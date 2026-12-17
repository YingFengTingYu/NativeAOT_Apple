"""Generate two-way SwiftUI bindings over boxed Equatable value types."""
from pathlib import Path

from symbols import version

HERE = Path(__file__).resolve().parent / 'adapters'
# Keep the original native entry points for PresentationDetentBinding.
VALUES = {'PresentationDetent': 'detent', 'ScrollPosition': 'scrollposition',
          'TabViewCustomization': 'tabviewcustomization'}
# These are actual SwiftUI.Binding<T> handles. An environment getter may
# return a binding owned by SwiftUI, with native read/write closures.
LIVE = {'EditMode': 'editmode', 'ToolbarLabelStyle': 'toolbarlabelstyle'}
LIVE_TYPES = {f'Binding<{typ}>{suffix}': (typ + 'Binding' + suffix, f'SwiftUI.Binding<SwiftUI.{typ}>')
              for typ in LIVE for suffix in ('', '?')}


def live(row):
    if (row['name'] == 'EnvironmentValues.editMode' and row['kind'] == 'property'
            and row['result'] == 'Binding<EditMode>?'
            and row['declaration'].strip() == 'var editMode: Binding<EditMode>? { get set }'):
        return dict(row, live_binding=row['result'])
    if (row['name'] == 'Scene.windowToolbarLabelStyle(_:)' and row['kind'] == 'method'
            and row['result'] == 'some Scene' and row['parameters'] == ['Binding<ToolbarLabelStyle>']
            and row['declaration'].strip() == 'nonisolated func windowToolbarLabelStyle(_ toolbarLabelStyle: '
                                             'Binding<ToolbarLabelStyle>) -> some Scene'):
        return dict(row, live_binding=row['parameters'][0])
    return row


def observed():
    return {f'Binding<{typ}>{suffix}': (typ + 'Binding' + suffix, f'VSBObservedState<SwiftUI.{typ}>')
            for typ in VALUES for suffix in ('', '?')}


def annotations(minimum):
    if not minimum:
        return '', '', ''
    floor = version(minimum)
    number = '.'.join(map(str, floor if floor[2] else floor[:2]))
    return (f'@available(visionOS {number}, *)\n',
            f'    [global::System.Runtime.Versioning.SupportedOSPlatform("visionos{number}")]\n',
            'global::VisionOS.Platform.Require(' + ', '.join(map(str, floor)) + ');\n            ')


def append_binding(emitter, key, binding, swift_type, managed_type, minimum, *, live=False, equal=None):
    attr, annotation, guard = annotations(minimum)
    template = 'LiveBinding.swift' if live else 'ValueBinding.swift'
    swift = (HERE / template).read_text()
    if not live:
        swift = swift.replace('@EQUALITY@', ', equal: ' + equal if equal else '')
    emitter.swift.append(swift.replace('SwiftUI.@VALUE@', swift_type).replace('@VALUE@', managed_type)
                         .replace('@KEY@', key).replace('@AVAILABILITY@', attr))
    managed = (HERE / 'ValueBinding.cs.in').read_text()
    adopt = f'        internal {binding}(nint retained) => Handle = new SwiftHandle(retained);\n' if live else ''
    emitter.managed.append(managed.replace('@VALUE@Binding', binding).replace('@VALUE@', managed_type)
                           .replace('@KEY@', key).replace('@ADOPT@', adopt)
                           .replace('@AVAILABILITY@', annotation).replace('@GUARD@', guard))


def append(emitter, by_name, selection):
    emitter.swift.append((HERE / 'LiveState.swift').read_text())
    for typ, key in (VALUES | LIVE).items():
        row, = by_name.get(typ, ())
        if typ not in selection or row['kind'] not in ('enum', 'struct'):
            raise ValueError(f'Missing SwiftUI value type {typ}')
        minimum = row['introduced'] if row['status'] == 'introduced-later' else None
        append_binding(emitter, key, typ + 'Binding', 'SwiftUI.' + typ, typ, minimum, live=typ in LIVE)


def scroll_position(row):
    """Use the same string identifiers as scroll targets, rows and Binding<String?>."""
    decl = row['declaration'].strip()
    if (row['kind'] == 'init' and row['parameters'][:1] == ['(some Hashable & Sendable).Type']
            and decl.startswith('init(idType: (some Hashable & Sendable).Type = Never.self')
            and decl.endswith(')') and row['name'].startswith('ScrollPosition.init(idType:')):
        return dict(row, parameters=row['parameters'][1:], generic=False, scroll_id_type=True)
    if (row['name'] in ('ScrollPosition.init(id:anchor:)', 'ScrollPosition.scrollTo(id:anchor:)')
            and row['parameters'] == ['some Hashable & Sendable', 'UnitPoint?']
            and decl.endswith('(id: some Hashable & Sendable, anchor: UnitPoint? = nil)')):
        return dict(row, parameters=['String', 'UnitPoint?'], generic=False)
    if (row['name'] == 'ScrollPosition.viewID(type:)'
            and decl == 'func viewID<T>(type: T.Type) -> T? where T : Hashable, T : Sendable'):
        return dict(row, parameters=[], result='String?', generic=False, scroll_text_id=True)
    return row


def customization(row):
    """Project Swift's labeled string subscripts as get/set pairs in C#."""
    if (row['name'] == 'TabViewCustomization.SectionCustomization.tabOrder'
            and row['kind'] == 'property' and row['result'] == '[String]?'
            and row['declaration'].strip() == 'var tabOrder: [String]? { get }'):
        return dict(row, optional_labels=True)
    if row['kind'] == 'subscript' and row['parameters'] == ['String']:
        for label in ('section', 'tab'):
            typ = 'TabViewCustomization.' + label.title() + 'Customization'
            if (row['name'] == f'TabViewCustomization.subscript({label}:)' and row['result'] == typ
                    and row['declaration'].strip() == f'subscript({label} id: String) -> {typ} {{ get set }}'):
                return dict(row, kind='property', keyed=label)
    return row
