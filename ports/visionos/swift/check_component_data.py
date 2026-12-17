"""Compile the real authoring wrapper and round-trip a custom component through a .reality file."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from generate import SWIFT_OPTIMIZATIONS
from reality_representation import NAME
from symbols import MINIMUM, TARGETS, Target

HERE = Path(__file__).resolve().parent
PROBE = r"""
struct Cargo: Component, Codable, Equatable {
    var label: String
    var sizes: [Int]
    var details: Details
    var note: String?
    struct Details: Codable, Equatable {
        var active: Bool
        var ratio: Float
    }
}

@main struct Check {
    @MainActor static func main() async throws {
        Cargo.registerComponent()
        let name = String(reflecting: Cargo.self)
        let entity = Entity()
        let set = vsbRetain(entity.components)
        defer { vsbrelease(set) }
        func store(_ key: String, _ json: String) -> Bool {
            let error = Array(key.utf8).withUnsafeBytes { k in
                Array(json.utf8).withUnsafeBytes { data in
                    vsbsetrepresentation(set, k.baseAddress!, k.count, data.baseAddress!, data.count)
                }
            }
            if let error { vsbfree(error); return false }
            return true
        }
        let json = #"{"label":"火星🚀","sizes":[2,-5,4],"details":{"active":true,"ratio":0.3125},"note":null}"#
        let expected = try JSONDecoder().decode(Cargo.self, from: Data(json.utf8))
        precondition(!store(name, "["))
        precondition(!store("RealityKit.RejectedComponent", json))
        precondition(store(name, json))
        precondition(entity.components[Cargo.self] == nil)
        let file = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".reality")
        defer { try? FileManager.default.removeItem(at: file) }
        try await entity.write(to: file)
        let result = try await Entity(contentsOf: file)
        precondition(result.components[Cargo.self] == expected)
        print("RealityKit named component file round-trip and rejection PASS")
    }
}
"""


def verify(device):
    with tempfile.TemporaryDirectory(prefix='Component data ') as temp:
        source = Path(temp) / 'Check.swift'
        source.write_text('\n'.join(['import RealityKit', (HERE / 'runtime.swift').read_text(),
                                    (HERE / 'adapters' / 'ComponentData.swift').read_text(), PROBE]))
        for rid in TARGETS:
            spec = json.loads((HERE / 'platform.json').read_text())['RealityKit']
            target = Target(rid, MINIMUM)
            rows = target.inspect(spec.get('module', 'RealityKit'))
            for module in spec.get('index', []):
                rows.extend(target.inspect(module, extensions=True))
            row, = [r for r in rows if r['name'] == NAME and r['status'] in ('available', 'introduced-later')]
            target = Target(rid, row['introduced'] if row['status'] == 'introduced-later' else MINIMUM)
            binary = Path(temp) / rid
            subprocess.run(['xcrun', '--sdk', target.sdk, 'swiftc', '-parse-as-library', *target.flags,
                            *SWIFT_OPTIMIZATIONS, source, '-o', binary], check=True)
            print(rid, 'component representation compiled', flush=True)
            if device and 'simulator' in target.triple:
                subprocess.run(['codesign', '--sign', '-', binary], check=True)
                subprocess.run(['xcrun', 'simctl', 'spawn', device, binary], check=True, timeout=30)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', help='Run on this booted visionOS simulator')
    verify(parser.parse_args().device)
