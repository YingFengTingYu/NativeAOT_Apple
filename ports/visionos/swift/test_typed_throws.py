import unittest
from emit import typed_throws, reason, SIGNATURE_ALIASES


class TypedThrowsTests(unittest.TestCase):
    def test_outer_failure_is_widened_without_losing_declaration(self):
        member = dict(name='CVError.check(_:)', kind='type.method', status='available', generic=False,
                      parameters=[SIGNATURE_ALIASES['CVReturn']], result='()', path=['CVError', 'check(_:)'], sdk_projection=True,
                      declaration='static func check(_ status: CVReturn) throws(CVError)')
        owner = dict(path=['CVError'], generic=False)
        projected = typed_throws(member, 'CoreVideo')
        self.assertEqual(projected['typed_failure'], 'CVError')
        self.assertEqual(projected['declaration'], member['declaration'])
        self.assertIsNone(reason(projected, owner, {'CVError'}))
        self.assertEqual(reason(member, owner, {'CVError'}), 'unsupported-effects')
        self.assertIs(typed_throws(member, 'RealityKit'), member)
        for change in [dict(parameters=['UnsafePointer<CChar>']), dict(generic=True),
                       dict(declaration='func run(_ f: () throws(CVError) -> Void)'),
                       dict(declaration='func run() async throws(CVError)'),
                       dict(declaration='func run() throws(Unknown)')]:
            self.assertNotIn('typed_failure', typed_throws(dict(member, **change), 'CoreVideo'))
