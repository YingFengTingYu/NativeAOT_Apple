"""Project SwiftUI's generic attribute scope, formatting and drawing overloads."""
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
FORMAT = 'View.attributedTextFormattingDefinition(_:)'
RENDER = 'View.textRenderer(_:)'
METHODS = {
    'nonisolated func attributedTextFormattingDefinition<D>(_ definition: D) -> some View where D : AttributedTextFormattingDefinition':
        (FORMAT, 'vsbformatdefinition', 'AttributedTextFormattingDefinition'),
    'nonisolated func attributedTextFormattingDefinition<S>(_ scope: S.Type) -> some View where S : AttributeScope':
        (FORMAT, 'vsbformatscope', 'AttributedTextFormattingScope'),
    'nonisolated func attributedTextFormattingDefinition<S>(_ path: KeyPath<AttributeScopes, S.Type>) -> some View where S : AttributeScope':
        (FORMAT, 'vsbformatpath', 'AttributedTextFormattingPath'),
    'nonisolated func textRenderer<T>(_ renderer: T) -> some View where T : TextRenderer':
        (RENDER, 'vsbtextrenderer', 'TextRenderer'),
}


def append(emitter, rows):
    template = HERE / 'adapters/TextRendering'
    managed = template.with_suffix('.cs.in').read_text()
    base, *parts = re.split(r'^// wrapper:(vsb\w+)\n', template.with_suffix('.swift').read_text(), flags=re.M)
    wrappers = dict(zip(parts[::2], parts[1::2]))
    selected = {}
    for decl, (name, token, method) in METHODS.items():
        matches = [r for r in rows if r['kind'] == 'method' and r['name'] == name
                   and r['status'] in ('available', 'introduced-later')
                   and r['declaration'].strip().removeprefix('@export(implementation) ') == decl]
        if len(matches) != 1:
            raise ValueError('Expected exactly one SwiftUI text modifier: ' + decl)
        row, = matches
        if (token not in wrappers or 'public func ' + token + '(' not in wrappers[token]
                or managed.count('@' + token + '@') != 1 or 'public AnyView ' + method + '(' not in managed):
            raise ValueError('Incomplete SwiftUI text wrapper ' + token)
        selected[token] = row, method
    if set(wrappers) != set(selected):
        raise ValueError('Unexpected text renderer wrapper')
    for marker, token in (('format', 'vsbformatdefinition'), ('render', 'vsbtextrenderer')):
        row = selected[token][0]
        availability = '@available(visionOS @' + marker + '@, *)'
        base = base.replace(availability, f"@available(visionOS {row['introduced']}, *)"
                            if row['status'] == 'introduced-later' else '')
    emitter.swift.append(base)
    emitter.managed.append(managed)
    for token, (row, method) in selected.items():
        links = {'call': dict(method=token, entryPoint='@' + token + '@')}
        entry = dict(module='SwiftUI', name=row['name'], id=row['id'], status='swift-wrapper',
                     managed='SwiftBindings.SwiftUI.AnyView.' + method, imports=links)
        minimum = row['introduced'] if row['status'] == 'introduced-later' else None
        emitter.report.append(entry)
        emitter.wrappers[len(emitter.swift)] = (token, entry, minimum)
        emitter.swift.append(wrappers[token])
