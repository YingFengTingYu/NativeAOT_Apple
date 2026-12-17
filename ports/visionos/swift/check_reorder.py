"""Exercise the installed C# callbacks with native SwiftUI destinations, without simulating gestures."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from build_platform import BRIDGE, OUTPUT
from generate import compile_swift
from spatial_storage import bridge_target
from symbols import MINIMUM, Target


PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>$(NativeAOTVisionOSTargetFramework)</TargetFramework>
    <OutputType>Exe</OutputType>
    <TreatWarningsAsErrors>true</TreatWarningsAsErrors>
    <Nullable>enable</Nullable>
  </PropertyGroup>
  <ItemGroup><NativeReference Include="libDriver.a" /></ItemGroup>
</Project>"""

# SwiftUI constructs ReorderDifference internally. Its Destination does have public initializers.
# Exercise the same bridge using actual destinations. The test only observes weak references,
# so the driver cannot keep a callback alive after a view has been disposed.
SWIFT = r"""
private nonisolated(unsafe) weak var lastTrigger: VSBTrigger?

@available(visionOS @minimum@, *)
@MainActor @_cdecl("test_vision_reorder")
public func testVisionReorder(_ operation: Int32) -> Int32 {
    guard let trigger = lastTrigger else { return 0 }
    typealias Single = SwiftUI.ReorderDifference<String, SwiftUI.ReorderableSingleCollectionIdentifier>.Destination
    typealias Group = SwiftUI.ReorderDifference<String, String>.Destination
    let ids = ["駅\0🚆", "", "駅\0🚆"]
    switch operation {
    case 1:
        guard trigger.dragIDs() == ids, trigger.dragIDs().isEmpty else { return -1 }
    case 2:
        trigger.sendMove(ids, to: Single(position: .before("")), collection: nil)
        trigger.sendMove(ids, to: Single(position: .end), collection: nil)
    case 3:
        trigger.sendMove(ids, to: Group(position: .before("B\0X"), collectionID: ""), collection: "")
        trigger.sendMove(ids, to: Group(position: .end, collectionID: "🗂"), collection: "🗂")
    case 4:
        _ = trigger.selectionMenu(Set(ids))
    case 5:
        trigger.selectionPrimary(Set(ids))
    default: return -1
    }
    return 1
}
"""

CS = r"""
using SwiftBindings.SwiftUI;
using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;

[DllImport("__Internal", EntryPoint = "test_vision_reorder")]
static extern int Invoke(int command);
static void Run(int command) {
    GC.Collect();
    if (Invoke(command) != 1) throw new Exception("Missing callback " + command);
}
if (!OperatingSystem.IsOSPlatformVersionAtLeast("visionos", @minimum@))
    throw new PlatformNotSupportedException();
string[] ids = ["駅\0🚆", "", "駅\0🚆"];
int reads = 0, menus = 0, actions = 0;
using var title = Text.CreateVerbatim("Station");
using var view = title.AsAnyView();
using (var selected = view.DragContainerSelection(() => ++reads == 1 ? ids : [], null)) Run(1);
if (reads != 2) throw new Exception("Selection was cached or evaluated eagerly");
var moves = new List<TextReorderChange>();
using (var single = view.ReorderTextContainer(true, moves.Add)) Run(2);
using (var group = view.ReorderTextCollectionsByText(true, moves.Add)) Run(3);
if (moves.Count != 4 || moves.Any(c => !ids.SequenceEqual(c.Sources)) ||
    !moves.Select(c => c.BeforeId).SequenceEqual(["", null, "B\0X", null]) ||
    !moves.Select(c => c.CollectionId).SequenceEqual([null, null, "", "🗂"]))
    throw new Exception("Move changed or empty identifier lost");
View Menu(string[] keys) {
    if (keys.Length == 2 && new HashSet<string>(keys).SetEquals(ids)) menus++;
    return Text.CreateVerbatim("Menu");
}
using (var menu = view.ContextMenuForSelection(Menu, null)) Run(4);
using (var menu = view.ContextMenuForSelection(Menu, keys => {
    if (keys.Length == 2 && new HashSet<string>(keys).SetEquals(ids)) actions++;
})) Run(5);
if (Invoke(0) != 0) throw new Exception("Disposed selection still owns its callback");
if (menus != 1 || actions != 1) throw new Exception("Selection set changed");
Console.WriteLine("SwiftUI native destination and callback round trips PASS");
"""


def check(device, bridge):
    rid = 'visionossimulator-arm64'
    symbols = json.loads((bridge / 'swift-bound.json').read_text())['symbols']
    minimum, = {row['requires'] for row in symbols if row['name'].startswith('View.reorderContainer(')}
    with tempfile.TemporaryDirectory(prefix='Reorder callback ') as tmp:
        project = Path(tmp)
        # Link an instrumented copy of the bridge only into this disposable app.
        source = (bridge / 'Bindings.swift').read_text()
        create = 'vsbRetain(VSBTrigger(context, invoke))'
        if source.count(create) != 1:
            raise ValueError('Expected a single VSBTrigger creation function')
        source = source.replace(create, 'let value = VSBTrigger(context, invoke); lastTrigger = value; return vsbRetain(value)')
        path = project / 'Driver.swift'
        path.write_text(source + SWIFT.replace('@minimum@', minimum))
        target = bridge_target(Target(rid, MINIMUM), project, symbols)
        obj = compile_swift(target, BRIDGE, [path], project)
        subprocess.run(['xcrun', 'libtool', '-static', '-o', project / 'libDriver.a', obj], check=True)
        (project / 'Program.cs').write_text(CS.replace('@minimum@', minimum.replace('.', ', ')))
        (project / 'Reorder.csproj').write_text(PROJECT)
        subprocess.run(['dotnet', 'publish', '-r', rid, '-c', 'Release', '-o', 'out', '--disable-build-servers',
                        '-p:NuGetAudit=false'], cwd=project, check=True)
        executable = project / 'out/Reorder.app/Reorder'
        result = subprocess.run(['xcrun', 'simctl', 'spawn', device, executable], text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        if result.returncode or 'SwiftUI native destination and callback round trips PASS' not in result.stdout:
            raise RuntimeError(result.stdout)
        print(result.stdout)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', required=True, help='Booted visionOS simulator identifier')
    parser.add_argument('--bridge', type=Path, default=OUTPUT / 'visionossimulator-arm64')
    args = parser.parse_args()
    check(args.device, args.bridge)
