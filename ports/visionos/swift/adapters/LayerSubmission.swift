// A borrowed frame is confined to a single thread, from query through end.
// Only this object owns the submission buffer, even after a callback throws.
private final class VSBFrameTransaction: VSBLayerTiming {
    enum Phase { case new, timed, updating, updated, acquired, submitting, submitted, cancelled }
    let session: VSBLayerSession
    let frame: LayerRenderer.Frame
    let buffer: any MTLCommandBuffer
    let wait: Bool
    var phase: Phase = .new
    var drawables: [LayerRenderer.Drawable] = []
    var presented: Set<Int> = []
    var completed = false

    init(_ session: VSBLayerSession, _ frame: LayerRenderer.Frame, _ buffer: any MTLCommandBuffer, _ wait: Bool) {
        self.session = session
        self.frame = frame
        self.buffer = buffer
        self.wait = wait
    }

    static func read(_ raw: UnsafeMutableRawPointer) -> VSBFrameTransaction {
        Unmanaged<VSBFrameTransaction>.fromOpaque(raw).takeUnretainedValue()
    }

    func abandon() {
        if phase == .updating { frame.endUpdate() }
        guard phase == .acquired || phase == .submitting else { return }
        if phase == .acquired { frame.startSubmission() }
        // Previously encoded presentations must stay on the same buffer.
        for (index, drawable) in drawables.enumerated() where !presented.contains(index) {
            _ = vsbEncodeClear(VSBLayerDrawable(drawable, buffer), 0, 0, 0, 0, 0)
            drawable.encodePresent(commandBuffer: buffer)
        }
        buffer.commit()
        frame.endSubmission()
        if wait { buffer.waitUntilCompleted() }
    }
}

// wrapper:vsbqueryframe
public func vsbqueryframe(_ raw: UnsafeMutableRawPointer, _ wait: UInt8, _ context: Int,
        _ invoke: @convention(c) (Int, UnsafeMutableRawPointer) -> Void) -> UInt8 {
    let session = vsbBorrow(raw, VSBLayerContext.self).value.session
    guard session.lock.try() else { return 2 }
    defer { session.lock.unlock() }
    guard session.renderer.state == .running else { return 0 }
    // Do not submit legacy buffers to a layer configured for the Metal 4 queue.
    if vsbMetal4Layer(session.renderer) { return 6 }
    guard let buffer = session.queue?.makeCommandBuffer() else { return 3 }
    guard let frame = session.renderer.queryNextFrame() else { return 0 }
    let transaction = VSBFrameTransaction(session, frame, buffer, wait != 0)
    invoke(context, Unmanaged.passUnretained(transaction).toOpaque())
    switch transaction.phase {
    case .cancelled: return 0
    case .submitted: return transaction.completed ? 1 : 4
    default:
        transaction.abandon()
        return 5
    }
}

// wrapper:vsbpredictframe
public func vsbpredictframe(_ raw: UnsafeMutableRawPointer) -> Int {
    let state = VSBFrameTransaction.read(raw)
    guard state.phase == .new else { return -1 }
    state.timing = state.frame.predictTiming()
    guard state.timing != nil else { state.phase = .cancelled; return 0 }
    state.phase = .timed
    return 1
}

// wrapper:vsbstartupdate
public func vsbstartupdate(_ raw: UnsafeMutableRawPointer) -> UInt8 {
    let state = VSBFrameTransaction.read(raw)
    guard state.phase == .timed else { return 0 }
    state.frame.startUpdate()
    state.phase = .updating
    return 1
}

// wrapper:vsbendupdate
public func vsbendupdate(_ raw: UnsafeMutableRawPointer) -> UInt8 {
    let state = VSBFrameTransaction.read(raw)
    guard state.phase == .updating else { return 0 }
    state.frame.endUpdate()
    state.phase = .updated
    return 1
}

// wrapper:vsbquerydrawables
public func vsbquerydrawables(_ raw: UnsafeMutableRawPointer) -> Int {
    let state = VSBFrameTransaction.read(raw)
    guard state.phase == .updated, let timing = state.timing else { return -1 }
    LayerRenderer.Clock().wait(until: timing.optimalInputTime)
    guard state.session.renderer.state == .running else { state.phase = .cancelled; return 0 }
    state.drawables = state.frame.queryDrawables()
    state.phase = state.drawables.isEmpty ? .cancelled : .acquired
    return state.drawables.count
}

// wrapper:vsbstartsubmission
public func vsbstartsubmission(_ raw: UnsafeMutableRawPointer) -> UInt8 {
    let state = VSBFrameTransaction.read(raw)
    guard state.phase == .acquired else { return 0 }
    state.frame.startSubmission()
    state.phase = .submitting
    return 1
}

// wrapper:vsbencodepresent
public func vsbencodepresent(_ raw: UnsafeMutableRawPointer, _ index: Int, _ context: Int,
        _ invoke: @convention(c) (Int, UInt64, Double, UnsafeMutableRawPointer) -> UInt8) -> UInt8 {
    let state = VSBFrameTransaction.read(raw)
    guard state.phase == .submitting, let timing = state.timing else { return 0 }
    guard state.drawables.indices.contains(index) else { return 2 }
    guard !state.presented.contains(index) else { return 0 }
    let drawable = state.drawables[index]
    let config = state.session.renderer.configuration
    let target = VSBLayerDrawable(drawable, state.buffer,
        flippedMapsEnabled: config.generateFlippedRasterizationRateMaps, trackingLimit: state.session.trackingLimit)
    if #available(visionOS 26.0, *) {
        target.stencilFormat = config.drawableRenderContextStencilFormat
        target.sampleCount = config.drawableRenderContextRasterSampleCount
    }
    let time = LayerRenderer.Clock.Instant.epoch.duration(to: timing.presentationTime).components
    let seconds = Double(time.seconds) + Double(time.attoseconds) * 1e-18
    let success = withExtendedLifetime(target) {
        invoke(context, state.frame.frameIndex, seconds, Unmanaged.passUnretained(target).toOpaque())
    }
    guard success != 0 else { return 0 }
    drawable.encodePresent(commandBuffer: state.buffer)
    state.presented.insert(index)
    return 1
}

// wrapper:vsbendsubmission
public func vsbendsubmission(_ raw: UnsafeMutableRawPointer) -> UInt8 {
    let state = VSBFrameTransaction.read(raw)
    guard state.phase == .submitting && state.presented.count == state.drawables.count else { return 0 }
    state.buffer.commit()
    state.frame.endSubmission()
    state.phase = .submitted
    if state.wait { state.buffer.waitUntilCompleted() }
    state.completed = !state.wait || state.buffer.status == .completed
    return 1
}
