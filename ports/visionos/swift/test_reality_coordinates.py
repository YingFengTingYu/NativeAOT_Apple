"""Guard the overloads whose native argument types and C# representations coincide."""
from unittest import TestCase, mock

from emit import Emitter
from coordinate_audit import coordinate_calls
from reality_coordinates import REALITY, append_coordinates, select, signatures


def methods():
    return [dict(name=name, parameters=params, result=result, declaration=decl, id='s:' + str(i),
                 status='available', kind='method', generic=True)
            for i, (name, params, result, decl) in enumerate(signatures())]


class CoordinateTests(TestCase):
    def test_argument_labels_availability_and_generic_constraints(self):
        rows = methods()
        self.assertEqual(len(list(select(rows))), 16)
        for change in [dict(status='unavailable'), dict(status='introduced-later'), dict(generic=False),
                       dict(parameters=list(reversed(rows[0]['parameters']))), dict(result='Transform'),
                       dict(declaration=rows[0]['declaration'] + ' where Self : Other')]:
            with self.assertRaisesRegex(ValueError, 'conversion'):
                list(select([dict(rows[0], **change), *rows[1:]]))
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            list(select(rows + rows[:1]))

    def test_concrete_protocol_and_simd_calls_are_distinct(self):
        emitter = Emitter('Test', set())
        rows = methods() + [dict(name=REALITY, kind='protocol', status='available')]
        append_coordinates(emitter, rows, {'SceneRealityCoordinateSpace', 'ModelEntity', 'AnchorEntity',
                                          'ViewAttachmentEntity', 'Entity'})
        cs = '\n'.join(emitter.managed)
        swift = '\n'.join(emitter.swift)
        self.assertEqual(len({r['imports']['call']['method'] for r in emitter.report}), 16)
        self.assertEqual(cs.count('MainThread.VerifyAccess();'), 16)
        self.assertEqual(cs.count('this IRealityViewContent context'), 14)
        self.assertEqual(swift.count('let host: any RealityCoordinateSpaceConverting'), 14)
        self.assertIn('class Entity : IRealityCoordinateSpace', cs)
        self.assertIn('class SceneRealityCoordinateSpace : IRealityCoordinateSpace', cs)
        for name in ('point', 'vector', 'size'):
            self.assertIn(f'host.convert({name}: SIMD3<Float>(input[0], input[1], input[2])', swift)
            self.assertIn(f'Convert{name.title()}(this IRealityViewContent context, global::System.Numerics.Vector3', cs)
        self.assertIn('output[3] = value.vector[3]', swift)
        self.assertNotIn('output[4]', swift)
        self.assertIn('host.convert(boundingBox: vsbBorrow(input, BoundingBox.self)', swift)

    def test_sil_wrong_callee_or_reversed_witness_cannot_satisfy_an_import(self):
        row = dict(module='RealityKit', name='RealityCoordinateSpaceConverting.convert(point:from:to:)',
                   id='s:7convertPoint', status='swift-wrapper', imports={'call': {'entryPoint': 'entry'}})
        def check(body):
            return coordinate_calls({'entry': body}, {'entry'}, [row])

        with mock.patch('coordinate_audit.demangle', side_effect=lambda names: {s: s for s in names}):
            self.assertTrue(check(' = function_ref @$s7convertPoint : '))
            with self.assertRaisesRegex(ValueError, 'overload'):
                check(' = function_ref @$s7convertVector : ')
        row.update(name='RealityCoordinateSpaceConverting.transform(from:to:)', id='s:protocol')
        signature = ('_RealityKit_SwiftUI.RealityCoordinateSpaceConverting.transform<A, B where '
                     'A1: SwiftUI.CoordinateSpaceProtocol, B1: RealityKit.RealityCoordinateSpace>'
                     '(from: A1, to: B1) -> __C.SPAffineTransform3D')
        witness = (' = witness_method $C, #RealityCoordinateSpaceConverting.transform : '
                   '<τ_1_0, τ_1_1 where τ_1_0 : {}, τ_1_1 : {}>')
        with mock.patch('coordinate_audit.demangle', return_value={'$sprotocol': signature}):
            self.assertTrue(check(witness.format('CoordinateSpaceProtocol', REALITY)))
            with self.assertRaisesRegex(ValueError, 'overload'):
                check(witness.format(REALITY, 'CoordinateSpaceProtocol'))
