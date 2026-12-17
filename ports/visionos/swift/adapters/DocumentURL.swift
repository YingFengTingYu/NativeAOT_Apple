// Each button can be evaluated more than once and preparations can overlap.
// Retain the individual Swift continuation until the managed task settles.
private typealias VSBDocumentURLProvider = VSBDocumentProvider<Foundation.URL>
private final class VSBDocumentProvider<Payload: Sendable>: @unchecked Sendable {
    let context: Int
    let invoke: VSBViewOperation.Invoke
    init(_ context: Int, _ invoke: @escaping VSBViewOperation.Invoke) {
        self.context = context
        self.invoke = invoke
    }
    func prepare() async throws -> Payload? {
        try Task.checkCancellation()
        let state = invoke(context, 1, nil)
        guard state != 0 else { throw CocoaError(.fileWriteUnknown) }
        let operation = VSBViewOperation(state, invoke)
        let result: Payload? = try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { continuation in
                _ = invoke(state, 2, vsbRetain(continuation))
            }
        } onCancel: {
            operation.cancel()
        }
        try Task.checkCancellation()
        return result
    }
    deinit { _ = invoke(context, 0, nil) }
}

public func vsbnewdocumenturlprovider(_ context: Int, _ invoke: @escaping @convention(c)
        (Int, UInt8, UnsafeMutableRawPointer?) -> Int) -> UnsafeMutableRawPointer {
    vsbRetain(VSBDocumentURLProvider(context, invoke))
}

public func vsbcompletedocumenturl(_ raw: UnsafeMutableRawPointer, _ status: UInt8,
        _ url: UnsafeMutableRawPointer?, _ error: UnsafeRawPointer?, _ length: Int) {
    typealias Continuation = CheckedContinuation<Foundation.URL?, any Error>
    let box = Unmanaged<VSBStorage<Continuation>>.fromOpaque(raw).takeRetainedValue()
    switch status {
    case 0:
        let result = url.map { Unmanaged<Foundation.NSURL>.fromOpaque($0).takeUnretainedValue() as Foundation.URL }
        box.value.resume(returning: result)
    case 1: box.value.resume(throwing: CancellationError())
    default:
        let message = vsbString(error, length)
        box.value.resume(throwing: NSError(domain: "NativeAOT.visionOS.DocumentUrlProvider", code: 1,
                                          userInfo: [NSLocalizedDescriptionKey: message]))
    }
}

public func vsbpreparedocumenturl(_ raw: UnsafeMutableRawPointer, _ token: Int,
        _ finish: @escaping @convention(c) (Int, UInt8, UnsafeMutableRawPointer?) -> Void) -> UnsafeMutableRawPointer {
    let provider = vsbBorrow(raw, VSBDocumentURLProvider.self).value
    let task = Task<Void, Never> {
        do {
            let url = try await provider.prepare()
            finish(token, 0, url.map { Unmanaged.passRetained($0 as Foundation.NSURL).toOpaque() })
        } catch is CancellationError {
            finish(token, 1, nil)
        } catch {
            finish(token, 2, vsbCopy(error.localizedDescription))
        }
    }
    return vsbRetain(task)
}

public func vsbcanceldocumenturl(_ raw: UnsafeMutableRawPointer) {
    vsbBorrow(raw, Task<Void, Never>.self).value.cancel()
}

private typealias VSBDocumentDataProvider = VSBDocumentProvider<Foundation.Data>

private final class VSBReferenceDataDocument: SwiftUI.ReferenceFileDocument {
    static let readableContentTypes: [UTType] = [.data]
    let data: Foundation.Data

    init(_ data: Foundation.Data) { self.data = data }

    init(configuration: ReadConfiguration) throws {
        guard let data = configuration.file.regularFileContents else { throw CocoaError(.fileReadCorruptFile) }
        self.data = data
    }

    func snapshot(contentType: UTType) throws -> Foundation.Data {
        guard contentType.conforms(to: .data) else { throw CocoaError(.fileWriteInapplicableStringEncoding) }
        return data
    }

    func fileWrapper(snapshot: Foundation.Data, configuration: WriteConfiguration) throws -> Foundation.FileWrapper {
        Foundation.FileWrapper(regularFileWithContents: snapshot)
    }
}

private extension VSBDocumentProvider where Payload == Foundation.Data {
    func document() async throws -> VSBReferenceDataDocument? {
        try await prepare().map(VSBReferenceDataDocument.init)
    }
}

public func vsbnewdocumentdataprovider(_ context: Int, _ invoke: @escaping @convention(c)
        (Int, UInt8, UnsafeMutableRawPointer?) -> Int) -> UnsafeMutableRawPointer {
    vsbRetain(VSBDocumentDataProvider(context, invoke))
}

public func vsbcompletedocumentdata(_ raw: UnsafeMutableRawPointer, _ status: UInt8,
        _ bytes: UnsafeRawPointer?, _ size: Int, _ error: UnsafeRawPointer?, _ length: Int) {
    typealias Continuation = CheckedContinuation<Foundation.Data?, any Error>
    let box = Unmanaged<VSBStorage<Continuation>>.fromOpaque(raw).takeRetainedValue()
    switch status {
    case 0:
        // Nil requests the system default, while a zero-length buffer is an empty file.
        let result: Foundation.Data? = size < 0 ? nil : (size == 0 ? Data() : Data(bytes: bytes!, count: size))
        box.value.resume(returning: result)
    case 1: box.value.resume(throwing: CancellationError())
    default:
        let message = vsbString(error, length)
        box.value.resume(throwing: NSError(domain: "NativeAOT.visionOS.DocumentDataProvider", code: 1,
                                          userInfo: [NSLocalizedDescriptionKey: message]))
    }
}

public func vsbpreparedocumentdata(_ raw: UnsafeMutableRawPointer, _ token: Int,
        _ finish: @escaping @convention(c) (Int, UInt8, UnsafeMutableRawPointer?) -> Void) -> UnsafeMutableRawPointer {
    let provider = vsbBorrow(raw, VSBDocumentDataProvider.self).value
    let task = Task<Void, Never> {
        do {
            let document = try await provider.document()
            let snapshot = try document?.snapshot(contentType: .data)
            finish(token, 0, snapshot.map { data in
                vsbCopyValues(Array(data), 1) { byte, output in output.storeBytes(of: byte, as: UInt8.self) }
            })
        } catch is CancellationError {
            finish(token, 1, nil)
        } catch {
            finish(token, 2, vsbCopy(error.localizedDescription))
        }
    }
    return vsbRetain(task)
}
