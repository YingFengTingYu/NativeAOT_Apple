import unittest

from emit import Emitter
from reality_audio import MEMBERS, append


class RealityAudio(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(name=name, kind=kind, declaration=sig, id='s:' + name, status='introduced-later',
                          introduced='27.0.0' if 'at:' in name else '2.0.0')
                     for name, (kind, sig, _, _) in MEMBERS.items()]

    def test_separate_generators_and_scheduled_playback(self):
        emitter = Emitter('Bridge', {})
        append(emitter, self.rows)
        self.assertEqual(len(emitter.wrappers), 6)
        roles = {row['name']: set(row['imports']) for row in emitter.report}
        self.assertEqual(roles['AudioGeneratorConfiguration.layoutTag'], {'get', 'set'})
        floors = {token: version for token, _, version in emitter.wrappers.values()}
        self.assertEqual(floors['vsbgeneratorprepare'], '2.0.0')
        self.assertEqual(floors['vsbscheduleaudio'], '27.0.0')
        self.assertNotIn('@available(visionOS @', emitter.swift[1])
        self.assertIn('@available(visionOS 2.0.0, *)\nprivate final class VSBPCMStream', emitter.swift[1])
        self.assertEqual(emitter.managed[1].count('/*guard:vsbgeneratorplay*/'), 2)

    def test_cannot_swap_overloads_or_make_layout_read_only(self):
        for old, new in [('AVAudioTime', 'TimeInterval'), ('@escaping ', ''), (' throws', ''),
                         ('var layoutTag:', 'let layoutTag:'), ('AudioChannelLayoutTag', 'UInt32')]:
            rows = [dict(row, declaration=row['declaration'].replace(old, new)) for row in self.rows]
            with self.subTest(old=old), self.assertRaisesRegex(ValueError, 'Expected one RealityKit'):
                append(Emitter('Bridge', {}), rows)
