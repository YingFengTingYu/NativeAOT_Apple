@available(visionOS @contextFloor@, *)
private final class VSBRenderContext {
    let context: LayerRenderer.Drawable.RenderContext
    unowned let target: VSBLayerDrawable
    var encoder: (any MTLRenderCommandEncoder)?
    var finished = false

    init(_ target: VSBLayerDrawable, _ context: LayerRenderer.Drawable.RenderContext) {
        self.target = target
        self.context = context
    }

    static func read(_ raw: UnsafeMutableRawPointer) -> VSBRenderContext {
        Unmanaged<VSBRenderContext>.fromOpaque(raw).takeUnretainedValue()
    }

    func bind(_ raw: UnsafeMutableRawPointer) -> (any MTLRenderCommandEncoder)? {
        guard !finished, let candidate = Unmanaged<AnyObject>.fromOpaque(raw).takeUnretainedValue()
                as? any MTLRenderCommandEncoder else { return nil }
        if let encoder, encoder !== candidate { return nil }
        encoder = candidate
        return candidate
    }

    deinit {
        // A throwing render callback may abandon the partially encoded pass.
        if !finished { encoder?.endEncoding() }
    }
}

@available(visionOS @contextFloor@, *)
public func vsbcontextencoder(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let state = VSBRenderContext.read(raw)
    let target = state.target
    guard let command = target.buffer else { return nil }
    guard !state.finished, state.encoder == nil, target.sampleCount == 1,
          let color = target.drawable.colorTextures.first, let depth = target.drawable.depthTextures.first else { return nil }
    let stencil: any MTLTexture
    if target.stencilFormat == .depth32Float_stencil8, depth.pixelFormat == target.stencilFormat {
        // A combined depth/stencil format must alias the drawable depth texture.
        stencil = depth
    } else if target.stencilFormat == .stencil8 {
        let spec = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: target.stencilFormat,
            width: color.width, height: color.height, mipmapped: false)
        spec.textureType = color.textureType
        spec.arrayLength = color.arrayLength
        spec.usage = .renderTarget
        spec.storageMode = .private
        guard let separate = command.device.makeTexture(descriptor: spec) else { return nil }
        stencil = separate
    } else {
        return nil
    }
    let pass = MTLRenderPassDescriptor()
    pass.renderTargetArrayLength = color.arrayLength
    pass.rasterizationRateMap = target.drawable.rasterizationRateMaps.first
    pass.colorAttachments[0].texture = color
    pass.colorAttachments[0].loadAction = .load
    pass.colorAttachments[0].storeAction = .store
    pass.depthAttachment.texture = depth
    pass.depthAttachment.loadAction = .load
    pass.depthAttachment.storeAction = .store
    pass.stencilAttachment.texture = stencil
    pass.stencilAttachment.loadAction = .clear
    pass.stencilAttachment.storeAction = .dontCare
    guard let encoder = command.makeRenderCommandEncoder(descriptor: pass) else { return nil }
    state.encoder = encoder
    return Unmanaged.passRetained(encoder as AnyObject).toOpaque()
}

// wrapper:vsbaddcontext
public func vsbaddcontext(_ raw: UnsafeMutableRawPointer, _ buffer: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer? {
    let owner = VSBLayerDrawable.read(raw)
    guard let command = owner.buffer else { return nil }
    if let buffer, buffer != Unmanaged.passUnretained(command as AnyObject).toOpaque() { return nil }
    guard owner.context == nil, owner.drawable.colorTextures.count == 1,
          owner.drawable.views.count == 1 || owner.drawable.colorTextures[0].arrayLength == owner.drawable.views.count else { return nil }
    let context = owner.drawable.addRenderContext(commandBuffer: command)
    let box = VSBRenderContext(owner, context)
    owner.context = box
    return Unmanaged.passUnretained(box).toOpaque()
}

// wrapper:vsbcontextmask
public func vsbcontextmask(_ raw: UnsafeMutableRawPointer, _ encoder: UnsafeMutableRawPointer, _ value: UInt8) -> UInt8 {
    let state = VSBRenderContext.read(raw)
    guard let active = state.bind(encoder) else { return 0 }
    state.context.drawMaskOnStencilAttachment(commandEncoder: active, value: value)
    return 1
}

// wrapper:vsbendcontext
public func vsbendcontext(_ raw: UnsafeMutableRawPointer, _ encoder: UnsafeMutableRawPointer) -> UInt8 {
    let state = VSBRenderContext.read(raw)
    guard let active = state.bind(encoder) else { return 0 }
    state.context.endEncoding(commandEncoder: active)
    state.finished = true
    state.encoder = nil
    return 1
}
