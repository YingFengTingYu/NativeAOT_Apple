import unittest
from types import SimpleNamespace

import scene_hosting as host


class SceneHostTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(name=k, id='s:' + str(i), declaration=d, status='available')
                     for i, (k, (_, d, _)) in enumerate(host.CONTRACTS.items())]
        for row in self.rows:
            if row['name'] == host.DISPLAY or row['name'].startswith('UIView.LayoutRegion'):
                row.update(status='introduced-later', introduced='27.1.0')
        self.emitter = SimpleNamespace(swift=[], managed=[], wrappers={},
            report=[dict(name=r['name'], module='UIKit', id=r['id'], status='unsupported-parameter')
                    for r in self.rows])

    def test_overloads_keep_their_own_guards_and_identity(self):
        other = dict(name='UIView.LayoutRegion.bar(onEdge:extent:)', id='s:directional',
                     module='UIKit', status='swift-wrapper')
        self.emitter.report.append(other)
        host.append(self.emitter, self.rows)
        self.assertNotIn('managed', other)
        self.assertIn('Platform.Require(27, 1, 0)', self.emitter.managed[0])
        (token, entry, version), = self.emitter.wrappers.values()
        self.assertEqual((token, entry['name'], version), (host.TOKEN, host.DISPLAY, '27.1.0'))
        entry['imports']['call']['entryPoint'] = 'bridge'
        target = '$s' + entry['id'][2:]
        ref = ' %1 = function_ref @' + target + ' : '
        self.assertTrue(host.audit({'bridge': ref}, {'bridge'}, [entry]))
        for incorrect in (ref + ref, ref.replace(target, 'other')):
            with self.assertRaises(ValueError):
                host.audit({'bridge': incorrect}, {'bridge'}, [entry])

    def test_signature_drift_and_duplicate_projection_fail_closed(self):
        entry = self.emitter.report[0]
        entry['status'] = 'direct'
        with self.assertRaises(ValueError):
            host.append(self.emitter, self.rows)
        entry['status'] = 'unsupported-parameter'
        self.rows[0]['declaration'] += '?'
        with self.assertRaises(ValueError):
            host.append(self.emitter, self.rows)

    def test_controller_configuration_needs_both_accessors(self):
        name = 'UIViewController.contentUnavailableConfiguration'
        method, decl, calls = host.CONTRACTS[name]
        key = 'UIKit:s:content'
        records = {key: dict(managed=host.PREFIX + method, name=name)}
        source = {key: dict(declaration=decl)}
        metadata = {'callers': [dict(member=host.PREFIX + prefix + method, calls=['UIKit.' + target])
                                for prefix, target in zip(('', 'Set'), calls)]}
        host.verify(records, source, metadata)
        metadata['callers'].pop()
        with self.assertRaises(ValueError):
            host.verify(records, source, metadata)
