"""Follow the compiled RealityKit event overloads through nested functions and witnesses."""
import re
import subprocess

from reality_events import PATHS

CONTENT_WITNESS = ('#RealityViewContentProtocol.subscribe : <Self where Self : RealityViewContentProtocol>'
                   '<E where E : Event> (Self) -> (E.Type, (any EventSource)?, (any Component.Type)?, '
                   '@escaping (E) -> ()) -> EventSubscription')


def signature(value):
    # The public graph uses the declaring module. The SDK retains the original
    # RealityKit ABI for moved types and qualifies later additions as extensions.
    # A moved nested type may occur twice in an initializer signature,
    # once as the owner and again as the result.
    value = value.replace('(extension in RealityFoundation):RealityKit.', 'RealityKit.')
    return re.sub(r'\bRealityFoundation\.', 'RealityKit.',
                  value.removeprefix('(extension in RealityFoundation):'))


def demangle(symbols):
    result = subprocess.check_output(['xcrun', 'swift-demangle', '--compact', *symbols], text=True).splitlines()
    if len(result) != len(symbols) or any(label == key for label, key in zip(result, symbols)):
        raise ValueError('Unresolved RealityKit event symbols')
    return dict(zip(symbols, map(signature, result)))


def event_calls(sil, functions, linked, rows):
    paths = {}
    expected = set()

    def references(body):
        return re.findall(r' = function_ref @(\$s\S+) : ', functions[body])

    for row in rows:
        if row['module'] != 'RealityKit' or row['name'] not in PATHS or row['status'] != 'swift-wrapper':
            continue
        key = 'RealityKit:' + row['id']
        entry = row['imports']['call']['entryPoint']
        if not row['id'].startswith('s:') or entry not in linked or entry not in functions:
            raise ValueError('Missing RealityKit event wrapper ' + key)
        path = PATHS[row['name']]
        if path == 'receive':
            if '#VSBPublisher.receive :' not in functions[entry]:
                raise ValueError('Expected publisher dispatch in ' + entry)
            witnesses = re.findall(r'^  method #VSBPublisher.receive: .*? : @(\$s\S+)', sil, re.M)
            if len(witnesses) != 1 or witnesses[0] not in functions:
                raise ValueError('Expected one concrete VSBPublisher witness')
            bodies = [sym for sym in references(witnesses[0]) if sym in functions and 'VSBScenePublisher' in sym]
        else:
            bodies = [sym for sym in references(entry) if sym.startswith(entry) and sym in functions]
        if len(bodies) != 1:
            raise ValueError('Expected one RealityKit event helper in ' + entry)
        body, = bodies
        if path == 'protocolsubscribe':
            symbol = '$s' + row['id'][2:]
            requirement = ('_RealityKit_SwiftUI.RealityViewContentProtocol.subscribe<A where A1: RealityKit.Event>'
                           '(to: A1.Type, on: RealityKit.EventSource?, componentType: RealityKit.Component.Type?, '
                           '_: (A1) -> ()) -> RealityKit.EventSubscription')
            if (demangle([symbol])[symbol] != requirement or
                    not re.search(r' = witness_method [^\n]*?, ' + re.escape(CONTENT_WITNESS) + ' : ', functions[body])):
                raise ValueError('Missing RealityViewContentProtocol subscription witness in ' + entry)
            paths[key] = dict(entryPoint=entry, body=body, witness=CONTENT_WITNESS)
            continue
        # Use only direct calls from this specific helper. Never search other
        # wrappers for the same selector, even when the labels match.
        calls = [sym for sym in references(body) if sym.startswith(('$s10RealityKit', '$s17RealityFoundation',
                                                                    '$s19_RealityKit_SwiftUI'))]
        expected.add('$s' + row['id'][2:])
        expected.update(calls)
        paths[key] = dict(entryPoint=entry, body=body, calls=calls)
    if expected:
        resolved = demangle(sorted(expected))
        for key, proof in paths.items():
            if 'calls' not in proof:
                continue
            match = resolved['$s' + key.removeprefix('RealityKit:s:')]
            actual = [sym for sym in proof.pop('calls') if resolved[sym] == match]
            if len(actual) != 1:
                raise ValueError('RealityKit overload mismatch for ' + key + ' in ' + proof['body'])
            proof.update(callee=actual[0], signature=match)
    return paths
