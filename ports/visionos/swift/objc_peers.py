"""Allow Swift APIs to use concrete macios NSObject peers from other frameworks."""

import re


# Only object classes. Never erase the ownership rules of CF types, nested
# collections, protocols or Swift structs that may bridge to Objective-C.
CLASSES = {
    'AVFAudio': 'AVAudioBuffer AVAudioChannelLayout AVAudioEngine AVAudioFormat AVAudioNode AVAudioPCMBuffer '
                 'AVAudioSession AVAudioTime AVAudioUnit AVMusicTrack AVSpeechUtterance',
    'AVFoundation': 'AVAsset AVAssetTrack AVCaptureSession AVDepthData AVMetadataItem AVPlayer AVPlayerLayer '
                    'AVPortraitEffectsMatte AVSampleBufferDisplayLayer AVSampleBufferVideoRenderer AVSemanticSegmentationMatte',
    'Contacts': 'CNContact CNPhoneNumber CNPostalAddress',
    'CoreImage': 'CIBarcodeDescriptor CIColor CIContext CIFilter CIImage',
    'MapKit': 'MKMapItem',
    'Metal': 'MTLFunctionConstantValues MTLRenderPassDescriptor MTLSamplerDescriptor MTLTextureDescriptor MTLVertexDescriptor',
    'Photos': 'PHLivePhoto PHPhotoLibrary',
    'QuartzCore': 'CAAnimation CADisplayLink CALayer CAMediaTimingFunction',
    'SceneKit': 'SCNNode SCNScene',
    'SpriteKit': 'SKNode',
    'UIKit': 'UIBarButtonItem UIBezierPath UIColor UIContextMenuInteraction UIEvent UIEventAttribution UIFindInteraction '
             'UIFont UIGestureRecognizer UIImage UIKey UIKeyCommand UIMenu UIMenuElement UIResponder UIScene UIScrollView '
             'UITextSelectionDisplayInteraction UITraitCollection UIView UIViewController UIWindow UIWindowScene',
    'UserNotifications': 'UNNotificationResponse',
}
NAMESPACES = {'QuartzCore': 'CoreAnimation', 'AVFAudio': 'AVFoundation'}
ALIASES = {'AVAudioPCMBuffer': 'AVAudioPcmBuffer'}
MODULES = {name: module for module, names in CLASSES.items() for name in names.split()}


def managed(name):
    module = MODULES[name]
    return NAMESPACES.get(module, module) + '.' + ALIASES.get(name, name)


def register(objects):
    for name, module in MODULES.items():
        qualified = module + '.' + name
        entry = 'global::' + managed(name), qualified, None
        if objects.setdefault(qualified, entry)[:2] != entry[:2]:
            raise ValueError('Conflicting macios object peer ' + qualified)


def lower(row, module):
    if re.search(r'\b(inout|borrowing|consuming|sending|isolated)\b', row['declaration']):
        return row
    used = set()

    def qualify(t):
        name = t.removesuffix('?')
        origin = MODULES.get(name)
        if not origin or origin == module or {origin, module} == {'AVFAudio', 'AVFoundation'}:
            return t
        used.add(name)
        return origin + '.' + t

    parameters = [qualify(p) for p in row['parameters']]
    result = qualify(row['result'])
    if not used:
        return row
    return dict(row, parameters=parameters, result=result, objcPeers=sorted(used))


def verify(tables, wrappers):
    reference = None
    for table in tables.values():
        found = {}
        for row in table['symbols']:
            name = row['name']
            if row['kind'] != 'class' or name not in MODULES or row['framework'] != MODULES[name]:
                continue
            if (name in found or row['status'] not in ('available', 'introduced-later')
                    or wrappers.get(name) != managed(name)):
                raise ValueError('Missing or ambiguous Objective-C class peer ' + name)
            found[name] = row
        if found.keys() != MODULES.keys() or (reference is not None and found != reference):
            raise ValueError('Review device and simulator object peers ' + str(sorted(MODULES.keys() - found.keys())))
        reference = found
