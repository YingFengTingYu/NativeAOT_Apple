#!/usr/bin/env python3
"""Prioritize application-host symbols without hiding the larger framework inventory."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'apple'))
from config import ROOT, TARGETS, MINIMUM, sdk_version

BASE = ROOT / 'artifacts/obj/apple'
OBJC = BASE / 'visionos-api'
SWIFT = BASE / 'visionos-swift'
REPORT = BASE / 'visionos-host'
BASELINE = HERE / 'host-baseline.json'
OBJC_BASELINE = HERE / 'bindings/baseline.json'
MEMBERS = {'method', 'type.method', 'property', 'type.property'}


def read(path):
    return json.loads(path.read_text())


def inventory(selected):
    entries = {}
    type_only = set()
    versions = set()

    def add(module, key, name, state, why, rid, source):
        owner = name.partition('.')[0]
        if owner not in selected.get(module, ()):
            return
        data = entries.setdefault(module + ':' + key, dict(module=module, owner=owner, name=name, targets={}))
        if data['name'] != name:
            raise ValueError(f'Different names for {key} on different platforms')
        target = dict(status=state, detail=why)
        if state == 'pending' or 'declaration' in source:
            target.update(declaration=source['declaration'].strip(), introduced=source.get('introduced'))
            for proof in ('constructorCall', 'dialogCall', 'eventCall'):
                if proof in source:
                    target[proof] = source[proof]
            if 'generic' in source:
                target['generic'] = source['generic']
        data['targets'][rid] = target

    objc = read(OBJC / 'bound.json')
    routed = read(OBJC / 'lifecycle.json')['routed']
    managed = (OBJC / 'Bindings.g.cs').read_text()
    for module in read(OBJC / 'coverage.json')['frameworks']:
        graph = read(OBJC / (module + '.json'))
        versions.add((graph['sdk'], graph['minimum']))
        for item in graph['symbols']:
            if item['kind'] == 'class' and item['status'] == 'available' and 'class ' + item['name'] + ' :' in managed:
                type_only.add(module + '.' + item['name'])
            if item['kind'] not in MEMBERS or item['status'] not in ('available', 'introduced-later'):
                continue
            key, name = item['id'], item['name']
            if objc.get(key) == name:
                state, why = 'generated', name
            elif name in routed:
                state, why = 'routed', routed[name]
            else:
                state, why = 'pending', item['status']
            add(module, key, name, state, why, 'objc-headers', item)

    for rid in TARGETS:
        directory = SWIFT / rid
        graph = read(directory / 'coverage.json')
        versions.add((graph['sdk'], graph['minimum']))
        if graph.get('boundDeclarations', {}).keys() != graph['bound'].keys():
            raise ValueError(f'Refresh Swift SDK declarations for {rid} without --reuse')
        for row in read(directory / 'swift-bound.json')['symbols']:
            identifier = row['module'] + ':' + row['id']
            if identifier in graph['bound'] and row.get('managed') == graph['bound'][identifier]:
                source = graph['boundDeclarations'][identifier]
                if source['name'] != row['name']:
                    raise ValueError(f'Inconsistent Swift declaration for {identifier} on {rid}')
                add(row['module'], row['id'], row['name'], row['status'], row['managed'], rid, source)
        for identifier, row in graph['notGenerated'].items():
            add(row['framework'], identifier.partition(':')[2], row['name'], 'pending', row['reason'], rid, row)
    expected = {(sdk_version(sdk), MINIMUM) for sdk, _ in TARGETS.values()}
    if versions != expected:
        raise ValueError('Rebuild reports for the current SDK and deployment target.')
    return entries, type_only


def pending_report(doc):
    groups = {}
    for key, row in doc['members'].items():
        pending = [(rid, t) for rid, t in row['targets'].items() if t['status'] == 'pending']
        if pending:
            groups.setdefault(row['module'] + '.' + row['owner'], []).append((row['name'], key, pending))
    lines = [f"# visionOS {doc['sdk']} 宿主待绑定声明", "",
             f"共 {doc['pending']} 项，按类型归类。最低版本取自符号图或头文件，未标注版本时仍需编译器确认。",
             "同一符号在两个目标上声明不同时分别列出。精确标识符可用于核对重载。", ""]
    reasons = Counter(tuple(sorted(set(t['detail'] for _, t in pending)))
                      for rows in groups.values() for _, _, pending in rows)
    if sum(reasons.values()) != doc['pending']:
        raise ValueError('Pending declaration count is inconsistent')
    if reasons:
        lines.extend(['## 待绑定原因', '',
                      '每个符号只计一次。两个目标的原因不同时合并显示。版本要求在下方单独列出。',
                      '未选入生成清单的 Swift 声明按原始签名分类。协议成员可能需要选择具体类型或实现泛型特化。', '',
                      '| 分类 | 公开成员数 |', '|---|---:|'])
        for labels, count in sorted(reasons.items(), key=lambda item: (-item[1], item[0])):
            lines.append('| ' + ' / '.join(f'`{label}`' for label in labels) + f' | {count} |')
        lines.append('')
    for owner, rows in sorted(groups.items()):
        lines.extend([f"## {owner}（{len(rows)}）", ""])
        for name, key, pending in sorted(rows):
            lines.append(f"- `` {name} ``")
            declarations = {}
            for rid, target in pending:
                group = (target['declaration'], target['introduced'], target['detail'],
                         target.get('access', {}).get('message'))
                declarations.setdefault(group, []).append(rid)
            for (signature, minimum, detail, restriction), rids in declarations.items():
                version = f' · visionOS {minimum}' if minimum and minimum != '0.0.0' else ''
                lines.append(f"  - {', '.join(rids)}{version} · `{detail}`")
                lines.append("  - `` " + " ".join(signature.split()) + " ``")
                if restriction:
                    lines.append("  - " + restriction)
            lines.append(f"  - `` {key} ``")
        lines.append("")
    return '\n'.join(lines)


def snapshot(doc):
    # Store each precise symbol once, grouped by the set of SDKs that expose it.
    # An unbound declaration is still part of the public inventory.
    owners = {name: {} for name in doc['owners']}
    for key, row in doc['members'].items():
        group = owners[row['module'] + '.' + row['owner']]
        targets = ','.join(sorted(row['targets']))
        state = 'pending' if any(t['status'] == 'pending' for t in row['targets'].values()) else 'bound'
        group.setdefault(targets, {}).setdefault(state, []).append(key)
    for owner in owners.values():
        for members in owner.values():
            for group in members.values():
                group.sort()
    return owners


def check_baseline(previous, doc):
    lost = sorted(previous.keys() - doc['owners'].keys())
    for name, groups in previous.items():
        for targets, states in groups.items():
            for state, keys in states.items():
                for key in keys:
                    row = doc['members'].get(key)
                    if not row or row['module'] + '.' + row['owner'] != name:
                        lost.append('missing ' + key)
                    elif set(targets.split(',')) - row['targets'].keys():
                        lost.append('lost platform for ' + key)
                    elif state == 'bound' and any(t['status'] == 'pending' for t in row['targets'].values()):
                        lost.append('unbound ' + key)
    if lost:
        raise ValueError(f'{len(lost)} host inventory regressions: ' + ', '.join(lost[:10]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--record', action='store_true', help='Advance the checked-in host inventory after verification.')
    parser.add_argument('--reuse', action='store_true', help='Reuse existing per-language reports from this build.')
    parser.add_argument('--require-complete', action='store_true')
    args = parser.parse_args()
    if not args.reuse:
        for language in ('bindings', 'swift'):
            subprocess.run([sys.executable, HERE / language / 'coverage.py'], check=True)
    selected = read(HERE / 'host-api.json')
    entries, declared = inventory(selected)
    type_only = []
    summary = {}
    incomplete = []
    for module, owners in selected.items():
        for owner in owners:
            rows = [v for v in entries.values() if v['module'] == module and v['owner'] == owner]
            pending = [row for row in rows if any(t['status'] == 'pending' for t in row['targets'].values())]
            if not rows:
                (type_only if module + "." + owner in declared else incomplete).append(module + '.' + owner)
            summary[module + '.' + owner] = dict(total=len(rows), pending=len(pending))
    missing = sum(x['pending'] for x in summary.values())
    doc = dict(sdk=sdk_version('xros'), minimum=MINIMUM, total=len(entries), pending=missing,
               unindexed=incomplete, typeOnly=type_only, owners=summary, members=entries)
    REPORT.mkdir(parents=True, exist_ok=True)
    (REPORT / 'coverage.json').write_text(json.dumps(doc, sort_keys=True, indent=2) + '\n')
    (REPORT / 'pending.md').write_text(pending_report(doc))
    lines = [f"# visionOS {doc['sdk']} 应用宿主绑定进度", "",
             f"重点类型清单共 {len(entries)} 个成员，已生成或接通 {len(entries)-missing} 个，待绑定 {missing} 个。",
             "Swift 取真机和模拟器声明的并集。Objective-C 使用真机公开头文件。一个符号在任一适用目标缺失就计为待绑定。",
             "统计反映签名与代理路由，行为另行验证。可查阅[待绑定声明](pending.md)和[逐符号数据](coverage.json)。", "",
             "| 框架 | 已接通 | 待绑定 | 合计 |", "|---|---:|---:|---:|"]
    for module in selected:
        group = [v for k, v in summary.items() if k.startswith(module + '.')]
        count, todo = (sum(r[k] for r in group) for k in ('total', 'pending'))
        lines.append(f"| {module} | {count-todo} | {todo} | {count} |")
    lines.extend(["", "## 类型清单", "", "| 类型 | 已接通 | 待绑定 | 合计 |", "|---|---:|---:|---:|"])
    for owner, item in summary.items():
        count, todo = item['total'], item['pending']
        lines.append(f"| `{owner}` | {count-todo} | {todo} | {count} |")
    if incomplete:
        lines.extend(["", "未找到声明的类型包括 " + "、".join(incomplete) + "。"])
    (REPORT / 'coverage.md').write_text('\n'.join(lines) + '\n')
    print(f'Host inventory: {len(entries)} unique declarations, {missing} pending, {len(incomplete)} unindexed owners')
    if incomplete:
        print('Check declarations for ' + ', '.join(incomplete))
    objc = read(OBJC / 'bound.json')
    if OBJC_BASELINE.is_file():
        lost = [v for k, v in read(OBJC_BASELINE).items() if objc.get(k) != v]
        if lost:
            raise ValueError(f'{len(lost)} lost Objective-C imports: ' + ', '.join(sorted(lost)[:10]))
    elif not args.record:
        parser.error('Missing Objective-C baseline. Use --record to create it.')
    if BASELINE.is_file():
        check_baseline(read(BASELINE), doc)
    elif not args.record:
        parser.error('Missing host baseline. Use --record to create it.')
    if args.record:
        if incomplete:
            raise SystemExit('Cannot record unindexed host types.')
        OBJC_BASELINE.write_text(json.dumps(objc, sort_keys=True, indent=2) + '\n')
        BASELINE.write_text(json.dumps(snapshot(doc), sort_keys=True, indent=2) + '\n')
    if args.require_complete and (missing or incomplete):
        raise SystemExit('Host bindings remain incomplete.')


if __name__ == '__main__':
    main()
