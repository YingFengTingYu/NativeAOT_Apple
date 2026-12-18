'''Project Spatial extensions on imported SIMD types without crossing a vector ABI.'''
import hashlib
import re

import numerics

FLOATS = {'Point3DFloat', 'Vector3DFloat', 'Size3DFloat', 'RotationAxis3DFloat',
          'SphericalCoordinates3DFloat', 'Rotation3DFloat'}
MATRICES = {'simd_float4x3', 'simd_float4x4', 'simd_double4x3', 'simd_double4x4', 'simd_quatd', 'simd_quatf'}


def shape(row):
    if row['status'] not in ('available', 'introduced-later'):
        return
    owner, _, member = row['name'].rpartition('.')
    if (row['kind'] == 'property' and owner == 'RotationAxis3DFloat' and member in ('x', 'y', 'z')
            and row['declaration'].strip() == f'var {member}: Float {{ get set }}'):
        return 'axis', owner, member
    if (row['name'] == 'SIMD3.applying(_:)' and row['id'].startswith('s:s5SIMD3V7SpatialSfRszrlE') and
            row['declaration'].strip() == 'func applying(_ transform: ProjectiveTransform3DFloat) -> simd_float3'):
        return 'apply', 'ProjectiveTransform3DFloat', 'simd_float3'
    if row['kind'] != 'init' or member != 'init(_:)' or len(row['parameters']) != 1:
        return
    source, = row['parameters']
    if not re.fullmatch(r'init\(_ \w+: ' + re.escape(source) + r'\)', row['declaration'].strip()):
        return
    if source == 'simd_packed_float4' and owner in FLOATS:
        return 'packed', owner, 'simd_float4'
    if owner in MATRICES:
        if source.removesuffix('Float') in ('AffineTransform3D', 'ProjectiveTransform3D', 'Pose3D', 'Rotation3D'):
            return 'convert', source, owner
    if owner in ('SIMD3', 'SIMD4') and source.removesuffix('Float') + 'Float' in FLOATS:
        # The two extensions have identical labels. Their generic constraints are
        # encoded in the precise identifier, not in the declaration fragment.
        match = re.fullmatch(r's:s5' + owner + r'V7SpatialS([df])RszrlEy.+cfc', row['id'])
        if match:
            precision = {'d': 'Double', 'f': 'Float'}[match[1]]
            return 'convert', source, f'{owner}<{precision}>'


def append(emitter, rows):
    by_id = {record['id']: record for record in emitter.report if record['module'] == 'Spatial'}
    emitter.managed.append('namespace SwiftBindings.Spatial {')
    for row in rows:
        plan = shape(row)
        if not plan:
            continue
        kind, typ, value = plan
        token = 'vsbspatialvalue' + hashlib.sha256(row['id'].encode()).hexdigest()[:16]
        entry = by_id.get(row['id'])
        if not entry:
            entry = dict(module='Spatial', name=row['name'], id=row['id'])
            emitter.report.append(entry)
        if 'managed' in entry:
            raise ValueError('Duplicate Spatial conversion ' + row['id'])
        entry.update(status='swift-wrapper', imports={})
        floor = row['introduced'] if row['status'] == 'introduced-later' else None

        def wrapper(role, suffix, params, result, body):
            symbol = token + suffix
            entry['imports'][role] = dict(method=symbol, entryPoint='@' + symbol + '@')
            emitter.wrappers[len(emitter.swift)] = symbol, entry, floor
            emitter.swift.append(f'public func {symbol}({params}){result} {{ {body} }}')

        def native(suffix, result, args):
            symbol = token + suffix
            return f'''    [DllImport("__Internal", EntryPoint = "@{symbol}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern {result} {symbol}({args});'''

        arg = '_ raw: UnsafeMutableRawPointer'
        source = f'vsbBorrow(raw, Spatial.{typ}.self).value'
        if kind == 'axis':
            method = 'Component' + value.upper()
            entry['managed'] = 'SwiftBindings.Spatial.' + typ + '.' + method
            wrapper('get', 'get', arg, ' -> Float', source + '.' + value)
            wrapper('set', 'set', arg + ', _ input: Float', '', source + '.' + value + ' = input')
            emitter.managed.append(f'''public sealed partial class {typ} {{
{native('get', 'float', 'SwiftHandle value')}
{native('set', 'void', 'SwiftHandle value, float component')}
    /*available:{token}get*/public float {method} {{
        get {{ /*guard:{token}get*/return {token}get(Handle); }}
        set {{ /*guard:{token}set*/{token}set(Handle, value); }}
    }}
}}''')
            continue

        vector = numerics.managed(value)
        if kind == 'packed':
            method = 'FromPackedVector'
            entry['managed'] = 'SwiftBindings.Spatial.' + typ + '.' + method
            wrapper('call', '', '_ input: UnsafePointer<Float>', ' -> UnsafeMutableRawPointer',
                    f'vsbRetain(Spatial.{typ}({numerics.read(value, "input")}))')
            emitter.managed.append(f'''public sealed partial class {typ} {{
{native('', 'nint', 'in ' + vector + ' value')}
    /*available:{token}*/public static {typ} {method}({vector} value) {{
        /*guard:{token}*/return new {typ}({token}(in value));
    }}
}}''')
            continue

        scalar = numerics.scalar(value)
        method = 'To' + numerics.TYPES[value][0]
        formals, abi, passed = '', '', ''
        expression = f'{value}({source})'
        if kind == 'apply':
            method = 'Applying'
            arg += ', _ input: UnsafePointer<Float>'
            expression = numerics.read(value, 'input') + '.applying(' + source + ')'
            formals, abi, passed = ', ' + vector + ' point', ', in ' + vector + ' point', ', in point'
        entry['managed'] = 'SwiftBindings.Spatial.SpatialConversions.' + method
        wrapper('call', '', arg + ', _ output: UnsafeMutablePointer<' + scalar + '>', '',
                numerics.write(value, expression))
        emitter.managed.append(f'''public static partial class SpatialConversions {{
{native('', 'void', 'SwiftHandle handle' + abi + ', out ' + vector + ' output')}
    /*available:{token}*/public static {vector} {method}(this {typ} value{formals}) {{
        /*guard:{token}*/ArgumentNullException.ThrowIfNull(value);
        {token}(value.Handle{passed}, out var output);
        return output;
    }}
}}''')
    emitter.managed.append('}')


def verify_calls(functions, linked, rows):
    for row in rows:
        if row['module'] != 'Spatial' or row['status'] != 'swift-wrapper':
            continue
        for role, link in row['imports'].items():
            if not link['method'].startswith('vsbspatialvalue'):
                continue
            entry = link['entryPoint']
            expected = '$s' + row['id'].removeprefix('s:')
            if role in ('get', 'set'):
                expected = expected[:-1] + role[0]
            elif expected.endswith('cfc'):
                expected = expected[:-1] + 'C'
            if entry not in linked or functions.get(entry, '').count('function_ref @' + expected + ' ') != 1:
                raise ValueError('Missing Spatial conversion ' + entry + ' -> ' + expected)
