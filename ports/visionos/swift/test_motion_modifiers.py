from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from emit import Emitter
import motion_modifiers as motion
import swiftui_modifiers as templates


class MotionModifiers(unittest.TestCase):
    def setUp(self):
        self.emitter = Emitter('Bridge', {})
        self.rows = [dict(kind='method', name=name, id='s:' + token, declaration=signature,
                          status='introduced-later' if 'configuration:' in name else 'available',
                          introduced='2.0.0' if 'configuration:' in name else '1.0.0')
                     for name, (signature, token, _) in motion.METHODS.items()]

    def test_distinct_triggers_and_configured_transition(self):
        motion.append(self.emitter, self.rows)
        self.assertEqual(len(self.emitter.report), 5)
        for index, (token, entry, minimum) in self.emitter.wrappers.items():
            native = self.emitter.swift[index]
            self.assertEqual(entry['id'], 's:' + token)
            self.assertEqual(entry['imports']['call']['entryPoint'], '@' + token + '@')
            self.assertEqual('trigger: binding.wrappedValue' in native, 'trigger:' in entry['name'])
            self.assertEqual('repeating: repeating != 0' in native, 'repeating:' in entry['name'])
            if 'configuration:' in entry['name']:
                self.assertEqual(minimum, '2.0.0')
                self.assertIn('clipShape(RoundedRectangle', native)
            else:
                self.assertIsNone(minimum)

    def test_reject_sendability_and_trigger_drift(self):
        for old, new in (('@Sendable ', ''), ('some Equatable', 'Bool'), ('some Hashable', 'Int')):
            changed = [dict(row, declaration=row['declaration'].replace(old, new)) for row in self.rows]
            with self.subTest(old=old), self.assertRaisesRegex(ValueError, 'Expected one SwiftUI modifier'):
                motion.append(Emitter('Bridge', {}), changed)

    def test_fail_closed_on_template_mismatch(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'adapters').mkdir()
            stem = root / 'adapters/Motion'
            native = (templates.HERE / 'adapters/Motion.swift').read_text()
            managed = (templates.HERE / 'adapters/Motion.cs.in').read_text()
            for altered, source in (
                    (native + '\n// wrapper:vsbphaseanimator\n', managed),
                    (native.replace('func vsbphaseanimator(', 'func vsbmissing('), managed),
                    (native, managed.replace('/*guard:vsbphaseanimator*/', '')),
                    (native, managed.replace('@vsbkeyframeanimator@', '@vsbkeyframeanimatortrigger@')),
                    (native, managed.replace('AnyView MatchedTransitionSource(', 'AnyView Missing('))):
                stem.with_suffix('.swift').write_text(altered)
                stem.with_suffix('.cs.in').write_text(source)
                with patch.object(templates, 'HERE', root), self.assertRaises(ValueError):
                    motion.append(Emitter('Bridge', {}), self.rows)
