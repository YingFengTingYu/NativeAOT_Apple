import SwiftUI
import class UIKit.UIColor

// Keep the managed callback alive for as long as SwiftUI owns any copy of the View.
private final class VSBRealityActions {
    typealias Invoke = @convention(c) (Int, UInt8, UnsafeMutableRawPointer?, UnsafeMutableRawPointer?) -> Void
    let context: Int
    let invoke: Invoke

    init(_ context: Int, _ invoke: @escaping Invoke) {
        self.context = context
        self.invoke = invoke
    }

    @MainActor func send(_ operation: UInt8, _ content: RealityViewContent,
                         _ attachments: RealityViewAttachments? = nil) {
        invoke(context, operation, vsbRetain(content), attachments.map(vsbRetain))
    }

    deinit { invoke(context, 2, nil, nil) }
}

public func vsbrealityactions(_ context: Int,
    _ invoke: @escaping @convention(c) (Int, UInt8, UnsafeMutableRawPointer?, UnsafeMutableRawPointer?) -> Void
) -> UnsafeMutableRawPointer {
    vsbRetain(VSBRealityActions(context, invoke))
}

@MainActor public func vsbrealityview(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let actions = vsbBorrow(raw, VSBRealityActions.self).value
    let view = RealityView { content in
        actions.send(0, content)
    } update: { content in
        actions.send(1, content)
    }
    return vsbRetain(AnyView(view))
}

@MainActor public func vsbrealityhost(_ me: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    return Unmanaged.passRetained(UIHostingController(rootView: view)).toOpaque()
}

@MainActor public func vsbrealityexport(_ me: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let view = UnsafeMutablePointer<AnyView>.allocate(capacity: 1)
    view.initialize(to: vsbBorrow(me, AnyView.self).value)
    return UnsafeMutableRawPointer(view)
}

@MainActor public func vsbcontentedit(_ handle: UnsafeMutableRawPointer, _ item: UnsafeMutableRawPointer, _ add: UInt8) {
    let content = vsbBorrow(handle, RealityViewContent.self).value
    let entity = vsbBorrow(item, Entity.self).value
    if add != 0 { content.add(entity) } else { content.remove(entity) }
}

@MainActor public func vsbentitylist(_ handle: UnsafeMutableRawPointer, _ children: UInt8,
                                      _ count: UnsafeMutablePointer<Int>) -> UnsafeMutableRawPointer {
    let values: [Entity]
    if children != 0 {
        values = Array(vsbBorrow(handle, Entity.self).value.children)
    } else {
        values = Array(vsbBorrow(handle, RealityViewContent.self).value.entities)
    }
    count.pointee = values.count
    return vsbRetain(values)
}

@MainActor public func vsbentityat(_ handle: UnsafeMutableRawPointer, _ index: Int) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(handle, [Entity].self).value[index])
}

@MainActor public func vsbsimplematerial(_ color: UnsafeMutableRawPointer, _ roughness: Float,
                                          _ metallic: UInt8) -> UnsafeMutableRawPointer {
    let tint = Unmanaged<UIColor>.fromOpaque(color).takeUnretainedValue()
    return vsbRetain(SimpleMaterial(color: tint, roughness: .float(roughness), isMetallic: metallic != 0))
}

@MainActor public func vsbunlitmaterial(_ color: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let tint = Unmanaged<UIColor>.fromOpaque(color).takeUnretainedValue()
    return vsbRetain(UnlitMaterial(color: tint))
}

private protocol VSBMaterialBox {
    var material: any RealityKit.Material { get }
}
extension VSBStorage: VSBMaterialBox where Element: RealityKit.Material {
    fileprivate var material: any RealityKit.Material { value }
}

public func vsbmaterials() -> UnsafeMutableRawPointer {
    vsbRetain([any RealityKit.Material]())
}

public func vsbaddmaterial(_ list: UnsafeMutableRawPointer, _ item: UnsafeMutableRawPointer) -> UInt8 {
    let object = Unmanaged<AnyObject>.fromOpaque(item).takeUnretainedValue()
    guard let box = object as? any VSBMaterialBox else { return 0 }
    vsbBorrow(list, [any RealityKit.Material].self).value.append(box.material)
    return 1
}

@MainActor public func vsbmodelmesh(_ mesh: UnsafeMutableRawPointer, _ list: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(ModelEntity(mesh: vsbBorrow(mesh, MeshResource.self).value, materials: vsbBorrow(list, [any RealityKit.Material].self).value))
}

@MainActor public func vsbmodelbase(_ handle: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(handle, ModelEntity.self).value as Entity)
}

@MainActor public func vsbanchorbase(_ handle: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(handle, AnchorEntity.self).value as Entity)
}
