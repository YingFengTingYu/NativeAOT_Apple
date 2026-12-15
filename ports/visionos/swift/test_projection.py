"""Generator contracts that don't need a live simulator or physical sensors."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from availability import guard_platform
from emit import Emitter
from generate import decorate_managed


def item(path, kind, decl, result='Void', args=(), minimum=None):
    name = '.'.join(path)
    return dict(name=name, path=path, id='test:' + name, kind=kind, declaration=decl,
                parameters=list(args), result=result, provider=False, view=False, generic=False,
                introduced=minimum, status='introduced-later' if minimum else 'available')


class AvailabilityTests(unittest.TestCase):
    @patch('availability.subprocess.run')
    def test_setter_version_applies_to_entire_property(self, run):
        emitter = Emitter('Bridge', set())
        emitter.module('Example', [
            item(['Widget'], 'struct', 'struct Widget'),
            item(['Widget', 'value'], 'property', 'var value: Int { get set }', 'Int', minimum='2.0.0'),
            item(['Widget', 'other'], 'property', 'var other: Int { get }', 'Int'),
        ], {'Widget': ['value', 'other']})
        setter = next(i for i, (symbol, entry, _) in emitter.wrappers.items()
                      if entry['imports'].get('set', {}).get('method') == symbol)
        line = 1 + sum(chunk.count('\n') + 1 for chunk in emitter.swift[:setter])
        run.return_value = SimpleNamespace(stderr=f'Bindings.swift:{line}:1: error: only available in visionOS 3.1.2 or newer')
        with tempfile.TemporaryDirectory() as folder:
            guards = guard_platform(SimpleNamespace(flags=[]), 'Bridge', Path(folder) / 'Bindings.swift', emitter)
        self.assertEqual(len(guards), 2)
        managed = decorate_managed(emitter, guards)
        self.assertEqual(managed.count('Require(3, 1, 2)'), 2)
        self.assertEqual(managed.count('SupportedOSPlatform("visionos3.1.2")'), 1)
        self.assertEqual('\n'.join(emitter.swift).count('@available(visionOS 3.1.2, *)'), 2)
        self.assertNotIn('/*available:', managed)
        self.assertNotIn('/*guard:', managed)


if __name__ == '__main__':
    unittest.main()
