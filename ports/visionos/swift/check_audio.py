"""Verify the native real-time PCM reader with deterministic, inaudible test buffers."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

from generate import SWIFT_OPTIMIZATIONS
from symbols import MINIMUM, TARGETS, Target

HERE = Path(__file__).resolve().parent
PROBE = r"""
@main struct Check {
    static func verify(_ planar: Bool) {
        let source = VSBPCMStream(2, 3)
        var silent: ObjCBool = false
        let output = UnsafeMutablePointer<Float>.allocate(capacity: 8)
        defer { output.deallocate() }
        let list = AudioBufferList.allocate(maximumBuffers: 2)
        defer { free(list.unsafeMutablePointer) }
        func play(_ frames: Int) -> [Float] {
            output.update(repeating: -1, count: 8)
            list.unsafeMutablePointer.pointee.mNumberBuffers = planar ? 2 : 1
            for i in 0..<list.count {
                let width = planar ? 1 : 2
                list[i] = AudioBuffer(mNumberChannels: UInt32(width), mDataByteSize: UInt32(frames * width * 4),
                                      mData: UnsafeMutableRawPointer(output.advanced(by: i * frames)))
            }
            var stamp = AudioTimeStamp()
            let callback = source.handler()
            let status = callback(&silent, &stamp, UInt32(frames), list.unsafeMutablePointer)
            precondition(status == noErr)
            return Array(UnsafeBufferPointer(start: output, count: frames * 2))
        }
        precondition(play(2) == [0,0,0,0] && silent.boolValue)
        precondition(source.write([1,2,3,4,5,6,7,8], 4) == 3)
        precondition(source.write([0,0], 1) == 0)
        precondition(play(2) == (planar ? [1,3,2,4] : [1,2,3,4]) && !silent.boolValue)
        precondition(source.write([7,8,9,10], 2) == 2)
        precondition(play(4) == (planar ? [5,7,9,0,6,8,10,0] : [5,6,7,8,9,10,0,0]))
        precondition(source.consumed.load(ordering: .relaxed) == 5)
        precondition(play(1) == [0,0] && silent.boolValue)
    }
    static func main() {
        verify(false)
        verify(true)
        weak var weakStream: VSBPCMStream?
        var render: RealityKit.Audio.GeneratorRenderHandler?
        do {
            let stream = VSBPCMStream(1, 2)
            weakStream = stream
            render = stream.handler()
        }
        withExtendedLifetime(render) { precondition(weakStream != nil) }
        render = nil
        precondition(weakStream == nil)
        print("PCM consumer PASS interleaved, planar, saturation, wrap, silence and release")
    }
}
"""


def verify(device):
    with tempfile.TemporaryDirectory(prefix='Vision audio ') as temp:
        source = Path(temp) / 'Check.swift'
        template = (HERE / 'adapters' / 'AudioSources.swift').read_text()
        # The full build checks deployment guards. Exercise every path against
        # the installed SDK using its own version as the test deployment floor.
        swift = re.sub(r'@available\(visionOS @vsb\w+@, \*\)', '', template)
        source.write_text('\n'.join(['import RealityKit', (HERE / 'runtime.swift').read_text(), swift, PROBE]))
        for rid in TARGETS:
            target = Target(rid, Target(rid, MINIMUM).sdk_version)
            binary = Path(temp) / rid
            subprocess.run(['xcrun', '--sdk', target.sdk, 'swiftc', '-parse-as-library', *target.flags,
                            *SWIFT_OPTIMIZATIONS, source, '-o', binary], check=True)
            print(rid, 'audio compiled', flush=True)
            if device and 'simulator' in target.triple:
                subprocess.run(['codesign', '--sign', '-', binary], check=True)
                subprocess.run(['xcrun', 'simctl', 'spawn', device, binary], check=True, timeout=30)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', help='Run on this booted visionOS simulator')
    verify(parser.parse_args().device)
