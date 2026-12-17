"""Project CoreText's public extension of Foundation.AttributedString used by SwiftUI."""


def append_line_height(emitter, target):
    # This value type and its factories are dependencies. Keep them out of
    # both the SwiftUI symbol counts and the selected host surface.
    foundation = [r for r in target.inspect('Foundation') if r['name'] == 'AttributedString']
    overlay = [r for r in target.inspect('CoreText', extensions=True)
               if r['path'][:2] == ['AttributedString', 'LineHeight']]
    if (len(foundation) != 1 or foundation[0]['kind'] != 'struct' or foundation[0]['generic']
            or foundation[0]['status'] != 'available'):
        raise ValueError('Missing Foundation.AttributedString')
    parent = foundation[0]['id']
    line, = [r for r in overlay if r['name'] == 'AttributedString.LineHeight' and r['kind'] == 'struct']
    if not parent.startswith('s:') or not line['id'].startswith(parent + '8CoreTextE'):
        raise ValueError('Unexpected owner of CoreText line height extension')
    emitter.swift.append('import CoreText')
    start = len(emitter.report)
    emitter.module('Foundation', foundation + overlay, [line['name']])
    helpers = emitter.report[start:]
    del emitter.report[start:]
    required = {'normal', 'variable', 'tight', 'loose', 'exact(points:)', 'multiple(factor:)',
                'leading(increase:)', '==(_:_:)', 'encode(to:)', 'init(from:)', 'hash(into:)', 'hashValue'}
    projected = [row for row in helpers if row['status'] == 'swift-wrapper']
    if not required <= {row['name'].removeprefix(line['name'] + '.') for row in projected}:
        raise ValueError('Incomplete CoreText line height projection')
    emitter.specializations.extend(projected)
