import AVFAudio
import AudioToolbox
import Synchronization

public func vsbaudiotime(_ host: UInt64, _ sample: Int64, _ rate: Double, _ kind: UInt8) -> UnsafeMutableRawPointer {
    if kind == 0 { return vsbRetain(AVAudioTime(hostTime: host)) }
    if kind == 1 { return vsbRetain(AVAudioTime(sampleTime: sample, atRate: rate)) }
    return vsbRetain(AVAudioTime(hostTime: host, sampleTime: sample, atRate: rate))
}

public func vsbaudiohosttime(_ delay: Double) -> UInt64 {
    mach_absolute_time() &+ AVAudioTime.hostTime(forSeconds: delay)
}

@MainActor public func vsbaudiofile(_ utf8: UnsafeRawPointer, _ count: Int) throws -> UnsafeMutableRawPointer {
    let url = URL(fileURLWithPath: vsbString(utf8, count))
    let file = try RealityKit.AudioFileResource.load(contentsOf: url, configuration: .init())
    return vsbRetain(file as RealityKit.AudioResource)
}

private enum VSBAudioError: Error { case incompatibleChannels, alreadyConnected }

// The producer and consumer own different cursors. Publish a cursor only
// after copying samples, so the other side never sees a partially filled frame.
@available(visionOS @vsbgeneratorplay@, *)
private final class VSBPCMStream: @unchecked Sendable {
    let channels: Int
    let capacity: Int
    let samples: UnsafeMutablePointer<Float>
    let produced = Atomic<Int>(0)
    let consumed = Atomic<Int>(0)
    @MainActor var connected = false

    init(_ channels: Int, _ frames: Int) {
        self.channels = channels
        capacity = frames
        samples = .allocate(capacity: channels * frames)
    }

    deinit { samples.deallocate() }

    func write(_ input: UnsafePointer<Float>, _ frames: Int) -> Int {
        let start = produced.load(ordering: .relaxed)
        let remaining = capacity - (start &- consumed.load(ordering: .acquiring))
        let count = min(remaining, frames)
        let slot = start % capacity
        let first = min(count, capacity - slot)
        samples.advanced(by: slot * channels).update(from: input, count: first * channels)
        if count > first {
            samples.update(from: input.advanced(by: first * channels), count: (count - first) * channels)
        }
        produced.store(start &+ count, ordering: .releasing)
        return count
    }

    // This path runs on the audio thread. No managed calls, heap allocation,
    // dispatch to the main actor, or locking while filling the output buffers.
    func render(_ silent: UnsafeMutablePointer<ObjCBool>, _ frames: Int,
                _ list: UnsafeMutablePointer<AudioBufferList>) -> OSStatus {
        let buffers = UnsafeMutableAudioBufferListPointer(list)
        let start = consumed.load(ordering: .relaxed)
        let count = min(frames, produced.load(ordering: .acquiring) &- start)
        var offset = 0
        silent.pointee = true
        for i in 0..<buffers.count {
            let buffer = buffers[i]
            let width = Int(buffer.mNumberChannels)
            guard width > 0, offset + width <= channels,
                  Int(buffer.mDataByteSize) >= frames * width * MemoryLayout<Float>.stride,
                  let data = buffer.mData else { return kAudio_ParamError }
            let out = data.assumingMemoryBound(to: Float.self)
            for frame in 0..<count {
                let index = ((start &+ frame) % capacity) * channels + offset
                for channel in 0..<width { out[frame * width + channel] = samples[index + channel] }
            }
            if count < frames {
                out.advanced(by: count * width).update(repeating: 0, count: (frames - count) * width)
            }
            offset += width
        }
        guard offset == channels else { return kAudio_ParamError }
        silent.pointee = ObjCBool(count == 0)
        consumed.store(start &+ count, ordering: .releasing)
        return noErr
    }

    func handler() -> RealityKit.Audio.GeneratorRenderHandler {
        { [self] silence, _, frames, list in self.render(silence, Int(frames), list) }
    }

    @MainActor func check(_ config: RealityKit.AudioGeneratorConfiguration) throws {
        guard !connected else { throw VSBAudioError.alreadyConnected }
        guard Int(config.layoutTag & 0xffff) == channels else { throw VSBAudioError.incompatibleChannels }
    }
}

@available(visionOS @vsbgeneratorplay@, *)
public func vsbnewpcm(_ channels: Int, _ frames: Int) -> UnsafeMutableRawPointer {
    vsbRetain(VSBPCMStream(channels, frames))
}

@available(visionOS @vsbgeneratorplay@, *)
public func vsbwritepcm(_ stream: UnsafeMutableRawPointer, _ input: UnsafePointer<Float>, _ frames: Int) -> Int {
    vsbBorrow(stream, VSBPCMStream.self).value.write(input, frames)
}

@available(visionOS @vsbgeneratorplay@, *)
public func vsbconsumedpcm(_ stream: UnsafeMutableRawPointer) -> Int {
    vsbBorrow(stream, VSBPCMStream.self).value.consumed.load(ordering: .acquiring)
}

public func vsbaudiolayout(_ stereo: UInt8) -> UInt32 {
    stereo != 0 ? kAudioChannelLayoutTag_Stereo : kAudioChannelLayoutTag_Mono
}

// wrapper:vsbgeneratorconfig
public func vsbgeneratorconfig(_ layout: UInt32, _ group: UnsafeRawPointer?, _ count: Int) -> UnsafeMutableRawPointer {
    vsbRetain(RealityKit.AudioGeneratorConfiguration(layoutTag: layout,
              mixGroupName: count < 0 ? nil : vsbString(group, count)))
}

// wrapper:vsbgetlayouttag
public func vsbgetlayouttag(_ config: UnsafeMutableRawPointer) -> UInt32 {
    vsbBorrow(config, RealityKit.AudioGeneratorConfiguration.self).value.layoutTag
}

// wrapper:vsbsetlayouttag
public func vsbsetlayouttag(_ config: UnsafeMutableRawPointer, _ layout: UInt32) {
    vsbBorrow(config, RealityKit.AudioGeneratorConfiguration.self).value.layoutTag = layout
}

// wrapper:vsbgeneratorplay
@MainActor public func vsbgeneratorplay(_ raw: UnsafeMutableRawPointer, _ config: UnsafeMutableRawPointer,
                                        _ stream: UnsafeMutableRawPointer) throws -> UnsafeMutableRawPointer {
    let source = vsbBorrow(stream, VSBPCMStream.self).value
    let options = vsbBorrow(config, RealityKit.AudioGeneratorConfiguration.self).value
    try source.check(options)
    let entity = vsbBorrow(raw, RealityKit.Entity.self).value
    let controller = try entity.playAudio(configuration: options, source.handler())
    source.connected = true
    return vsbRetain(controller)
}

// wrapper:vsbgeneratorprepare
@MainActor public func vsbgeneratorprepare(_ raw: UnsafeMutableRawPointer, _ config: UnsafeMutableRawPointer,
                                           _ stream: UnsafeMutableRawPointer) throws -> UnsafeMutableRawPointer {
    let source = vsbBorrow(stream, VSBPCMStream.self).value
    let options = vsbBorrow(config, RealityKit.AudioGeneratorConfiguration.self).value
    try source.check(options)
    let entity = vsbBorrow(raw, RealityKit.Entity.self).value
    let controller = try entity.prepareAudio(configuration: options, source.handler())
    source.connected = true
    return vsbRetain(controller)
}

// wrapper:vsbscheduleaudio
@MainActor public func vsbscheduleaudio(_ raw: UnsafeMutableRawPointer, _ resource: UnsafeMutableRawPointer,
                                        _ time: UnsafeMutableRawPointer) throws -> UnsafeMutableRawPointer {
    let entity = vsbBorrow(raw, RealityKit.Entity.self).value
    let sound = vsbBorrow(resource, RealityKit.AudioResource.self).value
    return vsbRetain(try entity.playAudio(sound, at: vsbBorrow(time, AVAudioTime.self).value))
}
