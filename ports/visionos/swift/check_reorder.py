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
private nonisolated(unsafe) var currentTarget: SwiftUI.Binding<Bool>?
private nonisolated(unsafe) var currentProvider: NSItemProvider?
private nonisolated(unsafe) weak var lastTrigger: VSBTrigger?

@available(visionOS @minimum@, *)
@MainActor @_cdecl("test_vision_reorder")
public func testVisionReorder(_ operation: Int32) -> Int32 {
    if operation == 10 {
        guard let target = currentTarget else { return -1 }
        target.wrappedValue = true
        currentTarget = nil
        return target.wrappedValue ? -1 : 1
    }
    guard let trigger = lastTrigger else { return 0 }
    typealias Single = SwiftUI.ReorderDifference<String, SwiftUI.ReorderableSingleCollectionIdentifier>.Destination
    typealias Group = SwiftUI.ReorderDifference<String, String>.Destination
    let ids = ["駅\0🚆", "", "駅\0🚆"]
    switch operation {
    case 1:
        guard trigger.dragIDs() == ids, trigger.dragIDs().isEmpty else { return -1 }
    case 2:
        trigger.sendMove(ids, to: Single(position: .before("")), grouped: false)
        trigger.sendMove(ids, to: Single(position: .end), grouped: false)
    case 3:
        trigger.sendMove(ids, to: Group(position: .before("B\0X"), collectionID: ""), grouped: true)
        trigger.sendMove(ids, to: Group(position: .end, collectionID: "🗂"), grouped: true)
    case 4:
        _ = trigger.selectionMenu(Set(ids))
    case 5:
        trigger.selectionPrimary(Set(ids))
    case 6:
        guard trigger.provideItem() == nil else { return -1 }
    case 7:
        guard let provider = trigger.provideItem(), provider.suggestedName == "station 🚄.txt" else { return -1 }
        guard provider.hasItemConformingToTypeIdentifier(UTType.plainText.identifier) else { return -1 }
        currentProvider = provider
    case 8:
        guard let provider = currentProvider, trigger.receiveItems([provider, provider]) else { return -1 }
    case 9:
        guard let provider = currentProvider,
              trigger.receiveItems([provider], at: CGPoint(x: -1.5, y: 5.25)),
              !trigger.receiveItems([], at: .zero) else { return -1 }
        currentProvider = nil
        guard let target = currentTarget, !target.wrappedValue else { return -1 }
        target.wrappedValue = true
        guard target.wrappedValue else { return -1 }
        target.wrappedValue = false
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
if (Invoke(0) != 0) throw new Exception ("Disposed selection still owns its callback");
if (menus != 1 || actions != 1) throw new Exception("Selection set changed");
string path = System.IO.Path.Combine(System.IO.Path.GetTempPath(), Guid.NewGuid().ToString("N") + ".txt");
System.IO.File.WriteAllText(path, "Station 七");
try
{
    using var file = new Foundation.NSUrl(path, false);
    using var provider = new Foundation.NSItemProvider(file) { SuggestedName = "station 🚄.txt" };
    using var type = SwiftBindings.UniformTypeIdentifiers.UTType.PlainText;
    using (var absent = view.ItemProvider(() => null)) Run(6);
    using (var drag = view.OnDrag(() => provider)) Run(7);
    using (var drop = view.OnDrop([type], null, items => items.Length == 2 &&
           ReferenceEquals(items[0], provider) && ReferenceEquals(items[1], provider))) Run(8);
    var states = new List<bool>();
    using var target = new BoolBinding(false, states.Add);
    int calls = 0;
    using (var located = view.OnDrop([type], target, (items, point) => {
        calls++;
        return items.Length == 1 && ReferenceEquals(items[0], provider) && point.X == -1.5 && point.Y == 5.25;
    })) Run(9);
    target.Dispose();
    Run(10);
    if (!states.SequenceEqual([true, false])) throw new Exception("Incorrect drop highlight writeback");
    if (calls != 2 || provider.SuggestedName != "station 🚄.txt")
        throw new Exception("Provider peer was lost or consumed");
    Console.WriteLine("SwiftUI provider identity, arrays and drop location PASS");
}
finally { System.IO.File.Delete(path); }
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
        observe = 'let target = observed.map(vsbDropTarget)'
        if source.count(observe) != 2:
            raise ValueError('Expected two drop target bindings')
        source = source.replace(observe, observe + '; currentTarget = target')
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
