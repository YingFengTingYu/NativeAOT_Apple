"""Dispatch the registered application delegate through UIKit's Swift entry point."""

import re


NAME = 'UIApplicationDelegate.main()'
MAIN = 's:So21UIApplicationDelegateP5UIKitE4mainyyFZ'
DECLARATION = '@MainActor @preconcurrency static func main()'
MEMBER = 'SwiftBindings.UIKit.ApplicationEntry.Main'
TOKEN = 'vsbdelegatemain'
SWIFT = '''@MainActor public func vsbdelegatemain(_ cls: UnsafeMutableRawPointer) -> UInt8 {
    guard let type = Unmanaged<AnyObject>.fromOpaque(cls).takeUnretainedValue() as? any UIApplicationDelegate.Type else { return 0 }
    type.main()
    return 1
}'''
CS = '''namespace SwiftBindings.UIKit {
    public static class ApplicationEntry {
        [DllImport("__Internal", EntryPoint = "@vsbdelegatemain@")]
        [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
        private static extern byte vsbdelegatemain(nint type);

        /// <summary>Run the app's registered UIApplicationDelegate using the Swift main entry.
        /// Call once on the main thread, from the program's entry point.</summary>
        /*available:vsbdelegatemain*/public static void Main() {
            /*guard:vsbdelegatemain*/ nint type = global::UIKit.UIApplication.PrepareRegisteredDelegate();
            if (vsbdelegatemain(type) == 0)
                throw new InvalidOperationException("The registered class does not implement UIApplicationDelegate.");
        }
    }
}'''


def append(emitter, rows):
    row, = [r for r in rows if r['name'] == NAME and r['status'] in ('available', 'introduced-later')]
    if (row['id'] != MAIN or row['kind'] != 'type.method' or row['parameters'] or
            row['result'] != '()' or row['declaration'].strip() != DECLARATION):
        raise ValueError('Review UIApplicationDelegate.main signature')
    entry = dict(module='UIKit', id=MAIN, name=NAME, status='swift-wrapper', managed=MEMBER,
                 imports={'call': dict(method=TOKEN, entryPoint='@' + TOKEN + '@')})
    emitter.report.append(entry)
    emitter.wrappers[len(emitter.swift)] = TOKEN, entry, row['introduced'] if row['status'] == 'introduced-later' else None
    emitter.swift.append(SWIFT)
    emitter.managed.append(CS)


def audit(functions, linked, rows):
    found = {}
    for row in rows:
        if row['module'] != 'UIKit' or row['id'] != MAIN:
            continue
        entry = row['imports']['call']['entryPoint']
        native = '$s' + MAIN[2:]
        body = functions.get(entry, '')
        references = re.findall(r'(%\d+) = function_ref @(\S+) : ', body)
        refs = [index for index, name in references if name == native]
        if (entry not in linked or len(refs) != 1 or not re.search(r'\bapply ' + refs[0] + '<', body)):
            raise ValueError('Expected UIApplicationDelegate.main dispatch')
        found['UIKit:' + MAIN] = dict(applicationCall=dict(entryPoint=entry, target=native))
    return found


def verify(records, declarations):
    key = 'UIKit:' + MAIN
    if key not in records:
        return
    row, source = records[key], declarations[key]
    entry = row['imports']['call']
    if (source['declaration'].strip() != DECLARATION or row['name'] != NAME or row['managed'] != MEMBER or
            entry['method'] != TOKEN or
            source.get('applicationCall') != dict(entryPoint=entry['entryPoint'], target='$s' + MAIN[2:])):
        raise ValueError('Invalid UIApplicationDelegate.main dispatch')
