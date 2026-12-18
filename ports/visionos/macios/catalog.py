"""Build a standalone, offline index from verified macios host, Swift or header inventories."""
import argparse
import json
import sys
from collections import Counter
from itertools import chain
from pathlib import Path

from access_summary import breakdown

HERE = Path(__file__).resolve().parent


def pending(member):
    return any(target['status'] == 'pending' for target in member['targets'].values())


def validate(doc):
    sys.path.insert(0, str(HERE.parent / 'swift'))
    try:
        from spatial_storage import QUATERNION, verify_quaternion
        import application_entry
    finally:
        sys.path.pop(0)
    members = doc['members']
    if not members or any(not r['targets'] for r in members.values()):
        raise ValueError('No target evidence for one or more symbols')
    for member in members.values():
        for target in member['targets'].values():
            if target['status'] not in {'bgen', 'bgen-override', 'swift-wrapper', 'swift-async',
                                       'direct', 'adapter', 'pending'} or not target.get('detail'):
                raise ValueError('Unknown binding status or missing member evidence')
    for key, member in members.items():
        for rid, target in member['targets'].items():
            if 'access' in target:
                access = target['access']
                if not access.get('message'):
                    raise ValueError('Missing access restriction for ' + key)
                if access.get('kind') == 'no-public-collection':
                    if (member['module'] != 'RealityKit' or not member['name'].startswith('Scene.AnchorCollection.')
                            or access.get('floors') != list(dict.fromkeys((doc['minimum'], doc['sdk'])))
                            or len(access.get('diagnostics', [])) != 2):
                        raise ValueError('Missing Scene.AnchorCollection compiler evidence for ' + key)
                elif access.get('kind') == 'localized-action-keys':
                    if (member['module'] != 'RealityKit' or member['name'] != 'Entity.accessibilityCustomActions'
                            or target['status'] != 'swift-wrapper'):
                        raise ValueError('Unexpected custom action input restriction for ' + key)
                elif (access.get('kind') != 'invalid-initializer' or key != 'Foundation:c:objc(cs)NSNotification(im)init'
                        or target['status'] != 'pending' or access.get('header') != 'Foundation/NSNotification.h'):
                    raise ValueError('Unknown public access restriction for ' + key)
            if 'applicationCall' in target or (key == 'UIKit:' + application_entry.MAIN and target['status'] != 'pending'):
                call = target.get('applicationCall', {})
                if (member['module'] != 'UIKit' or key != 'UIKit:' + application_entry.MAIN
                        or member['name'] != application_entry.NAME or target['status'] != 'swift-wrapper'
                        or target['detail'] != application_entry.MEMBER or target['declaration'] != application_entry.DECLARATION
                        or not call.get('entryPoint') or call.get('target') != '$s' + application_entry.MAIN[2:]):
                    raise ValueError('Invalid UIApplicationDelegate.main evidence for ' + key)
            if 'compositorCalls' in target:
                sys.path.insert(0, str(HERE.parent / 'swift'))
                try:
                    from compositor_layers import contract, native_target
                    from layer_metal import MEMBERS as device_properties, CALLS as device_calls
                    from symbols import TARGETS
                finally:
                    sys.path.pop(0)
                calls = target['compositorCalls']
                ident = key.partition(':')[2]
                spec = contract(ident, member['name'])
                if (member['name'] in device_properties or ident in device_calls) and TARGETS[rid][0] != 'xros':
                    raise ValueError('Physical compositor API on simulator: ' + key)
                if (member['module'] != 'CompositorServices' or not spec or target['status'] != 'swift-wrapper'
                        or target['detail'] != 'SwiftBindings.CompositorServices.' + spec[1]
                        or target['declaration'] != spec[0] or calls.keys() != spec[2].keys()
                        or any(not proof.get('entryPoint') or proof.get('target') != native_target(key.partition(':')[2], role)
                               for role, proof in calls.items())):
                    raise ValueError('Invalid compositor dispatch for ' + key)
            if 'spatialCall' not in target:
                if key == 'Spatial:' + QUATERNION and target['status'] != 'pending':
                    raise ValueError('Missing Spatial storage evidence for ' + key)
                continue
            proof = target['spatialCall']
            if key == 'Spatial:' + QUATERNION:
                if member['module'] != 'Spatial' or target['status'] != 'swift-wrapper':
                    raise ValueError('Invalid Spatial storage binding for ' + key)
                verify_quaternion(key, member['name'], target['detail'], proof, proof.get('entryPoint'))
                continue
            peer = members.get(proof.get('peer'), {})
            partner = peer.get('targets', {}).get(rid, {})
            other = partner.get('spatialCall', {})
            stored = proof.get('origin') == 'storage'
            if (member['module'] != 'Spatial' or member['name'] != peer.get('name') or
                    target['status'] != 'swift-wrapper' or target['detail'] == partner.get('detail') or
                    not proof.get('entryPoint') or not proof.get('target') or other.get('peer') != key or
                    proof.get('entryPoint') == other.get('entryPoint') or
                    proof.get('origin') not in {'storage', 'clang', 'overlay'} or
                    stored == (other.get('origin') == 'storage') or
                    (stored and (proof.get('storage', {}).get('symbol') != key or
                                 proof['storage'].get('outcome') not in {'zero-initialized', 'memberwise'}))):
                raise ValueError('Inconsistent Spatial initializer pair for ' + key)
    if doc['total'] != len(members) or doc['pending'] != sum(map(pending, members.values())):
        raise ValueError('Inventory summary disagrees with its individual symbols')
    if 'accessSummary' in doc and doc['accessSummary'] != breakdown(doc):
        raise ValueError('Access summary disagrees with per-target restrictions')


def valid_imports(module, name, value, imports):
    if value['status'] == 'adapter':
        return not imports
    if any(not link.get('entryPoint') or not link.get('method') for link in imports.values()):
        return False
    if module == 'RealityKit' and name in ('MeshResource.Part.subscript(_:)', 'MeshDescriptor.subscript(_:)'):
        sys.path.insert(0, str(HERE.parent / 'swift'))
        try:
            from reality_buffers import ALIASES, CONTAINERS
        finally:
            sys.path.pop(0)
        index = CONTAINERS.index(name.split('.subscript')[0])
        expected = {role + alias for role in ('get', 'set') for alias in ALIASES}
        return (value['status'] == 'swift-wrapper' and value['managed'].endswith('.Item')
                and set(imports) == expected and len({s['entryPoint'] for s in imports.values()}) == len(expected)
                and all(link['method'] == f'vsbmesh{index}{role.lower()}' and link['method'] in link['entryPoint']
                        for role, link in imports.items()))
    if value.get('writeOnly') or set(imports) == {'set'}:
        sys.path.insert(0, str(HERE.parent / 'swift'))
        try:
            from write_only import supported
        finally:
            sys.path.pop(0)
        return (value.get('name') == name and value.get('module') == module
                and value.get('imports') == imports and supported(value))
    return set(imports) in ({'call'}, {'get'}, {'get', 'set'})


def swift_inventory(inventories):
    """Merge verified per-target reports without counting missing declarations on unrelated targets."""
    members = {}
    settings = {(d['sdk'], d['minimum']) for d in inventories.values()}
    if len(settings) != 1:
        raise ValueError('Expected a consistent SDK and deployment target')
    sdk, minimum = settings.pop()
    for rid, doc in inventories.items():
        bound, declarations, gaps = doc['bound'], doc['boundDeclarations'], doc['notGenerated']
        if (bound.keys() != declarations.keys() or bound.keys() & gaps.keys()
                or not doc['requires'].keys() <= bound.keys()):
            raise ValueError('Conflicting Swift inventory or missing declaration on ' + rid)
        totals = {module: dict(public=0, bound=0, missing=0) for module in doc['frameworks']}
        for key, row in chain(declarations.items(), gaps.items()):
            module, _, symbol = key.partition(':')
            if module not in totals or not symbol or not row['declaration']:
                raise ValueError('Invalid Swift declaration ' + key)
            name = row['name']
            target = dict(declaration=row['declaration'], introduced=row['introduced'])
            if key in bound:
                value = bound[key]
                if (value['name'] != name or value['status'] not in {'swift-wrapper', 'swift-async', 'adapter', 'direct'}
                        or value.get('requires') != doc['requires'].get(key)):
                    raise ValueError('Inconsistent Swift binding for ' + key)
                imports = value.get('imports', {})
                if value.get('writeOnly'):
                    if value.get('id') != symbol or row['kind'] != 'property':
                        raise ValueError('Wrong write-only property ID for ' + key)
                if not valid_imports(module, name, value, imports):
                    raise ValueError('Incomplete Swift import evidence for ' + key)
                target.update(status=value['status'], detail=value['managed'], requires=value.get('requires'))
                specialization = value.get('builderSpecialization')
                if 'meshElement' in value:
                    specialization = {'Element': value['meshElement']}
                if 'anchorType' in value:
                    specialization = {'AnchorType': value['anchorType']}
                if 'sequenceElement' in value:
                    specialization = {'S': '[' + value['sequenceElement'] + ']'}
                if 'animationValue' in value:
                    owner = name.partition('.')[0]
                    action = module == 'RealityKit' and owner in ('ActionAnimation', 'ActionEventDefinition')
                    specialization = {('ActionType' if action else 'Value'): value['animationValue']}
                # Previous archives recorded the concrete type only on the
                # original declaration. Check that exact managed family too.
                if not specialization and row.get('specialization'):
                    owner = name.split('.')[0]
                    if (module == 'RealityKit' and owner in ('SampledAnimation', 'FromToByAnimation', 'FromToByAction')
                            and value['managed'].startswith('SwiftBindings.RealityKit.Float' + owner + '.')):
                        specialization = {'Value': 'Float'}
                    elif (module == 'SwiftUI' and owner == 'Picker'
                          and value['managed'].startswith('SwiftBindings.SwiftUI.ViewFactory.CreatePicker')):
                        specialization = {'SelectionValue': 'String'}
                if row.get('specialization') != specialization:
                    raise ValueError('Inconsistent Swift generic specialization for ' + key)
                if specialization:
                    target['specialization'] = specialization
                if imports:
                    target['accessors'] = {role: link.get('requires', value.get('requires'))
                                           for role, link in imports.items()}
                if 'spatialCall' in row:
                    proof = row['spatialCall']
                    entry = imports.get('call', {}).get('entryPoint')
                    if (not entry or proof.get('entryPoint') != entry or module != 'Spatial'
                            or not proof.get('target') or ('peer' in proof and not proof['peer'].startswith('Spatial:'))):
                        raise ValueError('Inconsistent Spatial constructor evidence for ' + key)
                    target['spatialCall'] = proof
                if 'trackingCall' in row:
                    proof = row['trackingCall']
                    entry = imports.get('call', {}).get('entryPoint')
                    expected = ('#Accessory.Source.device!enumelt' if name == 'Accessory.Source.device(_:)'
                                else '$s' + symbol[2:-1] + 'C' if symbol.endswith('cfc') else None)
                    if (not entry or proof.get('entryPoint') != entry or not proof.get('body', '').startswith(entry)
                            or module != 'ARKit' or not symbol.startswith('s:') or not expected
                            or proof.get('trackingTarget') != expected):
                        raise ValueError('Inconsistent ARKit tracking evidence for ' + key)
                    target['trackingCall'] = proof
                if 'pixelBufferCall' in row:
                    proof = row['pixelBufferCall']
                    entry = imports.get('get', {}).get('entryPoint')
                    if (not entry or proof.get('entryPoint') != entry or not proof.get('body', '').startswith(entry)
                            or module != 'ARKit' or not symbol.startswith('s:') or not symbol.endswith('vp')
                            or proof.get('pixelGetter') != '$s' + symbol[2:-1] + 'g'):
                        raise ValueError('Inconsistent Core Video getter evidence for ' + key)
                    target['pixelBufferCall'] = proof
                if module == 'SwiftUI' and name in ('EnvironmentValues.subscript(_:)', 'EnvironmentValues.managedObjectContext'):
                    calls = row.get('environmentCalls', {})
                    if (set(calls) != {'get', 'set'} or calls.keys() != imports.keys() or
                            any(proof.get('entryPoint') != imports[role]['entryPoint'] or
                                proof.get('target') != '$s' + symbol.removeprefix('s:')[:-1] + role[0] or
                                not proof.get('callee') or not proof.get('signature') for role, proof in calls.items())):
                        raise ValueError('Incomplete SwiftUI environment evidence for ' + key)
                    target['environmentCalls'] = calls
                if 'componentCalls' in row:
                    calls = row['componentCalls']
                    if (module != 'RealityKit' or not name.startswith(('Entity.ComponentSet.', 'Entity.Observable.Components.'))
                            or not symbol.startswith('s:') or not calls or calls.keys() != imports.keys()):
                        raise ValueError('Incomplete RealityKit component evidence for ' + key)
                    for role, proof in calls.items():
                        entry = imports[role]['entryPoint']
                        expected = '$s' + symbol[2:]
                        method = 'RealityKit.' + name.partition('(')[0]
                        if '.subscript(' in name:
                            method += '.setter' if role == 'set' else '.getter'
                            expected = expected[:-1] + ('s' if role == 'set' else 'g')
                        if (proof.get('entryPoint') != entry or not proof.get('body', '').startswith(entry)
                                or proof.get('target') != expected or not proof.get('callee', '').startswith('$s')
                                or not proof.get('signature', '').startswith(method)):
                            raise ValueError('Inconsistent RealityKit component evidence for ' + key)
                    target['componentCalls'] = calls
                if 'meshCalls' in row:
                    calls = row['meshCalls']
                    if module != 'RealityKit' or not calls or calls.keys() != imports.keys():
                        raise ValueError('Incomplete RealityKit mesh evidence for ' + key)
                    for role, proof in calls.items():
                        entry = imports[role]['entryPoint']
                        method = 'RealityKit.' + name.partition('(')[0]
                        signature = proof.get('signature', '')
                        label = '(' if role == 'call' else '.' + role + 'ter'
                        if (proof.get('entryPoint') != entry or not proof.get('body', '').startswith(entry)
                                or not proof.get('call', '').startswith('$s') or method + label not in signature
                                or ('async' in signature.split()) != (value['status'] == 'swift-async')):
                            raise ValueError('Inconsistent RealityKit mesh evidence for ' + key)
                    target['meshCalls'] = calls
                if 'sceneCalls' in row:
                    calls = row['sceneCalls']
                    path = name == 'Entity.subscript(_:)'
                    method = 'RealityKit.' + name.partition('(')[0]
                    roles = {'call'}
                    if path or symbol.endswith(('vp', 'ip')):
                        declaration = row['declaration'].strip()
                        writable = '{ get set }' in declaration or (declaration.startswith('var ') and '{' not in declaration)
                        roles = {'get', 'set'} if writable else {'get'}
                    if module != 'RealityKit' or set(calls) != roles or set(imports) != roles:
                        raise ValueError('Incomplete RealityKit scene evidence for ' + key)
                    for role, proof in calls.items():
                        entry = imports[role]['entryPoint']
                        signature = proof.get('signature', '').removeprefix('static ')
                        if path:
                            matches = signature == ('RealityKit.Entity.subscript.getter : '
                                                    '(RealityKit.BindTarget.EntityPath) -> RealityKit.Entity?')
                        elif role == 'call':
                            matches = signature.startswith((method + '(', method + '<'))
                        else:
                            matches = signature.startswith(method + '.' + role + 'ter : ')
                        direct = proof.get('call', '').startswith('$s')
                        if not direct and name == 'Scene.synchronizationService':
                            sys.path.insert(0, str(HERE.parent / 'swift'))
                            try:
                                from mesh_audit import synchronization_slot
                            finally:
                                sys.path.pop(0)
                            direct = all(proof.get(k) == v for k, v in synchronization_slot(role).items())
                        if (not entry or proof.get('entryPoint') != entry or not proof.get('body', '').startswith(entry)
                                or not direct or not matches):
                            raise ValueError('Inconsistent RealityKit scene evidence for ' + key)
                    target['sceneCalls'] = calls
                if 'applicationCall' in row:
                    if row['applicationCall'].get('entryPoint') != imports.get('call', {}).get('entryPoint'):
                        raise ValueError('Inconsistent UIKit entry wrapper for ' + key)
                    target['applicationCall'] = row['applicationCall']
                if 'compositorCalls' in row:
                    calls = row['compositorCalls']
                    if calls.keys() != imports.keys() or any(
                            proof.get('entryPoint') != imports[role]['entryPoint'] for role, proof in calls.items()):
                        raise ValueError('Inconsistent compositor import for ' + key)
                    target['compositorCalls'] = calls
                if 'metalCalls' in row:
                    calls = row['metalCalls']
                    proof = calls.get('get', {})
                    entry = imports.get('get', {}).get('entryPoint')
                    getter = module + '.' + name + '.getter : '
                    dispatch = proof.get('call', '').startswith('$s')
                    if key == 'RealityKit:s:17RealityFoundation15TextureResourceC8DrawableC7textureSo10MTLTexture_pvp':
                        # SIL can reach this getter through a class_method slot.
                        # Reuse the build audit's exact slot and method type.
                        sys.path.insert(0, str(HERE.parent / 'swift'))
                        try:
                            from mesh_audit import TEXTURE, TEXTURE_SLOT
                        finally:
                            sys.path.pop(0)
                        dispatch |= name == TEXTURE and all(proof.get(k) == v for k, v in TEXTURE_SLOT.items())
                    if (set(calls) != {'get'} or not entry or proof.get('entryPoint') != entry
                            or not proof.get('body', '').startswith(entry) or not dispatch
                            or not proof.get('signature', '').startswith(getter)):
                        raise ValueError('Inconsistent Metal getter evidence for ' + key)
                    target['metalCalls'] = calls
                if 'modifierCall' in row:
                    proof = row['modifierCall']
                    entry = imports.get('call', {}).get('entryPoint')
                    if (not entry or proof.get('entryPoint') != entry or not proof.get('swiftModifier')
                            or not proof.get('body', '').startswith(entry)):
                        raise ValueError('Inconsistent modifier call evidence for ' + key)
                    target['modifierCall'] = proof
            else:
                if row['framework'] != module or row['status'] not in ('available', 'introduced-later'):
                    raise ValueError('Invalid Swift gap for ' + key)
                target.update(status='pending', detail=row['reason'])
                if row.get('diagnostic'):
                    target['detail'] += ' · ' + row['diagnostic']
            if row.get('sourceModule'):
                target['sourceModule'] = row['sourceModule']
            totals[module]['public'] += 1
            totals[module]['bound' if key in bound else 'missing'] += 1
            member = members.setdefault(key, dict(module=module, name=name, kind=row.get('kind'), targets={}))
            if member['name'] != name:
                # Keep one pending selector when both SDKs prove different Swift
                # labels. Never allow a generated entry to use this exception.
                if len(member['targets']) != 1:
                    raise ValueError('Inconsistent Swift names across targets for ' + key)
                peer, previous = next(iter(member['targets'].items()))
                for source, other, left, right in ((rid, peer, target, previous), (peer, rid, previous, target)):
                    report = inventories[source].get('targetComparison', {}).get(module, {})
                    diff = report.get('declarations', {}).get(symbol, {})
                    if (left['status'] != 'pending' or left['detail'] != 'different-target-declaration'
                            or report.get('current') != source or report.get('other') != other
                            or diff.get('reason') != 'signature' or left['declaration'] == right['declaration']
                            or left['declaration'] not in diff.get('current', ())
                            or right['declaration'] not in diff.get('other', ())):
                        raise ValueError('Inconsistent Swift names across targets for ' + key)
                previous['name'], target['name'] = member['name'], name
            member['targets'][rid] = target
        for module, counts in totals.items():
            if any(n != doc['frameworks'][module][k] for k, n in counts.items()):
                raise ValueError('Swift counts disagree with individual symbols on ' + rid + ' for ' + module)
    return dict(scope='swift', members=members, total=len(members), pending=sum(map(pending, members.values())),
                sdk=sdk, minimum=minimum)


def header_inventory(inventories):
    """Index only bgen evidence from the public header audit, including type declarations."""
    settings = {(d['sdk'], d['minimum']) for d in inventories.values()}
    if len(settings) != 1:
        raise ValueError('Expected one header SDK and deployment target')
    sdk, minimum = settings.pop()
    members = {}
    for rid, doc in inventories.items():
        counts = Counter()
        for row in doc['symbols']:
            status = row['status']
            bound = 'exports' in row
            if status not in ('available', 'introduced-later', 'deprecated', 'unavailable'):
                raise ValueError('Unknown header availability on ' + rid)
            counts['exported' if bound else 'missing' if status == 'available' else status] += 1
            if status in ('deprecated', 'unavailable'):
                # A deprecated class may still be required in a live signature.
                # It is a legal reference type but never counts as a current export.
                if bound and status == 'unavailable':
                    raise ValueError('Ineligible header export on ' + rid)
                continue
            key = row['framework'] + ':' + row['id']
            member = members.setdefault(key, dict(module=row['framework'], name=row['name'], kind=row['kind'], targets={}))
            if (member['name'] != row['name'] or member['kind'] != row['kind'] or rid in member['targets']
                    or not row['id'] or not row['declaration'] or not row['minimum']):
                raise ValueError('Conflicting or incomplete header declaration ' + key)
            if bound:
                detail = row['exports']
                if not isinstance(detail, list) or not detail or any(not isinstance(v, str) or not v for v in detail):
                    raise ValueError('Missing managed exports for ' + key)
            else:
                detail = row.get('unboundReason', 'missing' if status == 'available' else status)
            member['targets'][rid] = dict(status='bgen' if bound else 'pending', detail=detail,
                                          declaration=row['declaration'], introduced='.'.join(map(str, row['minimum'])))
            if row.get('sourceModule'):
                member['targets'][rid]['sourceModule'] = row['sourceModule']
        if dict(counts) != doc['counts']:
            raise ValueError('Header summary disagrees with individual symbols on ' + rid)
    return dict(scope='headers', members=members, total=len(members), pending=sum(map(pending, members.values())),
                sdk=sdk, minimum=minimum)


def load_headers(folder):
    inventories = json.loads((folder / 'inventory.json').read_bytes())
    if inventories.keys() != build_targets().keys():
        raise ValueError('Missing or unexpected header targets')
    return with_version(header_inventory(inventories), folder)


def build_targets():
    # Reuse the build matrix, while allowing an older report to retain its
    # own recorded OS floor when viewed with a later SDK checkout.
    sys.path.insert(0, str(HERE.parents[1]))
    try:
        from apple.config import MINIMUM, TARGETS
    finally:
        sys.path.pop(0)
    return {rid: template.replace('xros' + MINIMUM, 'xros{}') for rid, (_, template) in TARGETS.items()}


def load_swift(folder):
    inventories = {}
    for rid, template in build_targets().items():
        inputs = [p for p in (folder / rid / 'swift-inventory.json', folder / (rid + '.swift.json')) if p.is_file()]
        if len(inputs) != 1:
            raise ValueError('Expected one audited Swift inventory for ' + rid)
        data = json.loads(inputs[0].read_bytes())
        triple = template.format(data['minimum'])
        if data['target'] != triple:
            raise ValueError('Wrong Swift target for ' + rid)
        inventories[rid] = data
    return with_version(swift_inventory(inventories), folder)


def with_version(doc, folder):
    release = folder / 'release.json'
    if release.is_file():
        receipt = json.loads(release.read_bytes())
        if receipt['xcodeSDK'] != doc['sdk']:
            raise ValueError('Release receipt does not match the inventory SDK')
        doc['workload'] = receipt['workload']
    return doc


def swift_graphs(members):
    return {row['module'] for row in members.values()} | {
        target['sourceModule'] for row in members.values() for target in row['targets'].values()
        if 'sourceModule' in target}


def new_reexport(item, known, allowed):
    # Some SDK graphs can be imported only through an existing umbrella.
    # Every target must identify a newly opted-in graph.
    sources = {t.get('sourceModule') for t in item['targets'].values()}
    return bool(sources) and sources.isdisjoint(known) and sources <= set(allowed)


def same_surface(previous, current, *, allow_new_header_frameworks=False, allow_new_header_fields=(), allow_new_header_members=(), allow_new_swift_frameworks=(),
                 allow_new_host_frameworks=(), verified_host_imports=()):
    before, after = previous['members'], current['members']
    original = {row['module'] for row in before.values()}
    added = after.keys() - before.keys()
    # Swift modules are opt-in by exact name. A new SDK, a disappearing
    # selector or a change within an existing framework still fails below.
    scope = current.get('scope')
    known_graphs = swift_graphs(before) if scope == 'swift' else set()
    imported = {(item['module'], target['sourceModule']) for item in before.values()
                for target in item['targets'].values() if 'sourceModule' in target}
    kinds = {}
    for key, item in before.items():
        kind = item.get('kind')
        # The enum scanner also imports C records. Clang represents their
        # fields as properties, distinct from Objective-C accessors.
        if scope == 'headers' and kind == 'property' and '@FI@' in key and ':c:objc' not in key:
            kind = 'struct.field'
        # A previous C value-function scan (e.g. CoreMIDI) does not
        # enumerate ObjC classes. Match the exact C function USR prefix.
        if scope == 'headers' and kind == 'func' and key.startswith(item['module'] + ':c:@F@'):
            kind = 'c.function'
        kinds.setdefault(item['module'], set()).add(kind)

    def allowed(key):
        item = after[key]
        module = item['module']
        if not key.startswith(module + ':'):
            return False
        if scope in (None, 'host') and key in verified_host_imports:
            return True
        if scope == 'swift' and module in original:
            return new_reexport(item, known_graphs, allow_new_swift_frameworks)
        if module in original:
            if scope == 'headers':
                # A public import may contribute classes, functions, records
                # and constants to an already scanned umbrella. Require the
                # exact new source module on every eligible target.
                sources = {t.get('sourceModule') for t in item['targets'].values()}
                if len(sources) == 1 and None not in sources:
                    source, = sources
                    return (source and source != module and (module, source) not in imported
                            and module + ':' + source in allow_new_header_members)
            # Permit the first full scan of a named framework, including
            # unbound declarations. Never allow removal or changes to existing
            # enum values, availability or projected selectors.
            if (scope == 'headers' and module in allow_new_header_members
                    and kinds[module] <= {'enum', 'enum.case', 'var', 'struct', 'struct.field', 'c.function'}):
                # A nested public framework can add entire enums to the
                # umbrella. Existing enums retain their exact case sets.
                if item.get('kind') == 'enum':
                    # Clang uses @EA@ for typedefs of anonymous enums.
                    return key.startswith((module + ':c:@E@', module + ':c:@EA@'))
                if item.get('kind') == 'enum.case':
                    parent = key.rpartition('@')[0]
                    return (parent in added and after[parent].get('kind') == 'enum'
                            and after[parent]['module'] == module)
                return item.get('kind') in {
                    'class', 'protocol', 'property', 'method', 'type.method', 'type.property',
                    'ivar', 'var', 'macro', 'typealias', 'struct', 'union', 'func'}
            return (scope == 'headers' and module in allow_new_header_fields
                    and kinds[module] <= {'enum', 'enum.case'} and item.get('kind') == 'var')
        return ((scope == 'headers' and allow_new_header_frameworks)
                or (scope == 'swift' and module in allow_new_swift_frameworks)
                or (scope in (None, 'host') and module in allow_new_host_frameworks))

    expansion = all(allowed(key) for key in added)
    if (current.get('scope') != previous.get('scope')
            or current['sdk'] != previous['sdk'] or current['minimum'] != previous['minimum']
            or not before.keys() <= after.keys() or (added and not expansion)
            or any(before[k]['targets'].keys() != after[k]['targets'].keys() for k in before)):
        raise ValueError('Compare inventories for the same SDK, deployment floor, IDs and targets')


def render(current, previous=None, *, allow_new_header_frameworks=False, allow_new_header_fields=(), allow_new_header_members=(), allow_new_swift_frameworks=(),
           allow_new_host_frameworks=()):
    validate(current)
    added = []
    if previous is not None:
        validate(previous)
        before = previous['members']
        after = current['members']
        same_surface(previous, current, allow_new_header_frameworks=allow_new_header_frameworks, allow_new_header_fields=allow_new_header_fields, allow_new_header_members=allow_new_header_members,
                     allow_new_swift_frameworks=allow_new_swift_frameworks,
                     allow_new_host_frameworks=allow_new_host_frameworks)
        added = [key for key in after if (key not in before or pending(before[key])) and not pending(after[key])]
    data = dict(scope=current.get('scope', 'host'), version=current.get('workload'),
                baseline=previous.get('workload') if previous else None,
                sdk=current['sdk'], minimum=current['minimum'], members=current['members'],
                added=added if previous is not None else None)
    if data['scope'] == 'host':
        data['accessSummary'] = breakdown(current)
    # Never let a native declaration terminate the containing script element.
    safe = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
    return (HERE / 'catalog.html').read_text(encoding='utf-8').replace('@@DATA@@', safe)


def load(path):
    doc = json.loads(path.read_bytes())
    release = path.parent.parent / 'release.json'
    if path.parent.name == 'host' and release.is_file():
        record = json.loads(release.read_bytes())
        if (record['xcodeSDK'], record['selected'], record['pending']) != (doc['sdk'], doc['total'], doc['pending']):
            raise ValueError('Release receipt does not match the host inventory')
        doc['workload'] = record['workload']
    return doc


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inventory', type=Path, help='Host coverage.json or a report directory with --swift or --headers')
    parser.add_argument('output', type=Path, help='Output HTML file')
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument('--headers', action='store_true', help='Read the macios public header audit from a report directory')
    scope.add_argument('--swift', action='store_true', help='Read both Swift inventories from a macios obj or verified directory')
    parser.add_argument('--previous', type=Path, help='Earlier inventory of the same public symbols')
    parser.add_argument('--allow-new-header-frameworks', action='store_true',
                        help='Permit additions from previously unaudited header frameworks only')
    parser.add_argument('--allow-new-header-members', dest='header_members', action='append', default=[],
                        help='Expand an enum-only module or add a named public header import (umbrella:source)')
    parser.add_argument('--allow-new-header-fields', dest='header_fields', action='append', default=[],
                        help='Add the first audited global variables of a named enum-only framework (repeatable)')
    parser.add_argument('--allow-new-host-framework', dest='host_frameworks', action='append', default=[],
                        help='Include a new host framework by exact name (repeatable)')
    parser.add_argument('--allow-new-swift-framework', dest='swift_frameworks', action='append', default=[],
                        help='Include this new Swift framework when comparing inventories (repeatable)')
    args = parser.parse_args()
    if args.output.suffix.lower() != '.html' or args.output.resolve() == (HERE / 'catalog.html').resolve():
        parser.error('Choose a separate .html file for the output')
    read = load_headers if args.headers else load_swift if args.swift else load
    old = read(args.previous) if args.previous else None
    args.output.write_text(render(read(args.inventory), old,
                                  allow_new_header_frameworks=args.allow_new_header_frameworks, allow_new_header_fields=args.header_fields, allow_new_header_members=args.header_members,
                                  allow_new_swift_frameworks=args.swift_frameworks,
                                  allow_new_host_frameworks=args.host_frameworks), encoding='utf-8')
