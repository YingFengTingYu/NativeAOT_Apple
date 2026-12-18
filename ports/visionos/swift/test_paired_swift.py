import unittest

from paired_swift import differences, matching


class MatchTests(unittest.TestCase):
    def test_async_overlay_shares_selector_with_callback(self):
        async_api = dict(id="sel", status="available", declaration="func make() async")
        block = dict(async_api, declaration="func make(completion: @escaping () -> Void)")
        self.assertEqual(matching([block, async_api], [async_api, block, block]), {"sel"})
        self.assertEqual(matching([block, async_api], [async_api]), set())

    def test_diagnostics_do_not_drop_an_overload_or_a_platform(self):
        a = dict(status="available", id="a", declaration="func build() async")
        b = dict(a, declaration="func build(done: () -> Void)")
        notes = differences([a, b, dict(a, id="device"), dict(a, id="changed")],
                            [a, b, dict(a, id="simulator"), dict(b, id="changed")])
        self.assertEqual({k: v["reason"] for k, v in notes.items()},
                         dict(a="overloads", device="current-only", simulator="other-only", changed="signature"))
        self.assertEqual(len(notes["a"]["current"]), 2)
        self.assertEqual(notes["simulator"]["current"], [])

    def test_two_eligible_targets_with_equal_signatures_are_required(self):
        row = dict(id="a", status="introduced-later", introduced="2.0", result="Float",
                   parameters=[dict(name="f", type="Int")])
        self.assertEqual(matching([row], [row]), {"a"})
        for field, value in (("id", "b"), ("status", "unavailable"), ("introduced", "2.1"),
                             ("parameters", []), ("result", "Double"), ("generic", True)):
            with self.subTest(field=field):
                self.assertFalse(matching([row], [{**row, field: value}]))
        self.assertFalse(matching([], [row]))
        self.assertFalse(matching([dict(row, status="deprecated")], [dict(row, status="deprecated")]))

    def test_uncompared_extension_is_not_a_target_conflict(self):
        from paired_swift import missing_reason
        notes = {'local': {'reason': 'current-only'}, 'other': {'reason': 'other-only'},
                 'changed': {'reason': 'signature'}}
        for key in ('local', 'changed'):
            self.assertEqual(missing_reason(key, notes), 'different-target-declaration')
        for key in ('other', 'extension'):
            self.assertEqual(missing_reason(key, notes), 'outside-primary-module')
