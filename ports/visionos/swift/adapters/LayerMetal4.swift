#if !targetEnvironment(simulator)
@available(visionOS @floor@, *)
private final class VSBMetal4Feedback: @unchecked Sendable {
    // The feedback block publishes the result before waking the render thread.
    private let done = DispatchSemaphore(value: 0)
    private var success = false
    func finish(_ ok: Bool) { success = ok; done.signal() }
    func wait() -> Bool { done.wait(); return success }
}

@available(visionOS @floor@, *)
private final class VSBMetal4RenderContext {
    let context: LayerRenderer.Drawable.RenderContext
    private var encoder: (any MTL4RenderCommandEncoder)?
    private(set) var finished = false
    init(_ context: LayerRenderer.Drawable.RenderContext) { self.context = context }

    static func read(_ raw: UnsafeMutableRawPointer) -> VSBMetal4RenderContext {
        Unmanaged<VSBMetal4RenderContext>.fromOpaque(raw).takeUnretainedValue()
    }

    func bind(_ raw: UnsafeMutableRawPointer) -> (any MTL4RenderCommandEncoder)? {
        guard !finished, let candidate = Unmanaged<AnyObject>.fromOpaque(raw).takeUnretainedValue()
                as? any MTL4RenderCommandEncoder else { return nil }
        if let encoder, encoder !== candidate { return nil }
        encoder = candidate
        return candidate
    }

    func finish() { finished = true; encoder = nil }

    func abandon() {
        encoder?.endEncoding()
        encoder = nil
    }
}

@available(visionOS @floor@, *)
private func vsbMetal4Discard(_ drawable: LayerRenderer.Drawable, _ buffer: any MTL4CommandBuffer) {
    for (color, depth) in zip(drawable.colorTextures, drawable.depthTextures) {
        let pass = MTL4RenderPassDescriptor()
        pass.renderTargetArrayLength = color.arrayLength
        let attachment = pass.colorAttachments[0]!
        attachment.texture = color
        attachment.loadAction = .clear
        attachment.storeAction = .store
        attachment.clearColor = MTLClearColor(red: 0, green: 0, blue: 0, alpha: 0)
        pass.depthAttachment.texture = depth
        pass.depthAttachment.loadAction = .clear
        pass.depthAttachment.storeAction = .store
        pass.depthAttachment.clearDepth = 0
        buffer.makeRenderCommandEncoder(descriptor: pass)?.endEncoding()
    }
}
#endif

// wrapper:vsblayermetalframe
public func vsblayermetalframe(_ raw: UnsafeMutableRawPointer, _ context: Int,
        _ invoke: @convention(c) (Int, UInt64, Double, UnsafeMutableRawPointer, UnsafeMutableRawPointer) -> UInt8) -> UInt8 {
    let session = vsbBorrow(raw, VSBLayerContext.self).value.session
    guard session.lock.try() else { return 2 }
    defer { session.lock.unlock() }
    let renderer = session.renderer
    guard renderer.configuration.supportsMTL4 else { return 6 }
    guard renderer.state == .running, let frame = renderer.queryNextFrame(),
          let timing = frame.predictTiming() else { return 0 }
    let time = LayerRenderer.Clock.Instant.epoch.duration(to: timing.presentationTime).components
    let seconds = Double(time.seconds) + Double(time.attoseconds) * 1e-18
    frame.startUpdate()
    frame.endUpdate()
    LayerRenderer.Clock().wait(until: timing.optimalInputTime)
    guard renderer.state == .running else { return 0 }
    guard let allocator = renderer.device.makeCommandAllocator(),
          let buffer = renderer.device.makeCommandBuffer() else { return 3 }
    let drawables = frame.queryDrawables()
    guard !drawables.isEmpty else { return 0 }
    frame.startSubmission()
    buffer.beginCommandBuffer(allocator: allocator)
    var success = true
    for drawable in drawables {
        let target = VSBLayerDrawable(drawable, nil,
            flippedMapsEnabled: renderer.configuration.generateFlippedRasterizationRateMaps,
            trackingLimit: session.trackingLimit)
        target.allowsMetal4Context = renderer.configuration.layout == .layered || drawable.views.count == 1
        let result = withExtendedLifetime(target) {
            invoke(context, frame.frameIndex, seconds, Unmanaged.passUnretained(target).toOpaque(),
                   Unmanaged.passUnretained(buffer as AnyObject).toOpaque())
        }
        if let active = target.context as? VSBMetal4RenderContext, !active.finished {
            active.abandon()
            success = false
        }
        if result == 0 { success = false }
        if !success { break }
    }
    // Never abandon an acquired drawable, even after a managed exception.
    if !success {
        for drawable in drawables { vsbMetal4Discard(drawable, buffer) }
    }
    buffer.endCommandBuffer()
    let feedback = VSBMetal4Feedback()
    let options = MTL4CommitOptions()
    options.addFeedbackHandler { feedback.finish($0.error == nil) }
    renderer.commandQueue.commit([buffer], options: options)
    for drawable in drawables { drawable.encodePresent() }
    frame.endSubmission()
    let completed = withExtendedLifetime((allocator, buffer)) { feedback.wait() }
    return completed && success ? 1 : 4
}

// wrapper:vsbaddmetalcontext
public func vsbaddmetalcontext(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let target = VSBLayerDrawable.read(raw)
    guard target.allowsMetal4Context, target.context == nil else { return nil }
    let box = VSBMetal4RenderContext(target.drawable.addRenderContext())
    target.context = box
    return Unmanaged.passUnretained(box).toOpaque()
}

// wrapper:vsbmetalcontextmask
public func vsbmetalcontextmask(_ raw: UnsafeMutableRawPointer, _ encoder: UnsafeMutableRawPointer, _ value: UInt8) -> UInt8 {
    let state = VSBMetal4RenderContext.read(raw)
    guard let active = state.bind(encoder) else { return 0 }
    state.context.drawMaskOnStencilAttachment(commandEncoder: active, value: value)
    return 1
}

// wrapper:vsbendmetalcontext
public func vsbendmetalcontext(_ raw: UnsafeMutableRawPointer, _ encoder: UnsafeMutableRawPointer) -> UInt8 {
    let state = VSBMetal4RenderContext.read(raw)
    guard let active = state.bind(encoder) else { return 0 }
    state.context.endEncoding(commandEncoder: active)
    state.finish()
    return 1
}
