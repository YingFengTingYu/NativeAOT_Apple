import CoreVideo

// Borrow Core Video memory only inside a read lock. No pointer into a
// camera frame is stored by the application after the closure returns.
@available(visionOS @MINIMUM@, *)
private func vsbPixels(_ raw: UnsafeMutableRawPointer) -> CVReadOnlyPixelBuffer {
    vsbBorrow(raw, CVReadOnlyPixelBuffer.self).value
}

@available(visionOS @MINIMUM@, *)
public func vsbpixelinfo(_ raw: UnsafeMutableRawPointer, _ plane: Int, _ info: UnsafeMutablePointer<Int>) -> UInt8 {
    vsbPixels(raw).withUnsafeBuffer { buffer in
        let count = CVPixelBufferGetPlaneCount(buffer)
        guard plane >= 0, plane < max(1, count) else { return 0 }
        info[0] = count == 0 ? CVPixelBufferGetWidth(buffer) : CVPixelBufferGetWidthOfPlane(buffer, plane)
        info[1] = count == 0 ? CVPixelBufferGetHeight(buffer) : CVPixelBufferGetHeightOfPlane(buffer, plane)
        info[2] = count == 0 ? CVPixelBufferGetBytesPerRow(buffer) : CVPixelBufferGetBytesPerRowOfPlane(buffer, plane)
        info[3] = max(1, count)
        info[4] = Int(CVPixelBufferGetPixelFormatType(buffer))
        info[5] = CVPixelBufferGetWidth(buffer)
        info[6] = CVPixelBufferGetHeight(buffer)
        return 1
    }
}

@available(visionOS @MINIMUM@, *)
public func vsbpixelrows(_ raw: UnsafeMutableRawPointer, _ plane: Int, _ bytes: Int,
                         _ output: UnsafeMutableRawPointer, _ capacity: Int) -> UInt8 {
    vsbPixels(raw).withUnsafeBuffer { buffer in
        let count = CVPixelBufferGetPlaneCount(buffer)
        guard plane >= 0, plane < max(1, count), bytes > 0, capacity >= 0,
              CVPixelBufferLockBaseAddress(buffer, .readOnly) == kCVReturnSuccess else { return 0 }
        defer { CVPixelBufferUnlockBaseAddress(buffer, .readOnly) }
        let source = count == 0 ? CVPixelBufferGetBaseAddress(buffer) : CVPixelBufferGetBaseAddressOfPlane(buffer, plane)
        let height = count == 0 ? CVPixelBufferGetHeight(buffer) : CVPixelBufferGetHeightOfPlane(buffer, plane)
        let stride = count == 0 ? CVPixelBufferGetBytesPerRow(buffer) : CVPixelBufferGetBytesPerRowOfPlane(buffer, plane)
        guard let source, bytes <= stride, height <= capacity / bytes else { return 0 }
        for row in 0..<height {
            output.advanced(by: row * bytes).copyMemory(from: source.advanced(by: row * stride), byteCount: bytes)
        }
        return 1
    }
}

@available(visionOS @MINIMUM@, *)
public func vsbpixelcreate(_ width: Int, _ height: Int, _ kind: UInt8, _ input: UnsafeRawPointer,
                           _ capacity: Int) -> UnsafeMutableRawPointer? {
    guard width > 0, height > 0, capacity > 0 else { return nil }
    let format: OSType
    switch kind {
    case 0:
        guard width <= capacity / 4 / height else { return nil }
        format = kCVPixelFormatType_32BGRA
    case 1, 2:
        guard width.isMultiple(of: 2), height.isMultiple(of: 2),
              width <= capacity / height, width * height / 2 <= capacity - width * height else { return nil }
        format = kind == 1 ? kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange : kCVPixelFormatType_420YpCbCr8BiPlanarFullRange
    default:
        return nil
    }
    var created: CVPixelBuffer?
    guard CVPixelBufferCreate(nil, width, height, format, nil, &created) == kCVReturnSuccess,
          let buffer = created, CVPixelBufferLockBaseAddress(buffer, []) == kCVReturnSuccess else { return nil }
    do {
        defer { CVPixelBufferUnlockBaseAddress(buffer, []) }
        let count = CVPixelBufferGetPlaneCount(buffer)
        guard count == (kind == 0 ? 0 : 2) else { return nil }
        var offset = 0
        let bytes = kind == 0 ? width * 4 : width
        for plane in 0..<max(1, count) {
            let base = count == 0 ? CVPixelBufferGetBaseAddress(buffer) : CVPixelBufferGetBaseAddressOfPlane(buffer, plane)
            let stride = count == 0 ? CVPixelBufferGetBytesPerRow(buffer) : CVPixelBufferGetBytesPerRowOfPlane(buffer, plane)
            let rows = count == 0 ? height : CVPixelBufferGetHeightOfPlane(buffer, plane)
            guard let base, bytes <= stride, rows <= (capacity - offset) / bytes else { return nil }
            for row in 0..<rows {
                let line = base.advanced(by: row * stride)
                line.copyMemory(from: input.advanced(by: offset), byteCount: bytes)
                if stride > bytes { memset(line.advanced(by: bytes), 0, stride - bytes) }
                offset += bytes
            }
        }
        guard offset == capacity else { return nil }
    }
    return vsbRetain(CVReadOnlyPixelBuffer(unsafeBuffer: buffer))
}
