// Remember the format from the configuration that created the properties.
// The native tracking limit getter aborts for a disabled tracking attachment.
private struct VSBLayerProperties {
    let value: LayerRenderer.Properties
    let config: LayerRenderer.Configuration
}

// wrapper:vsbrenderconfig
public func vsbrenderconfig(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, VSBLayerContext.self).value.renderer.configuration)
}

// wrapper:vsbrenderproperties
public func vsbrenderproperties(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let renderer = vsbBorrow(raw, VSBLayerContext.self).value.renderer
    return vsbRetain(VSBLayerProperties(value: renderer.properties, config: renderer.configuration))
}

// wrapper:vsbrenderstate
public func vsbrenderstate(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, VSBLayerContext.self).value.renderer.state)
}

// wrapper:vsbrenderdevice
public func vsbrenderdevice(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let device = vsbBorrow(raw, VSBLayerContext.self).value.renderer.device
    return Unmanaged.passRetained(device as AnyObject).toOpaque()
}

// wrapper:vsbrenderwait
public func vsbrenderwait(_ raw: UnsafeMutableRawPointer) {
    vsbBorrow(raw, VSBLayerContext.self).value.renderer.waitUntilRunning()
}

// wrapper:vsbrenderrepeat
public func vsbrenderrepeat(_ raw: UnsafeMutableRawPointer) -> Int32 {
    vsbBorrow(raw, VSBLayerContext.self).value.renderer.minimumFrameRepeatCount
}

// wrapper:vsbsetrenderrepeat
public func vsbsetrenderrepeat(_ raw: UnsafeMutableRawPointer, _ count: Int32) {
    vsbBorrow(raw, VSBLayerContext.self).value.renderer.minimumFrameRepeatCount = count
}

// wrapper:vsbrenderquality
public func vsbrenderquality(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, VSBLayerContext.self).value.renderer.renderQuality)
}

// wrapper:vsbsetrenderquality
public func vsbsetrenderquality(_ raw: UnsafeMutableRawPointer, _ quality: UnsafeMutableRawPointer) -> UInt8 {
    let renderer = vsbBorrow(raw, VSBLayerContext.self).value.renderer
    let value = vsbBorrow(quality, LayerRenderer.RenderQuality.self).value
    guard value.rawValue >= 0, value.rawValue <= 1 else { return 0 }
    let config = renderer.configuration
    // cp_layer_renderer_set_render_quality terminates unfoveated clients.
    guard config.isFoveationEnabled else { return 2 }
    guard value.rawValue <= config.maxRenderQuality.rawValue else { return 0 }
    renderer.renderQuality = value
    return 1
}

// wrapper:vsbmakeproperties
public func vsbmakeproperties(_ raw: UnsafeMutableRawPointer) throws -> UnsafeMutableRawPointer {
    let config = vsbBorrow(raw, LayerRenderer.Configuration.self).value
    let value = try LayerRenderer.Properties(configuration: config)
    return vsbRetain(VSBLayerProperties(value: value, config: config))
}

// wrapper:vsbpropertyviews
public func vsbpropertyviews(_ raw: UnsafeMutableRawPointer) -> Int {
    vsbBorrow(raw, VSBLayerProperties.self).value.value.viewCount
}

// wrapper:vsbpropertytracking
public func vsbpropertytracking(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let owner = vsbBorrow(raw, VSBLayerProperties.self).value
    guard owner.config.trackingAreasFormat != .invalid else { return nil }
    return vsbRetain(owner.value.trackingAreasMaxValue)
}

// wrapper:vsbrendertopologies
public func vsbrendertopologies(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let owner = vsbBorrow(raw, VSBLayerProperties.self).value.value
    return vsbPackArray(owner.textureTopologies.map { VSBTextureTopology(owner: owner, topology: $0) })
}

// TextureTopology contains a borrowed C reference. Keep the owning properties
// value alive until the final C# topology is disposed.
private struct VSBTextureTopology {
    let owner: LayerRenderer.Properties
    let topology: TextureTopology
}

// wrapper:vsbtopologylength
public func vsbtopologylength(_ raw: UnsafeMutableRawPointer) -> UInt64 {
    vsbBorrow(raw, VSBTextureTopology.self).value.topology.arrayLength
}

// wrapper:vsbtopologytype
public func vsbtopologytype(_ raw: UnsafeMutableRawPointer) -> UInt64 {
    UInt64(vsbBorrow(raw, VSBTextureTopology.self).value.topology.textureType.rawValue)
}
