"""Protect SDK denominators, module identity and the boundary of simulator evidence."""
import unittest

from sdk_report import classify, compare, field_exercised, fingerprint, match_key, summary_text


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(kind='objective-c.method', declaration='- (void)draw;',
                        status='available', introduced='1.0.0')

    def test_window_projection_proof_does_not_cross_languages(self):
        from sdk_report import window_identity
        key = 'c:objc(cs)NSString(py)pathComponents'
        self.assertEqual(window_identity(key), ('clang', key))
        self.assertEqual(window_identity('swift:' + key), ('swift', key))
        self.assertEqual(window_identity('s:example'), ('swift', 's:example'))

    def test_window_proof_requires_native_initializers_and_both_binary_pairs(self):
        from sdk_report import FRAMEWORK, TARGETS, WINDOW_EXERCISES, window_exercised
        import hashlib
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as base:
            obj, probe = Path(base) / 'obj', Path(base) / 'WindowProbe'
            marker, symbols = next(iter(WINDOW_EXERCISES.items()))
            inputs = [obj / 'simulator.log', obj / 'Microsoft.visionOS.dll', Path(base) / 'SwiftBridge.cs',
                      probe / 'Program.cs', probe / 'Hosting.cs', probe / 'HostingOverrides.cs',
                      probe / 'NativeInitializers.cs']
            for rid in TARGETS:
                build = probe / 'bin/Release' / (FRAMEWORK + '-visionos') / rid
                build.mkdir(parents=True)
                (build / 'Microsoft.visionOS.dll').write_bytes(b'dll')
                inputs.extend([build / 'WindowProbe.dll', obj / rid / 'WindowProbe.app/WindowProbe'])
            for item in inputs:
                item.parent.mkdir(parents=True, exist_ok=True)
                item.write_bytes(b'dll')
            inputs[0].write_text('macios ' + marker + ' PASS')
            receipt = hashlib.sha256(b''.join(hashlib.sha256(p.read_bytes()).digest() for p in inputs))
            (obj / 'hosting.sha256').write_text(receipt.hexdigest())
            self.assertEqual(set(window_exercised(obj)), set(symbols))
            for item in inputs[6:]:
                item.write_bytes(b'changed')
                self.assertEqual(window_exercised(obj), {})
                item.write_bytes(b'dll')
            (probe / 'NativeInitializers.cs').unlink()
            self.assertEqual(window_exercised(obj), {})

    def test_window_markers_only_claim_executed_paths(self):
        from sdk_report import WINDOW_EXERCISES as evidence
        metal = evidence['Metal library data, shared buffer deallocation and log state result']
        self.assertIn('c:objc(pl)MTLDevice(im)newLogStateWithDescriptor:error:', metal)
        self.assertNotIn('c:objc(pl)MTLLogState(im)addLogHandler:', metal)
        actions = evidence['scene activation metadata, placement and optional zoom rectangles']
        self.assertTrue(any(key.startswith('swift:c:objc(cs)UIWindowSceneActivationInteraction') for key in actions))
        self.assertFalse(any('sourceBarButtonItemProvider' in key for key in actions))

    def test_payload_evidence_requires_exact_declarations_and_success(self):
        from sdk_report import payload_exercised
        import json
        import hashlib
        batch = {'c:class': 'MTRExample', 'c:property': 'NSNumber * value'}
        digest = hashlib.sha256(json.dumps(batch, sort_keys=True).encode()).hexdigest()
        line = f'macios Matter payloads 2 {digest} PASS'
        self.assertEqual(set(payload_exercised(batch, line)), set(batch))
        self.assertFalse(payload_exercised(batch, line, 'Core Image factories'))
        factories = line.replace('Matter payloads', 'Core Image factories')
        self.assertEqual(set(payload_exercised(batch, factories, 'Core Image factories')), set(batch))
        self.assertFalse(payload_exercised(batch, factories))
        self.assertFalse(payload_exercised(batch, line[:-5]))
        self.assertFalse(payload_exercised({**batch, 'c:property': 'NSString * value'}, line))

    def test_stale_swift_inventory_rejected(self):
        from sdk_report import verify_swift_inventory
        import hashlib
        data = {'managedExportsSHA256': hashlib.sha256(b'old').hexdigest()}
        verify_swift_inventory(data, b'old')
        for inventory in ({}, data):
            with self.assertRaisesRegex(ValueError, 'swift_audit'):
                verify_swift_inventory(inventory, b'changed')

    def test_summary_separates_evidence_and_pending(self):
        row = dict(eligible={'generated': 2, 'simulator-tested': 1, 'restricted': 1, 'unmapped': 4},
                   missingReasons={'unsupported-owner': 4})
        doc = dict(sdk='example', build='one', summary={'swift': row}, byModule={'swift/Kit': row})
        report = summary_text({'sim': doc})
        self.assertIn('| swift/Kit | 8 | 2 | 1 | 1 | 4 | unsupported-owner (4) |', report)
        row['eligible']['stale'] = 1
        with self.assertRaisesRegex(ValueError, 'Unexpected eligible state'):
            summary_text({'sim': doc})

    def test_ivar_is_not_an_objective_c_selector(self):
        row = dict(self.row, kind='objective-c.ivar', name='NSProcessInfo.arguments')
        for candidate in (False, True):
            result = classify('clang', row, None, None, None, candidate, None)
            self.assertEqual(result, dict(state='unmapped', reason='no-audited-ivar-mapping'))

    def test_no_export_never_earns_a_test(self):
        result = classify('clang', self.row, None, 'draw', None, True, None)
        self.assertEqual(result, dict(state='unmapped', reason='macios-definition-needs-review'))

    def test_scene_receipt_tracks_sources_and_both_binaries(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from sdk_report import FRAMEWORK, TARGETS, scene_exercised, SCENE_EXERCISES
        with tempfile.TemporaryDirectory() as root:
            obj, probe = Path(root) / 'obj', Path(root) / 'SceneProbe'
            marker = next(iter(SCENE_EXERCISES))
            log, dll = obj / 'scene.log', obj / 'Microsoft.visionOS.dll'
            files = [log, dll, probe / 'Program.cs']
            for rid in TARGETS:
                folder = probe / 'bin/Release' / (FRAMEWORK + '-visionos') / rid
                folder.mkdir(parents=True)
                (folder / dll.name).write_text('original')
                files.extend([folder / 'SceneProbe.dll', obj / 'SceneProbe' / rid / 'SceneProbe.app/SceneProbe'])
            for path in files:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('original')
            log.write_text('macios ' + marker + ' PASS')
            digest = hashlib.sha256(b''.join(hashlib.sha256(p.read_bytes()).digest() for p in files))
            (obj / 'scene.sha256').write_text(digest.hexdigest())
            self.assertEqual(set(scene_exercised(obj)), set(SCENE_EXERCISES[marker]))
            for path in files:
                original = path.read_bytes()
                path.write_text('modified')
                self.assertEqual(scene_exercised(obj), {})
                path.write_bytes(original)

    def test_field_receipt_rejects_substitutions(self):
        import hashlib
        digest = hashlib.sha256(b'{"Key": "Kit.Name"}').hexdigest()
        line = f'macios linked string fields 1 {digest} PASS'
        self.assertEqual(set(field_exercised({'Key': 'Kit.Name'}, line)), {'c:@Key'})
        for replaced in [{'Key': 'Kit.Other'}, {'Other': 'Kit.Name'}]:
            self.assertFalse(field_exercised(replaced, line))
        self.assertFalse(field_exercised({'Key': 'Kit.Name'}, line[:-5]))
        import json
        members = {'UTTypeText': 'UniformTypeIdentifiers.UTTypes.Text'}
        digest = hashlib.sha256(json.dumps(members, sort_keys=True).encode()).hexdigest()
        marker = f'macios linked object fields 1 {digest} PASS'
        self.assertEqual(set(field_exercised(members, marker)), {'c:@UTTypeText'})
        self.assertFalse(field_exercised(members, marker.replace('object', 'string')))

    def test_result_states(self):
        def state(proof=None, access=None):
            return classify('clang', self.row, ['View.Draw'], proof, access, False, None)['state']
        self.assertEqual('generated', state())
        self.assertEqual('simulator-tested', state('draw'))
        self.assertEqual('restricted', state('draw', dict(kind='no-constructor')))
        self.row['status'] = 'unavailable'
        self.assertEqual('review', state('draw'))

    def test_precise_id_and_origin_are_required(self):
        key = 'c:objc(pl)UICoordinateSpace(py)bounds'
        spec = {'UIKit': {'UICoordinateSpace': {'import': 'UIUtilities/UICoordinateSpace.h'}}}
        self.assertEqual(('clang', 'UIKit', key), match_key('clang', 'UIUtilities', key, {}, spec))
        self.assertEqual(('clang', 'Other', key), match_key('clang', 'Other', key, {}, spec))
        self.assertEqual(('swift', 'SwiftUI', key),
                         match_key('swift', 'SwiftUICore', key, {'SwiftUICore': 'SwiftUI'}, spec))

    def test_public_header_reexport_does_not_remap_swift_or_other_modules(self):
        module = '_LocationEssentials'
        spec = {'CoreLocation': {module: {'import': module + '/CLLocationEssentials.h', 'kind': 'header'}}}
        for key in ['c:@S@CLLocationCoordinate2D@FI@latitude', 'c:objc(cs)CLLocation(py)coordinate']:
            self.assertEqual(('clang', 'CoreLocation', key), match_key('clang', module, key, {}, spec))
            self.assertEqual(('clang', 'Other', key), match_key('clang', 'Other', key, {}, spec))
            self.assertEqual(('swift', module, key), match_key('swift', module, key, {}, spec))

    def test_enum_reexports_preserve_origin_and_exact_owner(self):
        spec = {'UIKit': {'UIRectEdge': {'import': 'UIUtilities/UIGeometry.h', 'kind': 'enum'}}}
        key = 'c:@E@UIRectEdge@UIRectEdgeBottom'
        self.assertEqual(('clang', 'UIKit', key), match_key('clang', 'UIUtilities', key, {}, spec))
        self.assertEqual(('clang', 'Other', key), match_key('clang', 'Other', key, {}, spec))
        other = key.replace('Edge@', 'EdgeExtra@')
        self.assertEqual(('clang', 'UIUtilities', other), match_key('clang', 'UIUtilities', other, {}, spec))

    def test_swift_generator_diagnostic_preserved(self):
        r = classify('swift', self.row, None, None, None, False, 'unsupported-async-signature')
        self.assertEqual('unsupported-async-signature', r['reason'])

    def test_detect_dropped_modules_availability_and_substitutions(self):
        def baseline(rows):
            return {'device': {'modules': {'clang/Kit': fingerprint(rows)}}}
        current = baseline({'id': self.row, 'other': self.row})
        compare(current, baseline({'other': self.row, 'id': self.row}))
        for change in [{'device': {'modules': {}}}, baseline({'id': self.row}),
                       baseline({'id': self.row, 'sameCount': self.row}),
                       baseline({'id': self.row, 'other': dict(self.row, status='unavailable')})]:
            with self.assertRaises(ValueError):
                compare(current, change)


if __name__ == '__main__':
    unittest.main()
