import unittest
from emit import Emitter, cs_type
from mesh_inputs import GENERATE, SKELETON, TEXT, lower, paragraph_enums


class MeshInputTests(unittest.TestCase):
    def test_skeleton_distinguishes_missing_parent_array_from_root_nodes(self):
        row = lower(dict(name=SKELETON, path=['MeshResource', 'Skeleton', SKELETON.split('.')[-1]],
                         parameters=['String', '[String]', '[simd_float4x4]', '[Transform]?', '[Int?]?'],
                         result='Void', id='s:array', kind='init', declaration='init?(id: String, jointNames: [String], '
                         'inverseBindPoseMatrices: [simd_float4x4], restPoseTransforms: [Transform]? = nil, '
                         'parentIndices: [Int?]? = nil)'))
        emitter = Emitter('Example', set())
        emitter.member('RealityKit', 'MeshResource.Skeleton', {}, row, 'Create', {})
        swift = '\n'.join(emitter.swift)
        managed = '\n'.join(emitter.managed)
        self.assertIn('nint?[]? arg4', managed)
        self.assertIn('arg4?.Length ?? -1', managed)
        self.assertIn('n4 < 0 ? nil', swift)
        self.assertIn('has4![k] == 0 ? nil : a4![k]', swift)
        self.assertIn('MeshResourceSkeleton? Create', managed)
        with self.assertRaisesRegex(ValueError, 'changed RealityKit mesh'):
            lower(dict(row, parameters=[*row['parameters'][:-1], '[Int]?']))

    def test_text_uses_typed_framework_objects(self):
        generate = lower(dict(name=GENERATE, parameters=['String', 'Float', 'MeshResource.Font', 'CGRect',
                                                         'CTTextAlignment', 'CTLineBreakMode']))
        attributed = lower(dict(name=TEXT, parameters=['AttributedString', 'MeshResource.GenerateTextOptions',
                                                       'MeshResource.ShapeExtrusionOptions']))
        self.assertEqual(cs_type(generate['parameters'][2]), 'global::UIKit.UIFont')
        self.assertEqual(cs_type(attributed['parameters'][0]), 'global::Foundation.NSAttributedString')
        with self.assertRaisesRegex(ValueError, 'changed RealityKit mesh'):
            lower(dict(attributed, parameters=['String', *attributed['parameters'][1:]]))

    def test_paragraph_enums_require_correct_core_text_abi(self):
        def declaration(name, prefix, members):
            fields = ', '.join(prefix + item + ' = ' + str(i) for i, item in enumerate(members.split()))
            return 'typedef CF_ENUM(uint8_t, ' + name + ') {' + fields + '};'
        header = declaration('CTTextAlignment', 'kCTTextAlignment', 'Left Right Center Justified Natural')
        header += declaration('CTLineBreakMode', 'kCTLineBreakBy',
                              'WordWrapping CharWrapping Clipping TruncatingHead TruncatingTail TruncatingMiddle')
        self.assertIn('CTTextAlignment : byte', paragraph_enums(header))
        for bad in (header.replace('uint8_t', 'uint32_t'), header.replace('Clipping = 2', 'Clipping = 7'),
                    header.replace('Natural', 'Custom')):
            with self.assertRaisesRegex(ValueError, 'Unexpected CoreText'):
                paragraph_enums(bad)
