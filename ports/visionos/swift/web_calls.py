"""Match the public WKWebView overlays before adapting their one-shot replies."""
JS = '(@MainActor @Sendable (Result<Any, any Error>) -> Void)?'
DATA = '@MainActor @Sendable (Result<Data, any Error>) -> Void'
FIND = '@MainActor @Sendable (WKFindResult) -> Void'
EVALUATE = ['String', 'WKFrameInfo?', 'WKContentWorld']
CALL = ['String', '[String : Any]', 'WKFrameInfo?', 'WKContentWorld']

# C# name before the Async suffix, Swift input types, Swift return, managed result.
CALLS = {
    'evaluateJavaScript(_:)': ('EvaluateJavaScript', ['String'], 'Any?', 'Foundation.NSObject?'),
    'evaluateJavaScript(_:in:contentWorld:)': ('EvaluateJavaScript', EVALUATE, 'Any?', 'Foundation.NSObject?'),
    'evaluateJavaScript(_:in:in:completionHandler:)':
        ('EvaluateJavaScriptWithCompletion', EVALUATE + [JS], '()', 'Foundation.NSObject?'),
    'callAsyncJavaScript(_:arguments:in:contentWorld:)': ('CallJavaScript', CALL, 'Any?', 'Foundation.NSObject?'),
    'callAsyncJavaScript(_:arguments:in:in:completionHandler:)':
        ('CallJavaScriptWithCompletion', CALL + [JS], '()', 'Foundation.NSObject?'),
    'createPDF(configuration:completionHandler:)':
        ('CreatePdfWithCompletion', ['WKPDFConfiguration', DATA], '()', 'Foundation.Data'),
    'createWebArchiveData(completionHandler:)':
        ('CreateWebArchiveWithCompletion', [DATA], '()', 'Foundation.Data'),
    'find(_:configuration:completionHandler:)':
        ('FindWithCompletion', ['String', 'WKFindConfiguration', FIND], '()', 'WKFindResult'),
}


def lower(row):
    spec = CALLS.get(row['name'].removeprefix('WKWebView.'))
    if not spec or row['kind'] != 'method' or row['generic']:
        return row
    name, args, result, target = spec
    if (row['parameters'] != args or result != row['result']
            or ('@MainActor' not in row['declaration'] and row['name'] != 'WKWebView.evaluateJavaScript(_:)')
            or ('async throws' in row['declaration']) != (result == 'Any?')):
        return row
    inputs = args[:-1] if result == '()' else args
    parameters = ['Foundation.NSDictionary' if t == '[String : Any]' else t for t in inputs]
    return dict(row, parameters=parameters, result=target, web_call=name, actor_call=True)


def peer(emitter, owner):
    # Bridge an existing native peer rather than constructing a second view.
    native = 'WKPdfConfiguration' if owner == 'WKPDFConfiguration' else owner
    symbol = 'vsbwebpeer' + owner.lower()
    emitter.swift.append(f'''@MainActor public func {symbol}(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {{
    vsbRetain(Unmanaged<WebKit.{owner}>.fromOpaque(raw).takeUnretainedValue())
}}''')
    emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{symbol}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {symbol}(global::Foundation.ObjCHandle peer);
    public static {owner} FromNative(global::WebKit.{native} peer) {{
        ArgumentNullException.ThrowIfNull(peer);
        if (!global::UIKit.MainThread.IsMainThread) throw new InvalidOperationException("WebKit requires the main thread");
        return new {owner}({symbol}(global::Foundation.SwiftFoundation.Borrow(peer)));
    }}''')


SUPPORT = """private enum VSBWebError: Error { case argumentKeysMustBeStrings, unsupportedResult }

@MainActor private extension WebKit.WKWebView {
    func vsbArguments(_ arguments: Foundation.NSDictionary) throws -> [String: Any] {
        guard let values = arguments as? [String: Any] else { throw VSBWebError.argumentKeysMustBeStrings }
        return values
    }

    func vsbObject(_ value: Any?) throws -> Foundation.NSObject? {
        guard let value else { return nil }
        guard let object = value as? Foundation.NSObject else { throw VSBWebError.unsupportedResult }
        return object
    }

    func vsbEvaluateJavaScript(_ script: String) async throws -> Foundation.NSObject? {
        try vsbObject(await evaluateJavaScript(script))
    }

    func vsbEvaluateJavaScript(_ script: String, _ frame: WKFrameInfo?, _ world: WKContentWorld) async throws -> Foundation.NSObject? {
        try vsbObject(await evaluateJavaScript(script, in: frame, contentWorld: world))
    }

    func vsbCallJavaScript(_ script: String, _ arguments: Foundation.NSDictionary, _ frame: WKFrameInfo?, _ world: WKContentWorld) async throws -> Foundation.NSObject? {
        try vsbObject(await callAsyncJavaScript(script, arguments: vsbArguments(arguments), in: frame, contentWorld: world))
    }

    func vsbEvaluateJavaScriptWithCompletion(_ script: String, _ frame: WKFrameInfo?, _ world: WKContentWorld) async throws -> Foundation.NSObject? {
        let result: Any = try await withCheckedThrowingContinuation { continuation in
            evaluateJavaScript(script, in: frame, in: world, completionHandler: { continuation.resume(with: $0) })
        }
        return try vsbObject(result)
    }

    func vsbCallJavaScriptWithCompletion(_ script: String, _ arguments: Foundation.NSDictionary, _ frame: WKFrameInfo?, _ world: WKContentWorld) async throws -> Foundation.NSObject? {
        let values = try vsbArguments(arguments)
        let result: Any = try await withCheckedThrowingContinuation { continuation in
            callAsyncJavaScript(script, arguments: values, in: frame, in: world, completionHandler: { continuation.resume(with: $0) })
        }
        return try vsbObject(result)
    }

    func vsbCreatePdfWithCompletion(_ config: WKPDFConfiguration) async throws -> Foundation.Data {
        try await withCheckedThrowingContinuation { continuation in
            createPDF(configuration: config, completionHandler: { continuation.resume(with: $0) })
        }
    }

    func vsbCreateWebArchiveWithCompletion() async throws -> Foundation.Data {
        try await withCheckedThrowingContinuation { continuation in
            createWebArchiveData(completionHandler: { continuation.resume(with: $0) })
        }
    }

    func vsbFindWithCompletion(_ query: String, _ config: WKFindConfiguration) async -> WKFindResult {
        await withCheckedContinuation { continuation in
            find(query, configuration: config, completionHandler: { continuation.resume(returning: $0) })
        }
    }
}"""
