// The array is captured by value. Validate using Swift's actual AnyHashable
// equality, including canonically equivalent spellings of a string ID.
@MainActor private func vsbAttachments(_ raw: UnsafeMutableRawPointer) -> [RealityKit.Attachment<AnyView>]? {
    let items = vsbUnpackArray(raw, RealityKit.Attachment<AnyView>.self)
    guard Set(items.map { $0.id }).count == items.count else { return nil }
    return items
}

@MainActor public func vsbrealityplaceholder(_ raw: UnsafeMutableRawPointer,
                                              _ loading: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let actions = vsbBorrow(raw, VSBRealityActions.self).value
    let placeholder = vsbBorrow(loading, AnyView.self).value
    let view = RealityView { content in
        actions.send(0, content)
    } update: { content in
        actions.send(1, content)
    } placeholder: { placeholder }
    return VSBRealityNode(view).retained()
}

@MainActor public func vsbrealityattachments(_ raw: UnsafeMutableRawPointer,
                                              _ list: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let actions = vsbBorrow(raw, VSBRealityActions.self).value
    guard let items = vsbAttachments(list) else { return nil }
    let view = RealityView { content, attachments in
        actions.send(0, content, attachments)
    } update: { content, attachments in
        actions.send(1, content, attachments)
    } attachments: {
        ForEach(items, id: \.id) { item in item }
    }
    return VSBRealityNode(view).retained()
}

@MainActor public func vsbrealityboth(_ raw: UnsafeMutableRawPointer, _ list: UnsafeMutableRawPointer,
                                       _ loading: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let actions = vsbBorrow(raw, VSBRealityActions.self).value
    guard let items = vsbAttachments(list) else { return nil }
    let placeholder = vsbBorrow(loading, AnyView.self).value
    let view = RealityView { content, attachments in
        actions.send(0, content, attachments)
    } update: { content, attachments in
        actions.send(1, content, attachments)
    } placeholder: { placeholder } attachments: {
        ForEach(items, id: \.id) { item in item }
    }
    return VSBRealityNode(view).retained()
}

@MainActor public func vsbattachmentnew(_ bytes: UnsafeRawPointer?, _ count: Int,
                                         _ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let content = vsbBorrow(raw, AnyView.self).value
    return vsbRetain(RealityKit.Attachment(id: vsbString(bytes, count)) { content })
}

@MainActor public func vsbattachmentid(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    // This specialization is only constructed by vsbattachmentnew with String IDs.
    vsbCopy(vsbBorrow(raw, RealityKit.Attachment<AnyView>.self).value.id.base as! String)
}

@MainActor public func vsbattachmentcontent(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, RealityKit.Attachment<AnyView>.self).value.content)
}

@MainActor public func vsbattachmentfind(_ raw: UnsafeMutableRawPointer, _ bytes: UnsafeRawPointer?,
                                          _ count: Int) -> UnsafeMutableRawPointer? {
    let attachments = vsbBorrow(raw, RealityViewAttachments.self).value
    return attachments.entity(for: vsbString(bytes, count)).map(vsbRetain)
}

@MainActor public func vsbattachmententity(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, ViewAttachmentEntity.self).value as Entity)
}

public func vsbcomponentid(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, ViewAttachmentComponent.self).value.id)
}

public func vsbcomponentidstring(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    (vsbBorrow(raw, AnyHashable.self).value.base as? String).map(vsbCopy)
}

public func vsbcomponentidequal(_ lhs: UnsafeMutableRawPointer, _ rhs: UnsafeMutableRawPointer) -> UInt8 {
    vsbBorrow(lhs, AnyHashable.self).value == vsbBorrow(rhs, AnyHashable.self).value ? 1 : 0
}

@MainActor public func vsbsetattachmentid(_ raw: UnsafeMutableRawPointer, _ bytes: UnsafeRawPointer?, _ count: Int) {
    vsbBorrow(raw, RealityKit.Attachment<AnyView>.self).value.id = vsbString(bytes, count)
}

@MainActor public func vsbsetattachmentcontent(_ raw: UnsafeMutableRawPointer, _ value: UnsafeMutableRawPointer) {
    vsbBorrow(raw, RealityKit.Attachment<AnyView>.self).value.content = vsbBorrow(value, AnyView.self).value
}

@MainActor public func vsbtransactionanimation(_ raw: UnsafeMutableRawPointer,
                                               _ value: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let view = vsbRealityNode(raw)
    let animation = vsbBorrow(value, SwiftUI.Animation.self).value
    return VSBRealityNode(view, animation: animation).retained()
}

// wrapper:vsbentityanimate
@MainActor public func vsbentityanimate(_ raw: UnsafeMutableRawPointer, _ body: UnsafeMutableRawPointer,
                                        _ completion: UnsafeMutableRawPointer?) {
    let animation = vsbBorrow(raw, SwiftUI.Animation.self).value
    let perform = vsbBorrow(body, VSBViewAction.self).value
    let finish = completion.map { vsbBorrow($0, VSBViewAction.self).value.perform }
    Entity.animate(animation, body: perform.perform, completion: finish)
}

// wrapper:vsbcomponentroot
@MainActor public func vsbcomponentroot(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(ViewAttachmentComponent(rootView: vsbBorrow(raw, AnyView.self).value))
}

// wrapper:vsbcontentanimate
@MainActor public func vsbcontentanimate(_ raw: UnsafeMutableRawPointer, _ body: UnsafeMutableRawPointer,
                                         _ completion: UnsafeMutableRawPointer?) {
    let host = vsbBorrow(raw, RealityViewContent.self).value
    let perform = vsbBorrow(body, VSBViewAction.self).value
    let finish = completion.map { vsbBorrow($0, VSBViewAction.self).value.perform }
    host.animate(body: perform.perform, completion: finish)
}
