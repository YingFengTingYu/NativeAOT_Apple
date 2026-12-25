#!/usr/bin/env python3
"""Audit public Swift members against actual per-RID imports, including unselected APIs."""
import argparse
import reality_animation
import storekit_pricing
from collections import Counter
import json
from pathlib import Path

from build_platform import OUTPUT
from constructor_audit import audit_overloads
from emit import HERE, gap_reason, owner_name
from symbols import MEMBERS, Target, TARGETS, MINIMUM

BOUND = {'direct', 'swift-wrapper', 'swift-async', 'adapter'}
BASELINE = HERE / 'baseline.json'


def imports(report):
    return {s['module'] + ':' + s['id']: s['managed'] for s in report['symbols'] if s['status'] in BOUND}


def regressions(previous, current):
    lost = [value for key, value in previous.items() if current.get(key) != value]
    if lost:
        raise ValueError(f'{len(lost)} lost or renamed Swift imports: ' + ', '.join(sorted(lost)[:10]))


def select_declaration(rows, row, module, projected):
    # Swift can import a single Clang selector as both a completion-handler
    # method and an async method/property. The USR by itself is ambiguous.
    key = row['id']
    name = projected.get(module + ':' + key)
    previous = rows.setdefault(key, row)
    if name and previous['name'] != name and row['name'] == name:
        rows[key] = row


def audit(target, output, spec):
    report = json.loads((output / 'swift-bound.json').read_text())
    if (report['target'], report['sdk']) != (target.triple, target.sdk_version):
        raise ValueError('Rebuild the Swift platform bindings for this Xcode SDK.')
    if any(s.get('writeOnly') for s in spec.values()):
        from write_only import audit as audit_setters
        audit_setters(report['symbols'], spec, (output / 'Bindings.swift').read_text())
    managed = imports(report)
    projected = {s['module'] + ':' + s['id']: s['name'] for s in report['symbols'] if s['status'] in BOUND}
    attachments = {s['module'] + ':' + s['id']: s.get('builderSpecialization') for s in report['symbols']
                   if s['name'].startswith('ModifiedContent.accessibility') and s['status'] in BOUND}
    columns = {s['module'] + ':' + s['id']: s.get('builderSpecialization', {}) for s in report['symbols']
               if s['name'].startswith('TableColumn.init(') and s['status'] in BOUND}
    anchor_types = {s['module'] + ':' + s['id']: s['anchorType'] for s in report['symbols']
                    if s.get('anchorType') and s['status'] in BOUND}
    sequences = {s['module'] + ':' + s['id']: s['sequenceElement'] for s in report['symbols']
                 if s.get('sequenceElement') and s['status'] in BOUND}
    animations = {s['module'] + ':' + s['id']: s['animationValue'] for s in report['symbols']
                  if s.get('animationValue') and s['status'] in BOUND}
    meshes = {s['module'] + ':' + s['id']: (s['meshElement'], s['managed'].split('.')[-1])
              for s in report['symbols'] if s.get('meshElement') and s['status'] in BOUND}
    statuses = {s['module'] + ':' + s['id']: s['status'] for s in report['symbols']}
    diagnostics = {s['module'] + ':' + s['id']: s['diagnostic'] for s in report['symbols'] if 'diagnostic' in s}
    requires = {s['module'] + ':' + s['id']: s['requires'] for s in report['symbols'] if 'requires' in s}
    summary, missing, found, declarations = {}, {}, {}, {}
    target_comparison = {}
    for name, config in spec.items():
        rows = {}
        for module in [config.get('module', name), *config.get('index', [])]:
            for row in target.inspect(module, extensions=True):
                # Retain the exact public graph, including new modules that
                # project into an existing umbrella namespace. The original
                # graph wins when a re-export repeats an existing USR.
                select_declaration(rows, dict(row, sourceModule=module), name, projected)
        owners = {r['name']: r for r in rows.values() if r['kind'] in ('class', 'struct', 'enum', 'protocol')
                  and r['status'] in ('available', 'introduced-later')}
        types = {key for key, value in owners.items() if value['kind'] != 'protocol'}
        omitted = {}
        if config.get('checkOverlayProperties'):
            import overlay_getters
            omitted = overlay_getters.verify(target, name, rows.values())
        obsolete = set()
        if name == 'Foundation' and config.get('canonicalSelectors'):
            from selector_forms import obsolete_factories
            obsolete = obsolete_factories(rows.values())
        aliases = {}
        if config.get('writeOnly'):
            from write_only import verify
            verify(target, name, rows.values())
        if config.get('canonicalSelectors'):
            from selector_forms import renamed, unavailable_imports
            aliases = renamed(target.inspect(name))
            omitted.update(unavailable_imports(name, rows.values()))
        common = None
        if config.get('pairedDeclarations'):
            from paired_swift import paired
            common = paired(target, name, target.inspect(name), target_comparison)
        globals_ = None
        if name == 'ARKit':
            from paired_swift import paired
            globals_ = paired(target, name, target.inspect(name), target_comparison)
        available = Counter()
        for row in rows.values():
            if row['kind'] not in MEMBERS:
                continue
            key = name + ':' + row['id']
            state = row['status']
            if key in managed:
                if projected[key] != row['name']:
                    raise ValueError('Swift import has no matching declaration for ' + key)
                if storekit_pricing.retained(name, row):
                    state = storekit_pricing.for_emission(row, target.minimum)['status']
                    if state == 'introduced-later' and requires.get(key) != row['introduced']:
                        raise ValueError('Missing visionOS 26.4 guard for ' + key)
                if state not in ('available', 'introduced-later'):
                    raise ValueError(f'Unexpected {state} import: {key}')
                state = 'bound' if state == 'available' and key not in requires else 'bound-later'
                found[key] = managed[key]
                if key in meshes:
                    import reality_buffers
                    if (reality_buffers.initializer(row) != meshes[key] or
                            meshes[key][0] not in config.get('meshElements', ())):
                        raise ValueError('Incorrect mesh array or sequence overload for ' + key)
                if key in columns:
                    import table_builders
                    if not table_builders.sort_matches(row, columns[key]):
                        raise ValueError('Incorrect TableColumn sort constraint for ' + key)
                if key in anchor_types:
                    import reality_tracked
                    reality_tracked.verify_events(owners)
                    if (not config.get('anchorUpdateEvents') or name != 'ARKit' or anchor_types[key] != 'WorldAnchor' or
                            row['path'][:2] != ['AnchorUpdate', 'Event'] or
                            row['declaration'] != reality_tracked.EVENT_SHAPES.get(row['path'][-1]) or
                            not managed[key].startswith('SwiftBindings.ARKit.' + reality_tracked.EVENT_BOX + '.')):
                        raise ValueError('Unverified AnchorUpdate event ' + key)
                if key in sequences and (not config.get('animationSequences') or
                                         sequences[key] != row.get('sequenceElement')):
                    raise ValueError('Incorrect sequence specialization for ' + key)
                if key in animations:
                    # Re-evaluate the original graph's same-type constraints. A
                    # wrapper's own specialization metadata is not independent evidence.
                    concrete = animations[key]
                    scope = reality_animation.joint_scope(row)
                    if scope and (not config.get('skeletalOperations') or concrete != reality_animation.JOINT or
                            not managed[key].startswith('SwiftBindings.RealityKit.' +
                                                        reality_animation.joint_owner(scope, owners) + '.')):
                        raise ValueError('Incorrect skeletal operation specialization for ' + key)
                    if row['path'][0] in reality_animation.ACTION_OWNERS:
                        if (concrete != config.get('animationAction') or not row.get('actionConstraint') or
                                not owners.get(concrete, {}).get('entityAction') or
                                not owners.get(row['path'][0], {}).get('actionConstraint')):
                            raise ValueError('Incorrect EntityAction specialization for ' + key)
                    elif (concrete not in row.get('animationValues', ()) or
                            concrete not in config.get('animationValues', ())):
                        raise ValueError(f'Animation type {concrete} does not satisfy {key}')
                if name == 'SwiftUI' and row['name'].startswith('ModifiedContent.accessibility'):
                    if (not row.get('attachment') or not config.get('accessibilityAttachments')
                            or row['attachment'] != attachments.get(key)):
                        raise ValueError('Unverified accessibility specialization for ' + key)
                # Capture the SDK declaration before lowering or generic specialization.
                # A managed method name alone cannot distinguish Swift overloads.
                declarations[key] = {field: row[field] for field in
                                     ('name', 'kind', 'declaration', 'introduced', 'generic')}
                if name == 'SwiftUI' and row['name'].startswith(('Tab.init(', 'TabView.init(', 'List.init(', 'ForEach.init(', 'ShareLink.init(', 'SharePreview.init(', 'TableColumn.init(', 'TextField.init(', 'Stepper.init(')):
                    declarations[key]['parameters'] = row['parameters']
                if name == 'RealityKit' and row['name'].startswith('Model3D.init('):
                    declarations[key]['parameters'] = row['parameters']
                if name == 'SwiftUI' and ('.buildBlock(' in row['name'] or row['name'].startswith('CommandsBuilder.')):
                    declarations[key]['parameters'] = row['parameters']
            elif state in ('available', 'introduced-later'):
                owner = owners.get(owner_name(row))
                why = gap_reason(row, owner, types, statuses.get(key))
                if row['id'] in aliases:
                    why = 'alternate-selector-spelling'
                shared = globals_ if globals_ is not None and row['kind'] == 'var' else common
                if shared is not None and row['id'] not in shared:
                    from paired_swift import missing_reason
                    why = missing_reason(row['id'], target_comparison[name]['declarations'])
                if row['id'] in obsolete:
                    why = 'renamed-swift-import'
                if row['id'] in omitted:
                    why = omitted[row['id']]
                if config.get('nonescapableTypes'):
                    from move_only import references
                    if references(row, config['nonescapableTypes']):
                        why = 'nonescapable-type'
                if config.get('noncopyableTypes'):
                    from move_only import references
                    if references(row, config['noncopyableTypes']):
                        why = 'noncopyable-type'
                missing[key] = dict(framework=name, name=row['name'], declaration=row['declaration'],
                                    kind=row['kind'], status=state, reason=why, introduced=row['introduced'],
                                    parameters=row['parameters'], result=row['result'], generic=row['generic'])
                if row['id'] in aliases:
                    missing[key]['canonicalCandidate'] = aliases[row['id']]
                if key in diagnostics:
                    missing[key]['diagnostic'] = diagnostics[key]
                if row.get('overrides'):
                    missing[key]['overrides'] = row['overrides']
            if key in declarations or key in missing:
                record = declarations[key] if key in declarations else missing[key]
                record['sourceModule'] = row['sourceModule']
            available[state] += 1
        total = sum(available[k] for k in ('available', 'bound', 'introduced-later', 'bound-later'))
        bound = available['bound'] + available['bound-later']
        summary[name] = dict(public=total, bound=bound, missing=total-bound, counts=dict(available))
        print(f'{target.rid} {name}: {bound}/{total} Swift members, {available["introduced-later"]} newer unbound')
    regressions(managed, found)
    for row in report['symbols']:
        if row.get('builderSpecialization') and row['status'] in BOUND:
            declarations[row['module'] + ':' + row['id']]['specialization'] = row['builderSpecialization']
        if row.get('meshElement') and row['status'] in BOUND:
            declarations[row['module'] + ':' + row['id']]['specialization'] = {'Element': row['meshElement']}
        if row.get('anchorType') and row['status'] in BOUND:
            declarations[row['module'] + ':' + row['id']]['specialization'] = {'AnchorType': row['anchorType']}
        if row.get('sequenceElement') and row['status'] in BOUND:
            declarations[row['module'] + ':' + row['id']]['specialization'] = {'S': '[' + row['sequenceElement'] + ']'}
        if row.get('animationValue') and row['status'] in BOUND:
            action = row['name'].partition('.')[0] in reality_animation.ACTION_OWNERS
            param = 'ActionType' if action else 'Value'
            declarations[row['module'] + ':' + row['id']]['specialization'] = {param: row['animationValue']}
    # Custom builders also construct enum payloads. Use the SDK declaration,
    # even when a specialization bypasses the ordinary associated-case emitter.
    evidence = []
    for row in report['symbols']:
        declaration = declarations.get(row['module'] + ':' + row['id'], {})
        if (row['status'] == 'swift-wrapper' and declaration.get('kind') == 'enum.case' and
                '(' in row['name'] and row['name'] != 'Accessory.Source.device(_:)'):
            row = dict(row, associatedCase=True)
        evidence.append(row)
    overloads = audit_overloads(target, output, evidence)
    for key, call in overloads.items():
        if 'enumPayload' in call:
            declarations[key]['enumPayload'] = call['enumPayload']
            call = {k: v for k, v in call.items() if k != 'enumPayload'}
            if not call:
                continue
        if call.keys() & {'preferenceCalls', 'resultBuilderCall', 'factoryCall', 'spatialCall', 'componentCalls', 'subscriptCalls', 'meshCalls', 'metalCalls', 'compositorCalls', 'sceneCalls', 'coordinateCall', 'environmentCalls', 'inputCalls', 'ikCalls', 'sceneDisplay', 'applicationCall'}:
            declarations[key].update(call)
            continue
        field = 'constructorCall' if 'constructor' in call else ('eventCall' if key.startswith('RealityKit:') else 'dialogCall')
        if 'swiftModifier' in call:
            field = 'modifierCall'
        if 'searchModifier' in call:
            field = 'searchCall'
        if 'trackingTarget' in call:
            field = 'trackingCall'
        if 'pixelGetter' in call:
            field = 'pixelBufferCall'
        if 'providerCall' in call:
            field = 'providerStreamCall'
        if 'requirement' in call:
            field = 'codingCall'
        declarations[key][field] = call
    document = dict(target=target.triple, sdk=target.sdk_version, minimum=target.minimum,
                    targetComparison=target_comparison,
                    frameworks=summary, bound=found, boundDeclarations=declarations, requires=requires, notGenerated=missing)
    (output / 'coverage.json').write_text(json.dumps(document, indent=2, sort_keys=True) + '\n')
    print(f'{target.rid}: {len(found)} bound, {len(missing)} pending')
    return found, missing


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, default=BASELINE)
    parser.add_argument('--record', action='store_true', help='Advance the baseline after both RID checks pass.')
    parser.add_argument('--require-complete', action='store_true', help='Fail for any uncovered public member.')
    args = parser.parse_args()
    spec = json.loads((HERE / 'platform.json').read_text())
    previous = json.loads(args.baseline.read_text()) if args.baseline.is_file() else {}
    if not previous and not args.record:
        parser.error('Missing Swift baseline. Use --record to create it.')
    common = None
    pending = set()
    for rid in TARGETS:
        current, missing = audit(Target(rid, MINIMUM), OUTPUT / rid, spec)
        if spec.get('RealityKit', {}).get('trackedAnchors'):
            from reality_tracked import shared
            current = shared(current, rid)
        if spec.get('RealityKit', {}).get('deviceOnlyTypes'):
            from physical import require_surface
            current = require_surface(current, TARGETS[rid][0] == 'xros')
        regressions(previous, current)
        if common is not None and current != common:
            raise ValueError('The two platform imports differ.')
        common = current
        pending.update(missing)
    if args.record:
        args.baseline.write_text(json.dumps(common, indent=2, sort_keys=True) + '\n')
    if args.require_complete and pending:
        raise SystemExit(f'{len(pending)} distinct Swift members remain uncovered')
