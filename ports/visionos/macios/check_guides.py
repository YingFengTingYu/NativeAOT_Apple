"""Publish marked Swift projection examples from the installed visionOS workload."""
import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
README = HERE.parent / 'swift/README.md'
MARKER = '<!-- visionos-guide '


def examples(text):
    # Only standalone programs have a marker. Other snippets can rely on
    # earlier declarations or describe one part of an application.
    snippets = {}
    for section in text.split(MARKER)[1:]:
        match = re.match(r'([A-Z][a-zA-Z0-9]*) -->\n```csharp\n(.+?\n)```(?:\n|$)', section, re.S)
        if not match or '\n```' in match[2]:
            raise ValueError('Expected a named, fenced C# program after ' + MARKER)
        name, code = match.groups()
        if name.casefold() in {n.casefold() for n in snippets}:
            raise ValueError('Duplicate guide name: ' + name)
        snippets[name] = code
    if not snippets:
        raise ValueError('No standalone Swift projection guides found')
    return snippets


def check(macios):
    sys.path.insert(0, str(macios.resolve() / 'visionos'))
    from build import FRAMEWORK, TARGETS
    from probe import verify_bundle

    with tempfile.TemporaryDirectory(prefix='Swift guides ') as work:
        root = Path(work)
        for name, code in examples(README.read_text()).items():
            project = root / name
            subprocess.run(['dotnet', 'new', 'visionos', '-n', name], cwd=root, check=True)
            (project / 'Program.cs').write_text(code)
            # An unqualified build also runs platform compatibility checks on
            # escaping callbacks that may be skipped in RID-specific publishing.
            subprocess.run(['dotnet', 'build', name + '.csproj', '-c', 'Release',
                            '--disable-build-servers', '-p:NuGetAudit=false'], cwd=project, check=True)
            print(name, 'README build PASS', flush=True)
            for rid in TARGETS:
                output = project / 'published' / rid
                subprocess.run(['dotnet', 'publish', name + '.csproj', '-c', 'Release', '-r', rid,
                                '--disable-build-servers', '-p:NuGetAudit=false', '-o', output],
                               cwd=project, check=True)
                verify_bundle(project, output, name, FRAMEWORK + '-visionos', rid)
                print(name, rid, 'README compile PASS', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('macios', type=Path, help='Path to the restored macios checkout')
    check(parser.parse_args().macios)
