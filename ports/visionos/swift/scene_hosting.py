"""UIKit overlays using the matching bgen selectors and scene-owned Swift actions."""

import re

DISPLAY = 'UIWindowScene.displayLink(action:)'
CONTRACTS = {
    'UIWindowScene.ActivationInteraction.init(_:errorHandler:)': (
        'CreateActivationInteraction', 'init(_ configurationProvider: @escaping '
        'UIWindowScene.ActivationInteraction.ConfigurationProvider, errorHandler: @escaping (any Error) -> Void)',
        ('new UIKit.UIWindowSceneActivationInteraction..ctor',)),
    'UIWindowScene.ActivationAction.init(title:subtitle:image:identifier:discoverabilityTitle:attributes:alternate:_:)': (
        'CreateActivationAction', '@MainActor @preconcurrency convenience init(title: String? = nil, subtitle: String? = nil, '
        'image: UIImage? = nil, identifier: UIAction.Identifier? = nil, discoverabilityTitle: String? = nil, '
        'attributes: UIMenuElement.Attributes = [], alternate: UIAction? = nil, '
        '_ configuration: @escaping UIWindowScene.ActivationAction.ConfigurationProvider)',
        ('UIWindowSceneActivationAction.Create',)),
    'UIWindowScene.ActivationRequestOptions.placement': (
        'Placement', '@MainActor @preconcurrency var placement: (any UIWindowScenePlacement)? { get set }',
        ('UIWindowSceneActivationRequestOptions.get_Placement', 'UIWindowSceneActivationRequestOptions.set_Placement')),
    'UIViewController.Transition.zoom(options:sourceViewProvider:)': (
        'ZoomFromView', 'static func zoom(options: UIViewController.Transition.ZoomOptions? = nil, '
        'sourceViewProvider: @escaping (UIViewController.Transition.ZoomSourceViewProviderContext) -> UIView?) -> Self',
        ('UIViewControllerTransition.Zoom',)),
    'UIViewController.Transition.zoom(options:sourceBarButtonItemProvider:)': (
        'ZoomFromBarButtonItem', 'static func zoom(options: UIViewController.Transition.ZoomOptions? = nil, '
        'sourceBarButtonItemProvider: @escaping (UIViewController.Transition.ZoomSourceViewProviderContext) -> UIBarButtonItem?) -> Self',
        ('UIViewControllerTransition.Zoom',)),
    'UIViewController.Transition.ZoomOptions.interactiveDismissShouldBegin': (
        'InteractiveDismissShouldBegin', 'var interactiveDismissShouldBegin: '
        '((UIViewController.Transition.ZoomOptions.InteractionContext) -> Bool)? { get set }',
        ('UIZoomTransitionOptions.get_InteractiveDismissShouldBegin', 'UIZoomTransitionOptions.set_InteractiveDismissShouldBegin')),
    'UIViewController.Transition.ZoomOptions.alignmentRectProvider': (
        'AlignmentRectProvider', 'var alignmentRectProvider: '
        '((UIViewController.Transition.ZoomOptions.AlignmentRectContext) -> CGRect?)? { get set }',
        ('UIZoomTransitionOptions.get_AlignmentRectProvider', 'UIZoomTransitionOptions.set_AlignmentRectProvider')),
    DISPLAY: ('DisplayLink', '@MainActor @preconcurrency func displayLink(action: @escaping @Sendable '
              '(CADisplayLink) -> Void) -> CADisplayLink?', ()),
    'UIApplication.activateSceneSession(for:errorHandler:)': (
        'ActivateSceneSession', '@MainActor @preconcurrency func activateSceneSession(for request: '
        'UISceneSessionActivationRequest, errorHandler: ((any Error) -> Void)? = nil)',
        ('UIApplication.ActivateSceneSession',)),
    'UIView.animate(springDuration:bounce:initialSpringVelocity:delay:options:animations:completion:)': (
        'AnimateSpring', '@MainActor @preconcurrency class func animate(springDuration duration: '
        'TimeInterval = 0.5, bounce: CGFloat = 0.0, initialSpringVelocity: CGFloat = 0.0, delay: TimeInterval = 0.0, '
        'options: UIView.AnimationOptions = [], animations: () -> Void, completion: ((Bool) -> Void)? = nil)',
        ('UIView.Animate',)),
    'UIView.LayoutRegion.bar(onEdge:extent:)': (
        'Bar', 'static func bar(onEdge edge: UIRectEdge, extent: CGFloat) -> UIView.LayoutRegion',
        ('UIViewLayoutRegion.CreateBarLayoutRegion',)),
    'UIViewController.contentUnavailableConfiguration': (
        'ContentUnavailableConfiguration', '@MainActor @preconcurrency var contentUnavailableConfiguration: '
        '(any UIContentConfiguration)? { get set }',
        ('UIViewController.get_ContentUnavailableConfiguration', 'UIViewController.set_ContentUnavailableConfiguration')),
}

PREFIX = 'SwiftBindings.UIKit.SceneHosting.'
TOKEN = 'vsbscenedisplaylink'


def append(emitter, rows):
    # Match by declaration, then update the precise pending overload. The
    # directional-edge version of bar(onEdge:extent:) has its own Swift thunk.
    found = {}
    for name, (method, declaration, _) in CONTRACTS.items():
        matches = [r for r in rows if r['name'] == name and r['declaration'] == declaration
                   and r['status'] in ('available', 'introduced-later')]
        if len(matches) != 1:
            raise ValueError('Review UIKit overlay signature ' + name)
        row, = matches
        item, = [r for r in emitter.report if r['module'] == 'UIKit' and r['id'] == row['id']]
        if item['status'] not in ('unsupported-parameter', 'unsupported-result'):
            raise ValueError('Review UIKit overlay conflict ' + name)
        item.update(status='adapter', managed=PREFIX + method)
        if row['status'] == 'introduced-later':
            item['requires'] = row['introduced']
        found[method] = item
    display = found['DisplayLink']
    display.update(status='swift-wrapper', imports={'call': dict(method=TOKEN, entryPoint='@' + TOKEN + '@')})
    emitter.swift.append(LISTENER)
    emitter.wrappers[len(emitter.swift)] = (TOKEN, display, display.get('requires'))
    emitter.swift.append(WRAPPER)
    # The Swift overlay lists only iOS availability for these methods.
    # Enforce the effective floors of the paired UIKit selectors.
    code = MANAGED
    for method, floor in [('ZoomFromView', '2.0.0'), ('ZoomFromBarButtonItem', '26.0.0'),
                          ('AlignmentRectProvider', '2.0.0'), ('InteractiveDismissShouldBegin', '2.0.0')]:
        item = found[method]
        if 'requires' in item and item['requires'] != floor:
            raise ValueError('Review UIKit selector availability ' + method)
        item['requires'] = floor
        code = code.replace('@available:' + method + '@',
                            '[global::System.Runtime.Versioning.SupportedOSPlatform("visionos' + floor.removesuffix('.0') + '")]\n    ')
        code = code.replace('@guard:' + method + '@', 'global::VisionOS.Platform.Require(' + floor.replace('.', ', ') + '); ')
    minimum = found['Bar']['requires']
    emitter.managed.append(code.replace('@version@', minimum.removesuffix('.0'))
                           .replace('@floor@', minimum.replace('.', ', ')))


def audit(functions, linked, rows):
    result = {}
    for row in rows:
        if row['module'] != 'UIKit' or row['name'] != DISPLAY or row['status'] != 'swift-wrapper':
            continue
        entry = row['imports']['call']['entryPoint']
        target = '$s' + row['id'].removeprefix('s:')
        if entry not in linked or re.findall(r' = function_ref @(\S+) : ', functions.get(entry, '')).count(target) != 1:
            raise ValueError('Missing UIWindowScene Swift display link call ' + target)
        result['UIKit:' + row['id']] = dict(sceneDisplay=dict(entryPoint=entry, target=target))
    return result


def verify(records, declarations, metadata):
    for key, row in records.items():
        if not row['managed'].startswith(PREFIX):
            continue
        method, signature, callees = CONTRACTS[row['name']]
        source = declarations[key]
        if source['declaration'] != signature or row['managed'] != PREFIX + method:
            raise ValueError('Mismatched UIKit host adapter ' + key)
        if row['name'] == DISPLAY:
            entry = row['imports']['call']['entryPoint']
            if source.get('sceneDisplay') != dict(entryPoint=entry, target='$s' + key.split(':', 2)[2]):
                raise ValueError('No Swift display link dispatch proof ' + key)
        for index, callee in enumerate(callees):
            name = PREFIX + (method if index == 0 else 'Set' + method)
            target = callee if callee.startswith('new ') else 'UIKit.' + callee
            bodies = [b for b in metadata['callers'] if b['member'] == name and target in b['calls']]
            if len(bodies) != 1 or bodies[0]['calls'].count(target) != 1:
                raise ValueError('Expected direct bgen call ' + name + ' -> ' + callee)
            if minimum := row.get('requires'):
                body, = bodies
                if (body.get('guard') != minimum or body.get('supported') != 'visionos' + minimum.removesuffix('.0')
                        or 'VisionOS.Platform.Require' not in body['calls'][:body['calls'].index(target)]):
                    raise ValueError('Missing UIKit platform guard ' + name)


LISTENER = """
private final class VSBDisplayAction: Sendable {
    let context: Int
    let invoke: @Sendable @convention(c) (Int, UnsafeMutableRawPointer?) -> Void

    init(_ context: Int, _ invoke: @escaping @Sendable @convention(c) (Int, UnsafeMutableRawPointer?) -> Void) {
        self.context = context
        self.invoke = invoke
    }

    deinit { invoke(context, nil) }
}
"""

WRAPPER = """@MainActor public func vsbscenedisplaylink(_ raw: UnsafeMutableRawPointer, _ context: Int,
        _ invoke: @escaping @Sendable @convention(c) (Int, UnsafeMutableRawPointer?) -> Void) -> UnsafeMutableRawPointer? {
    let observer = VSBDisplayAction(context, invoke)
    let scene = Unmanaged<UIWindowScene>.fromOpaque(raw).takeUnretainedValue()
    let link = scene.displayLink { frame in
        observer.invoke(observer.context, Unmanaged.passUnretained(frame).toOpaque())
    }
    return link.map { Unmanaged.passRetained($0).toOpaque() }
}"""

MANAGED = """
namespace SwiftBindings.UIKit {
public static class SceneHosting {
    public static global::UIKit.UIWindowSceneActivationInteraction CreateActivationInteraction(
            global::UIKit.UIWindowSceneActivationInteractionConfigurationProvider configurationProvider,
            Action<global::Foundation.NSError> errorHandler) {
        global::UIKit.MainThread.VerifyAccess();
        return new global::UIKit.UIWindowSceneActivationInteraction(configurationProvider, errorHandler);
    }

    public static global::UIKit.UIWindowSceneActivationAction CreateActivationAction(
            global::UIKit.UIWindowSceneActivationActionConfigurationProvider configuration,
            string? title = null, string? subtitle = null, global::UIKit.UIImage? image = null, string? identifier = null,
            string? discoverabilityTitle = null, global::UIKit.UIMenuElementAttributes attributes = default,
            global::UIKit.UIAction? alternate = null) {
        global::UIKit.MainThread.VerifyAccess();
        using var key = identifier is null ? null : new global::Foundation.NSString(identifier);
        var action = global::UIKit.UIWindowSceneActivationAction.Create(key, alternate, configuration);
        try {
            action.Title = title;
            action.Subtitle = subtitle;
            action.Image = image;
            action.DiscoverabilityTitle = discoverabilityTitle;
            action.Attributes = attributes;
            return action;
        } catch {
            action.Dispose();
            throw;
        }
    }

    public static global::UIKit.UIWindowScenePlacement? Placement(
            this global::UIKit.UIWindowSceneActivationRequestOptions request) {
        global::UIKit.MainThread.VerifyAccess();
        ArgumentNullException.ThrowIfNull(request);
        return request.Placement;
    }

    public static void SetPlacement(this global::UIKit.UIWindowSceneActivationRequestOptions request,
            global::UIKit.UIWindowScenePlacement? placement) {
        global::UIKit.MainThread.VerifyAccess();
        ArgumentNullException.ThrowIfNull(request);
        request.Placement = placement;
    }

    @available:ZoomFromView@public static global::UIKit.UIViewControllerTransition ZoomFromView(
            global::UIKit.UIViewControllerTransitionZoomViewHandler sourceViewProvider,
            global::UIKit.UIZoomTransitionOptions? options = null) {
        @guard:ZoomFromView@global::UIKit.MainThread.VerifyAccess();
        return global::UIKit.UIViewControllerTransition.Zoom(options, sourceViewProvider);
    }

    @available:ZoomFromBarButtonItem@public static global::UIKit.UIViewControllerTransition ZoomFromBarButtonItem(
            global::UIKit.UIViewControllerTransitionZoomBarButtonHandler sourceBarButtonItemProvider,
            global::UIKit.UIZoomTransitionOptions? options = null) {
        @guard:ZoomFromBarButtonItem@global::UIKit.MainThread.VerifyAccess();
        return global::UIKit.UIViewControllerTransition.Zoom(options, sourceBarButtonItemProvider);
    }

    @available:InteractiveDismissShouldBegin@public static Func<global::UIKit.UIZoomTransitionInteractionContext, bool>?
            InteractiveDismissShouldBegin(this global::UIKit.UIZoomTransitionOptions options) {
        @guard:InteractiveDismissShouldBegin@global::UIKit.MainThread.VerifyAccess();
        ArgumentNullException.ThrowIfNull(options);
        return options.InteractiveDismissShouldBegin;
    }

    @available:InteractiveDismissShouldBegin@public static void SetInteractiveDismissShouldBegin(
            this global::UIKit.UIZoomTransitionOptions options, Func<global::UIKit.UIZoomTransitionInteractionContext, bool>? handler) {
        @guard:InteractiveDismissShouldBegin@global::UIKit.MainThread.VerifyAccess();
        ArgumentNullException.ThrowIfNull(options);
        options.InteractiveDismissShouldBegin = handler;
    }

    @available:AlignmentRectProvider@public static Func<global::UIKit.UIZoomTransitionAlignmentRectContext, global::CoreGraphics.CGRect?>?
            AlignmentRectProvider(this global::UIKit.UIZoomTransitionOptions options) {
        @guard:AlignmentRectProvider@global::UIKit.MainThread.VerifyAccess();
        ArgumentNullException.ThrowIfNull(options);
        var handler = options.AlignmentRectProvider;
        if (handler == null) return null;
        return context => {
            var value = handler(context);
            return global::CoreGraphics.CoreGraphicsFunctions.CGRectIsNull(value) ? null : value;
        };
    }

    @available:AlignmentRectProvider@public static void SetAlignmentRectProvider(this global::UIKit.UIZoomTransitionOptions options,
            Func<global::UIKit.UIZoomTransitionAlignmentRectContext, global::CoreGraphics.CGRect?>? provider) {
        @guard:AlignmentRectProvider@global::UIKit.MainThread.VerifyAccess();
        ArgumentNullException.ThrowIfNull(options);
        // UIZoomTransitionOptions.h uses CGRectNull to express no preference.
        options.AlignmentRectProvider = provider == null ? null :
            context => provider(context) ?? global::CoreGraphics.CoreGraphicsConstants.CGRectNull;
    }

    [DllImport("__Internal", EntryPoint = "@vsbscenedisplaylink@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    static extern unsafe nint vsbscenedisplaylink(global::Foundation.ObjCHandle scene, nint token,
        delegate* unmanaged<nint, nint, void> notify);

    [UnmanagedCallersOnly]
    static void Frame(nint token, nint value) {
        var handle = GCHandle.FromIntPtr(token);
        if (value == 0) {
            handle.Free();
            return;
        }
        var action = (Action<global::CoreAnimation.CADisplayLink>)handle.Target!;
        action(global::ObjCRuntime.Runtime.GetNSObject<global::CoreAnimation.CADisplayLink>(value)!);
    }

    /// <summary>Add the returned link to a run loop. Invalidate it to release its action.</summary>
    /*available:vsbscenedisplaylink*/public static unsafe global::CoreAnimation.CADisplayLink? DisplayLink(
            this global::UIKit.UIWindowScene scene, Action<global::CoreAnimation.CADisplayLink> action) {
        /*guard:vsbscenedisplaylink*/ global::UIKit.MainThread.VerifyAccess();
        ArgumentNullException.ThrowIfNull(action);
        using var owner = new global::Foundation.ObjCHandle(scene);
        var token = GCHandle.ToIntPtr(GCHandle.Alloc(action));
        // Swift takes ownership even when the scene returns no display link.
        var value = vsbscenedisplaylink(owner, token, &Frame);
        return global::ObjCRuntime.Runtime.GetNSObject<global::CoreAnimation.CADisplayLink>(value, owns: true);
    }

    public static void ActivateSceneSession(this global::UIKit.UIApplication app,
            global::UIKit.UISceneSessionActivationRequest request, Action<global::Foundation.NSError>? errorHandler = null) {
        global::UIKit.MainThread.VerifyAccess();
        ArgumentNullException.ThrowIfNull(app);
        app.ActivateSceneSession(request, errorHandler);
    }

    public static void AnimateSpring(Action animations, Action<bool>? completion = null,
            double duration = 0.5, NFloat bounce = default, NFloat initialSpringVelocity = default,
            double delay = 0, global::UIKit.UIViewAnimationOptions options = default) {
        global::UIKit.MainThread.VerifyAccess();
        global::UIKit.UIView.Animate(duration, bounce, initialSpringVelocity, delay, options, animations, completion);
    }

    public static global::UIKit.IUIContentConfiguration? ContentUnavailableConfiguration(
            this global::UIKit.UIViewController controller) {
        global::UIKit.MainThread.VerifyAccess();
        ArgumentNullException.ThrowIfNull(controller);
        return controller.ContentUnavailableConfiguration;
    }

    public static void SetContentUnavailableConfiguration(this global::UIKit.UIViewController controller,
            global::UIKit.IUIContentConfiguration? configuration) {
        global::UIKit.MainThread.VerifyAccess();
        ArgumentNullException.ThrowIfNull(controller);
        controller.ContentUnavailableConfiguration = configuration;
    }

    [global::System.Runtime.Versioning.SupportedOSPlatform("visionos@version@")]
    public static global::UIKit.UIViewLayoutRegion Bar(global::UIKit.UIRectEdge edge, NFloat extent) {
        global::VisionOS.Platform.Require(@floor@);
        return global::UIKit.UIViewLayoutRegion.CreateBarLayoutRegion(edge, extent);
    }
}
}
"""
