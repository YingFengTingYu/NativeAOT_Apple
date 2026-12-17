"""Specialize URL predicates, document factories, Combine subjects and image requests."""
from swiftui_modifiers import append_modifiers

MENU = '@MainActor @preconcurrency func documentBrowserContextMenu(@ContentBuilder _ menu: @escaping ([URL]?) -> some View) -> some '
METHODS = {
    'View.documentBrowserContextMenu(_:)': (MENU + 'View', 'vsbviewdocuments', 'DocumentBrowserContextMenu', 'DocumentBrowserMenu'),
    'Scene.documentBrowserContextMenu(_:)': (MENU + 'Scene', 'vsbscenedocuments', 'DocumentBrowserContextMenu', 'DocumentBrowserMenu'),
    'View.fileDialogURLEnabled(_:)': ('nonisolated func fileDialogURLEnabled(_ predicate: Predicate<URL>) -> some View',
                                     'vsbfileenabled', 'FileDialogUrlEnabled', 'FileUrlPredicate'),
    'View.onReceive(_:perform:)': ('nonisolated func onReceive<P>(_ publisher: P, perform action: @escaping (P.Output) -> Void) '
                                  '-> some View where P : Publisher, P.Failure == Never',
                                  'vsbonreceive', 'OnReceive', 'TextPublisher'),
    'View.asyncImageURLSession(_:)': ('nonisolated func asyncImageURLSession(_ urlSession: URLSession) -> some View',
                                     'vsbasyncimagesession', 'AsyncImageUrlSession', 'ImageUrlSession'),
}


def managed_method(owner, method, token, argument):
    subscription = argument == 'TextPublisher'
    callback = ', Action<string> receive' if subscription else ''
    raw = ', SwiftHandle callback' if subscription else ''
    setup = '''
        ArgumentNullException.ThrowIfNull(receive);
        using var callback = ViewAction.Retain(receive)!;''' if subscription else ''
    forward = ', callback' if subscription else ''
    return f'''namespace SwiftBindings.SwiftUI {{
public sealed partial class {owner} {{
    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {token}(SwiftHandle source, SwiftHandle value{raw});
    /*available:{token}*/public {owner} {method}({argument} value{callback}) {{
        /*guard:{token}*/ global::UIKit.MainThread.VerifyAccess();
        ArgumentNullException.ThrowIfNull(value);{setup}
        return new {owner}({token}(Handle, value.Handle{forward}));
    }}
}}
}}'''


def append(emitter, rows):
    append_modifiers(emitter, rows, 'Documents', METHODS, managed_method)
