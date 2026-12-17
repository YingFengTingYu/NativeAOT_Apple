"""Project conversions between SwiftUI layout spaces and RealityKit scenes or entities."""
import numerics
from reality_events import lookup
from view_protocols import append_box

UI = 'CoordinateSpaceProtocol'
REALITY = 'RealityCoordinateSpace'
PROTOCOL = 'RealityCoordinateSpaceConverting'
CONTENT = 'RealityViewContent'
# The external label distinguishes three operations with identical SIMD3 inputs.
VALUES = (
    ('point', 'Point3D', 'SIMD3<Float>'),
    ('vector', 'Vector3D', 'SIMD3<Float>'),
    ('size', 'Size3D', 'SIMD3<Float>'),
    ('rotation', 'Rotation3D', 'simd_quatf'),
    ('transform', 'AffineTransform3D', 'Transform'),
    ('boundingBox', 'Rect3D', 'BoundingBox'),
)


def signatures():
    for source, dest in ((UI, REALITY), (REALITY, UI)):
        spaces = ['some ' + source, 'some ' + dest]
        for owner in (CONTENT, PROTOCOL):
            yield (owner + '.transform(from:to:)', spaces, 'AffineTransform3D',
                   f'func transform(from: {spaces[0]}, to: {spaces[1]}) -> AffineTransform3D')
        for label, spatial, reality in VALUES:
            if source == UI:
                param, result = spatial, reality
                argument = '_ ' + ('rect' if label == 'boundingBox' else label)
                external, first, last = '_', 'space', 'realitySpace'
            else:
                param, result = reality, spatial
                argument = external = label
                first, last = 'realitySpace', 'space'
            yield (f'{PROTOCOL}.convert({external}:from:to:)', [param, *spaces], result,
                   f'func convert({argument}: {param}, from {first}: {spaces[0]}, to {last}: {spaces[1]}) -> {result}')


def select(rows):
    for name, params, result, declaration in signatures():
        found = [r for r in rows if r['name'] == name and r['parameters'] == params
                 and r['kind'] == 'method' and r['status'] == 'available']
        if (len(found) != 1 or found[0]['result'] != result or not found[0]['generic']
                or found[0]['declaration'].strip() != declaration):
            raise ValueError('Missing or ambiguous RealityKit conversion: ' + declaration)
        yield found[0]


def managed_type(typ):
    if typ in numerics.TYPES:
        return numerics.managed(typ)
    module = 'RealityKit' if typ in ('BoundingBox', 'Transform') else 'Spatial'
    return f'global::SwiftBindings.{module}.{typ}'


def append_coordinates(emitter, rows, types):
    if lookup(rows, REALITY, 'protocol')['status'] != 'available':
        raise ValueError('Review RealityCoordinateSpace availability')
    spaces = {'SceneRealityCoordinateSpace', 'Entity', 'AnchorEntity', 'ModelEntity', 'ViewAttachmentEntity'}
    if not spaces.issubset(types):
        raise ValueError('Missing RealityKit coordinate spaces: ' + str(sorted(spaces.difference(types))))
    emitter.managed.append('namespace SwiftBindings.RealityKit {')
    append_box(emitter, 'RealityKit', REALITY, spaces)
    for row in select(rows):
        emit_conversion(emitter, row)
    emitter.managed.append('}')


def emit_conversion(emitter, row):
    owner, selector = row['name'].split('.')
    protocol = owner == PROTOCOL
    params = row['parameters']
    result = row['result']
    source, dest = (p.removeprefix('some ') for p in params[-2:])
    method = 'Transform'
    arguments = []
    formals, calls = [], []
    native = ['_ raw: UnsafeMutableRawPointer']
    abi = ['SwiftHandle raw']
    steps = ['global::UIKit.MainThread.VerifyAccess();']
    if protocol:
        formals.append('this IRealityViewContent context')
        steps.append('ArgumentNullException.ThrowIfNull(context);')
        calls.append('context.Content')
    else:
        calls.append('handle')
    if len(params) == 3:
        typ = params[0]
        label = selector.split('(')[1].split(':')[0]
        method = 'Convert' + (label[0].upper() + label[1:] if label != '_' else '')
        cs = managed_type(typ)
        formals.append(cs + ' value')
        if typ in numerics.TYPES:
            native.append('_ input: UnsafePointer<Float>')
            abi.append(f'in {cs} input')
            calls.append('in value')
            arg = numerics.read(typ, 'input')
        else:
            steps.append('ArgumentNullException.ThrowIfNull(value);')
            native.append('_ input: UnsafeMutableRawPointer')
            abi.append('SwiftHandle input')
            calls.append('value.Handle')
            arg = f'vsbBorrow(input, {typ}.self).value'
        arguments.append(('' if label == '_' else label + ': ') + arg)
    for name, space in (('from', source), ('to', dest)):
        prefix = 'global::SwiftBindings.SwiftUI.' if space == UI else ''
        formals.append(f'{prefix}I{space} {name}')
        steps.append(f'ArgumentNullException.ThrowIfNull({name});')
        native.append(f'_ {name}: UnsafeMutableRawPointer')
        abi.append('SwiftHandle ' + name)
        calls.append(f'{name}.{space}Handle')
        arguments.append(f'{name}: vsb{space}({name})')
    token = ('vsbspace' + ('protocol' if protocol else 'content') +
             ('fromui' if source == UI else 'toui') + method.lower())
    if method == 'Convert':
        token += params[0].lower()
    invoke = 'host.' + selector.split('(')[0] + '(' + ', '.join(arguments) + ')'
    cs = managed_type(result)
    if result in numerics.TYPES:
        native.append('_ output: UnsafeMutablePointer<Float>')
        abi.append('out ' + cs + ' output')
        calls.append('out var lanes')
        native_ret, pinvoke_ret = 'Void', 'void'
        body = numerics.write(result, invoke)
        steps.extend([f'{token}({", ".join(calls)});', 'return lanes;'])
    else:
        native_ret, pinvoke_ret = 'UnsafeMutableRawPointer', 'nint'
        body = 'return vsbRetain(' + invoke + ')'
        steps.append(f'return new {cs}({token}({", ".join(calls)}));')
    annotation = ': any ' + PROTOCOL if protocol else ''
    emitter.swift.append(f'''@MainActor public func {token}({", ".join(native)}) -> {native_ret} {{
    let host{annotation} = vsbBorrow(raw, RealityViewContent.self).value
    {body}
}}''')
    static = 'static ' if protocol else ''
    declaration = 'static' if protocol else 'sealed'
    emitter.managed.append(f'''public {declaration} partial class {owner} {{
    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern {pinvoke_ret} {token}({", ".join(abi)});

    public {static}{cs} {method}({", ".join(formals)}) {{
        {(chr(10).join("        " + line for line in steps).lstrip())}
    }}
}}''')
    emitter.report.append(dict(module='RealityKit', id=row['id'], name=row['name'], status='swift-wrapper',
                               managed=f'SwiftBindings.RealityKit.{owner}.{method}',
                               imports={'call': dict(method=token, entryPoint='@' + token + '@')}))
