"""Swift initializer collisions are diagnostic only, never additional coverage."""
from copy import deepcopy
import unittest

from check_collisions import inspect_calls


class CollisionTests(unittest.TestCase):
    def setUp(self):
        self.inventory = [
            dict(id='s:Onecfc', name='Example.init(x:)', kind='init', parameters=['Int'], declaration='init(x: Int)'),
            dict(id='s:Twocfc', name='Example.init(x:)', kind='init', parameters=['Int'], declaration='init(x: Int = 0)'),
        ]
        self.rows = [dict(self.inventory[0], module='Spatial', status='name-collision'),
                     dict(self.inventory[1], module='Spatial', status='swift-wrapper', managed='Example.CreateX',
                          imports={'call': dict(entryPoint='$sEntry')})]

    def verify(self, *calls):
        body = '\n'.join('%0 = function_ref @' + target + ' : impl' for target in calls)
        report = inspect_calls(self.rows, self.inventory, {'$sEntry': body}, {'$sEntry'})
        return report['Spatial:s:Onecfc']['outcome']

    def test_calls_do_not_change_the_inventory(self):
        rows = deepcopy(self.rows)
        self.assertEqual(self.verify('$sOnecfC'), 'pending-symbol')
        self.assertEqual(self.verify('$sTwocfC'), 'mapped-symbol')
        self.assertEqual(self.rows, rows)

    def test_unlinked_ambiguous_and_other_overloads(self):
        with self.assertRaisesRegex(ValueError, 'Missing compiled wrapper'):
            inspect_calls(self.rows, self.inventory, {'$sEntry': ''}, set())
        self.assertEqual(self.verify('$sTwocfC', '$sOnecfC'), 'unresolved')
        self.assertEqual(self.verify('$sOther'), 'unresolved')
        self.inventory[1]['parameters'] = ['UInt']
        self.assertEqual(self.verify('$sOnecfC'), 'unresolved')
