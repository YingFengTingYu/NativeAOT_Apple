"""Specialize UIKit property wrappers on their required enclosing classes."""


def tuple_type(types):
    if len(types) == 1:
        return types[0]
    width = 1 << ((len(types) - 1).bit_length() - 1)
    return f'UIView.Invalidations.Tuple<{tuple_type(types[:width])}, {tuple_type(types[width:])}>'


def signature(n):
    if n == 1:
        return 'init(wrappedValue: Value, _ invalidation: InvalidationType)'
    types = [f'InvalidationType{i+1}' for i in range(n)]
    args = ', '.join(f'_ invalidation{i+1}: {t}' for i, t in enumerate(types))
    constraints = ', '.join(f'{t} : UIViewInvalidating' for t in types)
    return (f"init<{', '.join(types)}>(wrappedValue: Value, {args}) "
            f'where InvalidationType == {tuple_type(types)}, {constraints}')


ARITIES = range(1, 11)
MEMBERS = {
    **{'UIView.Invalidating.init(wrappedValue:' + '_:' * n + ')':
       ('InvalidatingView.Create', signature(n)) for n in ARITIES},
    'UIView.Invalidations.Tuple.init(_:_:)': ('InvalidatingView.InvalidatePair',
                                               'init(_ invalidation1: Invalidation1, _ invalidation2: Invalidation2)'),
    'UIView.Invalidations.Tuple.invalidate(view:)': ('InvalidatingView.InvalidatePair', 'func invalidate(view: UIView)'),
    'UIViewController.ViewLoading.init()': ('ViewLoadingController.Create', 'init()'),
    'UIViewController.ViewLoading.init(wrappedValue:)': ('ViewLoadingController.CreateWithInitial', 'init(wrappedValue: Value)'),
}


def append(emitter, rows):
    projected = []
    for name, (method, declaration) in MEMBERS.items():
        kind = 'init' if declaration.startswith('init') else 'method'
        found = [r for r in rows if r['name'] == name and r['kind'] == kind and r['status'] == 'available']
        if len(found) != 1 or found[0]['declaration'] != declaration:
            raise ValueError('Review UIKit property wrapper ' + name)
        projected.append(dict(module='UIKit', name=name, id=found[0]['id'], status='adapter',
                              managed='SwiftBindings.UIKit.' + method))
    properties, getters, setters, factories = [], [], [], []
    for n in ARITIES:
        changes = ', '.join(f'VSBChange(index: {i})' for i in range(n))
        properties.append(f'    @UIView.Invalidating({changes}) var model{n}: NSObject? = nil')
        getters.append(f'    case {n}: value = view.model{n}')
        setters.append(f'    case {n}: view.model{n} = value')
        parameters = ', '.join(f'Action<global::UIKit.UIView> action{i}' for i in range(n))
        actions = ', '.join(f'action{i}' for i in range(n))
        factories.append(f'    public static InvalidatingView Create({parameters}) => new([{actions}]);')
    emitter.swift.append(SWIFT.replace('@fields@', '\n'.join(properties)).replace(
        '@get@', '\n'.join(getters)).replace('@set@', '\n'.join(setters)))
    emitter.managed.append(MANAGED.replace('@factories@', '\n'.join(factories)))
    emitter.report.extend(projected)

SWIFT = """
private struct VSBChange: UIViewInvalidating {
    let index: Int
    func invalidate(view: UIView) {
        MainActor.assumeIsolated { (view as! VSBInvalidatingView).notify?(index) }
    }
}

@MainActor private final class VSBInvalidatingView: UIView {
    var notify: ((Int) -> Void)?
@fields@
}

@MainActor public func vsbmakeinvalidating() -> UnsafeMutableRawPointer {
    Unmanaged.passRetained(VSBInvalidatingView(frame: .zero)).toOpaque()
}

@MainActor public func vsbreadinvalidating(_ p: UnsafeMutableRawPointer, _ count: Int) -> UnsafeMutableRawPointer? {
    let view = Unmanaged<VSBInvalidatingView>.fromOpaque(p).takeUnretainedValue()
    let value: NSObject?
    switch count {
@get@
    default: preconditionFailure("Unknown invalidation arity")
    }
    return value.map { Unmanaged.passRetained($0).toOpaque() }
}

@MainActor public func vsbapplyinvalidating(_ p: UnsafeMutableRawPointer, _ count: Int,
        _ input: UnsafeMutableRawPointer?, _ context: Int, _ action: @escaping @convention(c) (Int, Int) -> Void) {
    let view = Unmanaged<VSBInvalidatingView>.fromOpaque(p).takeUnretainedValue()
    let value = input.map { Unmanaged<NSObject>.fromOpaque($0).takeUnretainedValue() }
    // UIKit dispatches invalidations synchronously. Preserve a nested setter's caller.
    let previous = view.notify
    defer { view.notify = previous }
    view.notify = { action(context, $0) }
    switch count {
    case 0: UIView.Invalidations.Tuple(VSBChange(index: 0), VSBChange(index: 1)).invalidate(view: view)
@set@
    default: preconditionFailure("Unknown invalidation arity")
    }
}

@MainActor private final class VSBLoadingController: UIViewController {
    @UIViewController.ViewLoading var content: NSObject
    var pending: NSObject?
    override func viewDidLoad() {
        super.viewDidLoad()
        if let value = pending {
            content = value
            pending = nil
        }
    }
}

@MainActor private final class VSBInitialController: UIViewController {
    @UIViewController.ViewLoading var content: NSObject
    init(_ initial: NSObject) {
        _content = .init(wrappedValue: initial)
        super.init(nibName: nil, bundle: nil)
    }
    required init?(coder: NSCoder) { nil }
}

@MainActor public func vsbmakeviewloading(_ p: UnsafeMutableRawPointer, _ initial: Int) -> UnsafeMutableRawPointer {
    let value = Unmanaged<NSObject>.fromOpaque(p).takeUnretainedValue()
    if initial != 0 { return Unmanaged.passRetained(VSBInitialController(value)).toOpaque() }
    let controller = VSBLoadingController()
    controller.pending = value
    return Unmanaged.passRetained(controller).toOpaque()
}

@MainActor public func vsbreadviewloading(_ p: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let controller = Unmanaged<UIViewController>.fromOpaque(p).takeUnretainedValue()
    let value = (controller as? VSBInitialController)?.content ?? (controller as! VSBLoadingController).content
    return Unmanaged.passRetained(value).toOpaque()
}
"""

MANAGED = """
namespace SwiftBindings.UIKit {
public sealed class InvalidatingView : IDisposable {
    [DllImport("__Internal", EntryPoint = "@vsbmakeinvalidating@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    static extern nint Make();

    [DllImport("__Internal", EntryPoint = "@vsbreadinvalidating@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    static extern nint Read(global::Foundation.ObjCHandle view, nint count);

    [DllImport("__Internal", EntryPoint = "@vsbapplyinvalidating@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    static extern unsafe void Apply(global::Foundation.ObjCHandle view, nint count, global::Foundation.ObjCHandle value,
        nint context, delegate* unmanaged<nint, nint, void> notify);

    readonly Action<global::UIKit.UIView>[] actions;
    public global::UIKit.UIView View { get; }
    bool disposed;
    int depth;

    InvalidatingView(Action<global::UIKit.UIView>[] handlers) {
        global::UIKit.MainThread.VerifyAccess();
        foreach (var handler in handlers) ArgumentNullException.ThrowIfNull(handler);
        actions = handlers;
        View = global::ObjCRuntime.Runtime.GetNSObject<global::UIKit.UIView>(Make(), owns: true)!;
    }

@factories@

    sealed class Invocation(global::UIKit.UIView view, Action<global::UIKit.UIView>[] handlers) {
        public global::System.Runtime.ExceptionServices.ExceptionDispatchInfo? Failure;
        public void Invoke(nint index) {
            if (Failure != null) return;
            try { handlers[index](view); }
            catch (Exception error) { Failure = global::System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(error); }
        }
    }

    [UnmanagedCallersOnly]
    static void Notify(nint token, nint index) => ((Invocation)GCHandle.FromIntPtr(token).Target!).Invoke(index);

    unsafe void Dispatch(int arity, global::Foundation.NSObject? value, Action<global::UIKit.UIView>[] handlers) {
        global::UIKit.MainThread.VerifyAccess();
        ObjectDisposedException.ThrowIf(disposed, this);
        var call = new Invocation(View, handlers);
        var handle = GCHandle.Alloc(call);
        depth++;
        try {
            Apply(new(View), arity, global::Foundation.SwiftFoundation.Borrow(value), GCHandle.ToIntPtr(handle), &Notify);
        } finally {
            depth--;
            handle.Free();
        }
        call.Failure?.Throw();
    }

    public global::Foundation.NSObject? Value {
        get {
            global::UIKit.MainThread.VerifyAccess();
            ObjectDisposedException.ThrowIf(disposed, this);
            nint p = Read(new(View), actions.Length);
            return p == 0 ? null : global::Foundation.SwiftFoundation.AdoptObject(p);
        }
        set => Dispatch(actions.Length, value, actions);
    }

    public void InvalidatePair(Action<global::UIKit.UIView> first, Action<global::UIKit.UIView> second) {
        ArgumentNullException.ThrowIfNull(first);
        ArgumentNullException.ThrowIfNull(second);
        Dispatch(0, null, [first, second]);
    }

    public void Dispose() {
        global::UIKit.MainThread.VerifyAccess();
        if (depth != 0) throw new InvalidOperationException("Cannot dispose a view from its invalidation callback.");
        if (disposed) return;
        disposed = true;
        Array.Clear(actions);
        View.Dispose();
    }
}

public sealed class ViewLoadingController : IDisposable {
    [DllImport("__Internal", EntryPoint = "@vsbmakeviewloading@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    static extern nint Make(global::Foundation.ObjCHandle value, nint initial);

    [DllImport("__Internal", EntryPoint = "@vsbreadviewloading@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    static extern nint Read(global::Foundation.ObjCHandle controller);

    public global::UIKit.UIViewController Controller { get; }

    ViewLoadingController(global::Foundation.NSObject value, bool initial) {
        global::UIKit.MainThread.VerifyAccess();
        ArgumentNullException.ThrowIfNull(value);
        Controller = global::ObjCRuntime.Runtime.GetNSObject<global::UIKit.UIViewController>(
            Make(new(value), initial ? 1 : 0), owns: true)!;
    }

    public static ViewLoadingController Create(global::Foundation.NSObject onLoad) => new(onLoad, false);
    public static ViewLoadingController CreateWithInitial(global::Foundation.NSObject initial) => new(initial, true);

    public global::Foundation.NSObject Value {
        get {
            global::UIKit.MainThread.VerifyAccess();
            return global::Foundation.SwiftFoundation.AdoptObject(Read(new(Controller)));
        }
    }

    public void Dispose() {
        global::UIKit.MainThread.VerifyAccess();
        Controller.Dispose();
    }
}
}
"""
