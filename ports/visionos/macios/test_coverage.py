"""Per-target regressions must be visible even if the aggregate counts stay equal."""
from copy import deepcopy
import unittest

from check_coverage import compare


def report():
    device = dict(status='swift-wrapper', detail='Kit.Frame.Buffer',
                  accessors={'get': '2.0', 'set': '26.0'})
    simulator = dict(status='pending', detail='unsupported-result')
    member = dict(module='Kit', name='Frame.buffer', targets=dict(device=device, simulator=simulator))
    return dict(sdk='sdk', minimum='1.0', members={'Kit:s:frame': member}, total=1, pending=1)


def targets(doc):
    return doc['members']['Kit:s:frame']['targets']


class CoverageTests(unittest.TestCase):
    def test_a_swap_between_targets_cannot_hide_a_loss(self):
        old = report()
        new = deepcopy(old)
        d = targets(new)
        d['device'], d['simulator'] = d['simulator'], d['device']
        with self.assertRaisesRegex(ValueError, 'device Kit:s:frame became pending'):
            compare(old, new)

    def test_increment_only_after_the_last_target_is_mapped(self):
        old = report()
        new = deepcopy(old)
        targets(new)['simulator'] = deepcopy(targets(new)['device'])
        new['pending'] = 0
        self.assertEqual(compare(old, new), {'Kit': 1})
        self.assertFalse(compare(new, new))

    def test_retain_all_managed_names_on_partial_targets(self):
        old = report()
        targets(old)['device'].update(status='bgen', detail=['A', 'B'], accessors={})
        new = deepcopy(old)
        targets(new)['device']['detail'] = ['B', 'C']
        with self.assertRaisesRegex(ValueError, 'lost exports'):
            compare(old, new)
        targets(new)['device']['detail'].append('A')
        self.assertFalse(compare(old, new))

    def test_getter_and_setter_can_have_different_requirements(self):
        old = report()
        new = deepcopy(old)
        floors = targets(new)['device']['accessors']
        floors.update(get='2.0.0', set='3.0')
        self.assertFalse(compare(old, new))
        floors['get'] = '2.0.1'
        with self.assertRaisesRegex(ValueError, 'later OS for get'):
            compare(old, new)
        floors['get'] = '2.0'
        del floors['set']
        with self.assertRaisesRegex(ValueError, 'lost set'):
            compare(old, new)

    def test_an_sdk_change_requires_a_new_inventory_review(self):
        old = report()
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(old, dict(old, sdk='new'))
        new = deepcopy(old)
        del targets(new)['device']
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(old, new)
