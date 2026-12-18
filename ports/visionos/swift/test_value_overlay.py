import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import value_overlay as overlay


class CrossImports(unittest.TestCase):
    def test_pair_must_be_published_by_the_selected_sdk(self):
        with TemporaryDirectory() as root:
            target = SimpleNamespace(flags=['-sdk', root])
            base = Path(root)
            location = base / 'System/Library/Frameworks/Kit.framework/Modules/Kit.swiftcrossimport'
            location.mkdir(parents=True)
            spec = location / 'Views.swiftoverlay'
            spec.write_text('modules:\n  - name: _Kit_Views\n')
            graph = base / '_Kit_Views@Kit.symbols.json'
            graph.write_text(json.dumps({'module': {'name': 'Kit'}}))
            self.assertEqual(overlay.load(target, base, 'Kit', 'Views')['module']['name'], 'Kit')
            spec.write_text('modules:\n  - name: _Different_Views\n')
            with self.assertRaisesRegex(ValueError, 'cross-import'):
                overlay.load(target, base, 'Kit', 'Views')

    def test_only_new_concrete_owners_and_their_members(self):
        root = dict(id='root', path=['Value'], kind='struct', status='available', view=False, generic=False)
        field = dict(root, id='member', path=['Value', 'field'], kind='property')
        other = dict(field, id='extension', path=['AnotherModule', 'field'])
        extra = dict(root, id='generic', path=['Generic'], generic=True)
        duplicate = dict(root, id='known', path=['Known'])
        rows = overlay.select([duplicate], [field, other, root, extra, duplicate])
        self.assertEqual(rows, [duplicate, field, root])
        with self.assertRaisesRegex(ValueError, 'No concrete types'):
            overlay.select([], [extra, other])
