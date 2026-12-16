using System.Numerics;
using System.Runtime.InteropServices;

namespace SwiftBindings.Simd;

// Only scalar lanes cross the ABI. Storage for e.g. Swift's aligned SIMD3 never
// aliases one of these structures. C0 ... C3 follow Apple's column convention.
[StructLayout(LayoutKind.Sequential)]
public readonly record struct Double3(double X, double Y, double Z);

[StructLayout(LayoutKind.Sequential)]
public readonly record struct Double4(double X, double Y, double Z, double W);

[StructLayout(LayoutKind.Sequential)]
public readonly record struct QuaternionD(double X, double Y, double Z, double W);

[StructLayout(LayoutKind.Sequential)]
public readonly record struct Double3x3(Double3 C0, Double3 C1, Double3 C2);

[StructLayout(LayoutKind.Sequential)]
public readonly record struct Double4x3(Double3 C0, Double3 C1, Double3 C2, Double3 C3);

[StructLayout(LayoutKind.Sequential)]
public readonly record struct Double4x4(Double4 C0, Double4 C1, Double4 C2, Double4 C3);

[StructLayout(LayoutKind.Sequential)]
public readonly record struct Float3x3(Vector3 C0, Vector3 C1, Vector3 C2);

[StructLayout(LayoutKind.Sequential)]
public readonly record struct Float4x3(Vector3 C0, Vector3 C1, Vector3 C2, Vector3 C3);
