@MainActor public func vsbbutton(_ bytes: UnsafeRawPointer?, _ count: Int, _ handler: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let action = vsbBorrow(handler, VSBViewAction.self).value
    let title = vsbString(bytes, count)
    return vsbRetain(SwiftUI.AnyView(SwiftUI.Button(title, action: { action.perform() })))
}

@MainActor public func vsbbuttonkey(_ raw: UnsafeMutableRawPointer, _ handler: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let action = vsbBorrow(handler, VSBViewAction.self).value
    let key = vsbBorrow(raw, SwiftUI.LocalizedStringKey.self).value
    return vsbRetain(SwiftUI.AnyView(SwiftUI.Button(key, action: { action.perform() })))
}

@MainActor public func vsbbuttonresource(_ raw: UnsafeMutableRawPointer, _ handler: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let action = vsbBorrow(handler, VSBViewAction.self).value
    let resource = vsbBorrow(raw, Foundation.LocalizedStringResource.self).value
    return vsbRetain(SwiftUI.AnyView(SwiftUI.Button(resource, action: { action.perform() })))
}
