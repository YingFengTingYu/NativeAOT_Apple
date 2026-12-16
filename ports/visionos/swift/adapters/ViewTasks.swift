// Each evaluation owns a separate operation. Cancellation can race with
// completion and both closures must keep the operation's GCHandle alive.
private final class VSBViewOperation: @unchecked Sendable {
    typealias Invoke = @convention(c) (Int, UInt8, UnsafeMutableRawPointer?) -> Int
    let state: Int
    let invoke: Invoke
    init(_ state: Int, _ invoke: @escaping Invoke) {
        self.state = state
        self.invoke = invoke
    }
    func start(_ continuation: CheckedContinuation<Void, Never>) {
        let raw = vsbRetain(continuation)
        _ = invoke(state, 2, raw)
    }
    func cancel() { _ = invoke(state, 3, nil) }
    deinit { _ = invoke(state, 4, nil) }
}

private final class VSBViewTask: @unchecked Sendable {
    let context: Int
    let invoke: VSBViewOperation.Invoke
    init(_ context: Int, _ invoke: @escaping VSBViewOperation.Invoke) {
        self.context = context
        self.invoke = invoke
    }
    func run() async {
        let state = invoke(context, 1, nil)
        guard state != 0 else { return }
        let operation = VSBViewOperation(state, invoke)
        await withTaskCancellationHandler {
            await withCheckedContinuation { operation.start($0) }
        } onCancel: {
            operation.cancel()
        }
    }
    deinit { _ = invoke(context, 0, nil) }
}

public func vsbnewviewtask(_ context: Int, _ invoke: @escaping @convention(c)
        (Int, UInt8, UnsafeMutableRawPointer?) -> Int) -> UnsafeMutableRawPointer {
    vsbRetain(VSBViewTask(context, invoke))
}

public func vsbcompleteviewtask(_ raw: UnsafeMutableRawPointer) {
    let value = Unmanaged<VSBStorage<CheckedContinuation<Void, Never>>>.fromOpaque(raw).takeRetainedValue()
    value.value.resume()
}

public func vsbviewpriority(_ index: UInt8) -> UInt8 {
    switch index {
    case 0: return TaskPriority.background.rawValue
    case 1: return TaskPriority.low.rawValue
    case 2: return TaskPriority.medium.rawValue
    case 3: return TaskPriority.high.rawValue
    case 4: return TaskPriority.userInitiated.rawValue
    default: return TaskPriority.utility.rawValue
    }
}

public func vsbviewqueue(_ label: UnsafeRawPointer?, _ count: Int) -> UnsafeMutableRawPointer {
    vsbRetain(DispatchQueue(label: vsbString(label, count)))
}

@available(visionOS @introduced(View.task(name:executorPreference:priority:file:line:action:))@, *)
private final class VSBViewExecutor: TaskExecutor {
    let queue: DispatchQueue
    init(_ queue: DispatchQueue) { self.queue = queue }
    func enqueue(_ job: consuming ExecutorJob) {
        let work = UnownedJob(job)
        queue.async { work.runSynchronously(on: self.asUnownedTaskExecutor()) }
    }
}
