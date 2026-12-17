private func vsbCopyLayerMatrix(_ matrix: simd_float4x4, _ output: UnsafeMutablePointer<Float>) {
    // Columns in the Swift transform are rows in System.Numerics.
    for column in 0..<4 {
        for row in 0..<4 { output[4 * column + row] = matrix[column][row] }
    }
}

public func vsblayerresource(_ raw: UnsafeMutableRawPointer, _ kind: Int, _ index: Int) -> UnsafeMutableRawPointer? {
    guard let resources = VSBLayerDrawable.read(raw).resources[kind],
          resources.indices.contains(index) else { return nil }
    return Unmanaged.passUnretained(resources[index]).toOpaque()
}

// wrapper:vsbdrawanchor
public func vsbdrawanchor(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    VSBLayerDrawable.read(raw).drawable.deviceAnchor.map { vsbRetain($0) }
}

// wrapper:vsbsetdrawanchor
public func vsbsetdrawanchor(_ raw: UnsafeMutableRawPointer, _ anchor: UnsafeMutableRawPointer?) {
    VSBLayerDrawable.read(raw).drawable.deviceAnchor = anchor.map { vsbBorrow($0, ARKit.DeviceAnchor.self).value }
}

// wrapper:vsblayerviews
public func vsblayerviews(_ raw: UnsafeMutableRawPointer) -> Int {
    let owner = VSBLayerDrawable.read(raw)
    owner.views = owner.drawable.views
    return owner.views.count
}

// wrapper:vsbviewtransform
public func vsbviewtransform(_ raw: UnsafeMutableRawPointer, _ index: Int, _ output: UnsafeMutablePointer<Float>) {
    vsbCopyLayerMatrix(VSBLayerDrawable.read(raw).views[index].transform, output)
}

// wrapper:vsbviewmap
public func vsbviewmap(_ raw: UnsafeMutableRawPointer, _ index: Int) {
    let owner = VSBLayerDrawable.read(raw)
    owner.maps[index] = owner.views[index].textureMap
}

// wrapper:vsbmapslice
public func vsbmapslice(_ raw: UnsafeMutableRawPointer, _ index: Int) -> Int {
    VSBLayerDrawable.read(raw).maps[index]!.sliceIndex
}

// wrapper:vsbmapindex
public func vsbmapindex(_ raw: UnsafeMutableRawPointer, _ index: Int) -> Int {
    VSBLayerDrawable.read(raw).maps[index]!.textureIndex
}

// wrapper:vsbmapviewport
public func vsbmapviewport(_ raw: UnsafeMutableRawPointer, _ index: Int, _ output: UnsafeMutablePointer<Double>) {
    let viewport = VSBLayerDrawable.read(raw).maps[index]!.viewport
    output[0] = viewport.originX
    output[1] = viewport.originY
    output[2] = viewport.width
    output[3] = viewport.height
    output[4] = viewport.znear
    output[5] = viewport.zfar
}

// wrapper:vsbdrawprojection
public func vsbdrawprojection(_ raw: UnsafeMutableRawPointer, _ convention: UnsafeMutableRawPointer,
        _ index: Int, _ output: UnsafeMutablePointer<Float>) -> UInt8 {
    let drawable = VSBLayerDrawable.read(raw).drawable
    guard drawable.views.indices.contains(index) else { return 0 }
    let axis = vsbBorrow(convention, CompositorServices.AxisDirectionConvention.self).value
    vsbCopyLayerMatrix(drawable.computeProjection(convention: axis, viewIndex: index), output)
    return 1
}

// wrapper:vsbdrawdepth
public func vsbdrawdepth(_ raw: UnsafeMutableRawPointer, _ output: UnsafeMutablePointer<Float>) {
    let range = VSBLayerDrawable.read(raw).drawable.depthRange
    output[0] = range.x
    output[1] = range.y
}

// wrapper:vsbsetdrawdepth
public func vsbsetdrawdepth(_ raw: UnsafeMutableRawPointer, _ far: Float, _ near: Float) {
    VSBLayerDrawable.read(raw).drawable.depthRange = SIMD2<Float>(far, near)
}

// wrapper:vsblayertiming
public func vsblayertiming(_ raw: UnsafeMutableRawPointer) {
    let owner = VSBLayerDrawable.read(raw)
    owner.timing = owner.drawable.frameTiming
}

// wrapper:vsbdrawstate
public func vsbdrawstate(_ raw: UnsafeMutableRawPointer) -> UInt32 {
    VSBLayerDrawable.read(raw).drawable.state.rawValue
}

// wrapper:vsbdrawtarget
public func vsbdrawtarget(_ raw: UnsafeMutableRawPointer) -> UInt32 {
    VSBLayerDrawable.read(raw).drawable.target.rawValue
}

// wrapper:vsbdrawindex
public func vsbdrawindex(_ raw: UnsafeMutableRawPointer) -> UInt64 {
    VSBLayerDrawable.read(raw).drawable.presentationFrameIndex
}

// wrapper:vsbdrawprotected
public func vsbdrawprotected(_ raw: UnsafeMutableRawPointer) -> UInt8 {
    VSBLayerDrawable.read(raw).drawable.isContentCaptureProtected ? 1 : 0
}
