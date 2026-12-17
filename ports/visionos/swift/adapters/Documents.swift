import Combine

private func vsbDocumentURLs(_ raw: UnsafeMutableRawPointer) -> [Foundation.URL] {
    vsbBorrow(raw, [AnyObject].self).value.map { ($0 as! Foundation.NSURL) as Foundation.URL }
}

private extension VSBPresentationFactory {
    @MainActor func documents(_ selection: [Foundation.URL]?) -> AnyView {
        // Preserve nil (no selection) separately from an empty array.
        let objects: [AnyObject]? = selection.map { $0.map { $0 as Foundation.NSURL } }
        guard let view = invoke(context, 0, objects.map(vsbRetain)) else { return AnyView(EmptyView()) }
        return vsbTakeView(view)
    }
}

@MainActor public func vsbpreviewdocuments(_ raw: UnsafeMutableRawPointer,
                                            _ items: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    let factory = vsbBorrow(raw, VSBPresentationFactory.self).value
    return vsbRetain(factory.documents(items.map(vsbDocumentURLs)))
}

public func vsbfileextensions(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let allowed = vsbBorrow(raw, [String].self).value
    let filter = #Predicate<Foundation.URL> { url in allowed.contains(url.pathExtension) }
    return vsbRetain(filter)
}

public func vsbfilelocations(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let allowed = vsbDocumentURLs(raw)
    let filter = #Predicate<Foundation.URL> { url in allowed.contains(url) }
    return vsbRetain(filter)
}

public func vsbevaluatefile(_ raw: UnsafeMutableRawPointer, _ item: UnsafeMutableRawPointer) -> UInt8 {
    let url = Unmanaged<Foundation.NSURL>.fromOpaque(item).takeUnretainedValue() as Foundation.URL
    let predicate = vsbBorrow(raw, Foundation.Predicate<Foundation.URL>.self).value
    do { return try predicate.evaluate(url) ? 1 : 0 } catch { return 2 }
}

private typealias VSBTextPublisher = Combine.PassthroughSubject<String, Never>

@MainActor public func vsbnewpublisher() -> UnsafeMutableRawPointer {
    vsbRetain(VSBTextPublisher())
}

@MainActor public func vsbpublishtext(_ raw: UnsafeMutableRawPointer,
                                      _ bytes: UnsafeRawPointer?, _ count: Int) {
    let publisher = vsbBorrow(raw, VSBTextPublisher.self).value
    if count < 0 { publisher.send(completion: .finished) }
    else { publisher.send(vsbString(bytes, count)) }
}

public func vsbimagesession(_ ephemeral: UInt8, _ timeout: Double) -> UnsafeMutableRawPointer {
    let config: Foundation.URLSessionConfiguration = ephemeral != 0 ? .ephemeral : .default
    config.timeoutIntervalForRequest = timeout
    return vsbRetain(Foundation.URLSession(configuration: config))
}

public func vsbimagetimeout(_ raw: UnsafeMutableRawPointer) -> Double {
    vsbBorrow(raw, Foundation.URLSession.self).value.configuration.timeoutIntervalForRequest
}

// wrapper:vsbviewdocuments
@MainActor public func vsbviewdocuments(_ me: UnsafeMutableRawPointer, _ menu: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    let factory = vsbBorrow(menu, VSBPresentationFactory.self).value
    return vsbRetain(AnyView(view.documentBrowserContextMenu { factory.documents($0) }))
}

// wrapper:vsbscenedocuments
@MainActor public func vsbscenedocuments(_ me: UnsafeMutableRawPointer, _ menu: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let configuration = vsbBorrow(me, VSBSceneConfiguration.self).value
    let factory = vsbBorrow(menu, VSBPresentationFactory.self).value
    return vsbRetain(configuration.appending { scene in
        scene.documentBrowserContextMenu { factory.documents($0) }
    })
}

// wrapper:vsbfileenabled
@MainActor public func vsbfileenabled(_ me: UnsafeMutableRawPointer, _ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    let predicate = vsbBorrow(raw, Foundation.Predicate<Foundation.URL>.self).value
    return vsbRetain(AnyView(view.fileDialogURLEnabled(predicate)))
}

// wrapper:vsbonreceive
@MainActor public func vsbonreceive(_ me: UnsafeMutableRawPointer, _ raw: UnsafeMutableRawPointer,
                                    _ callback: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    let publisher = vsbBorrow(raw, VSBTextPublisher.self).value
    let target = vsbBorrow(callback, VSBViewAction.self).value
    let content = view.onReceive(publisher) { [weak target] text in target?.changed(text) }
    return vsbRetain(AnyView(VSBActionLifetime(handler: target, content: content)))
}

// wrapper:vsbasyncimagesession
@MainActor public func vsbasyncimagesession(_ me: UnsafeMutableRawPointer, _ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    let session = vsbBorrow(raw, Foundation.URLSession.self).value
    return vsbRetain(AnyView(view.asyncImageURLSession(session)))
}
