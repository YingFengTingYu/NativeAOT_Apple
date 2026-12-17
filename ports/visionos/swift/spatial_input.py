"""Spatial input across SwiftUI, Spatial, RealityKit and the compositor overlay."""
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent / 'adapters'
SOURCE = {
    'Spatial': [
        ('CoordinateSpace3D.worldReference', 'static var worldReference: WorldReferenceCoordinateSpace { get }',
         'Spatial.WorldReferenceCoordinateSpace.WorldReference', {'get': 'vsbspatialworld'})],
    'SwiftUI': [
        ('SpatialEventGesture.init(coordinateSpace3D:)', 'nonisolated init(coordinateSpace3D: some CoordinateSpace3D)',
         'SwiftUI.SpatialEventGesture.CreateCoordinateSpace3D', {'call': 'vsbspatialgesture'}),
        ('SpatialEventCollection.subscript(_:)',
         'subscript(position: SpatialEventCollection.Index) -> SpatialEventCollection.Event { get }',
         'SwiftUI.SpatialEventCollection.Item', {'get': 'vsbspatialposition'}),
        ('SpatialEventCollection.subscript(_:)',
         'subscript(index: SpatialEventCollection.Event.ID) -> SpatialEventCollection.Event? { get }',
         'SwiftUI.SpatialEventCollection.Item', {'get': 'vsbspatiallookup'}),
        ('SpatialEventCollection.Event.targetedEntity', 'var targetedEntity: Entity?',
         'SwiftUI.SpatialEventCollectionEvent.TargetedEntity', {'get': 'vsbspatialtarget', 'set': 'vsbsetspatialtarget'})],
    'CompositorServices': [
        ('SpatialEventCollection.Event.trackingAreaIdentifier',
         'var trackingAreaIdentifier: LayerRenderer.Drawable.TrackingArea.Identifier { get }',
         'SwiftUI.SpatialEventCollectionEvent.TrackingAreaIdentifier', {'get': 'vsbspatialarea'}),
        ('LayerRenderer.onSpatialEvent',
         '@MainActor @preconcurrency var onSpatialEvent: @MainActor (SpatialEventCollection) -> Void { get set }',
         'CompositorServices.LayerRenderer.OnSpatialEvent', {'get': 'vsbgetspatialaction', 'set': 'vsbsetspatialaction'})],
}


def append(emitter, modules):
    code = (HERE / 'SpatialInput.cs.in').read_text()
    prefix, *chunks = re.split(r'^// wrapper:(vsb\w+)\n', (HERE / 'SpatialInput.swift').read_text(), flags=re.M)
    bodies = dict(zip(chunks[::2], chunks[1::2]))
    if len(bodies) * 2 != len(chunks):
        raise ValueError('Duplicate spatial input wrapper')
    emitter.managed.append(code)
    emitter.swift.append(prefix)
    for module, declarations in SOURCE.items():
        for name, text, member, roles in declarations:
            matches = [r for r in modules[module] if r['name'] == name and r['declaration'].strip() == text
                       and r['status'] in ('available', 'introduced-later')]
            if len(matches) != 1:
                raise ValueError('Expected one public spatial input declaration for ' + text)
            row, = matches
            links = {k: dict(method=t, entryPoint='@' + t + '@') for k, t in roles.items()}
            entry = dict(module=module, id=row['id'], name=name, status='swift-wrapper',
                         managed='SwiftBindings.' + member, imports=links)
            emitter.report.append(entry)
            for token in roles.values():
                body = bodies.pop(token, '')
                if (body.count('public func ' + token + '(') != 1 or code.count('@' + token + '@') != 1
                        or code.count('/*guard:' + token + '*/') != 1):
                    raise ValueError('Incomplete spatial input wrapper ' + token)
                floor = row['introduced'] if row['status'] == 'introduced-later' else None
                emitter.wrappers[len(emitter.swift)] = (token, entry, floor)
                emitter.swift.append(body.rstrip())
    if bodies:
        raise ValueError('Unused spatial input wrapper')


def target(symbol, token, role):
    if not symbol.startswith('s:'):
        raise ValueError('Not a Swift spatial input symbol')
    suffixes = {'call': ('fc', 'fC'), 'get': ('p', 'g'), 'set': ('p', 's')}
    suffix, replacement = suffixes[role]
    if symbol.endswith('vpZ') and role == 'get':
        suffix, replacement = 'vpZ', 'vgZ'
    if not symbol.endswith(suffix):
        raise ValueError('Unexpected spatial input signature ' + symbol)
    name = '$s' + symbol[2:-len(suffix)] + replacement
    if token in ('vsbspatialtarget', 'vsbsetspatialtarget'):
        # The graph uses RealityFoundation. The ABI still spells the
        # re-exported Entity type with its original module.
        name = name.replace('14targetedEntity17RealityFoundation0G0C', '14targetedEntity10RealityKit0G0C')
    return name


def audit(functions, linked, rows):
    verified = {}
    for row in rows:
        if not any(row['name'] == spec[0] for spec in SOURCE.get(row['module'], [])) or row['status'] != 'swift-wrapper':
            continue
        key = row['module'] + ':' + row['id']
        calls = {}
        for role, link in row['imports'].items():
            entry = link['entryPoint']
            expected = target(row['id'], link['method'], role)
            refs = re.findall(r' = function_ref @(\S+) : ', functions.get(entry, ''))
            if entry not in linked or refs.count(expected) != 1:
                raise ValueError('Unexpected spatial input dispatch for ' + key + ' ' + role + ' ' + str(refs))
            calls[role] = dict(entryPoint=entry, target=expected)
        verified[key] = dict(inputCalls=calls)
    return verified


def verify(records, declarations):
    for key, row in records.items():
        module, _, symbol = key.partition(':')
        options = [spec for spec in SOURCE.get(module, []) if spec[0] == row['name']]
        if not options:
            continue
        decl = declarations[key]
        options = [spec for spec in options if spec[1] == decl['declaration'].strip()]
        if len(options) != 1:
            raise ValueError('Unexpected spatial input declaration ' + key)
        _, _, managed, roles = options[0]
        links, calls = row['imports'], decl.get('inputCalls', {})
        if (row['managed'] != 'SwiftBindings.' + managed or row['status'] != 'swift-wrapper'
                or roles.keys() != links.keys() or roles.keys() != calls.keys()):
            raise ValueError('Missing spatial input evidence ' + key)
        for role, token in roles.items():
            if (links[role]['method'] != token or
                    calls[role] != dict(entryPoint=links[role]['entryPoint'], target=target(symbol, token, role))):
                raise ValueError('Incorrect spatial input target ' + key)
