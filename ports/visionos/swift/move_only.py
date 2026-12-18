"""Check value storage constraints against both public Swift interfaces."""
from pathlib import Path
import re


def interfaces(target, module):
    root = Path(target.flags[target.flags.index('-sdk') + 1])
    paths = [root / 'System/Library/Frameworks' / (module + '.framework') / 'Modules', root / 'usr/lib/swift']
    paths.append(root / 'System/Library/SubFrameworks' / (module + '.framework') / 'Modules')
    suffix = '-apple-xros' + ('-simulator' if target.sdk == 'xrsimulator' else '') + '.swiftinterface'
    files = sorted(f for path in paths for f in (path / (module + '.swiftmodule')).glob('arm64*' + suffix))
    if not files:
        raise ValueError('Missing public Swift interface for ' + module)
    for file in files:
        yield file.read_text().replace('::', '.')


def verify_reexports(target, name, spec):
    # The Swift compiler rejects direct imports of implementation modules.
    # Require public re-exports by the umbrella before expanding its graph.
    modules = {spec['module'], *spec['index']} - {name}
    if not set(spec['storageModules'].values()) <= modules:
        raise ValueError('Storage constraint outside the indexed modules')
    for text in interfaces(target, name):
        exports = set(re.findall(r'^@_exported (?:public )?import (\w+)$', text, re.M))
        if missing := modules - exports:
            raise ValueError(f'{name} does not re-export {sorted(missing)}')


def verify_storage(target, name, spec, key, constraint):
    groups = {}
    for typ in spec[key]:
        module = spec.get('storageModules', {}).get(typ.partition('.')[0], name)
        groups.setdefault(module, []).append(typ)
    for module, types in groups.items():
        verify(target, module, types, constraint)


def verify(target, module, types, constraint='Copyable'):
    for text in interfaces(target, module):
        check(text, types, constraint)


def check(interface, types, constraint='Copyable'):
    if constraint not in ('Copyable', 'Escapable'):
        raise ValueError('Unknown Swift storage constraint')
    for name in types:
        outer, _, leaf = name.rpartition('.')
        scopes = [interface] if not outer else re.findall(
            r'^(?:extension (?:\w+\.)?|(?:final )?public (?:class|struct|enum) )' + re.escape(outer) +
            r'\b[^{\n]*\{(.*?)^\}', interface, re.M | re.S)
        pattern = (r'^ *public (?:struct|enum) ' + re.escape(leaf) +
                   r'\s*:[^{\n]*~(?:Swift(?:::|\.))?' + constraint + r'\b')
        if not any(re.search(pattern, scope, re.M) for scope in scopes):
            raise ValueError('Recheck ' + ('noncopyable' if constraint == 'Copyable' else 'nonescapable') +
                             ' type ' + name)


def references(row, types):
    return any('.'.join(row['path']).startswith(name + '.') or
               re.search(r'\b' + re.escape(name) + r'\b', row['declaration']) for name in types)
