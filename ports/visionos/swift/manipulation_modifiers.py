"""Project SwiftUI manipulation gestures using the selected SDK's event and Spatial values."""
from swiftui_modifiers import append_modifiers
from value_bindings import append_binding

TYPES = {'AnyView', 'Manipulable.GestureState', 'Manipulable.Operation.Set', 'Manipulable.Inertia',
         'Manipulable.Event', 'Manipulable.Event.Phase', 'Manipulable.Event.Value', 'Manipulable.InputDevice',
         'Manipulable.InputDevice.Chirality', 'Manipulable.InputDevice.Kind'}
OPTIONS = ('coordinateSpace: some CoordinateSpaceProtocol = .local, operations: Manipulable.Operation.Set = .all, '
           'inertia: Manipulable.Inertia = .medium, isEnabled: Bool = true, '
           'onChanged: ((Manipulable.Event) -> Void)? = nil) -> some View')
METHODS = {
    'View.manipulable(coordinateSpace:operations:inertia:isEnabled:onChanged:)': (
        '@export(implementation) nonisolated func manipulable(' + OPTIONS,
        'vsbmanipulable', 'Manipulable', None),
    'View.manipulable(transform:coordinateSpace:operations:inertia:isEnabled:onChanged:)': (
        'nonisolated func manipulable(transform: Binding<AffineTransform3D>, ' + OPTIONS,
        'vsbmanipulabletransform', 'Manipulable', 'AffineTransform3DBinding'),
    'View.manipulationGesture(updating:coordinateSpace:operations:inertia:isEnabled:onChanged:)': (
        '@export(implementation) nonisolated func manipulationGesture(updating gestureState: '
        'Binding<Manipulable.GestureState>, ' + OPTIONS,
        'vsbmanipulationgesture', 'ManipulationGesture', 'ManipulableGestureStateBinding'),
}


def managed_method(owner, method, token, binding):
    parameter = binding + ' state, ' if binding else ''
    native = 'SwiftHandle state, ' if binding else ''
    forward = 'state.Handle, ' if binding else ''
    check = 'ArgumentNullException.ThrowIfNull(state);' if binding else ''
    return f'''namespace SwiftBindings.SwiftUI {{
public sealed partial class {owner} {{
    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {token}(SwiftHandle source, {native}SwiftHandle space, SwiftHandle operations,
        SwiftHandle inertia, byte enabled, SwiftHandle callback);
    /// <summary>The event wrapper is valid during the callback. Its returned values are independent snapshots.</summary>
    /*available:{token}*/public {owner} {method}({parameter}ICoordinateSpaceProtocol coordinates,
        ManipulableOperationSet operations, ManipulableInertia inertia, bool isEnabled = true,
        Action<ManipulableEvent>? onChanged = null) {{
        /*guard:{token}*/ global::UIKit.MainThread.VerifyAccess();
        {check}
        ArgumentNullException.ThrowIfNull(coordinates);
        ArgumentNullException.ThrowIfNull(operations);
        ArgumentNullException.ThrowIfNull(inertia);
        using var callback = onChanged == null ? null : ViewAction.Retain((ViewAction.Payload)(items => {{
            using var current = new ManipulableEvent(items[0]);
            onChanged(current);
        }}));
        return new {owner}({token}(Handle, {forward}coordinates.CoordinateSpaceProtocolHandle,
            operations.Handle, inertia.Handle, isEnabled ? (byte)1 : (byte)0, callback ?? SwiftHandle.Nil));
    }}
}}
}}'''


def append(emitter, rows):
    append_modifiers(emitter, rows, 'Manipulation', METHODS, managed_method)
    for _, token, _, binding in METHODS.values():
        if binding is None:
            continue
        _, _, minimum = next(spec for spec in emitter.wrappers.values() if spec[0] == token)
        if binding == 'AffineTransform3DBinding':
            append_binding(emitter, 'affinetransform3d', binding, 'Spatial.AffineTransform3D',
                            'global::SwiftBindings.Spatial.AffineTransform3D', minimum)
        else:
            append_binding(emitter, 'manipulablegesturestate', binding, 'SwiftUI.Manipulable.GestureState',
                            'ManipulableGestureState', minimum,
                            equal=('{ (a: Manipulable.GestureState, b: Manipulable.GestureState) in '
                                   'guard a.isActive == b.isActive else { return false }; return a.transform == b.transform }'))
