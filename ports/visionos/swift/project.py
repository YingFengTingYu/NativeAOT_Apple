"""Build public Swift sources listed by MSBuild, keeping paths out of shell arguments."""
from pathlib import Path
import sys

from generate import generate
from symbols import Target, identifier


def build(path):
    rid, minimum, module, _, *files = path.read_text(encoding='utf-8-sig').splitlines()
    if not files:
        raise ValueError('No Swift sources were supplied.')
    generate(Target(rid, minimum), path.resolve().parent, identifier(module),
             [Path(source) for source in files], {}, 'AppSwiftBridge')


if __name__ == '__main__':
    build(Path(sys.argv[1]))
