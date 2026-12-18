import Metal

// Copies share one queue and one submission lock. Compositor Services requires
// serial access to queryDrawables, including calls through another wrapper.
private final class VSBLayerSession {
    let renderer: CompositorServices.LayerRenderer
    let lock = NSLock()
    lazy var queue = renderer.device.makeCommandQueue()
    lazy var trackingLimit: Int = {
        guard #available(visionOS 26.0, *), renderer.configuration.trackingAreasFormat != .invalid else { return 0 }
        return Int(renderer.properties.trackingAreasMaxValue.rawValue)
    }()
    init(_ renderer: CompositorServices.LayerRenderer) { self.renderer = renderer }
}

@available(visionOS 26.0, *)
private final class VSBLayerTrackingArea {
    let area: LayerRenderer.Drawable.TrackingArea
    var hasEffect = false
    init(_ area: LayerRenderer.Drawable.TrackingArea) { self.area = area }
    static func read(_ raw: UnsafeMutableRawPointer) -> VSBLayerTrackingArea {
        Unmanaged<VSBLayerTrackingArea>.fromOpaque(raw).takeUnretainedValue()
    }
}

private class VSBLayerTiming {
    var timing: LayerRenderer.Frame.Timing?
    static func readTimer(_ raw: UnsafeMutableRawPointer) -> VSBLayerTiming {
        Unmanaged<VSBLayerTiming>.fromOpaque(raw).takeUnretainedValue()
    }
}

private final class VSBLayerDrawable: VSBLayerTiming {
    let drawable: LayerRenderer.Drawable
    let buffer: (any MTLCommandBuffer)?
    var allowsMetal4Context = false
    let flippedMapsEnabled: Bool
    // Borrowed C handles cannot outlive the encoder callback. Cache them
    // on this drawable, never in independent managed SwiftHandle boxes.
    var views: [LayerRenderer.Drawable.View] = []
    var maps: [Int: LayerRenderer.Drawable.View.TextureMap] = [:]
    var resources: [Int: [AnyObject]] = [:]
    let trackingLimit: Int
    var trackingAreas: [UInt64: AnyObject] = [:]
    var context: AnyObject?
    var stencilFormat: MTLPixelFormat = .invalid
    var sampleCount = 0
    init(_ drawable: LayerRenderer.Drawable, _ buffer: (any MTLCommandBuffer)?,
         flippedMapsEnabled: Bool = false, trackingLimit: Int = 0) {
        self.trackingLimit = trackingLimit
        self.drawable = drawable
        self.buffer = buffer
        self.flippedMapsEnabled = flippedMapsEnabled
    }

    static func read(_ raw: UnsafeMutableRawPointer) -> VSBLayerDrawable {
        Unmanaged<VSBLayerDrawable>.fromOpaque(raw).takeUnretainedValue()
    }
}

public func vsblayerframe(_ raw: UnsafeMutableRawPointer, _ wait: UInt8, _ context: Int,
        _ invoke: @convention(c) (Int, UInt64, Double, UnsafeMutableRawPointer?, UnsafeMutableRawPointer?) -> UInt8) -> UInt8 {
    let session = vsbBorrow(raw, VSBLayerContext.self).value.session
    guard session.lock.try() else { return 2 }
    defer { session.lock.unlock() }
    let renderer = session.renderer
    guard renderer.state == .running else { return 0 }
    // Do not submit legacy buffers to a layer configured for the Metal 4 queue.
    if vsbMetal4Layer(session.renderer) { return 6 }
    guard let queue = session.queue else { return 3 }
    return autoreleasepool {
        guard let frame = renderer.queryNextFrame(), let timing = frame.predictTiming() else { return 0 }
        let time = LayerRenderer.Clock.Instant.epoch.duration(to: timing.presentationTime).components
        let seconds = Double(time.seconds) + Double(time.attoseconds) * 1e-18
        let index = frame.frameIndex
        frame.startUpdate()
        let update = VSBStorage(frame)
        let ready = withExtendedLifetime(update) {
            invoke(context, index, seconds, Unmanaged.passUnretained(update).toOpaque(), nil)
        }
        frame.endUpdate()
        LayerRenderer.Clock().wait(until: timing.optimalInputTime)
        guard renderer.state == .running else { return 0 }
        let drawables: [LayerRenderer.Drawable]
        if #available(visionOS 26.0, *) {
            drawables = frame.queryDrawables()
        } else {
            drawables = frame.queryDrawable().map { [$0] } ?? []
        }
        // An empty array cancels the frame. No further frame calls are valid.
        guard !drawables.isEmpty else { return 0 }
        guard let buffer = queue.makeCommandBuffer() else { return 3 }
        frame.startSubmission()
        var success = ready != 0
        for drawable in drawables where success {
            let target = VSBLayerDrawable(drawable, buffer,
                flippedMapsEnabled: renderer.configuration.generateFlippedRasterizationRateMaps,
                trackingLimit: session.trackingLimit)
            if #available(visionOS 26.0, *) {
                target.stencilFormat = renderer.configuration.drawableRenderContextStencilFormat
                target.sampleCount = renderer.configuration.drawableRenderContextRasterSampleCount
            }
            let encoded = withExtendedLifetime(target) {
                invoke(context, index, seconds, nil, Unmanaged.passUnretained(target).toOpaque())
            }
            if encoded == 0 { success = false; break }
        }
        // Compositor Services requires encodePresent on EVERY acquired
        // drawable before endSubmission, even when a managed callback throws.
        // Drop partially encoded work and present a transparent frame.
        let submitted = success ? buffer : (queue.makeCommandBuffer() ?? buffer)
        if !success {
            for drawable in drawables {
                _ = vsbEncodeClear(VSBLayerDrawable(drawable, submitted), 0, 0, 0, 0, 0)
            }
        }
        for drawable in drawables { drawable.encodePresent(commandBuffer: submitted) }
        submitted.commit()
        frame.endSubmission()
        if wait != 0 {
            submitted.waitUntilCompleted()
            guard submitted.status == .completed else { return 4 }
        }
        return success ? 1 : 0
    }
}

public func vsblayertarget(_ raw: UnsafeMutableRawPointer, _ index: Int, _ kind: UInt8) -> UnsafeMutableRawPointer? {
    let target = VSBLayerDrawable.read(raw)
    if kind == 0 { return target.buffer.map { Unmanaged.passUnretained($0 as AnyObject).toOpaque() } }
    let textures = kind == 1 ? target.drawable.colorTextures : target.drawable.depthTextures
    guard textures.indices.contains(index) else { return nil }
    return Unmanaged.passUnretained(textures[index] as AnyObject).toOpaque()
}

public func vsblayercount(_ raw: UnsafeMutableRawPointer, _ kind: UInt8) -> Int {
    let drawable = VSBLayerDrawable.read(raw).drawable
    return kind == 0 ? drawable.views.count : drawable.colorTextures.count
}

public func vsblayerclear(_ raw: UnsafeMutableRawPointer, _ red: Double, _ green: Double,
        _ blue: Double, _ alpha: Double, _ depth: Double) -> UInt8 {
    vsbEncodeClear(VSBLayerDrawable.read(raw), red, green, blue, alpha, depth)
}

private func vsbEncodeClear(_ target: VSBLayerDrawable, _ red: Double, _ green: Double,
        _ blue: Double, _ alpha: Double, _ depth: Double) -> UInt8 {
    guard let buffer = target.buffer else { return 0 }
    let colors = target.drawable.colorTextures
    let depths = target.drawable.depthTextures
    guard !colors.isEmpty, colors.count == depths.count else { return 0 }
    for (color, z) in zip(colors, depths) {
        let pass = MTLRenderPassDescriptor()
        pass.renderTargetArrayLength = color.arrayLength
        let attachment = pass.colorAttachments[0]!
        attachment.texture = color
        attachment.loadAction = .clear
        attachment.storeAction = .store
        attachment.clearColor = MTLClearColor(red: red, green: green, blue: blue, alpha: alpha)
        pass.depthAttachment.texture = z
        pass.depthAttachment.loadAction = .clear
        pass.depthAttachment.storeAction = .store
        pass.depthAttachment.clearDepth = depth
        guard let encoder = buffer.makeRenderCommandEncoder(descriptor: pass) else { return 0 }
        encoder.endEncoding()
    }
    return 1
}
