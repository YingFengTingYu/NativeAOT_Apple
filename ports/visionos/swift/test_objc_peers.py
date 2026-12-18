import unittest

import objc_peers


class ObjectPeers(unittest.TestCase):
    def test_pair_before_projecting(self):
        rows = [dict(name=n, framework=m, status='available', kind='class') for n, m in objc_peers.MODULES.items()]
        wrappers = {n: objc_peers.managed(n) for n in objc_peers.MODULES}
        tables = {target: dict(symbols=rows[:]) for target in ('device', 'simulator')}
        objc_peers.verify(tables, wrappers)
        self.assertEqual(wrappers['AVAudioPCMBuffer'], 'AVFoundation.AVAudioPcmBuffer')
        self.assertEqual(wrappers['CALayer'], 'CoreAnimation.CALayer')
        with self.assertRaises(ValueError):
            objc_peers.verify(tables, dict(wrappers, UIImage='Foundation.NSObject'))
        tables['simulator']['symbols'].pop()
        with self.assertRaises(ValueError):
            objc_peers.verify(tables, wrappers)

    def test_required_optional_and_module_identity(self):
        row = dict(parameters=['AVPlayer?', '[UIImage]', 'MTLTextureDescriptor', 'any MTLTexture', 'UIView!'],
                   result='UIImage?', declaration='func sample()')
        result = objc_peers.lower(row, 'RealityKit')
        self.assertEqual(result['parameters'], ['AVFoundation.AVPlayer?', '[UIKit.UIImage]', 'Metal.MTLTextureDescriptor',
                                                'any MTLTexture', 'UIView!'])
        self.assertEqual(result['result'], 'UIKit.UIImage?')
        self.assertEqual(result['objcPeers'], ['AVPlayer', 'MTLTextureDescriptor', 'UIImage'])
        self.assertEqual(objc_peers.lower(row, 'UIKit')['result'], 'UIImage?')
        self.assertEqual(objc_peers.lower(row, 'AVFAudio')['parameters'][0], 'AVPlayer?')
        self.assertEqual(row['result'], 'UIImage?')

    def test_nominal_foundation_peers_keep_optional_and_value_types_distinct(self):
        row = dict(parameters=['NSAttributedString?', 'AttributedString', 'any Error', '[NSSortDescriptor]'],
                   result='NSDecimalNumber?', declaration='func sample()')
        projected = objc_peers.lower(row, 'UIKit')
        self.assertEqual(projected['parameters'], ['Foundation.NSAttributedString?', 'AttributedString', 'any Error',
                                                   '[Foundation.NSSortDescriptor]'])
        self.assertEqual(projected['result'], 'Foundation.NSDecimalNumber?')
        self.assertEqual(objc_peers.lower(row, 'Foundation')['parameters'][0], 'NSAttributedString?')

    def test_renamed_cloudkit_metadata(self):
        objects = {}
        objc_peers.register(objects)
        row = dict(parameters=[], result='CKShareMetadata?', declaration='var cloudKitShareMetadata: CKShareMetadata?')
        key = objc_peers.lower(row, 'UIKit')['result']
        self.assertEqual(key, 'CloudKit.CKShare.Metadata?')
        self.assertEqual(objects[key[:-1]][0], 'global::CloudKit.CKShareMetadata')

    def test_exact_array_elements_and_nullable_container(self):
        arrays = {}
        objc_peers.register_arrays(arrays)
        self.assertEqual(arrays['[AVFAudio.AVAudioPCMBuffer]'], 'global::AVFoundation.AVAudioPcmBuffer')
        row = dict(parameters=['[CALayer]?', '[CALayer?]', '[[UIImage]]', '[any MTLTexture]'],
                   result='[UIMenuElement]', declaration='func sample()')
        result = objc_peers.lower(row, 'UIKit')
        self.assertEqual(result['parameters'], ['[QuartzCore.CALayer]?', '[CALayer?]', '[[UIImage]]', '[any MTLTexture]'])
        self.assertEqual(result['result'], '[UIKit.UIMenuElement]')
        self.assertEqual(result['objcPeers'], ['CALayer', 'UIMenuElement'])
        with self.assertRaises(ValueError):
            objc_peers.register_arrays({'[UIKit.UIView]': 'global::Foundation.NSObject'})

    def test_borrow_is_not_a_mutable_or_consuming_argument(self):
        for modifier in ('inout', 'isolated', 'sending', 'borrowing', 'consuming'):
            row = dict(parameters=['UIImage'], result='Void', declaration=f'func update(_ value: {modifier} UIImage)')
            self.assertIs(objc_peers.lower(row, 'SwiftUI'), row)
        with self.assertRaises(ValueError):
            objc_peers.register({'UIKit.UIImage': ('global::UIKit.UIView', 'UIKit.UIImage', None)})
