// Swift.Duration has a wider internal range than its public Int64 seconds.
// Check before reading components, which can trap for out-of-range results.
private func vsbDurationParts(_ value: Swift.Duration?, _ seconds: UnsafeMutablePointer<Int64>,
                              _ attos: UnsafeMutablePointer<Int64>) -> UInt8 {
    guard let value else { return 0 }
    let fraction: Int64 = 999_999_999_999_999_999
    guard value >= Swift.Duration(secondsComponent: .min, attosecondsComponent: -fraction),
          value <= Swift.Duration(secondsComponent: .max, attosecondsComponent: fraction) else { return 2 }
    (seconds.pointee, attos.pointee) = value.components
    return 1
}
