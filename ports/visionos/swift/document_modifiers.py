"""Specialize URL predicates, document factories, Combine subjects and image requests."""
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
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
    template = HERE / 'adapters/Documents'
    base, *pieces = re.split(r'^// wrapper:(vsb\w+)\n', template.with_suffix('.swift').read_text(), flags=re.M)
    wrappers = dict(zip(pieces[::2], pieces[1::2]))
    emitter.swift.append(base)
    emitter.managed.append(template.with_suffix('.cs.in').read_text())
    for name, (signature, token, method, argument) in METHODS.items():
        matches = [r for r in rows if r['kind'] == 'method' and r['name'] == name and
                   r['status'] in ('available', 'introduced-later') and r['declaration'].strip() == signature]
        if len(matches) != 1:
            raise ValueError('Expected one SwiftUI modifier with signature ' + signature)
        row, = matches
        owner = 'SceneConfiguration' if name.startswith('Scene.') else 'AnyView'
        body = wrappers.pop(token)
        if body.count('public func ' + token + '(') != 1:
            raise ValueError('Invalid SwiftUI modifier wrapper ' + token)
        minimum = row['introduced'] if row['status'] == 'introduced-later' else None
        entry = dict(module='SwiftUI', id=row['id'], name=name, status='swift-wrapper',
                     managed=f'SwiftBindings.SwiftUI.{owner}.{method}',
                     imports={'call': dict(method=token, entryPoint='@' + token + '@')})
        emitter.report.append(entry)
        emitter.wrappers[len(emitter.swift)] = token, entry, minimum
        emitter.swift.append(body)
        emitter.managed.append(managed_method(owner, method, token, argument))
    if wrappers:
        raise ValueError('Unmapped document modifiers ' + ', '.join(wrappers))
