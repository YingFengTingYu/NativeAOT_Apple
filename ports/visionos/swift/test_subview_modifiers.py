from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from availability import guard_platform
from emit import Emitter
from generate import decorate_managed
import subview_modifiers as modifiers


class SubviewModifiers(unittest.TestCase):
    def setUp(self):
        floors = {'ContainerValue': '2.0.0', 'SearchSelection': '26.0.0'}
        self.rows = [dict(kind='method', name=name, id='s:' + token, declaration=signature,
                          status='introduced-later' if method in floors else 'available',
                          introduced=floors.get(method, '1.0.0'))
                     for name, (signature, token, method) in modifiers.METHODS.items()]

    def generate(self):
        emitter = Emitter('Bridge', {})
        modifiers.append(emitter, self.rows)
        with TemporaryDirectory() as folder, patch('availability.subprocess.run', return_value=SimpleNamespace(stderr='')):
            guards = guard_platform(SimpleNamespace(flags=[]), 'Bridge', Path(folder) / 'Bindings.swift', emitter)
        return '\n'.join(emitter.swift[1:]), decorate_managed(emitter, guards)

    def test_support_types_and_readers_share_modifier_floor(self):
        native, managed = self.generate()
        for version, name in [('2.0', 'ContainerValue'), ('26.0', 'SearchSelection')]:
            self.assertIn('@available(visionOS ' + version + '.0, *)', native)
            self.assertEqual(managed.count('SupportedOSPlatform("visionos' + version + '")'), 2)
            self.assertEqual(managed.count('Platform.Require(' + version.replace('.', ', ') + ', 0)'), 2)
            self.assertIn('public AnyView ' + name + '(', managed)
        self.assertNotIn('/*also-', managed)

    def test_new_deployment_minimum_and_future_sdk(self):
        for row in self.rows:
            row.update(status='available')
        native, managed = self.generate()
        self.assertNotIn('@available', native)
        self.assertNotIn('Platform.Require(', managed)
        self.rows[-1].update(status='introduced-later', introduced='28.1.0')
        native, managed = self.generate()
        self.assertIn('@available(visionOS 28.1.0, *)', native)
        self.assertEqual(managed.count('SupportedOSPlatform("visionos28.1")'), 2)

    def test_reject_wrong_selection_nullability(self):
        row = self.rows[-1]
        row['declaration'] = row['declaration'].replace('TextSelection?', 'TextSelection')
        with self.assertRaisesRegex(ValueError, 'Expected one SwiftUI modifier'):
            self.generate()
