"""Use the Symbols graph's marker protocols for SwiftUI symbol effects and transitions."""
from pathlib import Path
import re
import subprocess
import tempfile

from emit import managed_name
from symbols import version
from view_protocols import append_box

BASE = 'SymbolEffect'
ACTIVE = 'IndefiniteSymbolEffect'
VALUE = 'DiscreteSymbolEffect'
TRANSITION = 'TransitionSymbolEffect'
CONTENT = 'ContentTransitionSymbolEffect'

# Each generic argument is opened on the Swift side. In particular, a content
# transition is not interchangeable with a view transition or a discrete effect.
SELECTORS = {
    'View.symbolEffect(_:options:isActive:)': (
        ACTIVE, 'AnyView', 'SymbolEffect', 'vsbsymbolactive',
        '@export(implementation) nonisolated func symbolEffect<T>(_ effect: T, options: SymbolEffectOptions = '
        '.default, isActive: Bool = true) -> some View where T : IndefiniteSymbolEffect, T : SymbolEffect'),
    'View.symbolEffect(_:options:value:)': (
        VALUE, 'AnyView', 'SymbolEffect', 'vsbsymbolvalue',
        '@export(implementation) nonisolated func symbolEffect<T, U>(_ effect: T, options: SymbolEffectOptions = '
        '.default, value: U) -> some View where T : DiscreteSymbolEffect, T : SymbolEffect, U : Equatable'),
    'Transition.symbolEffect(_:options:)': (
        TRANSITION, 'SymbolEffectTransition', 'CreateSymbolEffect', 'vsbsymboltransition',
        '@MainActor @export(implementation) @preconcurrency static func symbolEffect<T>(_ effect: T, '
        'options: SymbolEffectOptions = .default) -> SymbolEffectTransition where T : SymbolEffect, T : TransitionSymbolEffect'),
    'SymbolEffectTransition.init(effect:options:)': (
        TRANSITION, 'SymbolEffectTransition', 'CreateEffectOptions', 'vsbsymbolinit',
        '@MainActor @export(implementation) @preconcurrency init<T>(effect: T, options: SymbolEffectOptions) '
        'where T : SymbolEffect, T : TransitionSymbolEffect'),
    'ContentTransition.symbolEffect(_:options:)': (
        CONTENT, 'ContentTransition', 'CreateSymbolEffect', 'vsbsymbolcontent',
        'static func symbolEffect<T>(_ effect: T, options: SymbolEffectOptions = .default) -> ContentTransition '
        'where T : ContentTransitionSymbolEffect, T : SymbolEffect'),
}


def factories(rows, types):
    owners = {r['id']: r['name'] for r in rows if r['name'] in types and BASE in r.get('effect_protocols', ())}
    result = {}
    for row in rows:
        owner = owners.get(row.get('concrete_self'))
        if (owner and row['kind'] == 'type.property' and row['path'][0] == BASE and row['result'] == owner
                and row['status'] in ('available', 'introduced-later')):
            result.setdefault(owner, {BASE: []})[BASE].append(row['path'][-1])
    return result


def report(emitter, row, module, member, token):
    emitter.report.append(dict(module=module, name=row['name'], id=row['id'], status='swift-wrapper',
                               managed=f'SwiftBindings.{module}.{member}',
                               imports={'call': dict(method=token, entryPoint='@' + token + '@')}))


def conformances(rows, types):
    declared = {r['name'] for r in rows if r['kind'] == 'protocol' and r['status'] == 'available'}
    result = {}
    for protocol in (BASE, ACTIVE, VALUE, TRANSITION, CONTENT):
        concrete = [r for r in rows if r['name'] in types and r['status'] in ('available', 'introduced-later')
                    and {BASE, protocol}.issubset(r.get('effect_protocols', ()))]
        if not concrete or protocol not in declared:
            raise ValueError('Missing Symbols protocol or unconditional conformances for ' + protocol)
        result[protocol] = sorted(concrete, key=lambda r: r['name'])
    return result


def probe_conformances(target, groups):
    # The graph's conformsTo edges omit independent deployment floors.
    # Check the exact type / marker pairs at their type's minimum in Swift 6.
    lines = ['import Symbols']
    checks = {}
    for protocol, types in groups.items():
        if protocol == BASE:
            continue
        lines.append(f'func requires{protocol}<T: Symbols.{protocol} & Symbols.SymbolEffect>(_ type: T.Type) {{}}')
        for row in types:
            name = row['name']
            minimum = row['introduced'] if row['status'] == 'introduced-later' else target.minimum
            lines.append(f'@available(visionOS {minimum}, *) func check{len(checks)}() {{ '
                         f'requires{protocol}(Symbols.{name}.self) }}')
            checks[len(lines)] = name, protocol, minimum
    limits = {}
    with tempfile.TemporaryDirectory() as work:
        probe = Path(work) / 'EffectConformances.swift'
        command = ['xcrun', 'swiftc', '-swift-version', '6', '-typecheck', '-parse-as-library',
                   '-diagnostic-style', 'llvm', '-no-color-diagnostics', *target.flags, probe]
        for attempt in range(2):
            probe.write_text('\n'.join(lines) + '\n')
            result = subprocess.run(command, text=True, capture_output=True)
            if not result.returncode:
                return limits
            if attempt:
                break
            for line in result.stderr.splitlines():
                match = re.search(r"EffectConformances\.swift:(\d+):\d+: error: conformance of '([^']+)' "
                                  r"to '([^']+)' is only available in visionOS ([0-9.]+) or newer", line)
                if not match or int(match[1]) not in checks:
                    continue
                index = int(match[1])
                name, protocol, minimum = checks[index]
                if (name, protocol) != (match[2], match[3]) or version(match[4]) <= version(minimum):
                    raise ValueError('Unexpected Symbols conformance diagnostic: ' + line)
                limits[name, protocol] = match[4]
                lines[index - 1] = lines[index - 1].replace('visionOS ' + minimum, 'visionOS ' + match[4])
            if not limits:
                break
    raise ValueError('Unable to confirm Symbols conformances: ' + result.stderr[:1000])


def append_protocols(emitter, rows, types, target):
    groups = conformances(rows, types)
    limits = probe_conformances(target, groups)
    emitter.managed.append('namespace SwiftBindings.Symbols {')
    append_box(emitter, 'Symbols', BASE, {managed_name(r['name']) for r in groups[BASE]})
    for protocol, concrete in groups.items():
        if protocol == BASE:
            continue
        # A Swift marker has no runtime witness. Recover only the concrete
        # storage types with unconditional conformances in the active SDK.
        emitter.managed.append(f'public interface I{protocol} : ISymbolEffect {{ internal SwiftHandle {protocol}Handle {{ get; }} }}')
        casts = []
        for row in concrete:
            alias = managed_name(row['name'])
            floor = limits.get((row['name'], protocol))
            if not floor and row['status'] == 'introduced-later':
                floor = row['introduced']
            guard = f'#available(visionOS {floor}, *), ' if floor else ''
            verify = 'global::VisionOS.Platform.Require(%d, %d, %d); ' % version(floor) if floor else ''
            emitter.managed.append(f'''public sealed partial class {alias} : I{protocol} {{
    SwiftHandle I{protocol}.{protocol}Handle {{ get {{ {verify}return Handle; }} }}
}}''')
            casts.append(f"    if {guard}let box = storage as? VSBStorage<Symbols.{row['name']}> {{ return box.value }}")
        emitter.swift.append(f'''private func vsb{protocol}(_ raw: UnsafeMutableRawPointer) -> any Symbols.{protocol} & Symbols.SymbolEffect {{
    let storage = Unmanaged<AnyObject>.fromOpaque(raw).takeUnretainedValue()
{chr(10).join(casts)}
    preconditionFailure("Expected a registered {protocol}")
}}''')
    row, = [r for r in rows if r['name'] == 'SymbolEffect.configuration' and r['status'] == 'available'
            and r['declaration'].strip() == 'var configuration: SymbolEffectConfiguration { get }']
    emitter.swift.append('''public func vsbsymbolconfiguration(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbSymbolEffect(raw).configuration)
}''')
    emitter.managed.append('''public static class SymbolEffect {
    [DllImport("__Internal", EntryPoint = "@vsbsymbolconfiguration@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint vsbsymbolconfiguration(SwiftHandle effect);
    public static SymbolEffectConfiguration GetConfiguration(this ISymbolEffect effect) {
        ArgumentNullException.ThrowIfNull(effect);
        return new SymbolEffectConfiguration(vsbsymbolconfiguration(effect.SymbolEffectHandle));
    }
}
}''')
    report(emitter, row, 'Symbols', 'SymbolEffect.GetConfiguration', 'vsbsymbolconfiguration')


def append_modifiers(emitter, rows):
    for name, (protocol, owner, method, token, signature) in SELECTORS.items():
        matches = [r for r in rows if r['name'] == name and r['status'] == 'available' and r['generic']
                   and r['declaration'].strip() == signature]
        if len(matches) != 1:
            raise ValueError('Missing or ambiguous SwiftUI symbol effect: ' + name)
        row, = matches
        view = owner == 'AnyView'
        native = ['_ raw: UnsafeMutableRawPointer'] if view else []
        abi = ['SwiftHandle view'] if view else []
        calls = ['Handle'] if view else []
        native += ['_ effect: UnsafeMutableRawPointer', '_ options: UnsafeMutableRawPointer?']
        abi += ['SwiftHandle effect', 'SwiftHandle options']
        args = ['global::SwiftBindings.Symbols.I' + protocol + ' effect']
        calls += ['effect.' + protocol + 'Handle', 'options?.Handle ?? SwiftHandle.Nil']
        effect = 'vsb' + protocol + '(effect)'
        options = 'options: settings'
        if view:
            if protocol == ACTIVE:
                native.append('_ active: UInt8')
                abi.append('byte active')
                args.append('bool isActive = true')
                calls.append('isActive ? (byte)1 : (byte)0')
                trigger = 'isActive: active != 0'
            else:
                native.append('_ value: Int')
                abi.append('nint value')
                args.append('nint value')
                calls.append('value')
                trigger = 'value: value'
            expression = (f'SwiftUI.AnyView(vsbBorrow(raw, SwiftUI.AnyView.self).value.symbolEffect('
                          f'{effect}, {options}, {trigger}))')
        elif row['kind'] == 'init':
            expression = f'SwiftUI.SymbolEffectTransition(effect: {effect}, {options})'
        else:
            expression = f'SwiftUI.{owner}.symbolEffect({effect}, {options})'
        emitter.swift.append(f'''@MainActor public func {token}({", ".join(native)}) -> UnsafeMutableRawPointer {{
    let settings = options.map {{ vsbBorrow($0, Symbols.SymbolEffectOptions.self).value }} ?? .default
    return vsbRetain({expression})
}}''')
        args.append('global::SwiftBindings.Symbols.SymbolEffectOptions? options = null')
        static = '' if view else 'static '
        emitter.managed.append(f'''namespace SwiftBindings.SwiftUI {{
public sealed partial class {owner} {{
    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {token}({", ".join(abi)});
    public {static}{owner} {method}({", ".join(args)}) {{
        global::UIKit.MainThread.VerifyAccess();
        ArgumentNullException.ThrowIfNull(effect);
        return new {owner}({token}({", ".join(calls)}));
    }}
}}
}}''')
        report(emitter, row, 'SwiftUI', owner + '.' + method, token)
