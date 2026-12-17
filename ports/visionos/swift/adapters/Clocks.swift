import CoreMedia

// Always store CMClockOrTimebase as a single erased type, including when
// RealityKit supplies a concrete CMTimebase. Only user-created bases are writable.
private struct VSBAnimationClock {
    let source: CMClockOrTimebase
    var writable: CMTimebase? = nil
}

public func vsbhostclock() -> UnsafeMutableRawPointer {
    vsbRetain(VSBAnimationClock(source: CMClock.hostTimeClock))
}

public func vsbnewtimebase(_ seconds: Double, _ rate: Double) -> UnsafeMutableRawPointer? {
    do {
        let base = try CMTimebase(sourceClock: CMClock.hostTimeClock)
        try base.setTime(CMTime(seconds: seconds, preferredTimescale: 1_000_000_000))
        try base.setRate(rate)
        return vsbRetain(VSBAnimationClock(source: base, writable: base))
    } catch { return nil }
}

public func vsbclockvalue(_ raw: UnsafeMutableRawPointer, _ rate: UInt8) -> Double {
    let clock = vsbBorrow(raw, VSBAnimationClock.self).value.source
    return rate == 0 ? CMSyncGetTime(clock).seconds : CMSyncGetRelativeRate(clock, relativeTo: CMClock.hostTimeClock)
}

public func vsbsetclockvalue(_ raw: UnsafeMutableRawPointer, _ rate: UInt8, _ value: Double) -> UInt8 {
    guard let base = vsbBorrow(raw, VSBAnimationClock.self).value.writable else { return 0 }
    do {
        if rate == 0 { try base.setTime(CMTime(seconds: value, preferredTimescale: 1_000_000_000)) }
        else { try base.setRate(value) }
        return 1
    } catch { return 0 }
}

@MainActor public func vsbtransformanimation(_ first: UnsafeMutableRawPointer, _ last: UnsafeMutableRawPointer,
                                             _ duration: Double) -> UnsafeMutableRawPointer? {
    let from = vsbBorrow(first, RealityKit.Transform.self).value
    let to = vsbBorrow(last, RealityKit.Transform.self).value
    let definition = RealityKit.FromToByAnimation<RealityKit.Transform>(from: from, to: to, duration: duration,
                                                                        bindTarget: .transform)
    do { return vsbRetain(try RealityKit.AnimationResource.generate(with: definition)) }
    catch { return nil }
}

// wrapper:vsbscenetimebase
@MainActor public func vsbscenetimebase(_ me: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let scene = vsbBorrow(me, RealityKit.Scene.self).value
    return vsbRetain(VSBAnimationClock(source: scene.timebase))
}

// wrapper:vsbgetanimationclock
@MainActor public func vsbgetanimationclock(_ me: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let entity = vsbBorrow(me, RealityKit.Entity.self).value
    return vsbRetain(VSBAnimationClock(source: entity.defaultAnimationClock))
}

// wrapper:vsbsetanimationclock
@MainActor public func vsbsetanimationclock(_ me: UnsafeMutableRawPointer, _ raw: UnsafeMutableRawPointer) {
    let entity = vsbBorrow(me, RealityKit.Entity.self).value
    entity.defaultAnimationClock = vsbBorrow(raw, VSBAnimationClock.self).value.source
}

// wrapper:vsbplayanimation
@MainActor public func vsbplayanimation(_ me: UnsafeMutableRawPointer, _ raw: UnsafeMutableRawPointer,
                                        _ duration: Double, _ offset: Int, _ separate: UInt8, _ paused: UInt8,
                                        _ clock: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    let entity = vsbBorrow(me, RealityKit.Entity.self).value
    let animation = vsbBorrow(raw, RealityKit.AnimationResource.self).value
    let source = clock.map { vsbBorrow($0, VSBAnimationClock.self).value.source }
    return vsbRetain(entity.playAnimation(animation, transitionDuration: duration, blendLayerOffset: offset,
                                           separateAnimatedValue: separate != 0, startsPaused: paused != 0, clock: source))
}

// wrapper:vsbplayhandoff
@MainActor public func vsbplayhandoff(_ me: UnsafeMutableRawPointer, _ raw: UnsafeMutableRawPointer,
                                      _ duration: Double, _ offset: Int, _ separate: UInt8, _ paused: UInt8,
                                      _ clock: UnsafeMutableRawPointer?, _ mode: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let entity = vsbBorrow(me, RealityKit.Entity.self).value
    let animation = vsbBorrow(raw, RealityKit.AnimationResource.self).value
    let source = clock.map { vsbBorrow($0, VSBAnimationClock.self).value.source }
    let handoff = vsbBorrow(mode, RealityKit.AnimationHandoffType.self).value
    return vsbRetain(entity.playAnimation(animation, transitionDuration: duration, blendLayerOffset: offset,
                                           separateAnimatedValue: separate != 0, startsPaused: paused != 0, clock: source,
                                           handoffType: handoff))
}
