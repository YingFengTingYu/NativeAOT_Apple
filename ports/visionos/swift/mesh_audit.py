"""Verify cross-framework mesh, scene and Metal dispatch against Swift's emitted calls."""
import re
import subprocess

from reality_queries import ENTITY_PATH, SCENE_CALLS, SCENE_PROPERTIES, SCENE_SUBSCRIPTS
import mesh_inputs
import reality_tracked


def canonical(name):
    # The ABI preserves RealityKit for types now owned by RealityFoundation.
    # Preserve the cross-import overlay, parameter labels and async/throws.
    return (name.replace('(extension in RealityKit):', '')
                .replace('(extension in RealityFoundation):', '')
                .replace('RealityFoundation.', 'RealityKit.')
                .replace('.__allocating_init(', '.init('))


def signatures_for(symbols):
    symbols = sorted(symbols)
    demangled = subprocess.check_output(['xcrun', 'swift-demangle', '--compact', *symbols], text=True).splitlines()
    if len(symbols) != len(demangled) or any(n.startswith('$s') for n in demangled):
        raise ValueError('Could not resolve Swift dispatch signatures')
    return dict(zip(symbols, map(canonical, demangled)))


def synchronization_slot(role):
    if role not in ('get', 'set'):
        raise ValueError('Unexpected synchronization service accessor')
    value = '(any SynchronizationService)?'
    method = f'() -> {value}' if role == 'get' else f'({value}) -> ()'
    return dict(call=f'#Scene.synchronizationService!{role}ter', methodType='(Scene) -> ' + method,
                signature=f'RealityKit.Scene.synchronizationService.{role}ter : RealityKit.SynchronizationService?')


def synchronization_calls(body, role):
    # Non-final Scene properties dispatch through a vtable. Require the typed
    # slot and an application of the very same SIL value.
    slot = synchronization_slot(role)
    prefix = re.escape(slot['call'] + ' : ' + slot['methodType'] + ', $@convention(method) ')
    for register in re.findall(r'(%\d+) = class_method %\d+, ' + prefix, body):
        for _ in re.finditer(r' = apply ' + register + r'\(', body):
            yield slot


TEXTURE = 'TextureResource.Drawable.texture'
TEXTURE_SLOT = dict(call='#' + TEXTURE + '!getter',
                    methodType='(TextureResource.Drawable) -> () -> any MTLTexture',
                    signature='RealityKit.' + TEXTURE + '.getter : __C.MTLTexture')


def texture_calls(body):
    method = TEXTURE_SLOT['call'] + ' : ' + TEXTURE_SLOT['methodType']
    abi = ' : $@convention(method) (@guaranteed TextureResource.Drawable) -> @owned any MTLTexture'
    for register, receiver in re.findall(r'(%\d+) = class_method (%\d+), ' +
                                         re.escape(method + ',' + abi[2:]), body):
        for _ in re.finditer(re.escape(f' = apply {register}({receiver})' + abi), body):
            yield TEXTURE_SLOT


def mesh_calls(functions, linked, rows):
    checks, symbols = [], set()
    for row in rows:
        if row['status'] not in ('swift-wrapper', 'swift-async'):
            continue
        metal = row.get('metalResult')
        if row['module'] != 'RealityKit' and not (metal and row['module'] == 'ARKit'):
            continue
        name = row['name']
        scene = name in SCENE_CALLS or row['id'] == reality_tracked.ID
        if not metal and not scene and name not in mesh_inputs.TARGETS and name not in ('MeshResource.ShapeExtrusionOptions.chamferProfile',
                        'MeshResource.init(extruding:extrusionOptions:)') and not (
                name in ('MeshResource.init(from:)', 'ShapeResource.generateStaticMesh(from:)') and 'ARKit' in row['id']):
            continue
        key = row['module'] + ':' + row['id']
        roles = {'get', 'set'} if name.endswith('.chamferProfile') else {'call'}
        if name in SCENE_PROPERTIES:
            roles = SCENE_PROPERTIES[name]
        elif metal or name == ENTITY_PATH:
            roles = {'get'}
        if not row['id'].startswith('s:') or set(row.get('imports', {})) != roles:
            raise ValueError('Missing RealityKit or Metal entry for ' + key)
        for role, link in row['imports'].items():
            entry = link['entryPoint']
            if entry not in functions or entry not in linked:
                raise ValueError('Missing compiled RealityKit or Metal wrapper for ' + key)
            pending, visited, candidates = [entry], set(), []
            while pending:
                body = pending.pop()
                if body in visited:
                    continue
                visited.add(body)
                for target in re.findall(r' = function_ref @(\$s\S+) : ', functions[body]):
                    if target.startswith(entry) and target in functions:
                        pending.append(target)
                    elif target.startswith(('$s17RealityFoundation', '$s10RealityKit', '$s5ARKit')):
                        candidates.append((body, target))
            if metal and name == TEXTURE:
                candidates.extend((body, slot) for body in visited for slot in texture_calls(functions[body]))
            if name == 'Scene.synchronizationService':
                candidates.extend((body, slot) for body in visited
                                  for slot in synchronization_calls(functions[body], role))
            expected = '$s' + row['id'][2:]
            if role != 'call':
                if not expected.endswith('ip' if name in SCENE_SUBSCRIPTS else 'vp'):
                    raise ValueError('Unexpected RealityKit or Metal property ID ' + key)
                expected = expected[:-1] + ('g' if role == 'get' else 's')
            field = 'metalCalls' if metal else 'sceneCalls' if scene else 'meshCalls'
            checks.append((key, role, entry, expected, candidates, field))
            symbols.add(expected)
            symbols.update(target for _, target in candidates if isinstance(target, str))
    if not checks:
        return {}
    signatures = signatures_for(symbols)
    verified = {}
    for key, role, entry, expected, candidates, field in checks:
        matches = [(body, call) for body, call in candidates if signatures[expected] ==
                   (call['signature'] if isinstance(call, dict) else signatures[call])]
        if len(matches) != 1:
            kind = 'Metal' if field == 'metalCalls' else field.removesuffix('Calls')
            raise ValueError(f'Unexpected {kind} dispatch for {key} {role} in {entry}: {matches}')
        body, call = matches[0]
        verified.setdefault(key, {field: {}})[field][role] = dict(
            entryPoint=entry, body=body, **(call if isinstance(call, dict) else
                                            dict(call=call, signature=signatures[call])))
    return verified
