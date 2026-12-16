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

    def test_swift_index_uses_target_union_and_checked_declarations(self):
        from copy import deepcopy
        row = dict(declaration='func go()', name='Thing.go()', introduced=None)
        key = 'Kit:s:id'
        live = dict(sdk='one', minimum='1.0', frameworks={'Kit': dict(public=1, bound=1, missing=0)},
                    bound={key: dict(name=row['name'], status='swift-wrapper', managed='Managed.Go',
                                    imports={'call': dict(method='go', entryPoint='$sGo')})},
                    boundDeclarations={key: row}, notGenerated={}, requires={})
        gap = dict(live, bound={}, boundDeclarations={}, frameworks={'Kit': dict(public=1, bound=0, missing=1)},
                   notGenerated={key: dict(row, framework='Kit', reason='generic', status='available')})
        before = catalog.swift_inventory({'device': live, 'simulator': gap})
        self.assertEqual((before['pending'], before['total']), (1, 1))
        after = catalog.swift_inventory({'device': live, 'simulator': live})
        data = decode(catalog.render(after, before))
        self.assertEqual((data['scope'], data['added']), ('swift', [key]))
        other = deepcopy(gap)
        other['notGenerated'] = {'Kit:s:other': dict(other['notGenerated'][key], name='Another.go()')}
        union = catalog.swift_inventory({'device': live, 'simulator': other})
        self.assertEqual((union['pending'], union['total']), (1, 2))
        self.assertEqual(list(union['members'][key]['targets']), ['device'])

    def test_inconsistent_swift_reports_are_rejected(self):
        key = 'Kit:s:precise'
        row = dict(declaration='func go()', name='Thing.go()', introduced=None)
        doc = dict(sdk='one', minimum='1.0', frameworks={'Kit': dict(public=1, bound=1, missing=0)},
                   bound={key: dict(name=row['name'], status='swift-wrapper', managed='Managed.Go',
                                    imports={'call': dict(method='go', entryPoint='$sGo')})},
                   boundDeclarations={key: row}, notGenerated={}, requires={})
        for invalid in [dict(doc, sdk='two'), dict(doc, bound={key: dict(doc['bound'][key], imports={})}),
                        dict(doc, boundDeclarations={}), dict(doc, notGenerated={key: row}),
                        dict(doc, frameworks={'Kit': dict(public=2, bound=1, missing=1)}),
                        dict(doc, requires={key: '2.0.0'}), dict(doc, boundDeclarations={key: dict(row, name='Other')})]:
            with self.assertRaises(ValueError):
                catalog.swift_inventory({'device': doc, 'simulator': invalid})

    def test_unrelated_baselines_and_unknown_states_are_rejected(self):
        for before in (inventory(rid='sim'), dict(inventory(), sdk='other'),
                       dict(inventory(), minimum='other'), inventory('not-generated')):
            with self.assertRaises(ValueError):
                catalog.render(inventory('adapter'), before)


if __name__ == '__main__':
    unittest.main()
