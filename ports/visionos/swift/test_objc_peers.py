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
        self.assertEqual(result['parameters'], ['AVFoundation.AVPlayer?', '[UIImage]', 'Metal.MTLTextureDescriptor',
                                                'any MTLTexture', 'UIView!'])
        self.assertEqual(result['result'], 'UIKit.UIImage?')
        self.assertEqual(result['objcPeers'], ['AVPlayer', 'MTLTextureDescriptor', 'UIImage'])
        self.assertEqual(objc_peers.lower(row, 'UIKit')['result'], 'UIImage?')
        self.assertEqual(objc_peers.lower(row, 'AVFAudio')['parameters'][0], 'AVPlayer?')
        self.assertEqual(row['result'], 'UIImage?')

    def test_borrow_is_not_a_mutable_or_consuming_argument(self):
        for modifier in ('inout', 'isolated', 'sending', 'borrowing', 'consuming'):
            row = dict(parameters=['UIImage'], result='Void', declaration=f'func update(_ value: {modifier} UIImage)')
            self.assertIs(objc_peers.lower(row, 'SwiftUI'), row)
        with self.assertRaises(ValueError):
            objc_peers.register({'UIKit.UIImage': ('global::UIKit.UIView', 'UIKit.UIImage', None)})
