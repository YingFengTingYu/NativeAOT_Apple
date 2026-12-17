// wrapper:vsbupdateindex
public func vsbupdateindex(_ raw: UnsafeMutableRawPointer) -> UInt64 {
    vsbBorrow(raw, LayerRenderer.Frame.self).value.frameIndex
}

// wrapper:vsbupdateviews
public func vsbupdateviews(_ raw: UnsafeMutableRawPointer, _ target: UnsafeMutableRawPointer) -> Int {
    let frame = vsbBorrow(raw, LayerRenderer.Frame.self).value
    let display = vsbBorrow(target, LayerRenderer.Drawable.Target.self).value
    return frame.drawableTargetViewCount(target: display)
}

// wrapper:vsbupdatemonocular
public func vsbupdatemonocular(_ raw: UnsafeMutableRawPointer, _ target: UnsafeMutableRawPointer,
        _ convention: UnsafeMutableRawPointer, _ index: Int, _ increase: UnsafePointer<Float>,
        _ range: UnsafePointer<Float>, _ output: UnsafeMutablePointer<Float>) -> UInt8 {
    let frame = vsbBorrow(raw, LayerRenderer.Frame.self).value
    let display = vsbBorrow(target, LayerRenderer.Drawable.Target.self).value
    guard index >= 0, index < frame.drawableTargetViewCount(target: display) else { return 0 }
    let axis = vsbBorrow(convention, CompositorServices.AxisDirectionConvention.self).value
    let tangents = SIMD4(increase[0], increase[1], increase[2], increase[3])
    let matrix = frame.monocularFrustumMatrixForDrawableTarget(drawableTarget: display, convention: axis,
        viewIndex: index, increaseTangents: tangents, depthRange: SIMD2(range[0], range[1]))
    vsbCopyLayerMatrix(matrix, output)
    return 1
}

// wrapper:vsbupdatebinocular
public func vsbupdatebinocular(_ raw: UnsafeMutableRawPointer, _ target: UnsafeMutableRawPointer,
        _ convention: UnsafeMutableRawPointer, _ increase: UnsafePointer<Float>,
        _ range: UnsafePointer<Float>, _ output: UnsafeMutablePointer<Float>) -> UInt8 {
    let frame = vsbBorrow(raw, LayerRenderer.Frame.self).value
    let display = vsbBorrow(target, LayerRenderer.Drawable.Target.self).value
    guard frame.drawableTargetViewCount(target: display) > 1 else { return 0 }
    let axis = vsbBorrow(convention, CompositorServices.AxisDirectionConvention.self).value
    let tangents = SIMD4(increase[0], increase[1], increase[2], increase[3])
    let matrix = frame.binocularFrustumMatrixForDrawableTarget(drawableTarget: display, convention: axis,
        increaseTangents: tangents, depthRange: SIMD2(range[0], range[1]))
    vsbCopyLayerMatrix(matrix, output)
    return 1
}
