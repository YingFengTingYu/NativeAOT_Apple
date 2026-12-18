"""Project the layer Metal 4 configuration and queue only on the physical SDK."""

from symbols import Target, TARGETS

CONFIG = 'LayerRenderer.Configuration.supportsMTL4'
QUEUE = 'LayerRenderer.commandQueue'
MEMBERS = {
    CONFIG: ('var supportsMTL4: Bool { get set }', 'LayerRendererConfiguration.SupportsMTL4',
             {'get': 'vsbconfigmetal4', 'set': 'vsbsetconfigmetal4'}),
    QUEUE: ('var commandQueue: any MTL4CommandQueue { get }', 'LayerRenderer.CommandQueue',
            {'get': 'vsbrenderqueue4'}),
}


def select(target, rows):
    def eligible(records):
        return [r for r in records if r['name'] in MEMBERS and r['status'] in ('available', 'introduced-later')]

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
