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


def append(emitter, by_name, selection):
    observed_template = (HERE / 'ValueBinding.swift').read_text()
    live_template = (HERE / 'LiveBinding.swift').read_text()
    managed = (HERE / 'ValueBinding.cs.in').read_text()
    emitter.swift.append((HERE / 'LiveState.swift').read_text())
    for typ, key in (VALUES | LIVE).items():
        swift = live_template if typ in LIVE else observed_template
        row, = by_name.get(typ, ())
        if typ not in selection or row['kind'] not in ('enum', 'struct'):
            raise ValueError(f'Missing SwiftUI value type {typ}')
        attr = annotation = guard = ''
        if row['status'] == 'introduced-later':
            floor = version(row['introduced'])
            number = '.'.join(map(str, floor if floor[2] else floor[:2]))
            attr = f'@available(visionOS {number}, *)\n'
            annotation = f'    [global::System.Runtime.Versioning.SupportedOSPlatform("visionos{number}")]\n'
            guard = 'global::VisionOS.Platform.Require(' + ', '.join(map(str, floor)) + ');\n            '
        emitter.swift.append(swift.replace('@VALUE@', typ).replace('@KEY@', key).replace('@AVAILABILITY@', attr))
        adopt = f'        internal {typ}Binding(nint retained) => Handle = new SwiftHandle(retained);\n' if typ in LIVE else ''
        emitter.managed.append(managed.replace('@VALUE@', typ).replace('@KEY@', key).replace('@ADOPT@', adopt)
                               .replace('@AVAILABILITY@', annotation).replace('@GUARD@', guard))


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
