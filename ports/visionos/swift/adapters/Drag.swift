import CoreTransferable
import UniformTypeIdentifiers

// The identifier stays with the drag container. Only the text crosses apps.
private struct VSBTextDragItem: Identifiable, Transferable {
    let id: String
    let text: String
    static var transferRepresentation: some TransferRepresentation {
        DataRepresentation(exportedContentType: .utf8PlainText) { (item: Self) in
            Data(item.text.utf8)
        }
        // Core Transferable skips zero-byte representations during import.
        // External UTF-16 includes the byte-order mark even for an empty string.
        DataRepresentation(exportedContentType: .utf16ExternalPlainText) { (item: Self) in
            guard let data = item.text.data(using: .utf16) else { throw CocoaError(.fileWriteInapplicableStringEncoding) }
            return data
        }
    }
}

public func vsbtextdragitem(_ identifier: UnsafeRawPointer?, _ count: Int,
                            _ text: UnsafeRawPointer?, _ length: Int) -> UnsafeMutableRawPointer {
    vsbRetain(VSBTextDragItem(id: vsbString(identifier, count), text: vsbString(text, length)))
}

private extension VSBTrigger {
    func dragItem() -> VSBTextDragItem? {
        guard let result = UnsafeMutableRawPointer(bitPattern: invoke(context, 12, nil, nil)) else { return nil }
        return Unmanaged<VSBStorage<VSBTextDragItem>>.fromOpaque(result).takeRetainedValue().value
    }
}

// Keep the provider alive until Core Transferable calls back. Its mutable
// state is accessed only on the main actor, including on Swift 6.
@MainActor private final class VSBTransferRequest {
    let provider = NSItemProvider()
}

@MainActor public func vsbloadtextdrag(_ source: UnsafeMutableRawPointer, _ token: Int,
    _ done: @escaping @convention(c) (Int, UnsafeMutableRawPointer?, UnsafeMutableRawPointer?) -> Void) {
    guard let item = vsbBorrow(source, VSBTrigger.self).value.dragItem() else {
        done(token, nil, nil)
        return
    }
    let request = VSBTransferRequest()
    request.provider.register(item)
    _ = request.provider.loadDataRepresentation(forTypeIdentifier: UTType.utf8PlainText.identifier) { [request] data, error in
        withExtendedLifetime(request) {
            if let error { done(token, nil, vsbCopy(String(describing: error))) }
            else if let data, let text = String(data: data, encoding: .utf8) { done(token, vsbCopy(text), nil) }
            else { done(token, nil, vsbCopy("The item provider did not supply UTF-8 text.")) }
        }
    }
}

// Import plain text without depending on the sender's local item identifier.
private struct VSBTextDrop: Transferable {
    let text: String
    static var transferRepresentation: some TransferRepresentation {
        DataRepresentation(importedContentType: .utf8PlainText) { bytes in
            guard let text = String(data: bytes, encoding: .utf8) else {
                throw CocoaError(.fileReadInapplicableStringEncoding)
            }
            return Self(text: text)
        }
        DataRepresentation(importedContentType: .utf16ExternalPlainText) { bytes in
            guard let text = String(data: bytes, encoding: .utf16) else {
                throw CocoaError(.fileReadInapplicableStringEncoding)
            }
            return Self(text: text)
        }
    }
}

private extension VSBTrigger {
    func dragSingle(_ id: String) -> [VSBTextDragItem] { dragSelection([id]) }

    func dragSelection(_ ids: [String]) -> [VSBTextDragItem] {
        // Keep our own reference while managed code owns its temporary handle.
        // A failed provider must never expose a partially appended selection.
        let items = VSBStorage([VSBTextDragItem]())
        let ok = invoke(context, 13, vsbRetain(ids), Unmanaged.passRetained(items).toOpaque())
        return ok == 0 ? [] : items.value
    }

    func dropAtPoint(_ items: [VSBTextDrop], _ point: CGPoint) -> Bool {
        [Double(point.x), Double(point.y)].withUnsafeBufferPointer { lanes in
            invoke(context, 14, vsbRetain(items.map(\.text)), UnsafeMutableRawPointer(mutating: lanes.baseAddress)) != 0
        }
    }

    func dropTargeted(_ targeted: Bool) {
        _ = invoke(context, targeted ? 15 : 16, nil, nil)
    }

    @available(visionOS @introduced(DropSession)@, *)
    func dropInSession(_ items: [VSBTextDrop], _ session: SwiftUI.DropSession) {
        _ = invoke(context, 17, vsbRetain(items.map(\.text)), vsbRetain(session))
    }
}

public func vsbtextdragappend(_ list: UnsafeMutableRawPointer, _ item: UnsafeMutableRawPointer) {
    let value = vsbBorrow(item, VSBTextDragItem.self).value
    vsbBorrow(list, [VSBTextDragItem].self).value.append(value)
}

public func vsbtextdragresolve(_ source: UnsafeMutableRawPointer, _ labels: UnsafeMutableRawPointer,
                               _ single: UInt8) -> UnsafeMutableRawPointer {
    let ids = vsbBorrow(labels, [String].self).value
    let trigger = vsbBorrow(source, VSBTrigger.self).value
    let items = single == 0 ? trigger.dragSelection(ids) : trigger.dragSingle(ids[0])
    return vsbRetain(items.flatMap { [$0.id, $0.text] })
}

public func vsblabelcount(_ list: UnsafeMutableRawPointer) -> Int {
    vsbBorrow(list, [String].self).value.count
}

public func vsblabelat(_ list: UnsafeMutableRawPointer, _ index: Int) -> UnsafeMutableRawPointer {
    vsbCopy(vsbBorrow(list, [String].self).value[index])
}

// Use the same imported Transferable and callback as the SwiftUI destination.
// A native drop session can only be supplied by SwiftUI itself.
@MainActor public func vsbtrytextdrop(_ source: UnsafeMutableRawPointer, _ destination: UnsafeMutableRawPointer,
    _ x: Double, _ y: Double, _ token: Int,
    _ done: @escaping @convention(c) (Int, UInt8, UnsafeMutableRawPointer?) -> Void) {
    guard let item = vsbBorrow(source, VSBTrigger.self).value.dragItem() else {
        done(token, 0, nil)
        return
    }
    let request = VSBTransferRequest()
    let callback = vsbBorrow(destination, VSBTrigger.self).value
    let receive: @MainActor @Sendable (VSBTextDrop) -> Bool = { item in
        callback.dropAtPoint([item], CGPoint(x: x, y: y))
    }
    request.provider.register(item)
    _ = request.provider.loadTransferable(type: VSBTextDrop.self) { [request] result in
        Task { @MainActor in
            withExtendedLifetime(request) {
                switch result {
                case .success(let text):
                    let accepted = receive(text)
                    done(token, accepted ? 1 : 0, nil)
                case .failure(let error):
                    done(token, 0, vsbCopy(String(describing: error)))
                }
            }
        }
    }
}

@available(visionOS @introduced(ReorderDifference)@, *)
private func vsbReorderFields<C>(_ destination: SwiftUI.ReorderDifference<String, C>.Destination) -> [String] {
    let collection = destination.collectionID as? String
    // No sentinel strings. Empty identifiers are legal, even for a destination collection.
    var fields = collection.map { [$0] } ?? []
    switch destination.position {
    case .before(let id): fields.append(id)
    case .end: break
    }
    return fields
}

private extension VSBTrigger {
    func dragIDs() -> [String] {
        guard let result = UnsafeMutableRawPointer(bitPattern: invoke(context, 18, nil, nil)) else { return [] }
        return Unmanaged<VSBStorage<[String]>>.fromOpaque(result).takeRetainedValue().value
    }

    @available(visionOS @introduced(ReorderDifference)@, *)
    func reorder(_ change: SwiftUI.ReorderDifference<String, SwiftUI.ReorderableSingleCollectionIdentifier>) {
        sendMove(change.sources, to: change.destination, grouped: false)
    }

    @available(visionOS @introduced(ReorderDifference)@, *)
    func reorderGroup(_ change: SwiftUI.ReorderDifference<String, String>) {
        sendMove(change.sources, to: change.destination, grouped: true)
    }

    @available(visionOS @introduced(ReorderDifference)@, *)
    func sendMove<C>(_ sources: [String], to destination: SwiftUI.ReorderDifference<String, C>.Destination,
                     grouped: Bool) {
        let fields = vsbReorderFields(destination)
        _ = invoke(context, grouped ? 20 : 19, vsbRetain(sources), vsbRetain(fields))
    }

    @available(visionOS @introduced(DropSession|DropConfiguration)@, *)
    func configureDrop(_ session: SwiftUI.DropSession) -> SwiftUI.DropConfiguration {
        guard let result = UnsafeMutableRawPointer(bitPattern: invoke(context, 21, vsbRetain(session), nil)) else {
            return SwiftUI.DropConfiguration(operation: .cancel)
        }
        return Unmanaged<VSBStorage<SwiftUI.DropConfiguration>>.fromOpaque(result).takeRetainedValue().value
    }

    @MainActor func selectionMenu(_ ids: Set<String>) -> SwiftUI.AnyView {
        guard let result = UnsafeMutableRawPointer(bitPattern: invoke(context, 22, vsbRetain(Array(ids)), nil)) else {
            return SwiftUI.AnyView(SwiftUI.EmptyView())
        }
        return vsbTakeView(result)
    }

    func selectionPrimary(_ ids: Set<String>) {
        _ = invoke(context, 23, vsbRetain(Array(ids)), nil)
    }
}
