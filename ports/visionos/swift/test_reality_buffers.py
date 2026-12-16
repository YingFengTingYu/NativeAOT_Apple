import unittest

from emit import Emitter
from generate import decorate_managed
from reality_buffers import ALIASES, SEMANTICS, add_semantics, add_values, aliases


class MeshBufferTests(unittest.TestCase):
    def setUp(self):
        self.emitter = Emitter('Example', set())
        self.row = dict(name='MeshBuffers.UVs', path=['MeshBuffers', 'UVs'], kind='typealias',
                        status='introduced-later', introduced='27.0.0',
                        declaration='typealias UVs = MeshBuffer<SIMD4<Float>>')

    def test_alias_requires_the_exact_element_layout_and_availability(self):
        selected = {'MeshBuffers.UVs'}
        self.assertEqual(list(aliases([self.row], selected)), [self.row])
        for bad in [dict(self.row, declaration='typealias UVs = MeshBuffer<SIMD3<Float>>'),
                    dict(self.row, status='unavailable')]:
            with self.assertRaisesRegex(ValueError, 'mesh buffer alias'):
                list(aliases([bad], selected))

    def test_closed_helpers_do_not_inflate_sdk_coverage(self):
        rows = [self.row]
        for name, declaration in [
                ('init(_:)', 'init(_ array: [Element])'), ('count', 'let count: Int'),
                ('elements', 'var elements: [Element] { get }'), ('rate', 'var rate: MeshBuffers.Rate'),
                ('usingRate(_:)', 'func usingRate(_ rate: MeshBuffers.Rate) -> MeshBuffer<Element>')]:
            kind = {'init': 'init', 'func': 'method'}.get(declaration.split('(')[0].split()[0], 'property')
            rows.append(dict(kind=kind, name='MeshBuffer.' + name, status='available', declaration=declaration))
        add_values(self.emitter, rows, {'MeshBuffers.UVs'})
        self.assertEqual(self.emitter.report, [])
        self.assertEqual(len(self.emitter.specializations), 5)
        for symbol, entry, minimum in self.emitter.wrappers.values():
            self.assertEqual(minimum, self.row['introduced'])
            entry['requires'] = minimum
        managed = decorate_managed(self.emitter, {})
        self.assertIn('Vector4[]', managed)
        self.assertEqual(managed.count('SupportedOSPlatform("visionos27.0")'), 5)
        with self.assertRaisesRegex(ValueError, 'mesh operation'):
            add_values(self.emitter, rows[:-1], {'MeshBuffers.UVs'})

    def test_keys_match_sdk_element_types_and_use_distinct_handles(self):
        rows = []
        for field, alias in SEMANTICS.items():
            result = f'MeshBuffers.Semantic<{ALIASES[alias]}>'
            method = field.endswith(')')
            rows.append(dict(name='MeshBuffers.' + field, id='s:' + field, status='available',
                             path=['MeshBuffers', field], result=result, parameters=['String'] if method else [],
                             declaration=(f'static func blendShapeOffsets(named: String) -> {result}' if method
                                          else f'static let {field}: {result}'),
                             kind='type.method' if method else 'type.property'))
        add_semantics(self.emitter, rows)
        self.assertEqual(len(self.emitter.report), len(rows))
        self.assertEqual(set(SEMANTICS.values()), set(ALIASES))
        managed = decorate_managed(self.emitter, {})
        self.assertIn('MeshBuffersPositionsKey Positions', managed)
        self.assertIn('MeshBuffersNormalsKey Normals', managed)
        self.assertIn('MeshBuffersTangentsKey Bitangents', managed)
        self.assertIn('MeshBuffersBlendShapeOffsetsKey BlendShapeOffsets(string arg0)', managed)
        rows[0]['declaration'] = 'static let positions: MeshBuffers.Semantic<SIMD2<Float>>'
        with self.assertRaisesRegex(ValueError, 'mesh semantic'):
            add_semantics(self.emitter, rows)
