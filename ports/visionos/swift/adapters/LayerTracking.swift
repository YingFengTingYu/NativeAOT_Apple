// wrapper:vsbaddarea
public func vsbaddarea(_ raw: UnsafeMutableRawPointer, _ key: UnsafeMutableRawPointer,
        _ result: UnsafeMutablePointer<UnsafeMutableRawPointer?>) -> UInt8 {
    let owner = VSBLayerDrawable.read(raw)
    let identifier = vsbBorrow(key, LayerRenderer.Drawable.TrackingArea.Identifier.self).value
    guard identifier != .invalid else { return 1 }
    guard owner.trackingAreas[identifier.rawValue] == nil else { return 2 }
    guard owner.trackingAreas.count < owner.trackingLimit, !owner.drawable.trackingAreasTextures.isEmpty else { return 3 }
    let entry = VSBLayerTrackingArea(owner.drawable.addTrackingArea(identifier: identifier))
    owner.trackingAreas[identifier.rawValue] = entry
    result.pointee = Unmanaged.passUnretained(entry).toOpaque()
    return 0
}

// wrapper:vsbareaid
public func vsbareaid(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(VSBLayerTrackingArea.read(raw).area.identifier)
}

// wrapper:vsbareavalue
public func vsbareavalue(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(VSBLayerTrackingArea.read(raw).area.renderValue)
}

// wrapper:vsbareahover
public func vsbareahover(_ raw: UnsafeMutableRawPointer, _ value: UnsafeMutableRawPointer) -> UInt8 {
    let entry = VSBLayerTrackingArea.read(raw)
    guard !entry.hasEffect else { return 0 }
    let effect = vsbBorrow(value, LayerRenderer.Drawable.TrackingArea.HoverEffect.self).value
    entry.area.addHoverEffect(effect)
    entry.hasEffect = true
    return 1
}
