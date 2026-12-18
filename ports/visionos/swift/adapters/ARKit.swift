// On the simulator ARKit can trap instead of throwing when a reference
// file is missing. Run this check inside the task so the regular Swift
// error handoff also reports unreadable file URLs to the managed caller.
private func vsbReferenceURL(_ url: Foundation.URL) throws -> Foundation.URL {
    guard url.isFileURL, Foundation.FileManager.default.fileExists(atPath: url.path) else {
        throw Foundation.CocoaError(.fileReadNoSuchFile, userInfo: [NSURLErrorKey: url])
    }
    guard Foundation.FileManager.default.isReadableFile(atPath: url.path) else {
        throw Foundation.CocoaError(.fileReadNoPermission, userInfo: [NSURLErrorKey: url])
    }
    return url
}

// The collection owns strong references until ARKit.run has captured the Swift array.
private protocol VSBProviderBox {
    var provider: any ARKit.DataProvider { get }
}

extension VSBStorage: VSBProviderBox where Element: ARKit.DataProvider {
    fileprivate var provider: any ARKit.DataProvider { value }
}

public func vsbproviders() -> UnsafeMutableRawPointer {
    vsbRetain([any ARKit.DataProvider]())
}

public func vsbappendprovider(_ list: UnsafeMutableRawPointer, _ provider: UnsafeMutableRawPointer) -> UInt8 {
    let object = Unmanaged<AnyObject>.fromOpaque(provider).takeUnretainedValue()
    guard let box = object as? any VSBProviderBox else { return 0 }
    vsbBorrow(list, [any ARKit.DataProvider].self).value.append(box.provider)
    return 1
}

public func vsbsessionproviders(_ handle: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    if #available(visionOS @introduced(ARKitSession.dataProviders)@, *) {
        return vsbRetain(vsbBorrow(handle, ARKit.ARKitSession.self).value.dataProviders)
    }
    return nil
}

public func vsbprovidercount(_ list: UnsafeMutableRawPointer) -> Int {
    vsbBorrow(list, [any ARKit.DataProvider].self).value.count
}

public func vsbproviderat(_ list: UnsafeMutableRawPointer, _ index: Int,
                          _ kind: UnsafeMutablePointer<UInt32>) -> UnsafeMutableRawPointer? {
    let provider = vsbBorrow(list, [any ARKit.DataProvider].self).value[index]
@providerTypes@
    kind.pointee = 0
    return nil
}

public func vsbrunsession(_ handle: UnsafeMutableRawPointer, _ list: UnsafeMutableRawPointer, _ context: Int,
                          _ reply: @escaping @convention(c) (Int, UnsafeMutableRawPointer?, UInt32) -> Void) {
    let session = vsbBorrow(handle, ARKit.ARKitSession.self).value
    let providers = vsbBorrow(list, [any ARKit.DataProvider].self).value
    Task {
        do {
            try await session.run(providers)
            reply(context, nil, 0)
        } catch {
            reply(context, vsbCopy(String(describing: error)), 0)
        }
    }
}

private func vsbpermissions() -> [(UInt32, ARKit.ARKitSession.AuthorizationType)] {
    var values: [(UInt32, ARKit.ARKitSession.AuthorizationType)] = [(0, .handTracking), (1, .worldSensing)]
    if #available(visionOS @introduced(ARKitSession.AuthorizationType.cameraAccess)@, *) {
        values.append((2, .cameraAccess))
    }
    if #available(visionOS @introduced(ARKitSession.AuthorizationType.accessoryTracking)@, *) {
        values.append((3, .accessoryTracking))
    }
    return values
}

private func vsbRequiredPermissions(_ types: [ARKit.ARKitSession.AuthorizationType]) -> UInt32 {
    let supported = vsbpermissions()
    return types.reduce(0) { mask, type in
        guard let index = supported.first(where: { $0.1 == type })?.0 else { return mask | 0x80000000 }
        return mask | (1 << index)
    }
}

public func vsbsupportedpermissions() -> UInt32 {
    vsbpermissions().reduce(0) { $0 | (1 << $1.0) }
}

public func vsbauthorizations(_ handle: UnsafeMutableRawPointer, _ mask: UInt32, _ request: UInt8, _ context: Int,
                              _ reply: @escaping @convention(c) (Int, UnsafeMutableRawPointer?, UInt32) -> Void) {
    let session = vsbBorrow(handle, ARKit.ARKitSession.self).value
    let values = vsbpermissions().filter { mask & (1 << $0.0) != 0 }
    let keys = values.map { $0.1 }
    Task {
        let result = request != 0 ? await session.requestAuthorization(for: keys)
                                  : await session.queryAuthorization(for: keys)
        var bits: UInt32 = 0
        for (index, key) in values {
            guard let value = result[key] else { continue }
            bits |= vsbStatusCode(value) << (index * 8)
        }
        reply(context, nil, bits)
    }
}

public func vsbplanes(_ flags: UInt8) -> UnsafeMutableRawPointer {
    var alignments: [ARKit.PlaneAnchor.Alignment] = []
    if flags & 1 != 0 { alignments.append(.horizontal) }
    if flags & 2 != 0 { alignments.append(.vertical) }
    if #available(visionOS @introduced(PlaneAnchor.Alignment.slanted)@, *), flags & 4 != 0 {
        alignments.append(.slanted)
    }
    return vsbRetain(ARKit.PlaneDetectionProvider(alignments: alignments))
}

public func vsbslantedplanes() -> UInt8 {
    if #available(visionOS @introduced(PlaneAnchor.Alignment.slanted)@, *) { return 1 }
    return 0
}

public func vsbreconstruction(_ classify: UInt8) -> UnsafeMutableRawPointer {
    vsbRetain(ARKit.SceneReconstructionProvider(modes: classify == 0 ? [] : [.classification]))
}

public func vsbproviderstate(_ handle: UnsafeMutableRawPointer) -> UInt8 {
    vsbStateCode(vsbBorrow(handle, ARKit.DataProviderState.self).value)
}

private func vsbStatusCode(_ value: ARKit.ARKitSession.AuthorizationStatus) -> UInt32 {
    switch value {
    case .allowed: return 1
    case .denied: return 2
    case .notDetermined: return 3
    @unknown default: return 4
    }
}

private func vsbStateCode(_ state: ARKit.DataProviderState) -> UInt8 {
    switch state {
    case .initialized: return 1
    case .running: return 2
    case .paused: return 3
    case .stopped: return 4
    @unknown default: return 0
    }
}

// One outstanding next() per iterator. The task owns the iterator until it replies.
private final class VSBIterator {
    let read: () async -> UnsafeMutableRawPointer?
    init(_ read: @escaping () async -> UnsafeMutableRawPointer?) { self.read = read }
}

public func vsbevents(_ session: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    var iterator = vsbBorrow(session, ARKit.ARKitSession.self).value.events.makeAsyncIterator()
    return vsbRetain(VSBIterator { await iterator.next().map { vsbRetain($0) } })
}

private struct VSBAnchorSample {
    let kind: UInt8
    let timestamp: Double
    let description: String
    let retainAnchor: () -> UnsafeMutableRawPointer

    init<A: ARKit.Anchor>(_ update: ARKit.AnchorUpdate<A>) {
        switch update.event {
        case .added: kind = 1
        case .updated: kind = 2
        case .removed: kind = 3
        @unknown default: kind = 0
        }
        timestamp = update.timestamp
        description = update.description
        let anchor = update.anchor
        retainAnchor = { vsbRetain(anchor) }
    }
}

// The public sequence owns a concrete ARKit sequence. Each enumerator
// gets a separate Swift iterator and retains it independently.
private final class VSBUpdateStream {
    let make: () -> VSBIterator

    init(_ make: @escaping () -> VSBIterator) { self.make = make }

    init<A: ARKit.Anchor>(_ sequence: ARKit.AnchorUpdateSequence<A>) {
        make = {
            var iterator = sequence.makeAsyncIterator()
            return VSBIterator {
                guard let update = await iterator.next() else { return nil }
                return vsbRetain(VSBAnchorSample(update))
            }
        }
    }
}

// A CameraFrameUpdates value is supplied only by a running camera provider.
// Use the later of the two selectors' deployment versions.
public func vsbcameraiterator(_ sequence: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    guard #available(visionOS @introduced(CameraFrameProvider.CameraFrameUpdates.makeAsyncIterator()|CameraFrameProvider.CameraFrameUpdates.Iterator.next())@, *) else { return nil }
    var iterator = vsbBorrow(sequence, ARKit.CameraFrameProvider.CameraFrameUpdates.self).value.makeAsyncIterator()
    return vsbRetain(VSBIterator {
        guard let frame: ARKit.CameraFrame = await iterator.next() else { return nil }
        return vsbRetain(frame)
    })
}

public func vsbanchoriterator(_ sequence: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(sequence, VSBUpdateStream.self).value.make())
}

public func vsbanchorheading(_ handle: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbCopy(vsbBorrow(handle, VSBAnchorSample.self).value.description)
}

public func vsbanchorvalue(_ handle: UnsafeMutableRawPointer, _ kind: UnsafeMutablePointer<UInt8>,
                           _ timestamp: UnsafeMutablePointer<Double>) -> UnsafeMutableRawPointer {
    let sample = vsbBorrow(handle, VSBAnchorSample.self).value
    kind.pointee = sample.kind
    timestamp.pointee = sample.timestamp
    return sample.retainAnchor()
}

public func vsbnextupdate(_ handle: UnsafeMutableRawPointer, _ context: Int,
                          _ reply: @escaping @convention(c) (Int, UnsafeMutableRawPointer?) -> Void)
                          -> UnsafeMutableRawPointer {
    let iterator = vsbBorrow(handle, VSBIterator.self).value
    let task = Task {
        let item = await iterator.read()
        reply(context, item)
    }
    return vsbRetain(task)
}

public func vsbcancelnext(_ handle: UnsafeMutableRawPointer) {
    vsbBorrow(handle, Task<Void, Never>.self).value.cancel()
}

public func vsbeventinfo(_ handle: UnsafeMutableRawPointer) -> UInt32 {
    let event = vsbBorrow(handle, ARKit.ARKitSession.Event.self).value
    switch event {
    case .dataProviderStateChanged(_, let state, _):
        return 1 | (UInt32(vsbStateCode(state)) << 8)
    case .authorizationChanged(let type, let status):
        let permission = vsbpermissions().first(where: { $0.1 == type })?.0 ?? 255
        return 2 | (permission << 8) | (vsbStatusCode(status) << 16)
    @unknown default: return 0
    }
}

public func vsbeventproviders(_ handle: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let event = vsbBorrow(handle, ARKit.ARKitSession.Event.self).value
    if case .dataProviderStateChanged(let providers, _, _) = event { return vsbRetain(providers) }
    return vsbRetain([any ARKit.DataProvider]())
}

public func vsbeventdescription(_ handle: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbCopy(vsbBorrow(handle, ARKit.ARKitSession.Event.self).value.description)
}

public func vsbeventerror(_ handle: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let event = vsbBorrow(handle, ARKit.ARKitSession.Event.self).value
    if case .dataProviderStateChanged(_, _, let error) = event { return error.map { vsbRetain($0) } }
    return nil
}

public func vsbsessionerrorcode(_ handle: UnsafeMutableRawPointer) -> UInt8 {
    switch vsbBorrow(handle, ARKit.ARKitSession.Error.self).value.code {
    case .dataProviderFailedToRun: return 1
    case .dataProviderNotAuthorized: return 2
    @unknown default: return 0
    }
}

public func vsbsessionerrortext(_ handle: UnsafeMutableRawPointer, _ field: UInt8) -> UnsafeMutableRawPointer? {
    let error = vsbBorrow(handle, ARKit.ARKitSession.Error.self).value
    switch field {
    case 0: return vsbCopy(error.description)
    case 1: return error.errorDescription.map { vsbCopy($0) }
    case 2: return error.failureReason.map { vsbCopy($0) }
    case 3: return error.recoverySuggestion.map { vsbCopy($0) }
    default: return nil
    }
}

public func vsbsessionerrorprovider(_ handle: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    guard let provider = vsbBorrow(handle, ARKit.ARKitSession.Error.self).value.dataProvider else { return nil }
    let providers: [any ARKit.DataProvider] = [provider]
    return vsbRetain(providers)
}
