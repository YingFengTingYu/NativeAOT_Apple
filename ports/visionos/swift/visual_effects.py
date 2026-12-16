"""SwiftUI layout effects with a fixed native return type and dynamic numeric values."""
CALLBACKS = {
    '@Sendable (EmptyVisualEffect, GeometryProxy) -> some VisualEffect': ('Func<GeometryProxy, VisualEffectValues>', 1),
    '@Sendable (EmptyVisualEffect, GeometryProxy3D) -> some VisualEffect': ('Func<GeometryProxy3D, VisualEffectValues>', 2),
    '@Sendable (EmptyVisualEffect, ScrollTransitionPhase) -> some VisualEffect': ('Func<ScrollTransitionPhase, VisualEffectValues>', 3),
    '(EmptyHoverEffectContent, Bool, GeometryProxy) -> some HoverEffectContent': ('Func<bool, GeometryProxy, HoverEffectValues>', 4),
}
CONFIG = 'ScrollTransitionConfiguration'
SIGNATURES = {
    'View.visualEffect(_:)': (1, []),
    'View.visualEffect3D(_:)': (2, []),
    'View.scrollTransition(_:axis:transition:)': (3, [CONFIG, 'Axis?']),
    'View.scrollTransition(topLeading:bottomTrailing:axis:transition:)': (3, [CONFIG, CONFIG, 'Axis?']),
    'View.hoverEffect(in:isEnabled:body:)': (4, ['HoverEffectGroup?', 'Bool']),
}


def lower(row):
    if (row['name'] == 'View.onScrollTargetVisibilityChange(idType:threshold:_:)' and row['kind'] == 'method'
            and row['parameters'] == ['ID.Type', 'Double', '([ID]) -> Void'] and row['generic']
            and row['declaration'].strip() == 'nonisolated func onScrollTargetVisibilityChange<ID>(idType: ID.Type, '
            'threshold: Double = 0.5, _ action: @escaping ([ID]) -> Void) -> some View where ID : Hashable'):
        return dict(row, generic=False, parameters=['Double', 'AnyView'], visible_ids=True)
    if row['name'] not in SIGNATURES or row['result'] != 'some View' or row['kind'] != 'method' or not row['generic']:
        return row
    operation, before = SIGNATURES[row['name']]
    parameters = row['parameters']
    if not parameters or parameters[:-1] != before or parameters[-1] not in CALLBACKS:
        return row
    managed, actual = CALLBACKS[parameters[-1]]
    if operation != actual or not row['declaration'].strip().endswith('@escaping ' + parameters[-1] + ') -> some View'):
        return row
    return dict(row, generic=False, parameters=before + ['AnyView'], effect=(managed, operation))


def closure(operation, handle):
    capture = f'[callback = vsbBorrow({handle}, VSBEffect.self).value]'
    if operation == 4:
        return ('{ ' + capture + ' effect, active, proxy in let v = callback.read(active ? 5 : 4, proxy); '
                'return effect.scaleEffect(x: v.scaleX, y: v.scaleY).rotationEffect(.degrees(v.rotation))'
                '.offset(x: v.x, y: v.y).opacity(v.opacity) }')
    return '{ ' + capture + f' in callback.visual($0, {operation}, $1) }}'
