"""Compare public Spatial constructors with the corresponding Clang storage operations."""
import argparse
from pathlib import Path
import subprocess
import tempfile

from symbols import TARGETS, Target, sdk_version


def reference(suffix, number):
    """Build the same checks for both of Spatial's scalar widths."""
    precision = number.lower()
    header = f"""
static inline SPAffineTransform3D{suffix} zeroAffine{suffix}(void) {{
    return (SPAffineTransform3D{suffix}){{0}};
}}
static inline SPProjectiveTransform3D{suffix} zeroProjective{suffix}(void) {{
    return (SPProjectiveTransform3D{suffix}){{0}};
}}
static inline SPRotation3D{suffix} zeroRotation{suffix}(void) {{
    return (SPRotation3D{suffix}){{0}};
}}
static inline SPAngle{suffix} makeAngle{suffix}({precision} value) {{
    return SPAngle{suffix}MakeWithRadians(value);
}}
static inline SPRect3D{suffix} makeRect{suffix}(SPPoint3D{suffix} point, SPSize3D{suffix} size) {{
    return SPRect3D{suffix}MakeAtOrigin(point, size);
}}
static inline SPPose3D{suffix} storedPose{suffix}(SPPoint3D{suffix} p, SPRotation3D{suffix} r) {{
    return (SPPose3D{suffix}){{.position = p, .rotation = r}};
}}
static inline SPScaledPose3D{suffix} storedScaledPose{suffix}(SPPoint3D{suffix} p, SPRotation3D{suffix} r, {precision} s) {{
    return (SPScaledPose3D{suffix}){{.position = p, .rotation = r, .scale = s}};
}}
static inline SPRay3D{suffix} storedRay{suffix}(SPPoint3D{suffix} p, SPVector3D{suffix} v) {{
    return (SPRay3D{suffix}){{.origin = p, .direction = v}};
}}
"""
    swift = f"""
do {{
    let point = Point3D{suffix}(x: 5, y: -7, z: -1)
    let vector = Vector3D{suffix}(x: 2, y: 3, z: -5)
    let size = Size3D{suffix}(width: -1, height: 5, depth: 3)
    let rotation = Rotation3D{suffix}()
    let a = zeroAffine{suffix}().matrix
    let b = zeroProjective{suffix}().matrix
    precondition(a.columns.0 == .zero && a.columns.1 == .zero && a.columns.2 == .zero && a.columns.3 == .zero)
    precondition(b.columns.0 == .zero && b.columns.1 == .zero && b.columns.2 == .zero && b.columns.3 == .zero)
    let affine = AffineTransform3D{suffix}().matrix
    let projective = ProjectiveTransform3D{suffix}().matrix
    precondition(affine.columns.0 == SIMD3(1, 0, 0) && affine.columns.1 == SIMD3(0, 1, 0))
    precondition(affine.columns.2 == SIMD3(0, 0, 1) && affine.columns.3 == .zero)
    precondition(projective.columns.0 == SIMD4(1, 0, 0, 0) && projective.columns.1 == SIMD4(0, 1, 0, 0))
    precondition(projective.columns.2 == SIMD4(0, 0, 1, 0) && projective.columns.3 == SIMD4(0, 0, 0, 1))
    precondition(zeroRotation{suffix}().quaternion.vector == .zero)
    precondition(rotation.quaternion.vector == SIMD4(0, 0, 0, 1))

    for radians: {number} in [-0.0, 0.25, -0.5] {{
        let angle = Angle2D{suffix}(radians: radians)
        precondition(makeAngle{suffix}(radians).radians.bitPattern == radians.bitPattern)
        precondition(angle.radians.bitPattern == radians.bitPattern)
    }}
    let rect = makeRect{suffix}(point, size)
    let nativeRect = Rect3D{suffix}(origin: point, size: size)
    precondition(rect.origin == point && rect.size == size)
    precondition(rect.origin == nativeRect.origin && rect.size == nativeRect.size)
    let raw = storedRay{suffix}(point, vector)
    let ray = Ray3D{suffix}(origin: point, direction: vector)
    precondition(raw.origin == point && ray.origin == point && raw.direction == vector)
    precondition(abs(simd_length(ray.direction.vector) - 1) < 8 * {number}.ulpOfOne)
    precondition(simd_distance(ray.direction.vector, simd_normalize(vector.vector)) < 8 * {number}.ulpOfOne)
    let pose = storedPose{suffix}(point, rotation)
    let nativePose = Pose3D{suffix}(position: point, rotation: rotation)
    precondition(pose.position == nativePose.position && pose.rotation == nativePose.rotation)
    let scaled = storedScaledPose{suffix}(point, rotation, -2)
    let nativeScaled = ScaledPose3D{suffix}(position: point, rotation: rotation, scale: -2)
    precondition(scaled.position == nativeScaled.position && scaled.rotation == nativeScaled.rotation)
    precondition(scaled.scale == nativeScaled.scale)
    print("Spatial {number} storage PASS", raw.direction, ray.direction)
}}
"""
    return header, swift


def verify(device):
    # The probes include types added after the deployment floor. They run only
    # against the active SDK and never change the workload's availability.
    with tempfile.TemporaryDirectory(prefix='Spatial storage ') as tmp:
        root = Path(tmp)
        pairs = [reference('', 'Double'), reference('Float', 'Float')]
        (root / 'module.modulemap').write_text('module SpatialReference { header "Storage.h" export * }\n')
        (root / 'Storage.h').write_text('#include <Spatial/Spatial.h>\n' + ''.join(h for h, _ in pairs))
        source = root / 'main.swift'
        source.write_text('import Spatial\nimport SpatialReference\nimport simd\n' + ''.join(s for _, s in pairs))
        for rid, (sdk, _) in TARGETS.items():
            target = Target(rid, sdk_version(sdk))
            binary = root / rid
            subprocess.run(['xcrun', '--sdk', sdk, 'swiftc', *target.flags, '-I', root, source, '-o', binary], check=True)
            info = subprocess.check_output(['xcrun', 'vtool', '-show-build', binary], text=True)
            if 'platform ' + rid.partition('-')[0].upper() + '\n' not in info:
                raise ValueError(f'Unexpected platform for {rid}')
            print(rid, 'Spatial reference compiled', flush=True)
            if device and 'simulator' in target.triple:
                subprocess.run(['codesign', '--sign', '-', binary], check=True)
                subprocess.run(['xcrun', 'simctl', 'spawn', device, binary], check=True, timeout=30)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', help='Run on this booted visionOS simulator matching the current SDK')
    verify(parser.parse_args().device)
