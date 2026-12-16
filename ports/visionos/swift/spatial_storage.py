"""Distinguish public Clang factories, synthesized storage and Swift extensions."""
from copy import copy


# The Clang memberwise constructor is still public. The Swift extension
# with the same labels is deprecated and has a different precise identifier.
QUATERNION = 's:So12SPRotation3Da10quaternionABSo10simd_quatda_tcfc'


def verify_quaternion(key, name, managed, proof, entry):
    """Accept only the imported union initializer and its one verified helper."""
    storage = proof.get('storage', {})
    if (key != 'Spatial:' + QUATERNION or name != 'Rotation3D.init(quaternion:)' or
            managed != 'SwiftBindings.Spatial.Rotation3D.CreateQuaternion' or
            not entry or proof.get('entryPoint') != entry or 'peer' in proof or
            proof.get('origin') != 'storage' or proof.get('function') != 'storedRotation' or
            proof.get('target') != '$sSo14storedRotationySo12SPRotation3DaSo10simd_quatdaFTo' or
            storage.get('symbol') != key or storage.get('outcome') != 'quaternion-store' or
            storage.get('call') != '$s' + QUATERNION[2:-1] + 'C'):
        raise ValueError('Invalid Spatial quaternion storage proof for ' + key)


def reference_header(suffix, number):
    precision = number.lower()
    header = f"""
static inline SPAffineTransform3D{suffix} zeroAffine{suffix}(void) {{
    return (SPAffineTransform3D{suffix}){{0}};
}}
static inline SPProjectiveTransform3D{suffix} zeroProjective{suffix}(void) {{
    return (SPProjectiveTransform3D{suffix}){{0}};
}}
static inline SPRotation3D{suffix} zeroRotation{suffix}(void) {{
    return (SPRotation3D{suffix}){{0}};
}}
static inline SPAngle{suffix} makeAngle{suffix}({precision} value) {{
    return SPAngle{suffix}MakeWithRadians(value);
}}
static inline SPRect3D{suffix} makeRect{suffix}(SPPoint3D{suffix} point, SPSize3D{suffix} size) {{
    return SPRect3D{suffix}MakeAtOrigin(point, size);
}}
static inline SPPose3D{suffix} storedPose{suffix}(SPPoint3D{suffix} p, SPRotation3D{suffix} r) {{
    return (SPPose3D{suffix}){{.position = p, .rotation = r}};
}}
static inline SPScaledPose3D{suffix} storedScaledPose{suffix}(SPPoint3D{suffix} p, SPRotation3D{suffix} r, {precision} s) {{
    return (SPScaledPose3D{suffix}){{.position = p, .rotation = r, .scale = s}};
}}
static inline SPRay3D{suffix} storedRay{suffix}(SPPoint3D{suffix} p, SPVector3D{suffix} v) {{
    return (SPRay3D{suffix}){{.origin = p, .direction = v}};
}}
"""
    if not suffix:
        header += """
static inline SPRotation3D storedRotation(simd_quatd q) {
    return (SPRotation3D){.quaternion = q};
}
"""
    return header


def projection(row):
    """Only specialize the known parameter shapes, and only for platform Spatial."""
    if row['kind'] != 'init' or row.get('generic') or len(row['path']) != 2:
        return None
    owner, selector = row['path']
    if (row['id'] == QUATERNION and owner == 'Rotation3D' and selector == 'init(quaternion:)'
            and row['parameters'] == ['simd_quatd']):
        return dict(origin='storage', function='storedRotation', member='CreateQuaternion')
    suffix = 'Float' if owner.endswith('Float') else ''
    scalar = suffix or 'Double'
    base = owner.removesuffix('Float')
    rules = {
        'Rotation3D': ('', [], 'zeroRotation'),
        'AffineTransform3D': ('', [], 'zeroAffine'),
        'ProjectiveTransform3D': ('', [], 'zeroProjective'),
        'Pose3D': ('position:rotation:', ['Point3D' + suffix, 'Rotation3D' + suffix], 'storedPose'),
        'ScaledPose3D': ('position:rotation:scale:', ['Point3D' + suffix, 'Rotation3D' + suffix, scalar], 'storedScaledPose'),
        'Ray3D': ('origin:direction:', ['Point3D' + suffix, 'Vector3D' + suffix], 'storedRay'),
        'Angle2D': ('radians:', [scalar], 'makeAngle'),
        'Rect3D': ('origin:size:', ['Point3D' + suffix, 'Size3D' + suffix], 'makeRect'),
    }
    if base not in rules:
        return None
    labels, parameters, function = rules[base]
    if selector != 'init(' + labels + ')' or parameters != row['parameters']:
        return None
    symbol = row['id']
    native = 'SP' + ('Angle' + suffix if base == 'Angle2D' else owner)
    prefix = f's:So{len(native)}{native}a'
    if function.startswith('make'):
        factory = 'MakeWithRadians' if base == 'Angle2D' else 'MakeAtOrigin'
        if symbol.startswith('c:@F@' + native + factory + '#'):
            return dict(origin='clang', function=function + suffix)
    if not symbol.startswith(prefix) or not symbol.endswith('cfc'):
        return None
    if symbol.startswith(prefix + '7SpatialE'):
        return None if function.startswith('make') else dict(origin='overlay')
    result = dict(origin='storage', member='CreateStored' if labels else 'CreateZeroed')
    if not function.startswith('make'):
        result['function'] = function + suffix
    return result


def bridge_target(target, work, rows):
    # Import public C declarations into this platform bridge only. Application
    # modules and symbol graph extraction keep their unmodified search paths.
    folder = work / 'storage'
    folder.mkdir(exist_ok=True)
    (folder / 'module.modulemap').write_text('module VSBSpatialStorage { header "Storage.h" export * }\n')
    header = ''.join(reference_header(suffix, scalar) for suffix, scalar in [('', 'Double'), ('Float', 'Float')])
    import re
    from symbols import version as parse_version
    active = {plan['function']: plan.get('minimum') for row in rows
              if (plan := row.get('spatialInit')) and 'function' in plan}
    functions = []
    for match in re.finditer(r'^static inline \w+ (\w+)\(.*?^\}', header, re.M | re.S):
        name = match[1]
        if name not in active:
            continue
        if version := active[name]:
            parse_version(version)
            functions.append('__API_AVAILABLE(visionos(' + version + '))')
        functions.append(match[0])
    (folder / 'Storage.h').write_text('#include <Spatial/Spatial.h>\n' + '\n'.join(functions) + '\n')
    result = copy(target)
    result.flags = [*target.flags, '-I', folder]
    return result


def verify_pairs(target, rows, inventory, sil, functions, linked):
    """Check both calls and the compiler's synthesized storage initializer."""
    import re
    from symbols import version
    from check_collisions import constructor, inspect_storage

    sources = {r['id']: r for r in inventory if r['kind'] == 'init'}
    groups = {}
    for row in rows:
        if row['module'] != 'Spatial' or row['status'] != 'swift-wrapper':
            continue
        source = sources.get(row['id'])
        plan = projection(source) if source else None
        if not plan and 'spatialInit' not in row:
            continue
        actual = dict(row.get('spatialInit', {}))
        declared = actual.pop('minimum', None)
        # swiftc may raise the floor if a symbol graph omits availability.
        if (not plan or plan != actual or
                (declared and version(row.get('requires', '0.0')) < version(declared))):
            raise ValueError('Unexpected Spatial initializer or availability: ' + row['id'])
        groups.setdefault(source['name'], []).append(row)

    probes = {}
    proofs = {}
    clang = dict(re.findall(r'^sil [^\n]*?\[clang (\w+)\] @(\$s\S+) : \$@convention\(c\)', sil, re.M))
    for name, group in groups.items():
        if len(group) == 1 and group[0]['id'] == QUATERNION:
            row, = group
            key = 'Spatial:' + QUATERNION
            entry = row['imports']['call']['entryPoint']
            helper = row['spatialInit']['function']
            expected = clang.get(helper)
            calls = re.findall(r' = function_ref @(\$s\S+) : ', functions.get(entry, ''))
            if not expected or entry not in linked or calls.count(expected) != 1:
                raise ValueError('Missing Spatial quaternion storage call for ' + key)
            probes[key] = {}
            proofs[key] = dict(entryPoint=entry, origin='storage', function=helper, target=expected)
            continue
        if len(group) != 2 or sum(r['spatialInit']['origin'] == 'storage' for r in group) != 1:
            raise ValueError('Missing Spatial initializer pair: ' + name)
        storage, peer = sorted(group, key=lambda r: r['spatialInit']['origin'] != 'storage')
        storage_id = 'Spatial:' + storage['id']
        peer_id = 'Spatial:' + peer['id']
        probes[storage_id] = dict(peer=peer_id)
        for row, other in ((storage, peer_id), (peer, storage_id)):
            key = 'Spatial:' + row['id']
            entry = row['imports']['call']['entryPoint']
            if entry not in linked or entry not in functions:
                raise ValueError('Missing compiled Spatial wrapper for ' + key)
            spec = row['spatialInit']
            helper = spec.get('function')
            expected = clang.get(helper) if helper else constructor(row['id'])
            calls = re.findall(r' = function_ref @(\$s\S+) : ', functions[entry])
            if not expected or calls.count(expected) != 1:
                raise ValueError('Spatial overload mismatch for ' + key)
            proofs[key] = dict(entryPoint=entry, origin=spec['origin'], peer=other, target=expected)
            if helper:
                proofs[key]['function'] = helper
    if probes:
        inspect_storage(target, probes, inventory)
    for key, probe in probes.items():
        evidence = probe.get('storageProbe', {})
        wanted = 'zero-initialized' if not sources[key.partition(':')[2]]['parameters'] else 'memberwise'
        if key == 'Spatial:' + QUATERNION:
            wanted = 'quaternion-store'
        if evidence.get('symbol') != key or evidence.get('outcome') != wanted:
            raise ValueError('Missing synthesized storage evidence for ' + key)
        proofs[key]['storage'] = evidence
    return proofs
