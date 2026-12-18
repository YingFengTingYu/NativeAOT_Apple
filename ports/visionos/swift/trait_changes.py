"""UIKit Swift trait overloads backed by the paired macios protocol bindings."""

OWNERS = ('UIView', 'UIViewController', 'UIWindowScene')
REGISTER = '@discardableResult @MainActor func registerForTraitChanges'
METHODS = {
    'registerForTraitChanges(_:handler:)': (
        'RegisterForTraitChanges',
        REGISTER + '<Self>(_ traits: [UITrait], handler: @escaping {owner}.TraitChangeHandler<Self>) '
        '-> any UITraitChangeRegistration where Self : UITraitEnvironment'),
    'registerForTraitChanges(_:action:)': (
        'RegisterTraitAction', REGISTER + '(_ traits: [UITrait], action: Selector) -> any UITraitChangeRegistration'),
    'registerForTraitChanges(_:target:action:)': (
        'RegisterTraitTarget', REGISTER + '(_ traits: [UITrait], target: Any, action: Selector) -> any UITraitChangeRegistration'),
    'unregisterForTraitChanges(_:)': (
        'UnregisterForTraitChanges', '@MainActor func unregisterForTraitChanges(_ registration: any UITraitChangeRegistration)'),
}
NAMES = {owner + '.' + name for owner in OWNERS for name in METHODS}


def append(emitter, rows):
    # Concrete handler types preserve the Swift Self constraint. Each C#
    # overload calls the corresponding bgen selector via the protocol wrapper.
    projected = []
    methods = []
    for owner in OWNERS:
        for name, (method, signature) in METHODS.items():
            key = owner + '.' + name
            candidates = [r for r in rows if r['name'] == key and r['kind'] == 'method' and r['status'] == 'available']
            if len(candidates) != 1 or candidates[0]['declaration'] != signature.format(owner=owner):
                raise ValueError('Review Swift trait overload ' + key)
            row, = candidates
            projected.append(dict(module='UIKit', name=key, id=row['id'], status='adapter',
                                  managed='SwiftBindings.UIKit.' + owner + 'Traits.' + method))
        methods.append(BINDINGS.replace('@owner@', owner))
    emitter.managed.append('namespace SwiftBindings.UIKit {\n' + '\n'.join(methods) + '\n}')
    emitter.report.extend(projected)


BINDINGS = """public static class @owner@Traits {
    static global::UIKit.IUITraitChangeObservable Observe(global::UIKit.@owner@ owner) {
        ArgumentNullException.ThrowIfNull(owner);
        ObjectDisposedException.ThrowIf(owner.Handle == global::ObjCRuntime.NativeHandle.Zero, owner);
        return global::ObjCRuntime.Runtime.GetINativeObject<global::UIKit.IUITraitChangeObservable>(owner.Handle, false)!;
    }

    public static global::UIKit.IUITraitChangeRegistration RegisterForTraitChanges(
        this global::UIKit.@owner@ owner, global::ObjCRuntime.Class[] traits,
        Action<global::UIKit.@owner@, global::UIKit.UITraitCollection> handler) {
        ArgumentNullException.ThrowIfNull(handler);
        using var observer = Observe(owner);
        return global::UIKit.UITraitChangeObservable_Extensions.RegisterForTraitChanges(observer, traits, (environment, previous) => {
            // Resolve the callback receiver instead of retaining the owner in the block.
            handler(global::ObjCRuntime.Runtime.GetNSObject<global::UIKit.@owner@>(environment.Handle)!, previous);
        });
    }

    public static global::UIKit.IUITraitChangeRegistration RegisterTraitAction(
        this global::UIKit.@owner@ owner, global::ObjCRuntime.Class[] traits, global::ObjCRuntime.Selector action) {
        using var observer = Observe(owner);
        return global::UIKit.UITraitChangeObservable_Extensions.RegisterForTraitChanges(observer, traits, action);
    }

    public static global::UIKit.IUITraitChangeRegistration RegisterTraitTarget(
        this global::UIKit.@owner@ owner, global::ObjCRuntime.Class[] traits, global::Foundation.NSObject target,
        global::ObjCRuntime.Selector action) {
        using var observer = Observe(owner);
        return global::UIKit.UITraitChangeObservable_Extensions.RegisterForTraitChanges(observer, traits, target, action);
    }

    public static void UnregisterForTraitChanges(this global::UIKit.@owner@ owner, global::UIKit.IUITraitChangeRegistration token) {
        using var observer = Observe(owner);
        observer.UnregisterForTraitChanges(token);
    }
}"""
