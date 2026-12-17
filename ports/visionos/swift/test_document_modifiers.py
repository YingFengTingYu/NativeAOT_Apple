from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from availability import guard_platform
import document_modifiers as docs
from emit import Emitter
from generate import decorate_managed


class DocumentModifiers(unittest.TestCase):
    def setUp(self):
        self.emitter = Emitter('Bridge', {})
        self.rows = [
            dict(kind='method', name=name, id='s:' + token, declaration=signature,
                 status='introduced-later' if name == 'View.asyncImageURLSession(_:)' else 'available',
                 introduced='27.0.0' if name == 'View.asyncImageURLSession(_:)' else '1.0.0')
            for name, (signature, token, *_) in docs.METHODS.items()
        ]

    def test_separate_owners_and_entry_points(self):
        docs.append(self.emitter, self.rows)
        report = self.emitter.report
        self.assertEqual(len({entry['imports']['call']['entryPoint'] for entry in report}), 5)
        self.assertEqual({entry['id'] for entry in report}, {row['id'] for row in self.rows})
        menus = {entry['managed'] for entry in report if 'documentBrowser' in entry['name']}
        self.assertEqual(menus, {'SwiftBindings.SwiftUI.' + owner + '.DocumentBrowserContextMenu'
                                 for owner in ('AnyView', 'SceneConfiguration')})
        source = '\n'.join(self.emitter.managed)
        self.assertIn('using var callback = ViewAction.Retain(receive)', source)
        self.assertIn('vsbonreceive(Handle, value.Handle, callback)', source)

    def test_version_from_overload_resolution_or_graph(self):
        docs.append(self.emitter, self.rows)
        diagnostics = []
        for index, (_, entry, _) in self.emitter.wrappers.items():
            if 'documentBrowser' in entry['name']:
                line = 1 + sum(s.count('\n') + 1 for s in self.emitter.swift[:index])
                diagnostics.append(f'Bindings.swift:{line}:8: error: only available in visionOS 2.1 or newer')
        with TemporaryDirectory() as folder, patch('availability.subprocess.run',
                return_value=SimpleNamespace(stderr='\n'.join(diagnostics))):
            guards = guard_platform(SimpleNamespace(flags=[]), 'Bridge', Path(folder) / 'Bindings.swift', self.emitter)
        source = decorate_managed(self.emitter, guards)
        self.assertEqual(source.count('SupportedOSPlatform("visionos2.1")'), 2)
        self.assertEqual(source.count('Platform.Require(2, 1, 0)'), 2)
        self.assertIn('SupportedOSPlatform("visionos27.0")', source)
        self.assertEqual(set(guards), {'vsbviewdocuments', 'vsbscenedocuments', 'vsbasyncimagesession'})

    def test_refuse_contract_drift(self):
        menu, *rest = self.rows
        for rows in (rest, self.rows + [dict(menu, id='s:second')],
                     [dict(menu, status='unavailable'), *rest],
                     [dict(menu, declaration=docs.MENU + 'Scene'), *rest],
                     [dict(menu, declaration=menu['declaration'].replace('[URL]?', '[URL]')), *rest]):
            with self.subTest(rows=rows), self.assertRaisesRegex(ValueError, 'Expected one SwiftUI modifier'):
                docs.append(Emitter('Bridge', {}), rows)
