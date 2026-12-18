"""A concrete SwiftUI accessibility attachment that remains typed when chained."""

ALIAS = 'AccessibilityView'
NATIVE = 'ModifiedContent<AnyView, AccessibilityAttachmentModifier>'
RESULT = 'ModifiedContent<Content, Modifier>'
FACTORY = 'AnyView.WithAccessibilityLabel'
CONDITION = dict(kind='sameType', lhs='Modifier', rhs='AccessibilityAttachmentModifier',
                 rhsPrecise='s:7SwiftUI31AccessibilityAttachmentModifierV')
BASE = [dict(name='Content', index=0, depth=0), dict(name='Modifier', index=1, depth=0)]


def specialization(symbol):
    extension = symbol.get('swiftExtension', {})
    if (extension.get('extendedModule') != 'SwiftUICore' or extension.get('typeKind') != 'swift.struct'
            or extension.get('constraints') != [CONDITION]):
        return None
    generic = symbol.get('swiftGenerics', {})
    result = dict(Content='AnyView', Modifier='AccessibilityAttachmentModifier')
    if generic.get('parameters') == BASE and generic.get('constraints') == [CONDITION]:
        return result
    for var in ('S', 'V', 'some StringProtocol'):
        params = [] if var.startswith('some ') else [dict(name=var, index=0, depth=1)]
        text = dict(kind='conformance', lhs=var, rhs='StringProtocol', rhsPrecise='s:Sy')
        if generic.get('parameters') == BASE + params and generic.get('constraints') == [CONDITION, text]:
            return {**result, var: 'String'}
    return None


def project(rows, types, helpers):
    if not {'AnyView', 'Text'} <= set(types) or ALIAS in types:
        raise ValueError('Accessibility attachments require AnyView and Text')
    root, = [r for r in rows if r['kind'] == 'struct' and r['name'] == 'ModifiedContent'
             and r['generic'] and r['status'] == 'available']
    seed, = [r for r in rows if r['name'] == 'View.accessibilityLabel(_:)' and r['parameters'] == ['Text']
             and r['result'] == 'ModifiedContent<Self, AccessibilityAttachmentModifier>' and r['status'] == 'available']
    # Reuse the View overload to enter the concrete chain. It has already been
    # counted as a View API, so its typed variant goes only in the helper list.
    helpers.add(FACTORY)
    result = [dict(seed, id=FACTORY, name=FACTORY, path=['AnyView', seed['path'][-1]], generic=False,
                   result=ALIAS, swift_result=NATIVE, attachmentFactory=True)]
    for row in rows:
        spec = row.get('attachment')
        if row is root:
            row = dict(row, name=ALIAS, path=[ALIAS], specializedType=NATIVE, generic=False, view=True)
        elif (spec and row['kind'] == 'method' and row['result'] == RESULT and
              row['status'] in ('available', 'introduced-later')):
            inputs = list(row['parameters'])
            for k in spec.keys() - {'Content', 'Modifier'}:
                mapping = {k: 'String', k + '?': 'String?', f'[{k}]': '[String]'}
                if sum(p in mapping for p in inputs) != 1:
                    raise ValueError('Unexpected generic text parameter in ' + row['name'])
                inputs = [mapping.get(p, p) for p in inputs]
            row = dict(row, generic=False, parameters=inputs, path=[ALIAS, row['path'][-1]],
                       swift_result=NATIVE, result=ALIAS, swiftui_text=True)
        result.append(row)
    return result, [*types, ALIAS]
