"""Allow Swift APIs to use concrete macios NSObject peers from other frameworks."""

import re


# Only object classes. Never erase the ownership rules of CF types, nested
# collections, protocols or Swift structs that may bridge to Objective-C.
CLASSES = {
    'AVFAudio': 'AVAudioBuffer AVAudioConverter AVAudioChannelLayout AVAudioEngine AVAudioFormat AVAudioNode AVAudioPCMBuffer '
                 'AVAudioSession AVAudioTime AVAudioUnit AVAudioUnitComponent AVMusicTrack AVSpeechUtterance',
    'AVFoundation': 'AVAsset AVAssetExportSession AVAssetTrack AVAudioMix AVPlayerItem AVCaptureSession AVDepthData AVMetadataItem AVPlayer AVPlayerLayer '
                    'AVVideoCompositionLayerInstruction AVPortraitEffectsMatte AVSampleBufferDisplayLayer AVSampleBufferVideoRenderer AVSemanticSegmentationMatte',
    'Contacts': 'CNContact CNPhoneNumber CNPostalAddress',
    'Foundation': 'NSAttributedString NSComparisonPredicate NSDecimalNumber NSError NSExpression '
                  'NSExtensionContext NSFileCoordinator NSItemProvider NSOrderedSet NSOrthography '
                  'NSSortDescriptor NSTextCheckingResult NSValue',
    'CoreImage': 'CIBarcodeDescriptor CIColor CIContext CIFilter CIImage',
    'CoreLocation': 'CLLocation CLFloor CLLocationSourceInformation',
    'MapKit': 'MKMapItem',
    'Metal': 'MTLFunctionConstantValues MTLFunctionStitchingFunctionNode MTLRenderPassDescriptor MTLSamplerDescriptor MTLTextureDescriptor MTLVertexDescriptor',
    'Photos': 'PHCloudIdentifier PHLivePhoto PHPhotoLibrary',
    'QuartzCore': 'CAAnimation CADisplayLink CALayer CAMediaTimingFunction',
    'SceneKit': 'SCNHitTestResult SCNNode SCNScene',
    'SpriteKit': 'SKNode',
    'UIKit': 'NSTextListElement NSTextSelection UIAccessibilityCustomRotor UIControl UIAction UITab UICommandAlternate UIBarButtonItem UIBezierPath UIColor UIContextMenuInteraction UIEvent UIEventAttribution UIFindInteraction '
             'UIFont UIGestureRecognizer UIImage UIKey UIKeyCommand UIMenu UIMenuElement UIResponder UIScene UIScrollView '
             'UITextSelectionDisplayInteraction UITraitCollection UIView UIViewController UIWindow UIWindowScene',
    'UserNotifications': 'UNNotificationResponse',
    'Accessibility': 'AXDataPoint AXDataSeriesDescriptor',
    'CloudKit': 'CKContainer CKRecord CKRecordZone CKShare CKShareMetadata CKSubscription',
    'CoreData': 'NSManagedObjectContext NSManagedObjectModel',
    'CoreHaptics': 'CHHapticEngine',
    'CoreML': 'MLFeatureValue MLModel MLMultiArray',
    'CoreSpotlight': 'CSSearchableIndex CSSearchableItemAttributeSet',
    'EventKit': 'EKEventStore',
    'GameKit': 'GKPlayer',
    'HealthKit': 'HKQueryDescriptor',
    'Intents': 'INIntent INPersonHandle INReservationAction',
    'JavaScriptCore': 'JSContext',
    'LinkPresentation': 'LPLinkMetadata',
    'MetalPerformanceShaders': 'MPSCommandBuffer MPSImage MPSMatrix MPSNDArray MPSVector',
    'MetalPerformanceShadersGraph': 'MPSGraphOperation MPSGraphTensor MPSGraphTensorData',
    'ModelIO': 'MDLAsset MDLLight MDLLightProbe MDLMaterialProperty MDLMesh MDLObject MDLSubmesh MDLTexture MDLVertexDescriptor',
    'PassKit': 'PKPaymentSummaryItem PKShippingMethod',
    'PDFKit': 'PDFSelection PDFDocument',
    'PencilKit': 'PKToolPicker',
}
NAMESPACES = {'QuartzCore': 'CoreAnimation', 'AVFAudio': 'AVFoundation'}
ALIASES = {'AVAudioPCMBuffer': 'AVAudioPcmBuffer', 'PDFSelection': 'PdfSelection', 'PDFDocument': 'PdfDocument'}
MODULES = {name: module for module, names in CLASSES.items() for name in names.split()}


def managed(name):
    module = MODULES[name]
    return NAMESPACES.get(module, module) + '.' + ALIASES.get(name, name)


def swift_name(module, name):
    # The UIKit graph still uses the original Objective-C class name.
    return module + '.' + {'CKShareMetadata': 'CKShare.Metadata'}.get(name, name)


def register(objects):
    for name, module in MODULES.items():
        qualified = swift_name(module, name)
        entry = 'global::' + managed(name), qualified, None
        if objects.setdefault(qualified, entry)[:2] != entry[:2]:
            raise ValueError('Conflicting macios object peer ' + qualified)


def register_arrays(arrays):
    # The NSArray adapter copies a single level of nonoptional NSObject
    # elements. Do not widen the cast to protocols, structs or nested arrays.
    for name, module in MODULES.items():
        key = '[' + swift_name(module, name) + ']'
        value = 'global::' + managed(name)
        if arrays.setdefault(key, value) != value:
            raise ValueError('Conflicting macios array peer ' + key)


def lower(row, module):
    if re.search(r'\b(inout|borrowing|consuming|sending|isolated)\b', row['declaration']):
        return row
    used = set()

    def qualify(t):
        name = t.removesuffix('?')
        if name.startswith('[') and name.endswith(']') and (element := name[1:-1]) in MODULES:
            used.add(element)
            return '[' + swift_name(MODULES[element], element) + ']' + t[len(name):]
        origin = MODULES.get(name)
        if not origin or origin == module or {origin, module} == {'AVFAudio', 'AVFoundation'}:
            return t
        used.add(name)
        return swift_name(origin, name) + t[len(name):]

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
