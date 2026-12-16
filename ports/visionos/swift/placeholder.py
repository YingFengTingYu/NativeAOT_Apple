"""Lower placeholder builders and concrete ViewModifier bodies without erasing the overload."""
BUILDER = '(PlaceholderContentView<Self>) -> V'
RESULT = ' -> some View where V : View'
TRANSFORM = '(inout Transaction) -> Void'
MODIFIER = 'nonisolated func modifier<T>(_ modifier: T) -> ModifiedContent<Self, T>'
SIGNATURES = {
    'View.animation(_:body:)': (
        'nonisolated func animation<V>(_ animation: Animation?, @ContentBuilder body: ' + BUILDER + ')' + RESULT,
        ['Animation?']),
    'View.transaction(_:body:)': (
        'nonisolated func transaction<V>(_ transform: @escaping ' + TRANSFORM + ', @ContentBuilder body: '
        + BUILDER + ')' + RESULT, [TRANSFORM]),
    'View.accessibilityLabel(content:)': (
        'nonisolated func accessibilityLabel<V>(@ContentBuilder content: ' + BUILDER + ')' + RESULT, []),
}


def modifier(row):
    return (row['name'] == 'View.modifier(_:)' and row['kind'] == 'method' and row['parameters'] == ['T']
            and row['declaration'].strip() == MODIFIER and row['result'] == 'ModifiedContent<Self, T>')


def lower(row):
    if (row['name'] == 'View.buttonStyle(_:)' and row['kind'] == 'method' and row['parameters'] == ['S']
            and row['declaration'].strip() == 'nonisolated func buttonStyle<S>(_ style: S) -> some View where S : ButtonStyle'):
        return dict(row, generic=False, parameters=['ButtonStyleConfiguration'], button_style=True)
    if modifier(row):
        return dict(row, parameters=['AnyView'], result='some View', generic=False, custom_modifier=True)
    if row['kind'] != 'method' or row['name'] not in SIGNATURES or not row['generic'] or row['result'] != 'some View':
        return row
    signature, before = SIGNATURES[row['name']]
    if row['parameters'] != before + [BUILDER] or row['declaration'].strip() != signature:
        return row
    edit = before == [TRANSFORM]
    return dict(row, generic=False, trigger=edit, parameters=(['TriggerTransaction'] if edit else before) + ['AnyView'],
                content_builders=(len(before),), placeholder=len(before))
