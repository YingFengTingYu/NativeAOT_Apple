"""Verify SwiftUI, Spatial and RealityKit overloads using Swift compiler output for the selected SDK."""
import re
import subprocess
import tempfile
from pathlib import Path

from build_platform import BRIDGE
from generate import exported
from component_audit import component_calls
from event_audit import event_calls
from coordinate_audit import coordinate_calls
from coding_audit import coding_calls
from scenes import scene_symbol
import modifier_audit
import compositor_layers
import environment_keys
import reality_entities
import reality_materials
import reality_animation
from mesh_audit import mesh_calls


def enum_payload(functions, linked, row):
    entry = row['imports']['call']['entryPoint']
    name = row['name'].partition('(')[0]
    expected = '#' + name + '!enumelt'
    # Require materialization of the expected case. Merely allocating
    # payload storage (init_enum_data_addr) doesn't initialize an enum.
    cases = re.findall(r'^\s*(?:inject_enum_addr %\d+|%\d+ = enum [^\n]+?), (#[^\s,]+!enumelt)',
                       functions.get(entry, ''), re.M)
    if entry not in linked or [s.replace(chr(96), '') for s in cases].count(expected) != 1:
        raise ValueError('Expected one enum payload injection for ' + name)
    return dict(entryPoint=entry, element=expected)


def check_calls(sil, linked, rows):
    # Read SIL before optimization. An inlinable SwiftUI initializer can
    # disappear from the optimized object's undefined-symbol table.
    functions = {name: body for name, body in re.findall(
        r"^sil [^\n]*?@(\$s\S+) : [^\n]*\{\n(.*?)^\} // end sil function ", sil, re.S | re.M)}
    from reality_tracked import verify_clocks
    verify_clocks(functions, linked, rows)
    from reality_buffers import verify_mesh_protocol
    verify_mesh_protocol(functions, linked, rows)
    from entity_lists import verify_lists
    verify_lists(functions, linked, rows)
    from spatial_simd import verify_calls
    verify_calls(functions, linked, rows)

    def references(symbol):
        return re.findall(r' = function_ref @(\$s\S+|' + re.escape(modifier_audit.SECTION_ENTRY) +
                          r') : ', functions[symbol])

    def matching_bodies(entry, target):
        # Nested observed states produce nested closures. Only follow bodies
        # owned by this wrapper and reachable from its linked entry point.
        pending, visited, matches = [entry], set(), []
        while pending:
            current = pending.pop()
            if current in visited:
                continue
            visited.add(current)
            calls = references(current)
            matches.extend([current] * calls.count(target))
            pending.extend(c for c in calls if c.startswith(entry) and c in functions)
        return matches

    verified = {}
    for row in rows:
        if row.get('module') == 'SwiftUI' and row['name'].startswith('ImageRenderer.'):
            import image_renderer
            image_renderer.verify(row, functions, linked, references)
            continue
        if protocol := row.get('factoryProtocol'):
            from view_protocols import factory_call
            proof = factory_call(protocol, row['name'], row['id'], row['imports'])
            entry = proof['entryPoint']
            if (row['module'] != 'SwiftUI' or entry not in functions or entry not in linked or
                    references(entry).count(proof['factory']) != 1):
                raise ValueError(f"Wrong static extension for {row['name']} in {entry}: expected {proof['factory']}")
            verified['SwiftUI:' + row['id']] = dict(factoryCall=proof)
            continue
        if row['module'] == 'ARKit' and row.get('trackingInput'):
            key = 'ARKit:' + row['id']
            entry = row['imports']['call']['entryPoint']
            if not row['id'].startswith('s:') or entry not in functions or entry not in linked:
                raise ValueError('Missing compiled tracking wrapper for ' + key)
            if row['trackingInput'] == 'source':
                expected = '#Accessory.Source.device!enumelt'
                # SIL materializes the enum payload in-place. Require the
                # injection in this wrapper, not just a payload projection.
                injections = re.findall(r'^\s*inject_enum_addr %\d+, (\S+)', functions[entry], re.M)
                bodies = [entry] if injections == [expected] else []
            elif row['id'].endswith('cfc'):
                expected = '$s' + row['id'][2:-1] + 'C'
                bodies = matching_bodies(entry, expected)
            else:
                raise ValueError('Unexpected tracking initializer ' + key)
            if len(bodies) != 1:
                raise ValueError('ARKit tracking overload mismatch for ' + key)
            verified[key] = dict(entryPoint=entry, body=bodies[0], trackingTarget=expected)
            continue
        if row['module'] == 'ARKit' and (row.get('providerElement') or row.get('pixelBuffer') or row['name'] in (
                'CameraFrameProvider.CameraFrameUpdates.makeAsyncIterator()',
                'CameraFrameProvider.CameraFrameUpdates.Iterator.next()')):
            key = 'ARKit:' + row['id']
            expected = '$s' + row['id'].removeprefix('s:')
            if row.get('providerElement') or row.get('pixelBuffer'):
                entry = row['imports']['get']['entryPoint']
                if not expected.endswith('vp'):
                    raise ValueError('Unexpected ARKit getter ID ' + key)
                expected = expected[:-1] + 'g'
            else:
                name = 'vsbcameraiterator'
                entry, = [entry for entry in linked if str(len(name)) + name in entry]
            if not row['id'].startswith('s:') or entry not in functions or entry not in linked:
                raise ValueError('Missing compiled ARKit wrapper for ' + key)
            bodies = matching_bodies(entry, expected)
            if len(bodies) != 1:
                raise ValueError(f'ARKit overload mismatch for {key} in {entry}')
            field = 'pixelGetter' if row.get('pixelBuffer') else 'providerCall'
            verified[key] = {'entryPoint': entry, 'body': bodies[0], field: expected}
            continue
        spatial = row['module'] == 'Spatial' and '.init(' in row['name'] and 'binaryFloat' in row
        material = (row['module'] == 'RealityKit' and row['status'] == 'swift-wrapper'
                    and row['name'] in reality_materials.CONSTRUCTORS)
        entity = row['module'] == 'RealityKit' and row['name'] in reality_entities.CONSTRUCTORS
        mesh = row['module'] == 'RealityKit' and row.get('meshElement') and row['name'].startswith('MeshBuffer.init(')
        animation = (row.get('animationValue') or row.get('sequenceElement')) and '.init(' in row['name']
        model = row['module'] == 'RealityKit' and row.get('contentBuilder') and row['name'].startswith('Model3D.init(')
        if row['module'] != 'SwiftUI' and not (spatial or material or entity or mesh or animation or model or row.get('frameworkModifier')):
            continue
        if row['status'] not in ('swift-wrapper', 'adapter'):
            continue
        key = row['module'] + ':' + row['id']
        if row['name'].startswith(modifier_audit.DIALOGS):
            # SwiftUI evaluates the modifier in the observed content closure.
            # An overload used elsewhere in the same compilation is unrelated.
            entry = row['imports']['call']['entryPoint']
            if not row['id'].startswith('s:') or entry not in linked or entry not in functions:
                raise ValueError('Missing compiled SwiftUI dialog wrapper for ' + key)
            expected = '$s' + row['id'][2:]
            bodies = [name for name in references(entry) if name.startswith(entry) and name in functions
                      and references(name).count(expected) == 1]
            if len(bodies) != 1:
                raise ValueError('SwiftUI dialog overload mismatch for ' + key + ' in ' + entry)
            verified[key] = dict(entryPoint=entry, body=bodies[0], modifier=expected)
            continue
        if row['name'].startswith(modifier_audit.SEARCH):
            entry = row['imports']['call']['entryPoint']
            expected = '$s' + row['id'][2:]
            if not row['id'].startswith('s:') or entry not in linked or entry not in functions:
                raise ValueError('Missing compiled SwiftUI search wrapper for ' + key)
            bodies = matching_bodies(entry, expected)
            if len(bodies) != 1:
                raise ValueError('SwiftUI search overload mismatch for ' + key + ' in ' + entry)
            verified[key] = dict(entryPoint=entry, body=bodies[0], searchModifier=expected)
            continue
        if row.get('managedSetter'):
            if not row['id'].startswith('s:') or not row['id'].endswith('ip') or set(row['imports']) != {'get', 'set'}:
                raise ValueError('Incomplete SwiftUI subscript for ' + key)
            calls = {}
            for role, link in row['imports'].items():
                entry = link['entryPoint']
                target = '$s' + row['id'][2:-1] + role[0]
                bodies = matching_bodies(entry, target) if entry in linked and entry in functions else []
                if len(bodies) != 1:
                    raise ValueError(f'SwiftUI subscript {role} mismatch for {key} in {entry}')
                calls[role] = dict(entryPoint=entry, body=bodies[0], target=target)
            verified[key] = dict(subscriptCalls=calls)
            continue
        if modifier_audit.modifier(row['name'], row['status']):
            entry = row['imports']['call']['entryPoint']
            if entry not in linked or entry not in functions:
                raise ValueError('Missing compiled SwiftUI modifier wrapper for ' + key)
            matches = [(target, body) for target in modifier_audit.targets(row['id'], row['name'])
                       for body in matching_bodies(entry, target)]
            # A variadic toolbar wrapper calls the same overload once for each
            # argument count, including the call without explicit placements.
            if len(matches) != 1 + row.get('toolbarArity', 0) or len(set(matches)) != 1:
                raise ValueError(f"SwiftUI modifier overload mismatch for {key} in {entry}: {matches}")
            target, body = matches[0]
            verified[key] = dict(entryPoint=entry, body=body, swiftModifier=target)
            continue
        if not (spatial or material or entity or mesh or animation or row.get('contentBuilder')) and not row['name'].startswith(('WindowGroup.init(', 'ImmersiveSpace.init(', 'Text.init(',
                                       'ForEach.init(', 'VStack.init(', 'ScrollView.init(',
                                       'ScrollPosition.init(', 'TabViewCustomization.init()',
                                       'Button.init(', 'TextField.init(', 'NavigationStack.init(', 'GeometryReader.init(', 'GeometryReader3D.init(')):
            continue
        if not row['id'].startswith('s:') or not row['id'].endswith('fc'):
            raise ValueError('Unexpected constructor ID ' + key)
        # Symbol graph IDs name the initializing form (fc). Construction
        # from a metatype references its allocating entry point (fC).
        constructor = '$s' + row['id'][2:-1] + 'C'
        if row['status'] == 'adapter':
            # The legacy launch adapter shares its ID with a new scene factory.
            # Check the generated factory even for those two existing IDs.
            token = scene_symbol(row['id'])
            matches = [name for name in linked if str(len(token)) + token in name]
            if len(matches) != 1:
                raise ValueError('Missing or ambiguous generated factory for ' + key)
            entry = matches[0]
        else:
            entry = row['imports']['call']['entryPoint']
        if entry not in linked or entry not in functions:
            raise ValueError('Missing compiled initializer wrapper for ' + key)
        targets = reality_materials.targets(row['name'], row['id']) if material else {constructor}
        if model:
            import model_views
            targets = model_views.constructor_targets(row['name'], row['id'])
        if animation:
            targets = reality_animation.targets(row['name'], row['id'])
        if row['module'] == 'SwiftUI':
            targets = modifier_audit.constructor_targets(row['name'], row['id'])
        if entity:
            candidates = {s for name in functions if name.startswith(entry) for s in references(name)}
            targets = reality_entities.matching_constructors(row['id'], candidates)
        calls = [target for target in targets for _ in matching_bodies(entry, target)]
        if len(calls) != 1:
            raise ValueError('Initializer overload mismatch for ' + key + ' in ' + entry)
        verified[key] = dict(entryPoint=entry, constructor=calls[0])
    verified.update(environment_keys.audit(functions, linked, rows))
    verified.update(coordinate_calls(functions, linked, rows))
    verified.update(mesh_calls(functions, linked, rows))
    import app_storage
    verified.update(app_storage.audit(functions, linked, rows))
    import result_builders
    verified.update(result_builders.audit(functions, linked, rows))
    import reality_ik
    verified.update(reality_ik.audit(functions, linked, rows))
    import scene_hosting
    verified.update(scene_hosting.audit(functions, linked, rows))
    import application_entry
    verified.update(application_entry.audit(functions, linked, rows))
    import spatial_input
    verified.update(spatial_input.audit(functions, linked, rows))
    verified.update(compositor_layers.audit(sil, functions, linked, rows))
    verified.update(coding_calls(sil, functions, linked, rows))
    verified.update(event_calls(sil, functions, linked, rows))
    verified.update(component_calls(functions, linked, rows))
    for row in rows:
        if row.get('associatedCase'):
            key = row['module'] + ':' + row['id']
            verified.setdefault(key, {})['enumPayload'] = enum_payload(functions, linked, row)
    return verified


def audit_overloads(target, output, rows):
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / 'Bindings.sil'
        compile_target = target
        from paired_swift import bridge_target
        compile_target = bridge_target(target, Path(work), rows)
        if any(row['module'] == 'System' for row in rows):
            import system_module
            compile_target = system_module.bridge_target(compile_target)
        subprocess.run(['xcrun', 'swiftc', '-module-name', BRIDGE, *compile_target.flags, '-parse-as-library',
                        '-emit-silgen', '-o', path, output / 'Bindings.swift'], check=True)
        sil = path.read_text()
        linked = exported(output / 'libSwiftBindings.a')
        result = check_calls(sil, linked, rows)
        if any(call.get('constructor') == modifier_audit.SECTION_ENTRY for call in result.values()):
            sdk = Path(target.flags[target.flags.index('-sdk') + 1])
            folder = sdk / 'System/Library/Frameworks/SwiftUI.framework/Modules/SwiftUI.swiftmodule'
            interface, = folder.glob('arm64*-apple-xros*.swiftinterface')
            modifier_audit.verify_section_interface(interface.read_text())
        if any('spatialInit' in row for row in rows):
            from spatial_storage import verify_pairs
            bodies = dict(re.findall(r'^sil [^\n]*?@(\$s\S+) : [^\n]*\{\n(.*?)^\} // end sil function ', sil, re.S | re.M))
            for key, proof in verify_pairs(target, rows, target.inspect('Spatial'), sil, bodies, linked).items():
                result[key] = dict(spatialCall=proof)
    constructors = sum('constructor' in row or 'spatialCall' in row for row in result.values())
    dialogs = sum('modifier' in row for row in result.values())
    searches = sum('searchModifier' in row for row in result.values())
    modifiers = sum('swiftModifier' in row for row in result.values())
    coding = sum('requirement' in row for row in result.values())
    components = sum('componentCalls' in row for row in result.values())
    streams = sum('providerCall' in row for row in result.values())
    scenes = sum('sceneCalls' in row for row in result.values())
    meshes = sum('meshCalls' in row for row in result.values())
    metal = sum('metalCalls' in row for row in result.values())
    pixels = sum('pixelGetter' in row for row in result.values())
    tracking = sum('trackingTarget' in row for row in result.values())
    subscripts = sum('subscriptCalls' in row for row in result.values())
    coordinates = sum('coordinateCall' in row for row in result.values())
    layers = sum('compositorCalls' in row for row in result.values())
    events = len(result) - layers - coordinates - subscripts - tracking - pixels - metal - scenes - meshes - streams - components - constructors - dialogs - searches - modifiers - coding
    print(f'{target.rid} checked {constructors} SwiftUI, Spatial and RealityKit constructors, {dialogs} dialogs, {searches} search modifiers, {modifiers} other SwiftUI calls, {subscripts} read/write subscripts, {coding} coding requirements, {streams} ARKit stream calls, {components} component members, {scenes} scene calls, {layers} compositor members, {meshes} mesh members, {metal} Metal getters, {pixels} Core Video getters, {tracking} tracking inputs, {coordinates} RealityKit conversions and {events} RealityKit event calls in compiler SIL')
    return result
