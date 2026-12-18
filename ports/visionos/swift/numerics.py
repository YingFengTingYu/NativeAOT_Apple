"""Pass unpadded scalar lanes. Swift SIMD3 uses four lanes of storage."""
# On both supported ARM64 targets each CGFloat occupies one Double.
# Read the actual stored origin and size so negative extents are preserved.
GEOMETRY = {
    'CoreGraphics.CGAffineTransform': ('a', 'b', 'c', 'd', 'tx', 'ty'),
    'CoreGraphics.CGPoint': ('x', 'y'),
    'CoreGraphics.CGSize': ('width', 'height'),
    'CoreGraphics.CGVector': ('dx', 'dy'),
    'CoreGraphics.CGRect': ('origin.x', 'origin.y', 'size.width', 'size.height'),
}
# macios NSRange.Location and Length are signed native integers.
# Swift's NSNotFound sentinel must make a bit-exact round trip.
RANGE = 'Foundation.NSRange'
AXIS = '(x: CGFloat, y: CGFloat, z: CGFloat)'
TYPES = {
    RANGE: (RANGE, 2),
    AXIS: ('Double3', 3),
    **{key: (key, len(components)) for key, components in GEOMETRY.items()},
    'SIMD2<Float>': ('Vector2', 2), 'SIMD3<Float>': ('Vector3', 3), 'SIMD4<Float>': ('Vector4', 4),
    'simd_float2': ('Vector2', 2), 'simd_float3': ('Vector3', 3), 'simd_float4': ('Vector4', 4),
    'simd_quatf': ('Quaternion', 4), 'float4x4': ('Matrix4x4', 16), 'simd_float4x4': ('Matrix4x4', 16),
    'simd_double3': ('Double3', 3), 'simd_double4': ('Double4', 4), 'simd_packed_double4': ('Double4', 4),
    'SIMD3<Double>': ('Double3', 3), 'SIMD4<Double>': ('Double4', 4), 'simd_quatd': ('QuaternionD', 4),
    'simd_double3x3': ('Double3x3', 9), 'simd_double4x3': ('Double4x3', 12),
    'simd_float3x3': ('Float3x3', 9),
    'simd_float4x3': ('Float4x3', 12), 'simd_double4x4': ('Double4x4', 16),
}
OPTIONAL = {t + "?" for t in TYPES}


def managed(typ):
    if typ == RANGE or typ in GEOMETRY:
        return 'global::' + typ
    name = TYPES[typ][0]
    package = 'SwiftBindings.Simd' if name.startswith(('Double', 'Float')) or name == 'QuaternionD' else 'System.Numerics'
    return f'global::{package}.{name}'


def scalar(typ):
    if typ == RANGE:
        return 'Int'
    return 'Double' if typ == AXIS or typ in GEOMETRY or 'double' in typ or 'Double' in typ or typ == 'simd_quatd' else 'Float'


def read(typ, pointer):
    name, count = TYPES[typ]
    values = [f'{pointer}[{i}]' for i in range(count)]
    if typ == RANGE:
        return f'Foundation.NSRange(location: {values[0]}, length: {values[1]})'
    if typ == AXIS:
        return '(' + ', '.join(f'{k}: CGFloat({v})' for k, v in zip('xyz', values)) + ')'
    if typ in GEOMETRY:
        args = ', '.join(f'{k.split(".")[-1]}: {v}' for k, v in zip(GEOMETRY[typ], values))
        return f'{typ}({args})'
    if count > 4:
        # .NET Matrix4x4 uses row vectors. Its rows become Swift columns.
        height = int(name[-1])
        columns = [f'SIMD{height}<{scalar(typ)}>(' + ', '.join(values[i:i+height]) + ')'
                   for i in range(0, count, height)]
        matrix = 'simd_float4x4' if name == 'Matrix4x4' else typ
        return matrix + '(columns: (' + ', '.join(columns) + '))'
    vector = f'SIMD{count}<{scalar(typ)}>(' + ', '.join(values) + ')'
    return typ + '(vector: ' + vector + ')' if name.startswith('Quaternion') else vector


def write(typ, expression, output='output'):
    name, count = TYPES[typ]
    values = []
    for i in range(count):
        if typ == RANGE:
            field = 'value.' + ('location', 'length')[i]
        elif typ == AXIS:
            field = 'Double(value.' + 'xyz'[i] + ')'
        elif typ in GEOMETRY:
            field = 'value.' + GEOMETRY[typ][i]
        elif count > 4:
            height = int(name[-1])
            field = f'value.columns.{i // height}[{i % height}]'
        else:
            field = ('value.vector' if name.startswith('Quaternion') else 'value') + f'[{i}]'
        values.append(f'{output}[{i}] = {field}')
    return 'let value = ' + expression + '; ' + '; '.join(values)
