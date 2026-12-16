"""Synchronous SwiftUI modifiers with an escaping async action."""
PARAMETERS = {
    'ViewTaskPriority': 'ViewTaskPriority',
    'ViewTaskExecutor': 'ViewTaskExecutor',
    'ViewAsyncAction': 'Func<global::System.Threading.CancellationToken, global::System.Threading.Tasks.Task>',
}


def lower(row):
    if row['kind'] != 'method' or row['path'][0] != 'View' or row['result'] != 'some View':
        return row
    params = row['parameters']
    name = row['name']
    decl = row['declaration'].strip().removeprefix('@export(implementation) ')
    if (name == 'View.refreshable(action:)' and params == ['@Sendable () async -> Void'] and
            decl == 'nonisolated func refreshable(action: @escaping @Sendable () async -> Void) -> some View'):
        args = []
    elif name.startswith('View.task('):
        keyed = name.startswith('View.task(id:')
        custom = 'executorPreference:' in name
        labels = ('id:' if keyed else '') + 'name:' + ('executorPreference:' if custom else '')
        action = 'action:' if custom and not keyed else '_:'
        if name != f'View.task({labels}priority:file:line:{action})':
            return row
        arguments = (['id: T'] if keyed else []) + ['name: String? = nil']
        if custom:
            arguments.append('executorPreference taskExecutor: any TaskExecutor')
        label = 'action' if custom and not keyed else '_ action'
        arguments.extend(['priority: TaskPriority = .userInitiated', 'file: String = #fileID', 'line: Int = #line',
                          label + ': sending @escaping @isolated(any) () async -> Void'])
        header = 'nonisolated func task' + ('<T>' if keyed else '')
        signature = header + '(' + ', '.join(arguments) + ') -> some View' + (' where T : Equatable' if keyed else '')
        expected = (['T'] if keyed else []) + ['String?'] + (['any TaskExecutor'] if custom else [])
        if decl != signature or params != expected + ['TaskPriority', 'String', 'Int', '@isolated(any) () async -> Void']:
            return row
        args = (['String'] if keyed else []) + ['String?'] + (['ViewTaskExecutor'] if custom else [])
        args += ['ViewTaskPriority', 'String', 'Int']
    else:
        return row
    # The modifier returns immediately. Only its last argument suspends.
    return dict(row, parameters=args + ['ViewAsyncAction'], generic=False, view_task=True,
                declaration=decl.replace(' async -> Void', ' -> Void').replace('@isolated(any) ', ''))
