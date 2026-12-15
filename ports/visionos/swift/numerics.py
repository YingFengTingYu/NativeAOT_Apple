"""Map System.Numerics fields explicitly. Swift SIMD3 uses four lanes of storage."""
TYPES = {
    'SIMD2<Float>': ('Vector2', 2), 'SIMD3<Float>': ('Vector3', 3), 'SIMD4<Float>': ('Vector4', 4),
    'simd_float2': ('Vector2', 2), 'simd_float3': ('Vector3', 3), 'simd_float4': ('Vector4', 4),
    'simd_quatf': ('Quaternion', 4), 'float4x4': ('Matrix4x4', 16), 'simd_float4x4': ('Matrix4x4', 16),
}


def managed(typ):
    return 'global::System.Numerics.' + TYPES[typ][0]


def read(typ, pointer):
    name, count = TYPES[typ]
    values = [f'{pointer}[{i}]' for i in range(count)]
    if name == 'Matrix4x4':
        # .NET row vectors correspond to Swift column vectors. Rows become columns.
        columns = ['SIMD4<Float>(' + ', '.join(values[i:i+4]) + ')' for i in range(0, 16, 4)]
        return 'simd_float4x4(columns: (' + ', '.join(columns) + '))'
    vector = f'SIMD{count}<Float>(' + ', '.join(values) + ')'
    return 'simd_quatf(vector: ' + vector + ')' if name == 'Quaternion' else vector


def write(typ, expression):
    name, count = TYPES[typ]
    values = []
    for i in range(count):
        if name == 'Matrix4x4':
            field = f'value.columns.{i // 4}[{i % 4}]'
        else:
            field = ('value.vector' if name == 'Quaternion' else 'value') + f'[{i}]'
        values.append(f'output[{i}] = {field}')
    return 'let value = ' + expression + '; ' + '; '.join(values)
