"""Exercise the coverage gate without regenerating the Apple SDKs."""
import unittest

from host_coverage import check_baseline, snapshot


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
