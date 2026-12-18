"""Check noncopyable storage exclusions against the public Swift interface on each target."""
from pathlib import Path
import re


def verify(target, module, types):
    root = Path(target.flags[target.flags.index('-sdk') + 1])
    folder = root / 'System/Library/Frameworks' / (module + '.framework') / 'Modules' / (module + '.swiftmodule')
    suffix = '-apple-xros' + ('-simulator' if target.sdk == 'xrsimulator' else '') + '.swiftinterface'
    files = sorted(folder.glob('arm64*' + suffix))
    if not files:
        raise ValueError('Missing public Swift interface for ' + module)
    for file in files:
        check(file.read_text(), types)


def check(interface, types):
    for owner in types:
        if not re.search(r'^public (?:struct|enum) ' + re.escape(owner) +
                         r'\s*:[^{\n]*~(?:Swift(?:::|\.))?Copyable\b', interface, re.M):
            raise ValueError('Recheck noncopyable type ' + owner)


def references(row, types):
    return (row['path'][0] in types or
            any(re.search(r'\b' + re.escape(name) + r'\b', row['declaration']) for name in types))
