import unittest

from emit import adopt_object, lower_cf_references, retain_object, cs_type


class CFReferences(unittest.TestCase):
    def setUp(self):
        self.row = dict(parameters=['CVPixelBuffer', 'CGImage?', 'CVImageBuffer', '[CGImage]'],
                        result='CMFormatDescription?', declaration='func convert()')

    def test_only_known_nominal_types_are_lowered(self):
        result = lower_cf_references(self.row, set())
        self.assertEqual(result['parameters'], ['CoreVideo.CVPixelBuffer', 'CoreGraphics.CGImage?',
                                                'CVImageBuffer', '[CGImage]'])
        self.assertEqual(result['result'], 'CoreMedia.CMFormatDescription?')
        self.assertEqual(lower_cf_references(self.row, {'CGImage'})['parameters'][1], 'CGImage?')

    def test_explicit_ownership_is_not_rewritten(self):
        for effect in ('inout', 'consuming', 'borrowing', 'sending', 'isolated'):
            row = dict(self.row, declaration='func convert(_ image: ' + effect + ' CGImage)')
            self.assertIs(lower_cf_references(row, set()), row)

    def test_retain_and_type_checked_adoption_are_paired(self):
        for name in ('CoreMedia.CMFormatDescription', 'CoreVideo.CVPixelBuffer', 'CoreGraphics.CGImage',
                     'CoreGraphics.CGPath', 'CoreGraphics.CGColor', 'CoreGraphics.CGContext', 'ImageIO.CGImageSource'):
            with self.subTest(name=name):
                self.assertEqual(cs_type(name + '?'), 'global::' + name + '?')
                self.assertIn('Unmanaged.passRetained($0 as ' + name + ')', retain_object(name + '?', 'f()'))
                self.assertIn('data == 0 ? null : ', adopt_object(name + '?'))
                self.assertIn('GetINativeObject<global::' + name + '>(data, owns: true)', adopt_object(name))
