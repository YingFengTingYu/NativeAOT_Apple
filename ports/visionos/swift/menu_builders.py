"""Project SwiftUI toolbar and command builders over concrete item or menu content."""

BUILDERS = {
    'View.toolbar(content:)': (
        'nonisolated func toolbar<Content>(@ContentBuilder content: () -> Content) -> some View '
        'where Content : ToolbarContent',
        ['ToolbarItemPlacement', 'AnyView'],
        ' { SwiftUI.ToolbarItem(placement: input0) { input1 } }'),
    'View.toolbar(id:content:)': (
        'nonisolated func toolbar<Content>(id: String, @ContentBuilder content: () -> Content) -> some View '
        'where Content : CustomizableToolbarContent',
        ['String', 'String', 'ToolbarItemPlacement', 'AnyView'],
        '(id: input0) { SwiftUI.ToolbarItem(id: input1, placement: input2) { input3 } }'),
    'View.contentToolbar(for:content:)': (
        'nonisolated func contentToolbar<Content>(for placement: ContentToolbarPlacement, '
        '@ToolbarContentBuilder content: () -> Content) -> some View where Content : ToolbarContent',
        ['ContentToolbarPlacement', 'ToolbarItemPlacement', 'AnyView'],
        '(for: input0) { SwiftUI.ToolbarItem(placement: input1) { input2 } }'),
    **{'Scene.' + name + '(content:)': (
        f'nonisolated func {name}<Content>(@ContentBuilder content: () -> Content) -> some Scene '
        'where Content : Commands',
        ['String', 'AnyView'], ' { SwiftUI.CommandMenu(input0) { input1 } }')
        for name in ('commands', 'commandsReplaced')},
}


def lower(row, types):
    if not row['generic'] or row['kind'] != 'method' or row['name'] not in BUILDERS:
        return row
    signature, inputs, call = BUILDERS[row['name']]
    if row['declaration'].strip() != signature:
        return row
    if not (set(inputs) - {'String'}) <= set(types):
        return row
    return dict(row, generic=False, parameters=inputs, menu_builder=call)
