import SwiftUI
import UIKit
import class CoreData.NSManagedObjectContext

private struct VSBDataKey: EnvironmentKey {
    static let defaultValue: [String: String] = [:]
}
private struct VSBDataTrait: UITraitDefinition {
    static let defaultValue: [String: String] = [:]
}
private struct VSBDataTraitKey: UITraitBridgedEnvironmentKey {
    static let defaultValue: [String: String] = [:]
    static func read(from traits: UITraitCollection) -> [String: String] {
        traits[VSBDataTrait.self]
    }
    static func write(to traits: inout any UIMutableTraits, value: [String: String]) {
        traits[VSBDataTrait.self] = value
    }
}

// Observe the receiving view's environment. The callback gets an independent
// Swift value, so mutating its properties cannot write back into the view tree.
@MainActor private struct VSBEnvironmentReader: SwiftUI.View {
    @Environment(\.self) private var values
    let factory: VSBPresentationFactory

    var body: some SwiftUI.View { factory.buildDynamicValue(values) }
}

@MainActor public func vsbenvreader(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let factory = vsbBorrow(raw, VSBPresentationFactory.self).value
    return vsbRetain(AnyView(VSBEnvironmentReader(factory: factory)))
}

@MainActor public func vsbcontextnew() -> UnsafeMutableRawPointer {
    vsbRetain(NSManagedObjectContext(concurrencyType: .mainQueueConcurrencyType))
}

@MainActor public func vsbcontextsame(_ lhs: UnsafeMutableRawPointer, _ rhs: UnsafeMutableRawPointer) -> UInt8 {
    let a = vsbBorrow(lhs, NSManagedObjectContext.self).value
    let b = vsbBorrow(rhs, NSManagedObjectContext.self).value
    return a === b ? 1 : 0
}

@MainActor public func vsbcontextname(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let context = vsbBorrow(raw, NSManagedObjectContext.self).value
    return context.performAndWait { context.name.map(vsbCopy) }
}

@MainActor public func vsbcontextsetname(_ raw: UnsafeMutableRawPointer, _ text: UnsafeRawPointer?, _ count: Int) {
    let context = vsbBorrow(raw, NSManagedObjectContext.self).value
    let name = count < 0 ? nil : vsbString(text, count)
    context.performAndWait { context.name = name }
}
