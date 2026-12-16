using System.Numerics;
using SwiftBindings.Simd;
using SwiftBindings.VisionDemo;
using SwiftBindings.SwiftUI;

using (var focusItem = FocusObject.Create(42))
using (var focusModel = FocusModel.Create(focusItem))
using (var roundTrip = Functions.EchoFocus(focusModel))
using (var resultItem = roundTrip?.Item)
using (var emptyModel = FocusModel.Create(null))
{
    if (resultItem?.Value != 42 || emptyModel.Item != null || Functions.EchoFocus(null) != null)
        throw new Exception("App-defined focus types lost their Swift identity");
}
Console.WriteLine("Swift app-defined focus types PASS");

if (!Functions.OrderedIndices([0, 4, ushort.MaxValue]).SequenceEqual(new ushort[] { ushort.MaxValue, 4, 0 }) ||
    Functions.OrderedIndices([]).Length != 0)
    throw new Exception("UInt16 array lost a lane");
Vector3[] original = [Vector3.UnitY, new(2, -7, 21), new(-4, 3, 0.25f)];
var positions = original.ToArray();
ushort[] indices = [2, 0, 1];
var chosen = Functions.SelectedPointsAsync(positions, indices);
Array.Clear(positions);
Array.Clear(indices);
GC.Collect();
if (!(await chosen).SequenceEqual(new Vector3[] { original[2], original[0], original[1] }) ||
    (await Functions.SelectedPointsAsync([], [])).Length != 0)
    throw new Exception("Swift task did not preserve its SIMD and index arguments");
double[] scalarSamples = [-0.125, double.MaxValue, 98.25];
var delayed = Functions.DelayedSamplesAsync(scalarSamples);
Array.Clear(scalarSamples);
if (!(await delayed).SequenceEqual(new[] {-0.125, double.MaxValue, 98.25}) ||
    (await Functions.DelayedSamplesAsync([])).Length != 0)
    throw new Exception("Async scalar copy failed");
Console.WriteLine("Swift asynchronous array snapshots PASS");

var labels = new Dictionary<string, string> { [""] = "empty", ["key\0suffix"] = "héllo\0\U0001FA90", ["茶"] = "" };
var restoredLabels = Functions.Translations(labels);
if (restoredLabels.Count != labels.Count || labels.Any(pair => restoredLabels[pair.Key] != pair.Value))
    throw new Exception("String map lost UTF-8 data or embedded nulls");
if (Functions.Translations(new Dictionary<string, string>()).Count != 0)
    throw new Exception("Empty dictionary changed");
try
{
    Functions.Translations(new Dictionary<string, string> { ["\u00e9"] = "a", ["e\u0301"] = "b" });
    throw new Exception("Swift-equivalent keys accepted");
}
catch (ArgumentException e) when (e.ParamName == "values") { }
try
{
    Functions.Translations(new Dictionary<string, string> { ["\uD800"] = "invalid" });
    throw new Exception("Invalid UTF-16 key accepted");
}
catch (System.Text.EncoderFallbackException) { }
try
{
    Functions.Translations(new Dictionary<string, string> { ["valid"] = "ok", ["invalid"] = null! });
    throw new Exception("Null string accepted");
}
catch (ArgumentNullException) { }

Task<IReadOnlyDictionary<string, DelayedMeter>?> pendingMap;
using (var source = DelayedMeter.CreateValue(314))
{
    var values = new Dictionary<string, DelayedMeter> { ["left"] = source, ["right"] = source };
    pendingMap = Functions.DelayedMapAsync(values);
    values.Clear();
    source.Dispose();
    try
    {
        await Functions.DelayedMapAsync(new Dictionary<string, DelayedMeter> { ["disposed"] = source });
        throw new Exception("Released dictionary input accepted");
    }
    catch (ObjectDisposedException) { }
}
GC.Collect();
var returnedMap = await pendingMap ?? throw new Exception("Missing async result");
using (var left = returnedMap["left"])
using (var right = returnedMap["right"])
{
    if (left.Value != 314) throw new Exception("Lost dictionary input");
    left.Dispose();
    if (right.Value != 314) throw new Exception("Aliased dictionary wrappers share a release");
}
if (await Functions.DelayedMapAsync(null) != null ||
    (await Functions.DelayedMapAsync(new Dictionary<string, DelayedMeter>()))?.Count != 0)
    throw new Exception("Empty and absent maps confused");
Console.WriteLine("Swift dictionary key equality and ownership PASS");

using (var sourcePairs = TupleValues.Create())
{
    if (sourcePairs.Limits != null) throw new Exception("Expected absent tuple");
    sourcePairs.Limits = (0, 0);
    if (sourcePairs.Limits != (0, 0)) throw new Exception("Zero tuple treated as missing");
    sourcePairs.Limits = null;
    if (sourcePairs.Limits != null) throw new Exception("Failed to clear tuple");

    var first = sourcePairs.Next();
    using var left = first.Left;
    if (left?.Value != 1 || first.Right != null) throw new Exception("Optional element order changed");
    var second = sourcePairs.Next();
    using var a = second.Left;
    using var b = second.Right;
    if (sourcePairs.Count != 2 || a?.Value != 2 || b?.Value != 2)
        throw new Exception("Tuple source evaluated more than once");
    sourcePairs.Dispose();
    a.Value = 8;
    a.Dispose();
    if (b.Value != 8) throw new Exception("Aliased objects did not retain independent owners");
}
Console.WriteLine("Swift tuple evaluation and ownership PASS");

var identifier = Guid.Parse("AABBCCDD-1032-5476-98BA-DCFE01234567");
var sentinel = Guid.Parse("12345678-ABCD-1122-3344-5566778899AA");
if (!Functions.OrderedIDs([identifier, Guid.Empty]).SequenceEqual([Guid.Empty, identifier, sentinel]) ||
    !Functions.OrderedIDs([]).SequenceEqual([sentinel]) || Functions.FirstID([]) != null ||
    Functions.FirstID([identifier]) != identifier.ToString("D").ToUpperInvariant())
    throw new Exception("UUID array byte order or count changed");
var points = new Vector3[] { new(1, 2, 3), new(-4.5f, 5, 7) };
if (!Functions.RotatedPoints(points).SequenceEqual([new Vector3(2, -3, 1), new Vector3(5, -7, -4.5f)]) ||
    Functions.RotatedPoints([]).Length != 0)
    throw new Exception("SIMD3 padding or component order changed");
var translation = Matrix4x4.CreateTranslation(17, 13, -2);
if (Functions.TransformedPoint(null, null) != null ||
    Functions.TransformedPoint(null, translation) != null ||
    Functions.TransformedPoint(Vector3.Zero, null) != Vector3.Zero ||
    Functions.TransformedPoint(points[1], null) != points[1] ||
    Functions.TransformedPoint(points[1], new Matrix4x4()) != Vector3.Zero ||
    Functions.TransformedPoint(points[1], translation) != Vector3.Transform(points[1], translation))
    throw new Exception("Lost a nullable SIMD or matrix argument");
Console.WriteLine("Swift nullable SIMD input and output PASS");
if (!Functions.TransformRows([translation, Matrix4x4.Identity]).SequenceEqual([new Vector4(17, 13, -2, 1), Vector4.UnitW]))
    throw new Exception("Matrix translation did not reach column 3");
var matrix = new Float3x3(new(1, 2, 3), new(4, 5, 6), new(7, 8, 9));
if (Functions.SwapColumns(matrix) != new Float3x3(matrix.C2, matrix.C0, matrix.C1))
    throw new Exception("Matrix columns failed to rotate");
try
{
    Functions.RotatedPoints(null!);
    throw new Exception("Null SIMD array accepted");
}
catch (ArgumentNullException) { }
Console.WriteLine("Swift UUID arrays, SIMD lanes and matrix columns PASS");

if (Functions.Add(12, 3) != 15 || Functions.Zoom(1.5) != 3 || Functions.Ratio(10, 2) != 5)
    throw new Exception("Swift ABI scalar calls failed");
try
{
    Functions.Ratio(4, 0);
    throw new Exception("Expected Swift error");
}
catch (InvalidOperationException) { }

if (Functions.OptionalDouble(null) != null || Functions.OptionalDouble(0) != 0 ||
    Functions.OptionalDouble(0.125) != 0.125 || Functions.OptionalBool(false) != false ||
    Functions.OptionalBool(true) != true || Functions.OptionalBool(null) != null ||
    Functions.OptionalInteger(-1) != -1 || Functions.OptionalInteger(null) != null)
    throw new Exception("Optional scalar values failed");

const string name = "风\0🌈";
if (Functions.Greet(name) != "Hello " + name || Functions.Greet("") != "Hello ")
    throw new Exception("UTF-8 round trip failed");

if (Functions.Meters(null) != null || Functions.Meters([])?.Length != 0)
    throw new Exception("Swift array optionality failed");
Meter[] retained;
using (var source = Meter.CreateStart(123))
{
    retained = Functions.Meters([source, source])!;
    try
    {
        Functions.Meters([source, null!]);
        throw new Exception("Accepted a null array element");
    }
    catch (ArgumentNullException) { }
}
using (retained[0]) retained[0].Value = 234;
using (retained[1])
    if (retained[1].Value != 234) throw new Exception("Swift reference identity or lifetime failed");

Task<MeterSample[]?> samples;
using (var cm = MeterSampleUnit.Centimeters)
using (var length = MeterSample.CreateCountUnit(125, cm))
{
    samples = Meter.ReadingsAsync([length]);
    using var meters = MeterSampleUnit.Meters;
    length.Unit = meters;
    if (length.Meters != 125) throw new Exception("Nested enum write failed");
}
GC.Collect();
using (var reading = (await samples)!.Single())
{
    if (reading.Meters != 1.25 || await Meter.ReadingsAsync(null) != null ||
        (await Meter.ReadingsAsync([]))?.Length != 0)
        throw new Exception("Nested Swift arrays or value ownership failed");
}

using var meter = Meter.CreateStart(2);
if (meter.Advance(3) != 5 || Meter.Twice(6) != 12)
    throw new Exception("Swift class methods failed");
meter.Value = 9;
using var copy = meter.Copy(true);
if (meter.Value != 9 || copy == null || !meter.Matches(copy) || meter.Copy(false) != null)
    throw new Exception("Swift object conversion failed");
if (meter.Label != null || meter.Next != null) throw new Exception("Expected nil");
meter.Label = "";
meter.Next = copy;
using var next = meter.Next;
if (meter.Label != "" || next?.Value != 9) throw new Exception("Optional value failed");
meter.Label = name;
if (meter.Label != name) throw new Exception("Optional UTF-8 failed");
meter.Label = null;
meter.Next = null;
if (meter.Label != null || meter.Next != null) throw new Exception("Clearing optional values failed");
meter.Dispose();
try
{
    _ = meter.Value;
    throw new Exception("Expected disposed handle");
}
catch (ObjectDisposedException) { }

using var angle = Angle.CreateDegrees(90);
if (Math.Abs(angle.Radians - Math.PI / 2) > 1e-10)
    throw new Exception("Platform and app bindings must coexist");
await Task.Run(() =>
{
    try
    {
        using var entity = SwiftBindings.RealityKit.Entity.Create();
        throw new Exception("Expected a main actor guard");
    }
    catch (InvalidOperationException error) when (error.Message.Contains("@MainActor")) { }
});

Task<int> sum;
using (var first = DelayedMeter.CreateValue(12))
using (var other = DelayedMeter.CreateValue(30))
    sum = first.SumAsync(other);
GC.Collect();
if (await sum != 42) throw new Exception("Swift receiver or argument was released early");

Task<DelayedMeter[]?> returnedList;
Task<DelayedMeter?> returnedMeter;
using (var input = DelayedMeter.CreateValue(314))
{
    returnedList = Functions.DelayedListAsync([input], false);
    returnedMeter = Functions.DelayedObjectAsync(input);
}
GC.Collect();
using var firstResult = (await returnedList)!.Single();
using var secondResult = await returnedMeter;
if (firstResult.Value != 314 || secondResult?.Value != 314 ||
    await Functions.DelayedListAsync([], false) != null || await Functions.DelayedObjectAsync(null) != null)
    throw new Exception("Swift async object or array lifetime failed");
try
{
    await Functions.DelayedListAsync([], true);
    throw new Exception("Expected async array error");
}
catch (InvalidOperationException) { }

await Functions.WaitForTurnAsync();
var pending = Enumerable.Range(0, 64).Select(i => Functions.EchoAsync(name + i, false)).ToArray();
GC.Collect();
if (await Functions.LaterAsync(35) != 42 || !(await Task.WhenAll(pending)).SequenceEqual(
        Enumerable.Range(0, 64).Select(i => name + i)))
    throw new Exception("Swift task completion failed");
try
{
    await Functions.EchoAsync(name, true);
    throw new Exception("Expected Swift async error");
}
catch (InvalidOperationException error) when (error.Message.Contains("failed")) { }

Console.WriteLine("Swift bindings PASS");
