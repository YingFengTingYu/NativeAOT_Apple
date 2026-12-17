"""Build both Swift view-body adapters and check ownership on a booted visionOS simulator."""
import argparse
from pathlib import Path
import subprocess
import tempfile

from generate import SWIFT_OPTIMIZATIONS
from symbols import MINIMUM, TARGETS, Target

HERE = Path(__file__).resolve().parent
PROBE = r"""
private nonisolated(unsafe) var releases = 0

private struct Composite: SwiftUI.View {
    var body: some SwiftUI.View { Text("composite") }
}

@main private struct ViewBodyProbe {
    @MainActor static func main() {
        let text = vsbRetain(Text("primitive"))
        let loading = vsbRetain(AnyView(Text("loading")))
        let composite = vsbRetain(Composite())
        precondition(vsbviewbody(text) == nil && vsbviewbody(loading) == nil)
        let child = vsbviewbody(composite)!
        vsbrelease(composite)
        precondition(vsbviewbody(child) == nil)
        vsbrelease(child)
        vsbrelease(text)
        let attachment = vsbattachmentnew(nil, 0, loading)
        let items = vsbnewarray()
        vsbappendarray(items, attachment)
        vsbrelease(attachment)
        let animation = vsbRetain(SwiftUI.Animation.default)
        for i in 0..<4 {
            let actions = vsbrealityactions(i) { context, operation, _, _ in
                precondition(context == releases && operation == 2)
                releases += 1
            }
            var view: UnsafeMutableRawPointer
            switch i {
            case 0: view = vsbrealityview(actions)
            case 1: view = vsbrealityplaceholder(actions, loading)
            case 2: view = vsbrealityattachments(actions, items)!
            default: view = vsbrealityboth(actions, items, loading)!
            }
            vsbrelease(actions)
            let animated = vsbtransactionanimation(view, animation)
            vsbrelease(view)
            precondition(releases == i)
            vsbrelease(vsbviewbody(animated)!)
            let body = vsbrealitybody(animated)!
            precondition((vsbRealityNode(body).source is any VSBRealityContent) == (i < 2))
            vsbrelease(animated)
            precondition(releases == i)
            let exported = vsbrealityexport(body).assumingMemoryBound(to: AnyView.self)
            exported.deinitialize(count: 1)
            exported.deallocate()
            vsbrelease(vsbviewbody(body)!)
            let snapshot = vsbcontentbody(body)!
            vsbrelease(body)
            precondition(releases == i && vsbviewbody(snapshot) == nil)
            vsbrelease(snapshot)
            precondition(releases == i + 1)
        }
        vsbrelease(animation)
        vsbrelease(items)
        vsbrelease(loading)
        print("View.body PASS: composite, primitive, four RealityViews, export, animation, releases", releases)
    }
}
"""


def verify(device, optimized=False):
    flags = SWIFT_OPTIMIZATIONS if optimized else ('-Onone',)
    with tempfile.TemporaryDirectory(prefix='View body ') as tmp:
        source = Path(tmp) / 'Probe.swift'
        adapters = HERE / 'adapters'
        # The wrappers after this boundary require newer SDK availability
        # guards. Exercise the actual constructors at the deployment floor.
        attachments = (adapters / 'Attachments.swift').read_text().split('// wrapper:', 1)[0]
        source.write_text('\n'.join(['import RealityKit', (HERE / 'runtime.swift').read_text(),
                                    *((adapters / (name + '.swift')).read_text()
                                      for name in ('ViewBody', 'RealityBody', 'RealityKit')),
                                    attachments, PROBE]))
        for rid in TARGETS:
            target = Target(rid, MINIMUM)
            binary = Path(tmp) / rid
            subprocess.run(['xcrun', '--sdk', target.sdk, 'swiftc', '-parse-as-library',
                            *target.flags, *flags, source, '-o', binary], check=True)
            print(rid, 'view bodies compiled', *flags, flush=True)
            if device and 'simulator' in target.triple:
                subprocess.run(['codesign', '--sign', '-', binary], check=True)
                subprocess.run(['xcrun', 'simctl', 'spawn', device, binary], check=True, timeout=30)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', help='Run on this booted visionOS simulator')
    parser.add_argument('--optimized', action='store_true', help='Match the workload Swift optimization and ARC settings')
    args = parser.parse_args()
    verify(args.device, args.optimized)
