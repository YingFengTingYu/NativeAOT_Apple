import unittest

from emit import CF_PEERS, LINE_ENUMS, METAL_ENUMS, OBJC_OBJECTS, SHARED_OWNERS, cs_type, share_owners


class SharedOwnersTests(unittest.TestCase):
    def test_typed_storage_is_not_an_objc_peer_or_scalar(self):
        values = set(SHARED_OWNERS.values())
        self.assertFalse(values.intersection(OBJC_OBJECTS))
        self.assertFalse(values.intersection(CF_PEERS.values()))
        self.assertFalse(values.intersection(LINE_ENUMS))
        self.assertFalse(values.intersection(METAL_ENUMS))

    def test_exact_nominal_identity_preserves_optional_and_local_names(self):
        row = dict(declaration='func translate()', parameters=['Decimal?', 'IndexSet', 'Foo.Decimal',
                   '[Decimal]', 'Decimal!', 'Decimal??'], result='LocalizedStringResource?')
        other = share_owners(row, 'RealityKit', {'IndexSet'})
        self.assertEqual(other['parameters'], ['Foundation.Decimal?', 'IndexSet', 'Foo.Decimal',
                                             '[Decimal]', 'Decimal!', 'Decimal??'])
        self.assertEqual(other['result'], 'Foundation.LocalizedStringResource?')
        self.assertEqual(cs_type(other['result']), 'global::SwiftBindings.Foundation.LocalizedStringResource?')
        self.assertEqual(share_owners(row, 'Foundation', {}), row)

    def test_orientation_uses_the_same_scalar_for_input_and_output(self):
        from emit import abi_type, ORIENTATION, EXTERNAL_BOXES
        row = dict(declaration='var orientation: CGImagePropertyOrientation { get set }',
                   parameters=['CGImagePropertyOrientation'], result='CGImagePropertyOrientation')
        shared = share_owners(row, 'CoreImage', {})
        self.assertEqual(shared['parameters'], [shared['result']])
        self.assertEqual(shared['result'], ORIENTATION)
        self.assertNotIn(ORIENTATION, EXTERNAL_BOXES)
        self.assertEqual(abi_type(ORIENTATION), ('UInt32', 'uint'))
        self.assertEqual(cs_type(ORIENTATION), 'global::ImageIO.CGImagePropertyOrientation')

    def test_metrics_preserve_the_2d_input_shape(self):
        from emit import Emitter
        from test_projection import item
        owner = item(['PhysicalMetricsConverter'], 'struct', 'struct PhysicalMetricsConverter')
        for shape in ('CGRect', 'CGSize', 'CGPoint'):
            for label in ('to', 'from'):
                selector = f'convert(_:{label}:)'
                method = item(['PhysicalMetricsConverter', selector], 'method',
                              f'func convert(_ value: {shape}, {label} unit: UnitLength) -> {shape}',
                              shape, [shape, 'UnitLength'])
                selection = {'PhysicalMetricsConverter': [selector]}
                emitter = Emitter('Bridge', set())
                emitter.module('SwiftUI', [owner, method], selection)
                self.assertIn(f'global::CoreGraphics.{shape} Convert{label.title()}(', '\n'.join(emitter.managed))
                with self.assertRaises(ValueError):
                    Emitter('Bridge', set()).module('SwiftUI', [owner, dict(method, result='Size3D')], selection)

    def test_do_not_box_ownership_transfers_or_writeback(self):
        for effect in ('sending', 'inout', 'consuming', 'borrowing', 'isolated'):
            row = dict(declaration=f'func store(_ value: {effect} Decimal)', parameters=['Decimal'], result='()')
            self.assertEqual(share_owners(row, 'SwiftUI', {}), row)

    def test_orientation_is_optional_only_for_matching_initializer_inputs(self):
        from emit import ORIENTATION
        row = dict(kind='init', declaration='init(_ image: CGImage, orientation: CGImagePropertyOrientation? = nil)',
                   parameters=['CGImage', 'CGImagePropertyOrientation?'], result='Void')
        for module in ['Vision', 'FoundationModels']:
            self.assertEqual(share_owners(row, module, {})['parameters'][-1], ORIENTATION + '?')
            self.assertEqual(cs_type(ORIENTATION + '?'), 'global::ImageIO.CGImagePropertyOrientation?')
            self.assertEqual(share_owners(row, module, {'CGImagePropertyOrientation'}), row)
            changed = dict(row, declaration=row['declaration'].replace('nil', '.up'))
            self.assertEqual(share_owners(changed, module, {}), changed)
        getter = dict(row, kind='property', parameters=[], result='CGImagePropertyOrientation?')
        self.assertEqual(share_owners(getter, 'Vision', {}), getter)

    def test_optional_orientation_carries_presence_and_checks_raw_value(self):
        from emit import Emitter
        from test_projection import item
        owner = item(['ImageRequestHandler'], 'class', 'class ImageRequestHandler')
        init = item(['ImageRequestHandler', 'init(_:orientation:)'], 'init',
                    'convenience init(_ data: Data, orientation: CGImagePropertyOrientation? = nil)',
                    args=['Data', 'CGImagePropertyOrientation?'])
        emitter = Emitter('Bridge', set())
        emitter.module('Vision', [owner, init], {'ImageRequestHandler': ['init(_:orientation:)']})
        swift = '\n'.join(emitter.swift)
        managed = '\n'.join(emitter.managed)
        self.assertIn('_ a1Present: UInt8, _ a1: UInt32', swift)
        self.assertIn('a1Present == 0 ? nil : ImageIO.CGImagePropertyOrientation(rawValue: a1)', swift)
        self.assertIn('global::ImageIO.CGImagePropertyOrientation? arg1 = null', managed)
        self.assertIn('arg1.HasValue && !Enum.IsDefined(arg1.Value)', managed)
        self.assertIn('(byte)(arg1.HasValue ? 1 : 0), (uint)arg1.GetValueOrDefault()', managed)
