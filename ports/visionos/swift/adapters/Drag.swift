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
