"""Checks for the offline macios host index."""
import json
import unittest

import catalog


def inventory(status='pending', rid='device'):
    target = {'status': status, 'detail': 'sample', 'declaration': '</script><script>bad()</script>'}
    row = {'module': 'Example', 'name': 'Type.value', 'targets': {rid: target}}
    return dict(members={'test': row}, pending=int(status == 'pending'), total=1, sdk='test', minimum='1.0')


def decode(html):
    return json.loads(html.split('id="data">', 1)[1].split('</script>', 1)[0])


class CatalogTests(unittest.TestCase):
    def test_only_new_mappings_are_highlighted_and_html_is_inert(self):
        mapped = inventory('bgen')
        html = catalog.render(mapped, inventory())
        self.assertNotIn('<script>bad()', html)
        data = decode(html)
        self.assertEqual(data['members'], mapped['members'])
        self.assertEqual(data['added'], ['test'])
        self.assertEqual(decode(catalog.render(mapped, mapped))['added'], [])
        self.assertIsNone(decode(catalog.render(mapped))['added'])

    def test_one_missing_target_keeps_the_whole_member_pending(self):
        current = inventory()
        current['members']['test']['targets']['sim'] = dict(status='adapter', detail='binding')
        self.assertTrue(catalog.pending(current['members']['test']))
        catalog.validate(current)
        current['pending'] = 0
        with self.assertRaises(ValueError):
            catalog.render(current)

    def test_unrelated_baselines_and_unknown_states_are_rejected(self):
        for before in (inventory(rid='sim'), dict(inventory(), sdk='other'),
                       dict(inventory(), minimum='other'), inventory('not-generated')):
            with self.assertRaises(ValueError):
                catalog.render(inventory('adapter'), before)


if __name__ == '__main__':
    unittest.main()
