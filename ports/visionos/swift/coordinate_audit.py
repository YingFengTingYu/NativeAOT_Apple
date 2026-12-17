"""Require the exact RealityKit conversion target or type-ordered protocol witness in SIL."""
import re
from event_audit import demangle

CONVERSIONS = ('RealityViewContent.transform(', 'RealityCoordinateSpaceConverting.transform(',
               'RealityCoordinateSpaceConverting.convert(')


def witness(signature):
    for first, last in (('SwiftUI.CoordinateSpaceProtocol', 'RealityKit.RealityCoordinateSpace'),
                        ('RealityKit.RealityCoordinateSpace', 'SwiftUI.CoordinateSpaceProtocol')):
        expected = ('_RealityKit_SwiftUI.RealityCoordinateSpaceConverting.transform'
                    f'<A, B where A1: {first}, B1: {last}>(from: A1, to: B1) -> __C.SPAffineTransform3D')
        if signature == expected:
            return (first.split('.')[1], last.split('.')[1])
    return None


def coordinate_calls(functions, linked, rows):
    calls, symbols = {}, set()
    for row in rows:
        if (row['module'] != 'RealityKit' or row['status'] != 'swift-wrapper'
                or not row['name'].startswith(CONVERSIONS)):
            continue
        key = 'RealityKit:' + row['id']
        entry = row['imports']['call']['entryPoint']
        if not row['id'].startswith('s:') or entry not in linked or entry not in functions or key in calls:
            raise ValueError('Missing or duplicate RealityKit conversion ' + key)
        # Types moved from RealityFoundation can still use the original RealityKit ABI.
        # Compare the complete demangled signatures, including argument labels and order.
        refs = re.findall(r' = function_ref @(\$s\S+) : ', functions[entry])
        refs = [sym for sym in refs if '7convert' in sym or '9transform' in sym]
        expected = '$s' + row['id'][2:]
        calls[key] = entry, expected, refs
        symbols.update([expected, *refs])
    if not calls:
        return {}
    names = demangle(sorted(symbols))
    result = {}
    for key, (entry, target, refs) in calls.items():
        proof = dict(entryPoint=entry, target=target, signature=names[target])
        order = witness(names[target])
        witnesses = re.findall(r' = witness_method .*?#RealityCoordinateSpaceConverting\.transform : .*?'
                               r'where τ_1_0 : (\w+), τ_1_1 : (\w+)>', functions[entry])
        if order and witnesses == [order] and not refs:
            proof['witness'] = list(order)
        elif not order and not witnesses and len(refs) == 1 and names[refs[0]] == names[target]:
            proof['callee'] = refs[0]
        else:
            raise ValueError('RealityKit coordinate overload mismatch for ' + key)
        result[key] = dict(coordinateCall=proof)
    return result
