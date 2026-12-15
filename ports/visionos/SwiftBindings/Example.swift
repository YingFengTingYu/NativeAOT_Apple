public func add(_ left: Int32, to right: Int32) -> Int32 { left &+ right }
public func zoom(_ x: Double) -> Double { x * 2 }
public func greet(_ name: String) -> String { "Hello " + name }

private enum Trouble: Error { case failed }

public func ratio(_ a: Int, _ b: Int) throws -> Int {
    guard b != 0 else { throw Trouble.failed }
    return a / b
}

// These must never become callable from the generated C# surface.
public func identity<T>(_ value: T) -> T { value }
@available(visionOS, unavailable)
public func hidden() {}
func internalOnly() {}
