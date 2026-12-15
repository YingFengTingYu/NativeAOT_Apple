"""Verify SwiftUI constructor overload resolution on the selected visionOS SDK."""
import re
import subprocess
import tempfile
from pathlib import Path

from build_platform import BRIDGE
from generate import exported
from scenes import scene_symbol


def check_calls(sil, linked, rows):
    # Read SIL before optimization. An inlinable SwiftUI initializer can
    # disappear from the optimized object's undefined-symbol table.
    functions = {name: body for name, body in re.findall(
        r"^sil [^\n]*?@(\$s\S+) : [^\n]*\{\n(.*?)^\} // end sil function ", sil, re.S | re.M)}
    verified = {}
    for row in rows:
        if (row['module'] != 'SwiftUI' or row['status'] not in ('swift-wrapper', 'adapter')
                or not row['name'].startswith(('WindowGroup.init(', 'ImmersiveSpace.init(', 'Text.init('))):
            continue
        key = row['module'] + ':' + row['id']
        if not row['id'].startswith('s:') or not row['id'].endswith('fc'):
            raise ValueError('Unexpected constructor ID ' + key)
        # Symbol graph IDs name the initializing form (fc). Construction
        # from a metatype references its allocating entry point (fC).
        constructor = '$s' + row['id'][2:-1] + 'C'
        if row['status'] == 'adapter':
            # The legacy launch adapter shares its ID with a new scene factory.
            # Check the generated factory even for those two existing IDs.
            token = scene_symbol(row['id'])
            matches = [name for name in linked if str(len(token)) + token in name]
            if len(matches) != 1:
                raise ValueError('Missing or ambiguous generated factory for ' + key)
            entry = matches[0]
        else:
            entry = row['imports']['call']['entryPoint']
        if entry not in linked or entry not in functions:
            raise ValueError('Missing compiled SwiftUI wrapper for ' + key)
        calls = re.findall(r' = function_ref @(\$s\S+) : ', functions[entry])
        if calls.count(constructor) != 1:
            raise ValueError('SwiftUI initializer overload mismatch for ' + key + ' in ' + entry)
        verified[key] = dict(entryPoint=entry, constructor=constructor)
    return verified


def audit_constructors(target, output, rows):
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / 'Bindings.sil'
        subprocess.run(['xcrun', 'swiftc', '-module-name', BRIDGE, *target.flags, '-parse-as-library',
                        '-emit-silgen', '-o', path, output / 'Bindings.swift'], check=True)
        result = check_calls(path.read_text(), exported(output / 'libSwiftBindings.a'), rows)
    print(f'{target.rid} checked {len(result)} SwiftUI constructor overloads in compiler SIL')
    return result
