// A layer can be copied into multiple scenes. The last Swift reference releases
// the managed callbacks, even if no renderer ever started.
private final class VSBLayerCallbacks {
    typealias Invoke = @convention(c) (Int, UInt8, UnsafeMutableRawPointer?, UnsafeMutableRawPointer?) -> UInt8
    let token: Int
    let invoke: Invoke
    init(_ token: Int, _ invoke: @escaping Invoke) {
        self.token = token
        self.invoke = invoke
    }
    deinit { _ = invoke(token, 2, nil, nil) }
}

private struct VSBConfiguredLayer: CompositorLayerConfiguration {
    let callbacks: VSBLayerCallbacks
    @MainActor func makeConfiguration(capabilities: LayerRenderer.Capabilities,
                                      configuration: inout LayerRenderer.Configuration) {
        // Swift owns this copy throughout the call. Give C# an independent +1
        // and read back the stored value only after the callback succeeds.
        let copy = VSBStorage(configuration)
        guard callbacks.invoke(callbacks.token, 0, vsbRetain(capabilities),
                               Unmanaged.passRetained(copy).toOpaque()) != 0 else { return }
        do {
            _ = try LayerRenderer.Properties(configuration: copy.value)
            configuration = copy.value
        } catch {
            _ = callbacks.invoke(callbacks.token, 3, vsbCopy(String(describing: error)), nil)
        }
    }
}

@MainActor public func vsblayerspace(_ name: UnsafeRawPointer?, _ count: Int,
                                    _ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let layer = vsbBorrow(raw, CompositorLayer.self).value
    let id = vsbString(name, count)
    let space = SwiftUI.ImmersiveSpace<CompositorLayer, Never>(id: id, makeContent: { layer })
    return vsbRetain(VSBSceneDefinition(space, id: id))
}

// wrapper:vsbconfiguredlayer
@MainActor public func vsbconfiguredlayer(_ token: Int, _ custom: UInt8,
        _ invoke: @escaping @convention(c) (Int, UInt8, UnsafeMutableRawPointer?, UnsafeMutableRawPointer?) -> UInt8)
        -> UnsafeMutableRawPointer {
    let callbacks = VSBLayerCallbacks(token, invoke)
    let provider: any CompositorLayerConfiguration
    if custom == 0 {
        provider = DefaultCompositorLayerConfiguration.default
    } else {
        provider = VSBConfiguredLayer(callbacks: callbacks)
    }
    return vsbRetain(CompositorLayer(configuration: provider) { renderer in
        let layer = VSBLayerContext(session: VSBLayerSession(renderer), binding: nil)
        _ = callbacks.invoke(token, 1, vsbRetain(layer), nil)
    })
}

// wrapper:vsbdefaultlayerconfig
public func vsbdefaultlayerconfig() -> UnsafeMutableRawPointer {
    vsbRetain(DefaultCompositorLayerConfiguration.default)
}

// wrapper:vsbdefaultlayermake
@MainActor public func vsbdefaultlayermake(_ raw: UnsafeMutableRawPointer,
        _ caps: UnsafeMutableRawPointer, _ config: UnsafeMutableRawPointer) {
    let provider = vsbBorrow(raw, DefaultCompositorLayerConfiguration.self).value
    provider.makeConfiguration(capabilities: vsbBorrow(caps, LayerRenderer.Capabilities.self).value,
                               configuration: &vsbBorrow(config, LayerRenderer.Configuration.self).value)
}
