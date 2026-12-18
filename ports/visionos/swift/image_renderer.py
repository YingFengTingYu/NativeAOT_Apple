"""Bind SwiftUI.ImageRenderer over AnyView and audit its concrete SDK calls."""

from pathlib import Path

MEMBERS = {
    'ImageRenderer.allowedDynamicRange': '@MainActor final var allowedDynamicRange: Image.DynamicRange? { get set }',
    'ImageRenderer.cgImage': '@MainActor final var cgImage: CGImage? { get }',
    'ImageRenderer.colorMode': '@MainActor final var colorMode: ColorRenderingMode { get set }',
    'ImageRenderer.content': '@MainActor final var content: Content { get set }',
    'ImageRenderer.init(content:)': '@MainActor init(content view: Content)',
    'ImageRenderer.isObservationEnabled': '@export(implementation) final var isObservationEnabled: Bool { get set }',
    'ImageRenderer.isOpaque': '@MainActor final var isOpaque: Bool { get set }',
    'ImageRenderer.objectWillChange': 'final let objectWillChange: PassthroughSubject<Void, Never>',
    'ImageRenderer.proposedSize': '@MainActor final var proposedSize: ProposedViewSize { get set }',
    'ImageRenderer.render(rasterizationScale:renderer:)': '@MainActor final func render(rasterizationScale: CGFloat = 1, renderer: (CGSize, (CGContext) -> Void) -> Void)',
    'ImageRenderer.scale': '@MainActor final var scale: CGFloat { get set }',
    'ImageRenderer.uiImage': '@MainActor final var uiImage: UIImage? { get }',
}
POINTER = 'UnsafeMutableRawPointer'


def append(emitter, rows):
    records = {}
    for name, expected in MEMBERS.items():
        row, = [r for r in rows if r['name'] == name and r['status'] in ('available', 'introduced-later')]
        if row['declaration'].strip() != expected:
            raise ValueError('Review SwiftUI signature ' + name)
        records[name.split('.', 1)[1]] = row

    emitter.swift.append('''private typealias VSBImageRenderer = SwiftUI.ImageRenderer<SwiftUI.AnyView>
private typealias VSBImageRendererChanges = Combine.PassthroughSubject<Void, Never>''')
    code = (Path(__file__).parent / 'adapters' / 'ImageRenderer.cs.in').read_text()
    properties = []
    imports = {}

    def project(key, member, methods, owner='ImageRenderer'):
        row = records.pop(key) if key else None
        token = 'vsbimgr' + member.lower()
        entry = dict(module='SwiftUI', id=row['id'] if row else 'helper:' + token,
                     name=row['name'] if row else owner + '.' + member, status='swift-wrapper',
                     managed='SwiftBindings.SwiftUI.' + owner + '.' + member, imports={})
        (emitter.report if row else emitter.specializations).append(entry)
        for role, (swift, native, body) in methods.items():
            name = token + ('set' if role == 'set' else '')
            entry['imports'][role] = dict(method=name, entryPoint='@' + name + '@')
            floor = row['introduced'] if row and row['status'] == 'introduced-later' else None
            emitter.wrappers[len(emitter.swift)] = name, entry, floor
            emitter.swift.append(f'@MainActor public func {name}{swift} {{\n    {body}\n}}')
            imports.setdefault(owner, []).append(f'''        [DllImport("__Internal", EntryPoint = "@{name}@")]
        [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
        private static extern {native.replace("$", name)};''')
        return token

    new = 'init(content:)'
    project(new, 'Create', {'call': (f'(_ raw: {POINTER}) -> {POINTER}', 'nint $(SwiftHandle view)',
                                     'vsbRetain(VSBImageRenderer(content: vsbBorrow(raw, SwiftUI.AnyView.self).value))')})
    instance = 'vsbBorrow(raw, VSBImageRenderer.self).value'
    verify = 'global::UIKit.MainThread.VerifyAccess();'
    for field in ('content', 'proposedSize', 'colorMode', 'allowedDynamicRange', 'isOpaque', 'scale',
                  'isObservationEnabled', 'cgImage', 'uiImage', 'objectWillChange'):
        member = field[0].upper() + field[1:]
        path = instance + '.' + field
        ns = {'cgImage': 'global::CoreGraphics.CGImage', 'uiImage': 'global::UIKit.UIImage'}
        native, abi = POINTER, 'nint'
        value_type = 'SwiftHandle'
        if field in ('isOpaque', 'isObservationEnabled'):
            native, abi, managed = 'UInt8', 'byte', 'bool'
            get, read = path + ' ? 1 : 0', '$ != 0'
            write, arg, value_type = 'input != 0', 'value ? (byte)1 : (byte)0', abi
        elif field == 'scale':
            native, abi, managed = 'Double', 'double', 'double'
            get, read = 'Double(' + path + ')', '$'
            write, arg, value_type = 'CGFloat(input)', 'ValidScale(value)', abi
        elif field in ns:
            member = field[:2].upper() + 'Image'
            native, managed = POINTER + '?', ns[field] + '?'
            get = path + '.map { Unmanaged.passRetained($0).toOpaque() }'
            read = f'global::ObjCRuntime.Runtime.GetINativeObject<{ns[field]}>($, owns: true)'
        elif field == 'allowedDynamicRange':
            native, managed = POINTER + '?', 'ImageDynamicRange?'
            get, read = path + '.map { vsbRetain($0) }', '$ is var result && result != 0 ? new ImageDynamicRange(result) : null'
            write = 'input.map { vsbBorrow($0, SwiftUI.Image.DynamicRange.self).value }'
            arg = 'value?.Handle ?? SwiftHandle.Nil'
        else:
            managed = dict(content='AnyView', colorMode='ColorRenderingMode', proposedSize='ProposedViewSize',
                           objectWillChange='ImageRendererChanges')[field]
            get, read = 'vsbRetain(' + path + ')', 'new ' + managed + '($)'
            write, arg = f'vsbBorrow(input, SwiftUI.{managed}.self).value', 'value.Handle'
        methods = {'get': (f'(_ raw: {POINTER}) -> {native}', f'{abi} $(SwiftHandle self)', get)}
        if 'get set' in MEMBERS['ImageRenderer.' + field]:
            methods['set'] = (f'(_ raw: {POINTER}, _ input: {native})', f'void $(SwiftHandle self, {value_type} input)',
                              path + ' = ' + write)
        token = project(field, member, methods)
        properties.append(f'        /*available:{token}*/public {managed} {member} {{')
        properties.append(f'            get {{ /*guard:{token}*/ {verify} return {read.replace("$", token + "(handle)")}; }}')
        if 'set' in methods:
            properties.append(f'            set {{ /*guard:{token}set*/ {verify} {token}set(handle, {arg}); }}')
        properties.append('        }')

    project('render(rasterizationScale:renderer:)', 'Render', {'call': (
        '(_ raw: UnsafeMutableRawPointer, _ scale: Double, _ context: Int, '
        '_ callback: @convention(c) (Int, Double, Double, UnsafeMutableRawPointer) -> Void)',
        'unsafe void $(SwiftHandle self, double scale, nint context, delegate* unmanaged<nint, double, double, nint, void> callback)',
        instance + '''.render(rasterizationScale: CGFloat(scale)) { size, draw in
        withoutActuallyEscaping(draw) { fn in
            withUnsafePointer(to: fn) { ptr in
                callback(context, Double(size.width), Double(size.height), UnsafeMutableRawPointer(mutating: ptr))
            }
        }
    }''')})
    project(None, 'Draw', {'call': (
        f'(_ raw: {POINTER}, _ context: {POINTER})', 'void $(nint draw, nint context)',
        '''let draw = raw.assumingMemoryBound(to: ((CGContext) -> Void).self).pointee
    draw(Unmanaged<CGContext>.fromOpaque(context).takeUnretainedValue())''')}, 'ImageRenderPass')
    subject = 'vsbBorrow(raw, VSBImageRendererChanges.self).value'
    project(None, 'Subscribe', {'call': (
        f'(_ raw: {POINTER}, _ handler: {POINTER}) -> {POINTER}', 'nint $(SwiftHandle subject, SwiftHandle handler)',
        'let action = vsbBorrow(handler, VSBViewAction.self).value\n    return vsbRetain(' + subject +
        '.sink { action.perform() })')}, 'ImageRendererChanges')
    for member, arg in [('Send', ''), ('Complete', 'completion: .finished')]:
        project(None, member, {'call': (f'(_ raw: {POINTER})', 'void $(SwiftHandle subject)',
                                        subject + '.send(' + arg + ')')}, 'ImageRendererChanges')
    assert not records, records
    for owner, declarations in imports.items():
        code = code.replace('@' + owner + 'Imports@', '\n'.join(declarations))
    emitter.managed.append(code.replace('@Properties@', '\n'.join(properties)))


def verify(row, functions, linked, references):
    symbol = '$s' + row['id'].removeprefix('s:')
    # The graph uses the reexporting module and the UIKit overlay extension.
    symbol = symbol.replace('14CoreFoundation7CGFloatV', '12CoreGraphics7CGFloatV')
    symbol = symbol.replace('13ImageRendererCAAE02uiC0', '13ImageRendererC02uiC0')
    roles = {'get', 'set'} if 'get set' in MEMBERS[row['name']] else {'get'} if symbol.endswith('vp') else {'call'}
    if set(row['imports']) != roles:
        raise ValueError('Missing ImageRenderer accessors for ' + row['name'])
    for role, link in row['imports'].items():
        entry = link['entryPoint']
        target = symbol
        if role != 'call':
            target = symbol[:-1] + role[0]
        elif symbol.endswith('fc'):
            target = symbol[:-1] + 'C'
        if entry not in linked or entry not in functions or references(entry).count(target) != 1:
            raise ValueError(f'Unexpected ImageRenderer call in {entry}: expected {target}')
