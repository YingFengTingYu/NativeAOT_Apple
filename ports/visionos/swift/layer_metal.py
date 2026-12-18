"""Project the layer Metal 4 configuration and queue only on the physical SDK."""

from pathlib import Path
from symbols import Target, TARGETS

CONFIG = 'LayerRenderer.Configuration.supportsMTL4'
QUEUE = 'LayerRenderer.commandQueue'
MEMBERS = {
    CONFIG: ('var supportsMTL4: Bool { get set }', 'LayerRendererConfiguration.SupportsMTL4',
             {'get': 'vsbconfigmetal4', 'set': 'vsbsetconfigmetal4'}),
    QUEUE: ('var commandQueue: any MTL4CommandQueue { get }', 'LayerRenderer.CommandQueue',
            {'get': 'vsbrenderqueue4'}),
}


# MTL3 and MTL4 render context methods have the same Swift name and
# different Clang IDs. Match on both, then verify the complete signature.
DRAW = 'LayerRenderer.Drawable.'
CONTEXT = DRAW + 'RenderContext.'
CALLS = {
    'c:@F@cp_drawable_mtl4_encode_present': (DRAW + 'encodePresent()', 'func encodePresent()',
                                             'LayerRenderer.TryRenderMetal4Frame', 'vsblayermetalframe'),
    'c:@F@cp_drawable_add_mtl4_render_context': (DRAW + 'addRenderContext()',
        'func addRenderContext() -> LayerRenderer.Drawable.RenderContext',
        'LayerDrawable.AddMetal4RenderContext', 'vsbaddmetalcontext'),
    'c:@F@cp_drawable_render_context_mtl4_draw_mask_on_stencil_attachment': (
        CONTEXT + 'drawMaskOnStencilAttachment(commandEncoder:value:)',
        'func drawMaskOnStencilAttachment(commandEncoder command_encoder: any MTL4RenderCommandEncoder, value: UInt8)',
        'LayerMetal4RenderContext.DrawMaskOnStencilAttachment', 'vsbmetalcontextmask'),
    'c:@F@cp_drawable_render_context_mtl4_end_encoding': (CONTEXT + 'endEncoding(commandEncoder:)',
        'func endEncoding(commandEncoder command_encoder: any MTL4RenderCommandEncoder)',
        'LayerMetal4RenderContext.EndEncoding', 'vsbendmetalcontext'),
}


def contract(ident, name):
    expected, signature, member, token = CALLS[ident]
    if name != expected:
        raise ValueError('Unexpected Metal 4 compositor name: ' + name)
    return signature, member, {'call': token}


def select(target, rows):
    def eligible(records):
        return [r for r in records if r['status'] in ('available', 'introduced-later') and
                (r['name'] in MEMBERS or r['id'] in CALLS or
                 (r['name'].startswith(DRAW) and 'MTL4RenderCommandEncoder' in r['declaration']))]

    records = eligible(rows)
    if target.sdk != 'xros':
        if records:
            raise ValueError('Review simulator support for the Metal 4 layer')
        rid, = [rid for rid, (sdk, _) in TARGETS.items() if sdk == 'xros']
        peer = Target(rid, target.minimum)
        if peer.sdk_version != target.sdk_version:
            raise ValueError('Metal 4 device and simulator SDK versions differ')
        records = eligible(peer.inspect('CompositorServices', extensions=True))
    for name, (signature, _, _) in MEMBERS.items():
        row, = [r for r in records if r['name'] == name]
        if row['declaration'].strip() != signature or not row.get('introduced'):
            raise ValueError('Review physical layer property ' + name)
    if len(records) != len(MEMBERS) + len(CALLS):
        raise ValueError('Review Metal 4 compositor inventory')
    for ident in CALLS:
        row, = [r for r in records if r['id'] == ident]
        if row['declaration'].strip() != contract(ident, row['name'])[0] or not row.get('introduced'):
            raise ValueError('Review Metal 4 compositor signature: ' + ident)
    return records


BODIES = {
    'vsbconfigmetal4': '''public func vsbconfigmetal4(_ raw: UnsafeMutableRawPointer) -> UInt8 {
    vsbBorrow(raw, LayerRenderer.Configuration.self).value.supportsMTL4 ? 1 : 0
}''',
    'vsbsetconfigmetal4': '''public func vsbsetconfigmetal4(_ raw: UnsafeMutableRawPointer, _ enabled: UInt8) {
    vsbBorrow(raw, LayerRenderer.Configuration.self).value.supportsMTL4 = enabled != 0
}''',
    'vsbrenderqueue4': '''public func vsbrenderqueue4(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let renderer = vsbBorrow(raw, VSBLayerContext.self).value.renderer
    guard renderer.configuration.supportsMTL4 else { return nil }
    return Unmanaged.passRetained(renderer.commandQueue as AnyObject).toOpaque()
}''',
}

MANAGED = '''namespace SwiftBindings.CompositorServices {
    public sealed partial class LayerRendererConfiguration {
        [DllImport("__Internal", EntryPoint = "@vsbconfigmetal4@")]
        [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
        private static extern byte vsbconfigmetal4(SwiftHandle config);
        [DllImport("__Internal", EntryPoint = "@vsbsetconfigmetal4@")]
        [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
        private static extern void vsbsetconfigmetal4(SwiftHandle config, byte enabled);

        /*available:vsbconfigmetal4*/public bool SupportsMTL4 {
            get { /*guard:vsbconfigmetal4*/ return vsbconfigmetal4(Handle) != 0; }
            set { /*guard:vsbsetconfigmetal4*/ vsbsetconfigmetal4(Handle, value ? (byte)1 : (byte)0); }
        }
    }

    public sealed partial class LayerRenderer {
        [DllImport("__Internal", EntryPoint = "@vsbrenderqueue4@")]
        [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
        private static extern nint vsbrenderqueue4(SwiftHandle layer);

        /*available:vsbrenderqueue4*/public global::Metal.IMTL4CommandQueue CommandQueue {
            get {
                /*guard:vsbrenderqueue4*/ var raw = vsbrenderqueue4(handle);
                if (raw == 0) throw new InvalidOperationException("Enable Metal 4 in the layer configuration first.");
                return global::ObjCRuntime.Runtime.GetINativeObject<global::Metal.IMTL4CommandQueue>(raw, owns: true)!;
            }
        }
    }
}'''


def append(emitter, records):
    emitter.managed.append(MANAGED)
    config, = [r for r in records if r['name'] == CONFIG]
    emitter.swift.append('''private func vsbMetal4Layer(_ layer: LayerRenderer) -> Bool {
#if !targetEnvironment(simulator)
    if #available(visionOS @floor@, *) { return layer.configuration.supportsMTL4 }
#endif
    return false
}'''.replace('@floor@', config['introduced']))
    for name, (_, member, links) in MEMBERS.items():
        row, = [r for r in records if r['name'] == name]
        entry = dict(module='CompositorServices', id=row['id'], name=name, status='swift-wrapper',
                     managed='SwiftBindings.CompositorServices.' + member,
                     imports={role: dict(method=t, entryPoint='@' + t + '@') for role, t in links.items()})
        emitter.report.append(entry)
        for token in links.values():
            emitter.wrappers[len(emitter.swift)] = token, entry, row['introduced']
            emitter.swift.append(BODIES[token])

    adapters = Path(__file__).with_name('adapters')
    emitter.managed.append((adapters / 'LayerMetal4.cs.in').read_text())
    support, *methods = (adapters / 'LayerMetal4.swift').read_text().split('// wrapper:')
    bodies = dict(method.strip().split('\n', 1) for method in methods)
    if set(bodies) != {call[-1] for call in CALLS.values()} or len(methods) != len(CALLS):
        raise ValueError('Review Metal 4 compositor wrappers')
    frames = [r for r in records if r['id'] in CALLS]
    floor, = {r['introduced'] for r in frames}
    emitter.swift.append(support.replace('@floor@', floor))
    for row in frames:
        _, member, roles = contract(row['id'], row['name'])
        token = roles['call']
        entry = dict(module='CompositorServices', id=row['id'], name=row['name'], status='swift-wrapper',
                     managed='SwiftBindings.CompositorServices.' + member,
                     imports={'call': dict(method=token, entryPoint='@' + token + '@')})
        emitter.report.append(entry)
        emitter.wrappers[len(emitter.swift)] = token, entry, floor
        emitter.swift.append(bodies[token])
