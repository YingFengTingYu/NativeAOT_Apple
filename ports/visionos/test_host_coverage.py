"""Exercise the coverage gate without regenerating the Apple SDKs."""
import unittest

from host_coverage import check_baseline, pending_report, snapshot


class HostCoverageTests(unittest.TestCase):
    def setUp(self):
        def member(status):
            return dict(module='Kit', owner='Scene', targets={
                'device': {'status': status}, 'simulator': {'status': status}
            })
        self.doc = dict(owners={'Kit.Scene': {}, 'Kit.Session': {}},
                        members={'existing': member('adapter'), 'unbound': member('pending')})
        self.previous = snapshot(self.doc)

    def test_new_binding_is_allowed(self):
        for target in self.doc['members']['unbound']['targets'].values():
            target['status'] = 'generated'
        check_baseline(self.previous, self.doc)
        self.assertNotEqual(self.previous, snapshot(self.doc))

    def test_pending_report_distinguishes_overloads_and_targets(self):
        doc = dict(sdk='test', pending=2, members={})
        for key in ('first', 'second'):
            doc['members'][key] = dict(module='Kit', owner='Scene', name='Scene.run(_:)', targets={
                'device': dict(status='pending', detail='generic', declaration='func run(_ input: T)', introduced=None),
                'simulator': dict(status='pending', detail='generic', declaration='func run(_ input: U)', introduced=None)
            })
        report = pending_report(doc)
        self.assertEqual(report.count('Scene.run(_:)'), 2)
        self.assertEqual(report.count('func run(_ input: T)'), 2)
        self.assertEqual(report.count('func run(_ input: U)'), 2)
        self.assertIn('first', report)
        self.assertIn('second', report)
        self.assertIn('| `generic` | 2 |', report)
        doc['members']['second']['targets']['simulator']['detail'] = 'unselected'
        report = pending_report(doc)
        self.assertIn('| `generic` / `unselected` | 1 |', report)
        self.assertIn('| `generic` | 1 |', report)
        with self.assertRaisesRegex(ValueError, 'count is inconsistent'):
            pending_report(dict(doc, pending=3))

    def test_shared_signature_keeps_target_specific_access_limits(self):
        raw = dict(status='pending', detail='generic', declaration='func run()', introduced='0.0.0')
        doc = dict(sdk='test', pending=1, members={'key': dict(module='Kit', owner='Scene', name='Scene.run()',
                   targets=dict(device=raw, simulator=dict(raw, access=dict(message='simulator only'))))})
        text = pending_report(doc)
        self.assertEqual(text.count('func run()'), 2)
        self.assertEqual(text.count('simulator only'), 1)
        self.assertNotIn('visionOS 0.0.0', text)
        self.assertIn('| `generic` | 1 |', text)

    def test_missing_pending_symbol(self):
        del self.doc['members']['unbound']
        with self.assertRaisesRegex(ValueError, 'missing unbound'):
            check_baseline(self.previous, self.doc)

    def test_missing_type(self):
        del self.doc['owners']['Kit.Session']
        with self.assertRaisesRegex(ValueError, 'Kit.Session'):
            check_baseline(self.previous, self.doc)

    def test_missing_target(self):
        del self.doc['members']['existing']['targets']['device']
        with self.assertRaisesRegex(ValueError, 'lost platform'):
            check_baseline(self.previous, self.doc)

    def test_lost_binding(self):
        self.doc['members']['existing']['targets']['simulator']['status'] = 'pending'
        with self.assertRaisesRegex(ValueError, 'unbound existing'):
            check_baseline(self.previous, self.doc)


if __name__ == '__main__':
    unittest.main()
