#!/usr/bin/env python3
"""Prioritize application-host symbols without hiding the larger framework inventory."""
import argparse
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
MEMBERS = {'method', 'type.method', 'property', 'type.property'}


def read(path):
    return json.loads(path.read_text())


def inventory(selected):
    entries = {}
    type_only = set()
    versions = set()

    def add(module, key, name, state, why, rid):
        owner = name.partition('.')[0]
        if owner not in selected.get(module, ()):
            return
        data = entries.setdefault(module + ':' + key, dict(module=module, owner=owner, name=name, targets={}))
        if data['name'] != name:
            raise ValueError(f'Different names for {key} on different platforms')
        data['targets'][rid] = dict(status=state, detail=why)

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
            add(module, key, name, state, why, 'objc-headers')

    for rid in TARGETS:
        directory = SWIFT / rid
        graph = read(directory / 'coverage.json')
        versions.add((graph['sdk'], graph['minimum']))
        for row in read(directory / 'swift-bound.json')['symbols']:
            identifier = row['module'] + ':' + row['id']
            if identifier in graph['bound'] and row.get('managed') == graph['bound'][identifier]:
                add(row['module'], row['id'], row['name'], row['status'], row['managed'], rid)
        for identifier, row in graph['notGenerated'].items():
            add(row['framework'], identifier.partition(':')[2], row['name'], 'pending', row['reason'], rid)
    expected = {(sdk_version(sdk), MINIMUM) for sdk, _ in TARGETS.values()}
    if versions != expected:
        raise ValueError('Rebuild reports for the current SDK and deployment target.')
    return entries, type_only


def main():
    parser = argparse.ArgumentParser(description=__doc__)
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
    lines = [f"# visionOS {doc['sdk']} 应用宿主绑定进度", "",
             f"重点类型清单共 {len(entries)} 个成员，已生成或接通 {len(entries)-missing} 个，待绑定 {missing} 个。",
             "Swift 取真机和模拟器声明的并集。Objective-C 使用真机公开头文件。一个符号在任一适用目标缺失就计为待绑定。",
             "统计反映签名与代理路由，行为另行验证。逐符号数据见同目录的 coverage.json。", "",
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
    if args.require_complete and (missing or incomplete):
        raise SystemExit('Host bindings remain incomplete.')


if __name__ == '__main__':
    main()
