"""Specialize SwiftUI PreferenceKey while preserving each exact modifier signature."""

CALLBACKS = {
    'PreferenceEdit': ('Action<ViewPreferences>', 'editPreferences'),
    'PreferenceRead': ('Action<ViewPreferences>', 'observePreferences'),
    'AnchorEdit': ('Action<ViewPreferences, PreferenceAnchor>', 'editAnchors'),
    'AnchorCreate': ('Action<ViewPreferences, PreferenceAnchor>', 'makeAnchors'),
}

# SDK parameter spellings, the full generic declaration and the projected role.
MODIFIERS = {
    'preference(key:value:)': (
        ['K.Type', 'K.Value'],
        'preference<K>(key: K.Type = K.self, value: K.Value) -> some View where K : PreferenceKey',
        'ViewPreferences'),
    'onPreferenceChange(_:perform:)': (
        ['K.Type', '(K.Value) -> Void'],
        'onPreferenceChange<K>(_ key: K.Type = K.self, perform action: @escaping (K.Value) -> Void) '
        '-> some View where K : PreferenceKey, K.Value : Equatable',
        'PreferenceRead'),
    'transformPreference(_:_:)': (
        ['K.Type', '(inout K.Value) -> Void'],
        'transformPreference<K>(_ key: K.Type = K.self, _ callback: @escaping (inout K.Value) -> Void) '
        '-> some View where K : PreferenceKey',
        'PreferenceEdit'),
    'anchorPreference(key:value:transform:)': (
        ['K.Type', 'Anchor<A>.Source', '(Anchor<A>) -> K.Value'],
        'anchorPreference<A, K>(key _: K.Type = K.self, value: Anchor<A>.Source, transform: @escaping '
        '(Anchor<A>) -> K.Value) -> some View where K : PreferenceKey',
        'AnchorCreate'),
    'transformAnchorPreference(key:value:transform:)': (
        ['K.Type', 'Anchor<A>.Source', '(inout K.Value, Anchor<A>) -> Void'],
        'transformAnchorPreference<A, K>(key _: K.Type = K.self, value: Anchor<A>.Source, transform: @escaping '
        '(inout K.Value, Anchor<A>) -> Void) -> some View where K : PreferenceKey',
        'AnchorEdit'),
}

for name in ('backgroundPreferenceValue', 'overlayPreferenceValue', 'spatialOverlayPreferenceValue'):
    alignment = 'Alignment3D' if name.startswith('spatial') else 'Alignment'
    if alignment == 'Alignment':
        MODIFIERS[name + '(_:_:)'] = (
            ['Key.Type', '(Key.Value) -> T'],
            name + '<Key, T>(_ key: Key.Type = Key.self, @ContentBuilder _ transform: @escaping (Key.Value) -> T) '
            '-> some View where Key : PreferenceKey, T : View', 'PreferenceBuilder')
    MODIFIERS[name + '(_:alignment:_:)'] = (
        ['K.Type', alignment, '(K.Value) -> V'],
        name + f'<K, V>(_ key: K.Type, alignment: {alignment} = .center, @ContentBuilder _ transform: @escaping '
        '(K.Value) -> V) -> some View where K : PreferenceKey, V : View', 'PreferenceBuilder')


def lower(row):
    if row['kind'] != 'method' or len(row['path']) != 2 or row['path'][0] != 'View' or row['result'] != 'some View':
        return row
    spec = MODIFIERS.get(row['path'][-1])
    if not spec:
        return row
    types, decl, role = spec
    if (types != row['parameters'] or row['declaration'].strip().removeprefix('@export(implementation) ')
            != 'nonisolated func ' + decl):
        return row
    args = [types[1], role] if role == 'PreferenceBuilder' and len(types) == 3 else [role]
    return dict(row, parameters=args, generic=False, preference=role)


def apply(callee, expr, role):
    if role == 'ViewPreferences':
        args = 'key: VSBPreferences.self, value: ' + expr[0]
    elif role in ('AnchorCreate', 'AnchorEdit'):
        args = 'key: VSBPreferences.self, value: .bounds, transform: ' + expr[0]
    elif role == 'PreferenceRead':
        args = 'VSBPreferences.self, perform: ' + expr[0]
    elif role == 'PreferenceEdit':
        args = 'VSBPreferences.self, ' + expr[0]
    elif role == 'PreferenceBuilder':
        # Omitting alignment lets Swift choose the other overload using its default.
        if len(expr) == 1:
            callee += '(_:_:)'
        alignment = 'alignment: ' + expr[0] + ', ' if len(expr) == 2 else ''
        args = 'VSBPreferences.self, ' + alignment + expr[-1]
    else:
        raise ValueError('Unexpected preference projection ' + role)
    return f'vsbRetain(SwiftUI.AnyView({callee}({args})))'
