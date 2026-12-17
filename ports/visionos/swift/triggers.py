"""Bind Equatable triggers to String while preserving overloads and effects."""
# Only change a generic argument when it occurs in a supported role. In
# particular a callback receiving two values must not lose its old value.
CALLBACKS = {
    'TriggerDragIDs': ('Func<string[]>', 'dragIDs'),
    'TriggerReorder': ('Action<TextReorderChange>', 'reorder'),
    'TriggerReorderGroup': ('Action<TextReorderChange>', 'reorderGroup'),
    'TriggerDropConfiguration': ('Func<DropSession, DropConfiguration>', 'configureDrop'),
    'TriggerSelectionMenu': ('Func<string[], View>', 'selectionMenu'),
    'TriggerPrimary?': ('Action<string[]>?', 'selectionPrimary'),
    'TriggerDropPoint': ('Func<string[], global::CoreGraphics.CGPoint, bool>', 'dropAtPoint'),
    'TriggerDropTargeted': ('Action<bool>', 'dropTargeted'),
    'TriggerDropSession': ('Action<string[], DropSession>', 'dropInSession'),
    'TriggerActivity': ('Action<global::Foundation.NSUserActivity>', 'activity'),
    'TriggerElement': ('Action<string, global::Foundation.NSUserActivity>', 'element'),
    'TriggerAction': ('Action', 'perform'),
    'TriggerPair': ('Action<string, string>', 'changed'),
    'TriggerPredicate': ('Func<string, string, bool>', 'condition'),
    'TriggerFeedback': ('Func<SensoryFeedback?>', 'feedback'),
    'TriggerPairFeedback': ('Func<string, string, SensoryFeedback?>', 'pairFeedback'),
    'TriggerTransaction': ('Action<Transaction>', 'edit'),
}


def lower(row):
    if row['kind'] != 'method' or len(row['path']) != 2 or row['path'][0] not in ('View', 'Scene'):
        return row
    parent, selector = row['path']
    if row['result'] != 'some ' + parent:
        return row
    decl = row['declaration'].strip().removeprefix('@export(implementation) ')
    params = row['parameters']
    if selector == 'onChange(of:initial:_:)' and params[:2] == ['V', 'Bool'] and len(params) == 3:
        kind = {'() -> Void': 'TriggerAction', '(V, V) -> Void': 'TriggerPair'}.get(params[2])
        if kind and decl == (f'nonisolated func onChange<V>(of value: V, initial: Bool = false, _ action: @escaping '
                             f'{params[2]}) -> some {parent} where V : Equatable'):
            return dict(row, generic=False, parameters=['String', 'Bool', kind], trigger=True)
    if parent != 'View':
        return row
    activity = '(NSUserActivity) -> ()'
    if (selector == 'onContinueUserActivity(_:perform:)' and params == ['String', activity] and
            decl == 'nonisolated func onContinueUserActivity(_ activityType: String, perform action: @escaping ' + activity + ') -> some View'):
        return dict(row, parameters=['String', 'TriggerActivity'], trigger=True)
    if (selector == 'userActivity(_:isActive:_:)' and params == ['String', 'Bool', activity] and
            decl == 'nonisolated func userActivity(_ activityType: String, isActive: Bool = true, _ update: @escaping ' + activity + ') -> some View'):
        return dict(row, parameters=['String', 'Bool', 'TriggerActivity'], trigger=True)
    if (selector == 'userActivity(_:element:_:)' and params == ['String', 'P?', '(P, NSUserActivity) -> ()'] and
            decl == ('nonisolated func userActivity<P>(_ activityType: String, element: P?, '
                     '_ update: @escaping (P, NSUserActivity) -> ()) -> some View')):
        return dict(row, parameters=['String', 'String?', 'TriggerElement'], generic=False, trigger=True)
    if (selector == 'animation(_:value:)' and params == ['Animation?', 'V'] and
            decl == 'nonisolated func animation<V>(_ animation: Animation?, value: V) -> some View where V : Equatable'):
        return dict(row, generic=False, parameters=['Animation?', 'String'])
    if (selector == 'scrollIndicatorsFlash(trigger:)' and params == ['some Equatable'] and
            decl == 'nonisolated func scrollIndicatorsFlash(trigger value: some Equatable) -> some View'):
        return dict(row, generic=False, parameters=['String'])
    edit = '(inout Transaction) -> Void'
    if ((selector == 'transaction(_:)' and params == [edit] and
         decl == f'nonisolated func transaction(_ transform: @escaping {edit}) -> some View') or
        (selector == 'transaction(value:_:)' and params == ['some Equatable', edit] and
         decl == f'nonisolated func transaction(value: some Equatable, _ transform: @escaping {edit}) -> some View')):
        args = ['String'] if len(params) == 2 else []
        return dict(row, generic=False, parameters=args + ['TriggerTransaction'], trigger=True)
    if not (decl.startswith('nonisolated func sensoryFeedback<T>(') and decl.endswith(' -> some View where T : Equatable')):
        return row
    if selector == 'sensoryFeedback(_:trigger:)' and params == ['SensoryFeedback', 'T']:
        return dict(row, generic=False, parameters=['SensoryFeedback', 'String'])
    if selector == 'sensoryFeedback(_:trigger:condition:)' and params == ['SensoryFeedback', 'T', '(T, T) -> Bool']:
        return dict(row, generic=False, parameters=['SensoryFeedback', 'String', 'TriggerPredicate'], trigger=True)
    if selector == 'sensoryFeedback(trigger:_:)' and len(params) == 2 and params[0] == 'T':
        kind = {'() -> SensoryFeedback?': 'TriggerFeedback', '(T, T) -> SensoryFeedback?': 'TriggerPairFeedback'}.get(params[1])
        if kind:
            return dict(row, generic=False, parameters=['String', kind], trigger=True)
    return row
