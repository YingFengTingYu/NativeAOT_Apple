#!/usr/bin/env python3
"""Join SDK graphs with audited macios exports without counting smoke tests as whole frameworks."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from sdk_index import HERE, MINIMUM, OUTPUT, TARGETS
from config import FRAMEWORK

BASELINE = HERE / 'sdk-index-baseline.json'

# Only individual selectors with explicit assertions in RegistrarProbe.
# A marker about a delegate never verifies all members on its class or protocol.
EXERCISES = {
    'spatial accessory and stylus discovery': [
        'c:objc(cs)GCDeviceType(cm)deviceTypeWithIdentifier:',
        'c:objc(cs)GCDeviceType(cpy)spatialAccessoryType',
        'c:objc(cs)GCDeviceType(py)localizedDescription',
        'c:objc(cs)GCSpatialAccessory(cpy)spatialAccessories',
        'c:objc(cs)GCStylus(cpy)styli',
    ],
    'gamepad settings queue and handler removal': [
        'c:objc(cs)GCControllerHomeButtonSettingsManager(im)init',
        'c:objc(cs)GCControllerHomeButtonSettingsManager(im)initWithQueue:',
        'c:objc(cs)GCControllerHomeButtonSettingsManager(py)settingsDidChangeHandler',
    ],
    'gamepad UIKit event interaction and detach': [
        'c:objc(cs)GCEventInteraction(im)init',
        'c:objc(cs)GCEventInteraction(py)handledEventTypes',
        'c:objc(cs)GCEventInteraction(py)receivesEventsInView',
    ],
    'gamepad profile dictionaries and key identity': [
        'c:objc(cs)GCPhysicalInputProfile(py)axes',
        'c:objc(cs)GCPhysicalInputProfile(py)buttons',
        'c:objc(cs)GCPhysicalInputProfile(py)dpads',
        'c:objc(cs)GCPhysicalInputProfile(py)elements',
        'c:objc(cs)GCPhysicalInputProfile(py)touchpads',
    ],
    'gamepad physical element counts alias index and enumeration': [
        'c:objc(cs)GCPhysicalInputElementCollection(im)elementEnumerator',
        'c:objc(cs)GCPhysicalInputElementCollection(im)elementForAlias:',
        'c:objc(cs)GCPhysicalInputElementCollection(im)objectForKeyedSubscript:',
        'c:objc(cs)GCPhysicalInputElementCollection(py)count',
        'c:objc(pl)GCDevicePhysicalInputState(py)axes',
        'c:objc(pl)GCDevicePhysicalInputState(py)buttons',
        'c:objc(pl)GCDevicePhysicalInputState(py)dpads',
        'c:objc(pl)GCDevicePhysicalInputState(py)elements',
        'c:objc(pl)GCDevicePhysicalInputState(py)switches',
    ],
    'gamepad input and handler queue restoration': [
        'c:objc(pl)GCDevice(py)handlerQueue',
        'c:objc(pl)GCDevicePhysicalInput(py)queue',
    ],
    'URL components and mutable request headers': [
        'c:objc(cs)NSMutableURLRequest(im)setValue:forHTTPHeaderField:',
        'c:objc(cs)NSMutableURLRequest(py)HTTPMethod',
        'c:objc(cs)NSMutableURLRequest(py)cachePolicy',
        'c:objc(cs)NSMutableURLRequest(py)timeoutInterval',
        'c:objc(cs)NSURLComponents(im)initWithString:',
        'c:objc(cs)NSURLComponents(im)initWithURL:resolvingAgainstBaseURL:',
        'c:objc(cs)NSURLComponents(py)URL',
        'c:objc(cs)NSURLComponents(py)fragment',
        'c:objc(cs)NSURLComponents(py)host',
        'c:objc(cs)NSURLComponents(py)path',
        'c:objc(cs)NSURLComponents(py)percentEncodedQuery',
        'c:objc(cs)NSURLComponents(py)queryItems',
        'c:objc(cs)NSURLQueryItem(im)initWithName:value:',
        'c:objc(cs)NSURLQueryItem(py)name',
        'c:objc(cs)NSURLQueryItem(py)value',
        'c:objc(cs)NSURLRequest(im)valueForHTTPHeaderField:',
    ],
    'ephemeral session task snapshot and local data completion': [
        'c:objc(cs)NSURLSession(cm)sessionWithConfiguration:',
        'c:objc(cs)NSURLSession(im)dataTaskWithURL:completionHandler:',
        'c:objc(cs)NSURLSession(im)downloadTaskWithURL:',
        'c:objc(cs)NSURLSession(im)getAllTasksWithCompletionHandler:',
        'c:objc(cs)NSURLSession(im)invalidateAndCancel',
        'c:objc(cs)NSURLSession(im)uploadTaskWithRequest:fromData:',
        'c:objc(cs)NSURLSession(im)webSocketTaskWithURL:',
        'c:objc(cs)NSURLSession(py)configuration',
        'c:objc(cs)NSURLSessionConfiguration(cpy)ephemeralSessionConfiguration',
        'c:objc(cs)NSURLSessionConfiguration(py)timeoutIntervalForRequest',
        'c:objc(cs)NSURLSessionTask(im)cancel',
        'c:objc(cs)NSURLSessionTask(im)resume',
        'c:objc(cs)NSURLSessionTask(py)originalRequest',
        'c:objc(cs)NSURLSessionTask(py)state',
        'c:objc(cs)NSURLSessionTask(py)taskDescription',
        'c:objc(cs)NSURLSessionTask(py)taskIdentifier',
    ],
    'TextKit selection location and callback stop flags': [
        'c:objc(cs)NSTextRange(im)containsLocation:',
        'c:objc(cs)NSTextRange(im)initWithLocation:',
        'c:objc(cs)NSTextRange(im)initWithLocation:endLocation:',
        'c:objc(cs)NSTextRange(py)endLocation',
        'c:objc(cs)NSTextRange(py)location',
        'c:objc(pl)NSTextSelectionDataSource(im)enumerateCaretOffsetsInLineFragmentAtLocation:usingBlock:',
        'c:objc(pl)NSTextSelectionDataSource(im)enumerateSubstringsFromLocation:options:usingBlock:',
        'c:objc(pl)NSTextSelectionDataSource(im)locationFromLocation:withOffset:',
        'c:objc(pl)NSTextSelectionDataSource(im)offsetFromLocation:toLocation:',
        'c:objc(pl)NSTextSelectionDataSource(py)documentRange',
    ],
    'document types and nested typed arrays': [
        'c:objc(cs)UTType(cm)typeWithFilenameExtension:conformingToType:',
        'c:objc(cs)UTType(cm)typeWithIdentifier:',
        'c:objc(cs)UTType(cm)typeWithMIMEType:conformingToType:',
        'c:objc(cs)UTType(im)conformsToType:',
        'c:objc(cs)UTType(im)isSubtypeOfType:',
        'c:objc(cs)UTType(im)isSupertypeOfType:',
        'c:objc(cs)UTType(py)declared',
        'c:objc(cs)UTType(py)dynamic',
        'c:objc(cs)UTType(py)identifier',
        'c:objc(cs)UTType(py)preferredFilenameExtension',
        'c:objc(cs)UTType(py)preferredMIMEType',
        'c:objc(cs)UTType(py)publicType',
        'c:objc(cs)UTType(py)tags',
    ],
    'document picker content type configuration': [
        'c:objc(cs)UIDocumentPickerViewController(im)initForOpeningContentTypes:asCopy:',
        'c:objc(cs)UIDocumentPickerViewController(py)allowsMultipleSelection',
        'c:objc(cs)UIDocumentPickerViewController(py)shouldShowFileExtensions',
    ],
    'UUID and local HTTP response metadata': [
        'c:objc(cs)NSHTTPURLResponse(cm)localizedStringForStatusCode:',
        'c:objc(cs)NSHTTPURLResponse(im)initWithURL:statusCode:HTTPVersion:headerFields:',
        'c:objc(cs)NSHTTPURLResponse(im)valueForHTTPHeaderField:',
        'c:objc(cs)NSHTTPURLResponse(py)statusCode',
        'c:objc(cs)NSUUID(im)compare:',
        'c:objc(cs)NSUUID(im)initWithUUIDString:',
        'c:objc(cs)NSUUID(py)UUIDString',
    ],
    'PCM pointers and stream layout round trip': [
        'c:objc(cs)AVAudioBuffer(py)audioBufferList',
        'c:objc(cs)AVAudioBuffer(py)mutableAudioBufferList',
        'c:objc(cs)AVAudioChannelLayout(im)initWithLayout:',
        'c:objc(cs)AVAudioChannelLayout(im)initWithLayoutTag:',
        'c:objc(cs)AVAudioChannelLayout(im)isEqual:',
        'c:objc(cs)AVAudioChannelLayout(py)layout',
        'c:objc(cs)AVAudioFormat(im)initWithStreamDescription:',
        'c:objc(cs)AVAudioFormat(im)initWithStreamDescription:channelLayout:',
        'c:objc(cs)AVAudioFormat(im)isEqual:',
        'c:objc(cs)AVAudioFormat(py)streamDescription',
        'c:objc(cs)AVAudioPCMBuffer(py)floatChannelData',
        'c:objc(cs)AVAudioPCMBuffer(py)int16ChannelData',
        'c:objc(cs)AVAudioPCMBuffer(py)int32ChannelData',
    ],
    'audio timestamp construction and value return': [
        'c:objc(cs)AVAudioTime(cm)timeWithAudioTimeStamp:sampleRate:',
        'c:objc(cs)AVAudioTime(im)initWithAudioTimeStamp:sampleRate:',
        'c:objc(cs)AVAudioTime(py)audioTimeStamp',
    ],
    'audio mixing protocol gain pan and position': [
        'c:objc(pl)AVAudio3DMixing(py)position',
        'c:objc(pl)AVAudioMixing(py)volume',
        'c:objc(pl)AVAudioStereoMixing(py)pan',
    ],
    'MIDI event timing, writeback and removal': [
        'c:objc(cs)AVMIDINoteEvent(im)initWithChannel:key:velocity:duration:',
        'c:objc(cs)AVMIDINoteEvent(py)channel',
        'c:objc(cs)AVMIDINoteEvent(py)duration',
        'c:objc(cs)AVMIDINoteEvent(py)key',
        'c:objc(cs)AVMIDINoteEvent(py)velocity',
        'c:objc(cs)AVMusicTrack(im)addEvent:atBeat:',
        'c:objc(cs)AVMusicTrack(im)enumerateEventsInRange:usingBlock:',
    ],
    'audio node creation and converter end of stream': [
        'c:objc(cs)AVAudioConverter(im)convertToBuffer:error:withInputFromBlock:',
        'c:objc(cs)AVAudioSinkNode(im)initWithReceiverBlock:',
        'c:objc(cs)AVAudioSourceNode(im)initWithFormat:renderBlock:',
    ],
    'spatial audio listener and speech marker factories': [
        'c:objc(cs)AVAudioEnvironmentNode(py)listenerPosition',
        'c:objc(cs)AVSpeechSynthesisMarker(im)initWithBookmarkName:atByteSampleOffset:',
        'c:objc(cs)AVSpeechSynthesisMarker(im)initWithWordRange:atByteSampleOffset:',
    ],
    'text view protocols, menu leaf and native copy': [
        'c:objc(pl)NSCopying(im)copyWithZone:',
        'c:objc(pl)UIAccessibilityIdentification(py)accessibilityIdentifier',
        'c:objc(pl)UIContentSizeCategoryAdjusting(py)adjustsFontForContentSizeCategory',
        'c:objc(pl)UIMenuLeaf(py)title',
        'c:objc(pl)UIPasteConfigurationSupporting(py)pasteConfiguration',
        'c:objc(pl)UITextDraggable(py)textDragActive',
        'c:objc(pl)UITextDraggable(py)textDragDelegate',
        'c:objc(pl)UITextDroppable(py)textDropActive',
        'c:objc(pl)UITextDroppable(py)textDropDelegate',
        'c:objc(pl)UITextPasteConfigurationSupporting(py)pasteDelegate',
        'c:objc(pl)UITraitEnvironment(py)traitCollection',
    ],
    'CoreAudioTypes linear PCM constant': [
        'c:@Ea@kAudioFormatLinearPCM@kAudioFormatLinearPCM',
    ],
    'UIKit empty selection constant': [
        'c:@Ea@UISegmentedControlNoSegment@UISegmentedControlNoSegment',
    ],
    'JavaScriptCore local array expression': [
        'c:objc(cs)JSContext(im)init',
        'c:objc(cs)JSContext(py)name',
        'c:objc(cs)JSContext(im)evaluateScript:',
        'c:objc(cs)JSContext(py)exception',
        'c:objc(cs)JSValue(py)isNumber',
        'c:objc(cs)JSValue(im)toInt32',
    ],
    'SceneKit geometry and node identity': [
        'c:objc(cs)SCNBox(cm)boxWithWidth:height:length:chamferRadius:',
        'c:objc(cs)SCNBox(py)width',
        'c:objc(cs)SCNBox(py)height',
        'c:objc(cs)SCNBox(py)length',
        'c:objc(cs)SCNBox(py)chamferRadius',
        'c:objc(cs)SCNNode(cm)nodeWithGeometry:',
        'c:objc(cs)SCNNode(py)name',
        'c:objc(cs)SCNNode(py)geometry',
    ],
    'CryptoTokenKit local TLV encoding': [
        'c:objc(cs)TKSimpleTLVRecord(im)initWithTag:value:',
        'c:objc(cs)TKTLVRecord(py)tag',
        'c:objc(cs)TKTLVRecord(py)value',
        'c:objc(cs)TKTLVRecord(py)data',
    ],
    'PassKit LinkPresentation and ClassKit local objects': [
        'c:objc(cs)PKPaymentRequest(py)countryCode',
        'c:objc(cs)PKPaymentRequest(py)currencyCode',
        'c:objc(cs)LPLinkMetadata(py)title',
        'c:objc(cs)CLSQuantityItem(im)initWithIdentifier:title:',
        'c:objc(cs)CLSQuantityItem(py)quantity',
    ],
    'PDFKit page identity and removal': [
        'c:objc(cs)PDFDocument(im)init',
        'c:objc(cs)PDFPage(im)init',
        'c:objc(cs)PDFDocument(im)insertPage:atIndex:',
        'c:objc(cs)PDFDocument(py)pageCount',
        'c:objc(cs)PDFDocument(im)pageAtIndex:',
        'c:objc(cs)PDFDocument(im)indexForPage:',
        'c:objc(cs)PDFDocument(im)removePageAtIndex:',
    ],
    'GameplayKit edges and SpriteKit node': [
        'c:objc(cs)GKGraphNode(im)addConnectionsToNodes:bidirectional:',
        'c:objc(cs)GKGraphNode(py)connectedNodes',
        'c:objc(cs)GKGraphNode(im)removeConnectionsToNodes:bidirectional:',
        'c:objc(cs)SKNode(im)init',
        'c:objc(cs)SKNode(py)position',
        'c:objc(cs)SKNode(py)zPosition',
    ],
    'CoreBluetooth UUID and HealthKit length': [
        'c:objc(cs)CBUUID(cm)UUIDWithString:',
        'c:objc(cs)CBUUID(py)data',
        'c:objc(cs)CBUUID(cm)UUIDWithData:',
        'c:objc(cs)CBUUID(py)UUIDString',
        'c:objc(cs)HKUnit(cm)meterUnit',
        'c:objc(cs)HKUnit(cm)unitFromString:',
        'c:objc(cs)HKQuantity(cm)quantityWithUnit:doubleValue:',
        'c:objc(cs)HKQuantity(im)isCompatibleWithUnit:',
        'c:objc(cs)HKQuantity(im)doubleValueForUnit:',
    ],
    'CoreML configuration MapKit camera Vision point': [
        'c:objc(cs)MLModelConfiguration(py)computeUnits',
        'c:objc(cs)MKMapCamera(py)heading',
        'c:objc(cs)MKMapCamera(py)centerCoordinateDistance',
        'c:objc(cs)VNPoint(im)initWithX:y:',
        'c:objc(cs)VNPoint(im)distanceToPoint:',
    ],
    'notification provider and interruption level': [
        'c:objc(cs)UNMutableNotificationContent(py)interruptionLevel',
        'c:objc(cs)UNNotificationContent(im)contentByUpdatingWithProvider:error:',
        'c:objc(pl)UNNotificationContentProviding',
        'c:@UNAuthorizationOptionNone',
        'c:@UNNotificationActionOptionNone',
        'c:@UNNotificationCategoryOptionNone',
        'c:@UNNotificationPresentationOptionNone',
    ],
    'MetalKit mixed texture array and error': [
        'c:objc(cs)MTKTextureLoader(im)newTexturesWithContentsOfURLs:options:completionHandler:',
    ],
    'MetalKit ModelIO mesh buffer readback': [
        'c:objc(cs)MTKMeshBufferAllocator(im)initWithDevice:',
        'c:objc(pl)MDLMeshBufferAllocator(im)newBuffer:type:',
        'c:objc(pl)MDLMeshBuffer(py)length',
        'c:objc(pl)MDLMeshBuffer(py)type',
        'c:objc(pl)MDLMeshBuffer(im)fillData:offset:',
        'c:objc(cs)MTKMeshBuffer(py)length',
        'c:objc(cs)MTKMeshBuffer(py)type',
        'c:objc(cs)MTKMeshBuffer(py)allocator',
        'c:objc(cs)MTKMeshBuffer(py)offset',
        'c:objc(cs)MTKMeshBuffer(py)buffer',
        'c:objc(pl)MTLBuffer(im)contents',
        'c:objc(pl)MTLBuffer(py)length',
    ],
    'AVKit player assignment and detach': [
        'c:objc(cs)AVPlayer(py)muted',
        'c:objc(cs)AVPlayer(py)volume',
        'c:objc(cs)AVPlayerViewController(py)player',
        'c:objc(cs)AVPlayerViewController(py)showsPlaybackControls',
    ],
    'Core Image and Model IO material': [
        'c:objc(cs)CIColor(im)initWithRed:green:blue:alpha:',
        'c:objc(cs)CIColor(py)red',
        'c:objc(cs)CIColor(py)alpha',
        'c:objc(cs)MDLMaterialProperty(im)initWithName:semantic:float:',
        'c:objc(cs)MDLMaterialProperty(py)type',
        'c:objc(cs)MDLMaterialProperty(py)floatValue',
        'c:objc(cs)MDLMaterialProperty(py)semantic',
    ],
    'Core Data entities contact and picker': [
        'c:objc(cs)NSManagedObjectModel(py)entities',
        'c:objc(cs)NSEntityDescription(py)name',
        'c:objc(cs)CNMutableContact(py)givenName',
        'c:objc(cs)CNMutableContact(py)familyName',
        'c:objc(cs)PHPickerConfiguration(py)selectionLimit',
    ],
    'motion location haptics and speech queries': [
        'c:objc(cs)CLLocationManager(py)distanceFilter',
        'c:objc(cs)CMMotionManager(py)accelerometerUpdateInterval',
        'c:objc(cs)CHHapticEngine(cm)capabilitiesForHardware',
        'c:objc(pl)CHHapticDeviceCapability(py)supportsHaptics',
        'c:objc(pl)CHHapticDeviceCapability(py)supportsAudio',
        'c:objc(cs)SFSpeechRecognizer(cm)authorizationStatus',
    ],
    'CloudKit local record and zone': [
        'c:objc(cs)CKRecordZoneID(im)initWithZoneName:ownerName:',
        'c:objc(cs)CKRecordID(im)initWithRecordName:zoneID:',
        'c:objc(cs)CKRecord(im)initWithRecordType:recordID:',
        'c:objc(cs)CKRecord(py)recordType',
        'c:objc(cs)CKRecord(py)recordID',
        'c:objc(cs)CKRecordID(py)recordName',
        'c:objc(cs)CKRecordID(py)zoneID',
        'c:objc(cs)CKRecordZoneID(py)zoneName',
        'c:objc(cs)CKRecordZoneID(py)ownerName',
    ],
    'Intents airport and message': [
        'c:objc(cs)INAirport(im)initWithName:iataCode:icaoCode:',
        'c:objc(cs)INAirport(py)name',
        'c:objc(cs)INAirport(py)iataCode',
        'c:objc(cs)INAirport(py)icaoCode',
        'c:objc(cs)INSendMessageIntent(im)initWithRecipients:outgoingMessageType:content:speakableGroupName:conversationIdentifier:serviceName:sender:attachments:',
        'c:objc(cs)INSendMessageIntent(py)content',
        'c:objc(cs)INSendMessageIntent(py)conversationIdentifier',
    ],
    'notification attributed intent context': [
        'c:objc(cs)UNNotificationAttributedMessageContext(cm)contextWithSendMessageIntent:attributedContent:',
    ],
    'Metal compiler failure and function lookup': [
        'c:objc(pl)MTLDevice(im)newLibraryWithSource:options:error:',
        'c:objc(pl)MTLLibrary(py)functionNames',
        'c:objc(pl)MTLLibrary(im)newFunctionWithName:',
        'c:objc(pl)MTLFunction(py)name',
        'c:objc(pl)MTLFunction(py)functionType',
    ],
    'Metal function array and nil': [
        'c:objc(cs)MTLRenderPipelineFunctionsDescriptor(py)vertexAdditionalBinaryFunctions',
    ],
    'Metal managed compute dispatch and readback': [
        'c:objc(pl)MTLDevice(im)newComputePipelineStateWithFunction:error:',
        'c:objc(pl)MTLDevice(im)newBufferWithLength:options:',
        'c:objc(pl)MTLDevice(im)newCommandQueue',
        'c:objc(pl)MTLCommandQueue(im)commandBuffer',
        'c:objc(pl)MTLCommandBuffer(im)computeCommandEncoder',
        'c:objc(pl)MTLComputePipelineState(py)threadExecutionWidth',
        'c:objc(pl)MTLComputePipelineState(py)maxTotalThreadsPerThreadgroup',
        'c:objc(pl)MTLBuffer(py)length',
        'c:objc(pl)MTLBuffer(im)contents',
        'c:objc(pl)MTLResource(py)storageMode',
        'c:objc(pl)MTLComputeCommandEncoder(im)setComputePipelineState:',
        'c:objc(pl)MTLComputeCommandEncoder(im)setBuffer:offset:atIndex:',
        'c:objc(pl)MTLComputeCommandEncoder(im)dispatchThreadgroups:threadsPerThreadgroup:',
        'c:objc(pl)MTLCommandEncoder(im)endEncoding',
        'c:objc(pl)MTLCommandBuffer(im)commit',
        'c:objc(pl)MTLCommandBuffer(im)waitUntilCompleted',
        'c:objc(pl)MTLCommandBuffer(py)status',
        'c:objc(pl)MTLCommandBuffer(py)error',
    ],
    'mutable collection projections': [
        'c:objc(cs)NSMutableDictionary(im)addEntriesFromDictionary:',
        'c:objc(cs)NSMutableSet(im)initWithCapacity:',
        'c:objc(cs)NSMutableSet(im)removeAllObjects',
    ],
    'Foundation formatter nil and bundle path': [
        'c:objc(cs)NSNumberFormatter(py)minimumIntegerDigits',
        'c:objc(cs)NSNumberFormatter(py)locale',
        'c:objc(cs)NSNumberFormatter(im)numberFromString:',
        'c:objc(cs)NSNumberFormatter(im)stringFromNumber:',
        'c:objc(cs)NSFileManager(cpy)defaultManager',
        'c:objc(cs)NSFileManager(im)fileExistsAtPath:'],
    'UIKit segmented control and text field': [
        'c:objc(cs)UITextField(py)placeholder',
        'c:objc(cs)UITextField(py)text',
        'c:objc(cs)UISegmentedControl(im)insertSegmentWithTitle:atIndex:animated:',
        'c:objc(cs)UISegmentedControl(py)numberOfSegments',
        'c:objc(cs)UISegmentedControl(im)titleForSegmentAtIndex:',
        'c:objc(cs)UISegmentedControl(py)selectedSegmentIndex'],
    'UIKit table and configuration copy': [
        'c:objc(cs)UITableView(im)initWithFrame:style:',
        'c:objc(cs)UITableView(py)rowHeight',
        'c:objc(cs)UIListContentConfiguration(cm)cellConfiguration',
        'c:objc(cs)UIListContentConfiguration(py)text',
        'c:objc(cs)UIListContentView(im)initWithConfiguration:',
        'c:objc(cs)UIListContentView(py)configuration'],
    'Bezier path and Core Animation spring': [
        'c:objc(cs)UIBezierPath(im)moveToPoint:',
        'c:objc(cs)UIBezierPath(im)addLineToPoint:',
        'c:objc(cs)UIBezierPath(im)closePath',
        'c:objc(cs)UIBezierPath(py)bounds',
        'c:objc(cs)UIBezierPath(im)containsPoint:',
        'c:objc(cs)CASpringAnimation(py)mass',
        'c:objc(cs)CASpringAnimation(py)stiffness',
        'c:objc(cs)CASpringAnimation(py)damping',
        'c:objc(cs)CASpringAnimation(py)settlingDuration',
        'c:objc(cs)CABasicAnimation(py)fromValue'],
    'audio unit equalizer bands': [
        'c:objc(cs)AVAudioUnitEQ(im)initWithNumberOfBands:',
        'c:objc(cs)AVAudioUnitEQ(py)globalGain',
        'c:objc(cs)AVAudioUnitEQ(py)bands',
        'c:objc(cs)AVAudioUnitEQFilterParameters(py)gain'],
    'gamepad button native block and collection': [
        'c:objc(cs)GCControllerButtonInput(py)valueChangedHandler'],
    'gamepad snapshots and protocol lifetime': [
        'c:objc(cs)GCController(py)input',
        'c:objc(cs)GCControllerLiveInput(im)capture',
        'c:objc(pl)GCDevicePhysicalInputState(py)lastEventTimestamp',
        'c:objc(pl)GCDevicePhysicalInputState(py)lastEventLatency',
        'c:objc(pl)GCDevicePhysicalInput(py)inputStateQueueDepth',
        'c:objc(pl)GCDevicePhysicalInput(im)capture'],
    'spatial audio and now playing parity': [
        'c:objc(cs)AVAudioSession(py)intendedSpatialExperience',
        'c:objc(cs)AVAudioSession(py)intendedSpatialExperienceOptions',
        'c:objc(cs)AVAudioSession(py)isNowPlayingCandidate'],
    'TextKit attributed replacement and ranges': [
        'c:objc(cs)UITextView(im)initWithFrame:textContainer:',
        'c:objc(cs)UITextView(py)textContainer',
        'c:objc(cs)UITextView(py)textStorage',
        'c:objc(cs)NSTextContainer(py)lineFragmentPadding',
        'c:objc(pl)UITextInput(im)comparePosition:toPosition:',
        'c:objc(pl)UITextInput(im)attributedTextInRange:',
        'c:objc(pl)UITextInput(im)replaceRange:withAttributedText:'],
    'MetalKit synchronous and callback textures': [
        'c:objc(cs)MTKTextureLoader(im)initWithDevice:',
        'c:objc(cs)MTKTextureLoader(im)newTextureWithData:options:error:',
        'c:objc(cs)MTKTextureLoader(im)newTextureWithData:options:completionHandler:',
        'c:objc(pl)MTLTexture(py)width',
        'c:objc(pl)MTLTexture(py)height'],
    'virtual micro gamepad': [
        'c:objc(cs)GCController(cm)controllerWithMicroGamepad',
        'c:objc(cs)GCController(py)microGamepad',
        'c:objc(cs)GCMicroGamepad(py)buttonA',
        'c:objc(cs)GCMicroGamepad(py)dpad'],
    'audio route and PCM buffer': [
        'c:objc(cs)AVAudioFormat(im)initStandardFormatWithSampleRate:channels:',
        'c:objc(cs)AVAudioPCMBuffer(im)initWithPCMFormat:frameCapacity:',
        'c:objc(cs)AVAudioPCMBuffer(py)frameCapacity',
        'c:objc(cs)AVAudioPCMBuffer(py)frameLength',
        'c:objc(cs)AVAudioBuffer(py)format',
        'c:objc(cs)AVAudioFormat(py)sampleRate',
        'c:objc(cs)AVAudioFormat(py)channelCount',
        'c:objc(cs)AVAudioSession(py)currentRoute',
        'c:objc(cs)AVAudioSessionRouteDescription(py)inputs',
        'c:objc(cs)AVAudioSessionRouteDescription(py)outputs'],
    'notification actions calendar and category callback': [
        'c:objc(cs)UNCalendarNotificationTrigger(im)nextTriggerDate',
        'c:objc(cs)NSDateComponents(py)hour',
        'c:objc(cs)NSDateComponents(py)minute',
        'c:objc(cs)UNCalendarNotificationTrigger(cm)triggerWithDateMatchingComponents:repeats:',
        'c:objc(cs)UNCalendarNotificationTrigger(py)dateComponents',
        'c:objc(cs)UNNotificationAction(cm)actionWithIdentifier:title:options:',
        'c:objc(cs)UNNotificationAction(py)identifier',
        'c:objc(cs)UNNotificationAction(py)title',
        'c:objc(cs)UNNotificationCategory(cm)categoryWithIdentifier:actions:intentIdentifiers:options:',
        'c:objc(cs)UNNotificationCategory(py)identifier',
        'c:objc(cs)UNNotificationCategory(py)actions',
        'c:objc(cs)UNUserNotificationCenter(im)getNotificationCategoriesWithCompletionHandler:'],
    'text callback arrays and nil menu': [
        'c:objc(pl)UITextViewDelegate(im)textView:writingToolsIgnoredRangesInEnclosingRange:',
        'c:objc(pl)UITextViewDelegate(im)textView:editMenuForTextInRanges:suggestedActions:'],
    'text input view detach and display gamut': [
        'c:objc(cs)UITextView(py)inputView', 'c:objc(cs)UITextView(py)borderStyle',
        'c:objc(cs)UITraitCollection(cm)traitCollectionWithDisplayGamut:', 'c:objc(cs)UITraitCollection(py)displayGamut'],
    'audio route sharing policy and prompt style': [
        'c:objc(cs)AVAudioSession(py)routeSharingPolicy', 'c:objc(cs)AVAudioSession(py)promptStyle'],
    'audio input capability queries': [
        'c:objc(cs)AVAudioSession(py)isEchoCancelledInputAvailable', 'c:objc(cs)AVAudioSession(py)isMicrophoneInjectionAvailable'],
    'text ranges and Unicode callback': [
        'c:objc(pl)UITextViewDelegate(im)textView:shouldChangeTextInRanges:replacementText:',
        'c:objc(cs)UITextView(py)selectedRanges', 'c:objc(cs)NSValue(cm)valueWithRange:',
        'c:objc(cs)NSValue(py)rangeValue'],
    'text and scroll delegate release': [
        'c:objc(pl)UITextViewDelegate(im)textViewDidChange:',
        'c:objc(pl)UIScrollViewDelegate(im)scrollViewShouldScrollToTop:'],
    'MetalKit draw size color and release': [
        'c:objc(cs)MTLRenderPassColorAttachmentDescriptor(py)clearColor',
        'c:objc(cs)MTKView(py)currentRenderPassDescriptor',
        'c:objc(cs)MTLRenderPassDescriptor(py)colorAttachments',
        'c:objc(cs)MTLRenderPassColorAttachmentDescriptorArray(im)objectAtIndexedSubscript:',
        'c:objc(cs)MTLRenderPassAttachmentDescriptor(py)texture',
        'c:objc(cs)MTKView(im)draw', 'c:objc(cs)MTKView(py)clearColor',
        'c:objc(pl)MTKViewDelegate(im)drawInMTKView:',
        'c:objc(pl)MTKViewDelegate(im)mtkView:drawableSizeWillChange:'],
    'virtual gamepad button and axis': [
        'c:objc(cs)GCController(cm)controllerWithExtendedGamepad',
        'c:objc(cs)GCControllerAxisInput(im)setValue:', 'c:objc(cs)GCControllerButtonInput(im)setValue:',
        'c:objc(cs)GCControllerButtonInput(py)pressed'],
    'audio category and speech range release': [
        'c:objc(cs)AVAudioSession(cm)sharedInstance', 'c:objc(cs)AVAudioSession(py)category',
        'c:objc(cs)AVSpeechUtterance(im)initWithString:',
        'c:objc(pl)AVSpeechSynthesizerDelegate(im)speechSynthesizer:willSpeakRangeOfSpeechString:utterance:'],
    'notification settings and release': [
        'c:objc(cs)UNUserNotificationCenter(im)getNotificationSettingsWithCompletionHandler:',
        'c:objc(pl)UNUserNotificationCenterDelegate(im)userNotificationCenter:openSettingsForNotification:'],
}


def read(path):
    return json.loads(path.read_text())


def exercised(obj):
    """Use the same signed-off registrar run as macios/visionos/host.py."""
    proof = obj / 'layer-copy.sha256'
    if not proof.is_file():
        return {}
    probe = obj.parent / 'RegistrarProbe'
    log, dll = obj / 'registrar.log', obj / 'Microsoft.visionOS.dll'
    digest = hashlib.sha256()
    paths = [log, obj.parent / 'AppRegistrar.cs', probe / 'LayerCopy.cs', dll]
    for rid in TARGETS:
        folder = Path('Release') / (FRAMEWORK + '-visionos') / rid
        if (probe / 'bin' / folder / dll.name).read_bytes() != dll.read_bytes():
            return {}
        paths.extend(probe / 'obj' / folder / ('visionos.registrar.' + suffix) for suffix in ('m', 'g.cs'))
    for path in paths:
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    if digest.hexdigest() != proof.read_text().strip():
        return {}
    contents = log.read_text(errors='replace')
    return {key: marker for marker, ids in EXERCISES.items()
            if 'macios ' + marker + ' PASS' in contents for key in ids}


SCENE_EXERCISES = {
    'WebKit user script injection and removal': [
        'c:objc(cs)WKUserScript(im)initWithSource:injectionTime:forMainFrameOnly:',
        'c:objc(cs)WKUserScript(py)source',
        'c:objc(cs)WKUserScript(py)injectionTime',
        'c:objc(cs)WKUserScript(py)forMainFrameOnly',
        'c:objc(cs)WKUserContentController(im)addUserScript:',
        'c:objc(cs)WKUserContentController(py)userScripts',
        'c:objc(cs)WKUserContentController(im)removeAllUserScripts',
        'c:objc(cs)WKWebViewConfiguration(py)userContentController',
    ],
}


def scene_exercised(obj):
    return probe_exercised(obj, 'scene', 'SceneProbe', SCENE_EXERCISES)


def probe_exercised(obj, name, project, markers):
    receipt = obj / (name + '.sha256')
    if not receipt.is_file():
        return {}
    probe = obj.parent / project
    log, dll = obj / (name + '.log'), obj / 'Microsoft.visionOS.dll'
    paths = [log, dll, *sorted(probe.glob('*.cs'))]
    if not dll.is_file():
        return {}
    for rid in TARGETS:
        folder = probe / 'bin/Release' / (FRAMEWORK + '-visionos') / rid
        platform = folder / dll.name
        if not platform.is_file() or platform.read_bytes() != dll.read_bytes():
            return {}
        paths.extend([folder / (project + '.dll'), obj / project / rid / (project + '.app') / project])
    if not all(p.is_file() for p in paths):
        return {}
    digest = hashlib.sha256(b''.join(hashlib.sha256(p.read_bytes()).digest() for p in paths))
    if digest.hexdigest() != receipt.read_text().strip():
        return {}
    contents = log.read_text(errors='replace')
    return {key: marker for marker, ids in markers.items()
            if 'macios ' + marker + ' PASS' in contents for key in ids}


STORAGE_EXERCISES = {
    'SceneStorage copied value and binding redraw': [
        's:7SwiftUI12SceneStorageV12wrappedValuexvp',
        's:7SwiftUI12SceneStorageV14projectedValueAA7BindingVyxGvp',
    ],
}


WINDOW_EXERCISES = {
    'audio and controller functions, ranges, geometry and endian conversion': [
        'c:@F@AVAudioMake3DAngularOrientation',
        'c:@F@AVAudioMake3DPoint',
        'c:@F@AVAudioMake3DVector',
        'c:@F@AVAudioMake3DVectorOrientation',
        'c:@F@AVMakeBeatRange',
        'c:@F@AVMakeRectWithAspectRatioInsideRect',
        'c:@F@CFConvertDoubleHostToSwapped',
        'c:@F@CFConvertDoubleSwappedToHost',
        'c:@F@CFSwapInt16',
        'c:@F@CFSwapInt32',
        'c:@F@CFSwapInt64',
        'c:@F@CGPointMake',
        'c:@F@CGRectContainsPoint',
        'c:@F@CGRectContainsRect',
        'c:@F@CGRectGetHeight',
        'c:@F@CGRectGetMidY',
        'c:@F@CGRectGetWidth',
        'c:@F@CGRectIntersection',
        'c:@F@CGRectMake',
        'c:@F@CGRectOffset',
        'c:@F@CGSizeMake',
        'c:@F@CMTimeAdd',
        'c:@F@CMTimeCompare',
        'c:@F@CMTimeGetSeconds',
        'c:@F@CMTimeMake',
        'c:@F@CMTimeMakeWithSeconds',
        'c:@F@CMTimeMultiplyByRatio',
        'c:@F@CMTimeRangeContainsTime',
        'c:@F@CMTimeRangeEqual',
        'c:@F@CMTimeRangeFromTimeToTime',
        'c:@F@CMTimeRangeGetEnd',
        'c:@F@CMTimeRangeMake',
        'c:@F@CMTimeSubtract',
        'c:@F@GCInputArcadeButtonName',
        'c:@F@GCInputBackLeftButton',
        'c:@F@GCInputBackRightButton',
        'c:@F@GCPoint2Equal',
        'c:@F@GCPoint2Make',
        'c:@F@MTLRegionMake3D',
        'c:@F@NSStringFromGCPoint2',
    ],
    'SceneStorage 18 mounted values and release': [
        's:7SwiftUI12SceneStorageV12wrappedValue_ACy10Foundation3URLVGAG_SStcAGRszlufc',
        's:7SwiftUI12SceneStorageV12wrappedValue_ACy10Foundation4DataVGAG_SStcAGRszlufc',
        's:7SwiftUI12SceneStorageV12wrappedValue_ACy10Foundation4DateVGAG_SStcAGRszlufc',
        's:7SwiftUI12SceneStorageV12wrappedValue_ACySSGSS_SStcSSRszlufc',
        's:7SwiftUI12SceneStorageV12wrappedValue_ACySbGSb_SStcSbRszlufc',
        's:7SwiftUI12SceneStorageV12wrappedValue_ACySdGSd_SStcSdRszlufc',
        's:7SwiftUI12SceneStorageV12wrappedValue_ACySiGSi_SStcSiRszlufc',
        's:7SwiftUI12SceneStorageV12wrappedValue_ACyxGx_SStcSYRzSS03RawF0Rtzlufc',
        's:7SwiftUI12SceneStorageV12wrappedValue_ACyxGx_SStcSYRzSi03RawF0Rtzlufc',
        's:7SwiftUI12SceneStorageVAAs23ExpressibleByNilLiteralRzlEyACy10Foundation3URLVSgGSScAHRszrlufc',
        's:7SwiftUI12SceneStorageVAAs23ExpressibleByNilLiteralRzlEyACy10Foundation4DataVSgGSScAHRszrlufc',
        's:7SwiftUI12SceneStorageVAAs23ExpressibleByNilLiteralRzlEyACy10Foundation4DateVSgGSScAHRszrlufc',
        's:7SwiftUI12SceneStorageVAAs23ExpressibleByNilLiteralRzlEyACySSSgGSScAERszrlufc',
        's:7SwiftUI12SceneStorageVAAs23ExpressibleByNilLiteralRzlEyACySbSgGSScAERszrlufc',
        's:7SwiftUI12SceneStorageVAAs23ExpressibleByNilLiteralRzlEyACySdSgGSScAERszrlufc',
        's:7SwiftUI12SceneStorageVAAs23ExpressibleByNilLiteralRzlEyACySiSgGSScAERszrlufc',
        's:7SwiftUI12SceneStorageVyACyqd__SgGSScADRszSYRd__SS8RawValueRtd__lufc',
        's:7SwiftUI12SceneStorageVyACyqd__SgGSScADRszSYRd__Si8RawValueRtd__lufc',
    ],
    'AppStorage 18 initializers, binding ownership and nil removal': [
        's:7SwiftUI10AppStorageV12wrappedValue_5storeACy10Foundation3URLVGAH_SSSo14NSUserDefaultsCSgtcAHRszlufc',
        's:7SwiftUI10AppStorageV12wrappedValue_5storeACy10Foundation4DataVGAH_SSSo14NSUserDefaultsCSgtcAHRszlufc',
        's:7SwiftUI10AppStorageV12wrappedValue_5storeACy10Foundation4DateVGAH_SSSo14NSUserDefaultsCSgtcAHRszlufc',
        's:7SwiftUI10AppStorageV12wrappedValue_5storeACySSGSS_SSSo14NSUserDefaultsCSgtcSSRszlufc',
        's:7SwiftUI10AppStorageV12wrappedValue_5storeACySbGSb_SSSo14NSUserDefaultsCSgtcSbRszlufc',
        's:7SwiftUI10AppStorageV12wrappedValue_5storeACySdGSd_SSSo14NSUserDefaultsCSgtcSdRszlufc',
        's:7SwiftUI10AppStorageV12wrappedValue_5storeACySiGSi_SSSo14NSUserDefaultsCSgtcSiRszlufc',
        's:7SwiftUI10AppStorageV12wrappedValue_5storeACyxGx_SSSo14NSUserDefaultsCSgtcSYRzSS03RawF0Rtzlufc',
        's:7SwiftUI10AppStorageV12wrappedValue_5storeACyxGx_SSSo14NSUserDefaultsCSgtcSYRzSi03RawF0Rtzlufc',
        's:7SwiftUI10AppStorageV12wrappedValuexvp',
        's:7SwiftUI10AppStorageV14projectedValueAA7BindingVyxGvp',
        's:7SwiftUI10AppStorageVAAs23ExpressibleByNilLiteralRzlE_5storeACy10Foundation3URLVSgGSS_So14NSUserDefaultsCSgtcAIRszrlufc',
        's:7SwiftUI10AppStorageVAAs23ExpressibleByNilLiteralRzlE_5storeACy10Foundation4DataVSgGSS_So14NSUserDefaultsCSgtcAIRszrlufc',
        's:7SwiftUI10AppStorageVAAs23ExpressibleByNilLiteralRzlE_5storeACy10Foundation4DateVSgGSS_So14NSUserDefaultsCSgtcAIRszrlufc',
        's:7SwiftUI10AppStorageVAAs23ExpressibleByNilLiteralRzlE_5storeACySSSgGSS_So14NSUserDefaultsCSgtcAFRszrlufc',
        's:7SwiftUI10AppStorageVAAs23ExpressibleByNilLiteralRzlE_5storeACySbSgGSS_So14NSUserDefaultsCSgtcAFRszrlufc',
        's:7SwiftUI10AppStorageVAAs23ExpressibleByNilLiteralRzlE_5storeACySdSgGSS_So14NSUserDefaultsCSgtcAFRszrlufc',
        's:7SwiftUI10AppStorageVAAs23ExpressibleByNilLiteralRzlE_5storeACySiSgGSS_So14NSUserDefaultsCSgtcAFRszrlufc',
        's:7SwiftUI10AppStorageV_5storeACyqd__SgGSS_So14NSUserDefaultsCSgtcAERszSYRd__SS8RawValueRtd__lufc',
        's:7SwiftUI10AppStorageV_5storeACyqd__SgGSS_So14NSUserDefaultsCSgtcAERszSYRd__Si8RawValueRtd__lufc',
    ],
    'paired locale, text, CMTime and SceneKit transforms': [
        'c:objc(cs)AVPlayerItem(py)forwardPlaybackEndTime',
        'c:objc(cs)AVPlayerItem(py)reversePlaybackEndTime',
        'c:objc(cs)NSLocale(cm)localeIdentifierFromWindowsLocaleCode:',
        'c:objc(cs)NSLocale(cm)windowsLocaleCodeFromLocaleIdentifier:',
        'c:objc(cs)NSLocale(im)localizedStringForCountryCode:',
        'c:objc(cs)NSLocale(im)localizedStringForCurrencyCode:',
        'c:objc(cs)NSLocale(im)localizedStringForLanguageCode:',
        'c:objc(cs)NSLocale(im)localizedStringForLocaleIdentifier:',
        'c:objc(cs)NSLocale(im)localizedStringForScriptCode:',
        'c:objc(cs)NSLocale(py)currencyCode',
        'c:objc(cs)NSLocale(py)currencySymbol',
        'c:objc(cs)NSLocale(py)decimalSeparator',
        'c:objc(cs)NSLocale(py)groupingSeparator',
        'c:objc(cs)NSLocale(py)languageCode',
        'c:objc(cs)NSLocale(py)usesMetricSystem',
        'c:objc(cs)NSMutableParagraphStyle(py)alignment',
        'c:objc(cs)NSMutableParagraphStyle(py)lineBreakMode',
        'c:objc(cs)NSParagraphStyle(py)alignment',
        'c:objc(cs)NSParagraphStyle(py)lineBreakMode',
        'c:objc(cs)NSString(im)caseInsensitiveCompare:',
        'c:objc(cs)NSString(im)isEqualToString:',
        'c:objc(cs)NSString(im)localizedCaseInsensitiveCompare:',
        'c:objc(cs)NSString(im)localizedCompare:',
        'c:objc(cs)NSString(im)localizedStandardCompare:',
        'c:objc(cs)NSString(im)rangeOfComposedCharacterSequenceAtIndex:',
        'c:objc(cs)NSString(im)rangeOfComposedCharacterSequencesForRange:',
        'c:objc(cs)NSString(im)stringByAppendingString:',
        'c:objc(cs)NSString(im)substringFromIndex:',
        'c:objc(cs)NSString(im)substringToIndex:',
        'c:objc(cs)NSString(im)substringWithRange:',
        'c:objc(cs)SCNNode(cpy)localFront',
        'c:objc(cs)SCNNode(cpy)localRight',
        'c:objc(cs)SCNNode(cpy)localUp',
        'c:objc(cs)SCNNode(im)localTranslateBy:',
        'c:objc(cs)SCNNode(im)setWorldTransform:',
        'c:objc(cs)SCNNode(py)position',
        'c:objc(cs)SCNNode(py)worldFront',
        'c:objc(cs)SCNNode(py)worldPosition',
        'c:objc(cs)SCNNode(py)worldRight',
        'c:objc(cs)SCNNode(py)worldTransform',
        'c:objc(cs)SCNNode(py)worldUp',
        'c:objc(cs)UIButton(py)tintColor',
        'c:objc(cs)UIImageView(py)tintColor',
    ],
    'AVFAudio nonblocking block ownership and offline stereo render': [
        'c:objc(cs)AVAudioInputNode(im)setRealtimeSafeManualRenderingInputPCMFormat:inputBlock:',
        'c:objc(cs)AVAudioSinkNode(im)initWithRealtimeSafeReceiverBlock:',
        'c:objc(cs)AVAudioSourceNode(im)initWithFormat:realtimeSafeRenderBlock:',
        'c:objc(cs)AVAudioSourceNode(im)initWithRealtimeSafeRenderBlock:',
    ],
    'AVFAudio offline input, render, no-copy release and filter': [
        'c:objc(cs)AVAudioEngine(py)manualRenderingBlock',
        'c:objc(cs)AVAudioFormat(im)initWithFormatDescription:',
        'c:objc(cs)AVAudioFormat(py)formatDescription',
        'c:objc(cs)AVAudioInputNode(im)setManualRenderingInputPCMFormat:inputBlock:',
        'c:objc(cs)AVAudioPCMBuffer(im)initWithPCMFormat:bufferListNoCopy:deallocator:',
        'c:objc(cs)AVAudioUnitComponentManager(im)componentsPassingTest:',
    ],
    'RealityKit mesh container protocol writeback and release': [
        's:17RealityFoundation19MeshBufferContainerP7buffersSDyAA0C7BuffersO10IdentifierVAA03AnycD0VGvp',
        's:17RealityFoundation19MeshBufferContainerPAAE10bitangentsAA0cD0Vys5SIMD3VySfGGSgvp',
        's:17RealityFoundation19MeshBufferContainerPAAE15blendShapeNamesSaySSGvp',
        's:17RealityFoundation19MeshBufferContainerPAAE17blendShapeOffsets5namedAA0cD0Vys5SIMD3VySfGGSgSS_tF',
        's:17RealityFoundation19MeshBufferContainerPAAE18textureCoordinatesAA0cD0Vys5SIMD2VySfGGSgvp',
        's:17RealityFoundation19MeshBufferContainerPAAE19textureCoordinates1AA0cD0Vys5SIMD2VySfGGSgvp',
        's:17RealityFoundation19MeshBufferContainerPAAE19textureCoordinates2AA0cD0Vys5SIMD2VySfGGSgvp',
        's:17RealityFoundation19MeshBufferContainerPAAE19textureCoordinates3AA0cD0Vys5SIMD2VySfGGSgvp',
        's:17RealityFoundation19MeshBufferContainerPAAE19textureCoordinates4AA0cD0Vys5SIMD2VySfGGSgvp',
        's:17RealityFoundation19MeshBufferContainerPAAE19textureCoordinates5AA0cD0Vys5SIMD2VySfGGSgvp',
        's:17RealityFoundation19MeshBufferContainerPAAE19textureCoordinates6AA0cD0Vys5SIMD2VySfGGSgvp',
        's:17RealityFoundation19MeshBufferContainerPAAE19textureCoordinates7AA0cD0Vys5SIMD2VySfGGSgvp',
        's:17RealityFoundation19MeshBufferContainerPAAE20setBlendShapeOffsets5named6bufferySS_AA0cD0Vys5SIMD3VySfGGSgtF',
        's:17RealityFoundation19MeshBufferContainerPAAE3uv2AA0cD0Vys5SIMD4VySfGGSgvp',
        's:17RealityFoundation19MeshBufferContainerPAAE3uv3AA0cD0Vys5SIMD4VySfGGSgvp',
        's:17RealityFoundation19MeshBufferContainerPAAE3uv4AA0cD0Vys5SIMD4VySfGGSgvp',
        's:17RealityFoundation19MeshBufferContainerPAAE3uv5AA0cD0Vys5SIMD4VySfGGSgvp',
        's:17RealityFoundation19MeshBufferContainerPAAE3uv6AA0cD0Vys5SIMD4VySfGGSgvp',
        's:17RealityFoundation19MeshBufferContainerPAAE3uv7AA0cD0Vys5SIMD4VySfGGSgvp',
        's:17RealityFoundation19MeshBufferContainerPAAE7normalsAA0cD0Vys5SIMD3VySfGGSgvp',
        's:17RealityFoundation19MeshBufferContainerPAAE8tangentsAA0cD0Vys5SIMD3VySfGGSgvp',
        's:17RealityFoundation19MeshBufferContainerPAAE9positionsAA0cD0Vys5SIMD3VySfGGvp',
        's:17RealityFoundation19MeshBufferContainerPyAA0cD0Vy7ElementQyd__GSgqd__cAA0cD8SemanticRd__luip',
    ],
    'SwiftUI 71 result builder overloads and table mount': [
        's:7SwiftUI15TableRowBuilderV10buildBlockyAA05TuplecD7ContentVyxqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_qd_7_qd_8_tGqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_qd_7_qd_8_t0cD5ValueQyd__RszAA0cdI0Rd__AaJRd_0_AaJRd_1_AaJRd_2_AaJRd_3_AaJRd_4_AaJRd_5_AaJRd_6_AaJRd_7_AaJRd_8_AHQyd_0_AIRSAHQyd_1_AKRSAHQyd_2_ALRSAHQyd_3_AMRSAHQyd_4_ANRSAHQyd_5_AORSAHQyd_6_APRSAHQyd_7_AQRSAHQyd_8_ARRSr8_lFZ',
        's:7SwiftUI15TableRowBuilderV10buildBlockyAA05TuplecD7ContentVyxqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_qd_7_tGqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_qd_7_t0cD5ValueQyd__RszAA0cdI0Rd__AaJRd_0_AaJRd_1_AaJRd_2_AaJRd_3_AaJRd_4_AaJRd_5_AaJRd_6_AaJRd_7_AHQyd_0_AIRSAHQyd_1_AKRSAHQyd_2_ALRSAHQyd_3_AMRSAHQyd_4_ANRSAHQyd_5_AORSAHQyd_6_APRSAHQyd_7_AQRSr7_lFZ',
        's:7SwiftUI15TableRowBuilderV10buildBlockyAA05TuplecD7ContentVyxqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_tGqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_t0cD5ValueQyd__RszAA0cdI0Rd__AaJRd_0_AaJRd_1_AaJRd_2_AaJRd_3_AaJRd_4_AaJRd_5_AaJRd_6_AHQyd_0_AIRSAHQyd_1_AKRSAHQyd_2_ALRSAHQyd_3_AMRSAHQyd_4_ANRSAHQyd_5_AORSAHQyd_6_APRSr6_lFZ',
        's:7SwiftUI15TableRowBuilderV10buildBlockyAA05TuplecD7ContentVyxqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_tGqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_t0cD5ValueQyd__RszAA0cdI0Rd__AaJRd_0_AaJRd_1_AaJRd_2_AaJRd_3_AaJRd_4_AaJRd_5_AHQyd_0_AIRSAHQyd_1_AKRSAHQyd_2_ALRSAHQyd_3_AMRSAHQyd_4_ANRSAHQyd_5_AORSr5_lFZ',
        's:7SwiftUI15TableRowBuilderV10buildBlockyAA05TuplecD7ContentVyxqd___qd_0_qd_1_qd_2_qd_3_qd_4_tGqd___qd_0_qd_1_qd_2_qd_3_qd_4_t0cD5ValueQyd__RszAA0cdI0Rd__AaJRd_0_AaJRd_1_AaJRd_2_AaJRd_3_AaJRd_4_AHQyd_0_AIRSAHQyd_1_AKRSAHQyd_2_ALRSAHQyd_3_AMRSAHQyd_4_ANRSr4_lFZ',
        's:7SwiftUI15TableRowBuilderV10buildBlockyAA05TuplecD7ContentVyxqd___qd_0_qd_1_qd_2_qd_3_tGqd___qd_0_qd_1_qd_2_qd_3_t0cD5ValueQyd__RszAA0cdI0Rd__AaJRd_0_AaJRd_1_AaJRd_2_AaJRd_3_AHQyd_0_AIRSAHQyd_1_AKRSAHQyd_2_ALRSAHQyd_3_AMRSr3_lFZ',
        's:7SwiftUI15TableRowBuilderV10buildBlockyAA05TuplecD7ContentVyxqd___qd_0_qd_1_qd_2_tGqd___qd_0_qd_1_qd_2_t0cD5ValueQyd__RszAA0cdI0Rd__AaJRd_0_AaJRd_1_AaJRd_2_AHQyd_0_AIRSAHQyd_1_AKRSAHQyd_2_ALRSr2_lFZ',
        's:7SwiftUI15TableRowBuilderV10buildBlockyAA05TuplecD7ContentVyxqd___qd_0_qd_1_tGqd___qd_0_qd_1_t0cD5ValueQyd__RszAA0cdI0Rd__AaJRd_0_AaJRd_1_AHQyd_0_AIRSAHQyd_1_AKRSr1_lFZ',
        's:7SwiftUI15TableRowBuilderV10buildBlockyAA05TuplecD7ContentVyxqd___qd_0_tGqd___qd_0_t0cD5ValueQyd__RszAA0cdI0Rd__AaJRd_0_AHQyd_0_AIRSr0_lFZ',
        's:7SwiftUI15TableRowBuilderV10buildBlockyqd__qd__0cD5ValueQyd__RszAA0cD7ContentRd__lFZ',
        's:7SwiftUI17SliderTickBuilderV10buildBlockQryFZ',
        's:7SwiftUI17SliderTickBuilderV10buildBlockyQrqd__5ValueQyd__RszAA0cD7ContentRd__lFZ',
        's:7SwiftUI17SliderTickBuilderV10buildBlockyQrqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_qd_7_qd_8_t5ValueQyd__RszAA0cD7ContentRd__AaGRd_0_AaGRd_1_AaGRd_2_AaGRd_3_AaGRd_4_AaGRd_5_AaGRd_6_AaGRd_7_AaGRd_8_AEQyd_0_AFRSAEQyd_1_AHRSAEQyd_2_AIRSAEQyd_3_AJRSAEQyd_4_AKRSAEQyd_5_ALRSAEQyd_6_AMRSAEQyd_7_ANRSAEQyd_8_AORSr8_lFZ',
        's:7SwiftUI17SliderTickBuilderV10buildBlockyQrqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_qd_7_t5ValueQyd__RszAA0cD7ContentRd__AaGRd_0_AaGRd_1_AaGRd_2_AaGRd_3_AaGRd_4_AaGRd_5_AaGRd_6_AaGRd_7_AEQyd_0_AFRSAEQyd_1_AHRSAEQyd_2_AIRSAEQyd_3_AJRSAEQyd_4_AKRSAEQyd_5_ALRSAEQyd_6_AMRSAEQyd_7_ANRSr7_lFZ',
        's:7SwiftUI17SliderTickBuilderV10buildBlockyQrqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_t5ValueQyd__RszAA0cD7ContentRd__AaGRd_0_AaGRd_1_AaGRd_2_AaGRd_3_AaGRd_4_AaGRd_5_AaGRd_6_AEQyd_0_AFRSAEQyd_1_AHRSAEQyd_2_AIRSAEQyd_3_AJRSAEQyd_4_AKRSAEQyd_5_ALRSAEQyd_6_AMRSr6_lFZ',
        's:7SwiftUI17SliderTickBuilderV10buildBlockyQrqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_t5ValueQyd__RszAA0cD7ContentRd__AaGRd_0_AaGRd_1_AaGRd_2_AaGRd_3_AaGRd_4_AaGRd_5_AEQyd_0_AFRSAEQyd_1_AHRSAEQyd_2_AIRSAEQyd_3_AJRSAEQyd_4_AKRSAEQyd_5_ALRSr5_lFZ',
        's:7SwiftUI17SliderTickBuilderV10buildBlockyQrqd___qd_0_qd_1_qd_2_qd_3_qd_4_t5ValueQyd__RszAA0cD7ContentRd__AaGRd_0_AaGRd_1_AaGRd_2_AaGRd_3_AaGRd_4_AEQyd_0_AFRSAEQyd_1_AHRSAEQyd_2_AIRSAEQyd_3_AJRSAEQyd_4_AKRSr4_lFZ',
        's:7SwiftUI17SliderTickBuilderV10buildBlockyQrqd___qd_0_qd_1_qd_2_qd_3_t5ValueQyd__RszAA0cD7ContentRd__AaGRd_0_AaGRd_1_AaGRd_2_AaGRd_3_AEQyd_0_AFRSAEQyd_1_AHRSAEQyd_2_AIRSAEQyd_3_AJRSr3_lFZ',
        's:7SwiftUI17SliderTickBuilderV10buildBlockyQrqd___qd_0_qd_1_qd_2_t5ValueQyd__RszAA0cD7ContentRd__AaGRd_0_AaGRd_1_AaGRd_2_AEQyd_0_AFRSAEQyd_1_AHRSAEQyd_2_AIRSr2_lFZ',
        's:7SwiftUI17SliderTickBuilderV10buildBlockyQrqd___qd_0_qd_1_t5ValueQyd__RszAA0cD7ContentRd__AaGRd_0_AaGRd_1_AEQyd_0_AFRSAEQyd_1_AHRSr1_lFZ',
        's:7SwiftUI17SliderTickBuilderV10buildBlockyQrqd___qd_0_t5ValueQyd__RszAA0cD7ContentRd__AaGRd_0_AEQyd_0_AFRSr0_lFZ',
        's:7SwiftUI17TabContentBuilderV10buildBlockyQrqd__0C5ValueQyd__RszAA0cD0Rd__lFZ',
        's:7SwiftUI17TabContentBuilderV10buildBlockyQrqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_qd_7_qd_8_t0C5ValueQyd__RszAA0cD0Rd__AaGRd_0_AaGRd_1_AaGRd_2_AaGRd_3_AaGRd_4_AaGRd_5_AaGRd_6_AaGRd_7_AaGRd_8_AEQyd_0_AFRSAEQyd_1_AHRSAEQyd_2_AIRSAEQyd_3_AJRSAEQyd_4_AKRSAEQyd_5_ALRSAEQyd_6_AMRSAEQyd_7_ANRSAEQyd_8_AORSr8_lFZ',
        's:7SwiftUI17TabContentBuilderV10buildBlockyQrqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_qd_7_t0C5ValueQyd__RszAA0cD0Rd__AaGRd_0_AaGRd_1_AaGRd_2_AaGRd_3_AaGRd_4_AaGRd_5_AaGRd_6_AaGRd_7_AEQyd_0_AFRSAEQyd_1_AHRSAEQyd_2_AIRSAEQyd_3_AJRSAEQyd_4_AKRSAEQyd_5_ALRSAEQyd_6_AMRSAEQyd_7_ANRSr7_lFZ',
        's:7SwiftUI17TabContentBuilderV10buildBlockyQrqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_t0C5ValueQyd__RszAA0cD0Rd__AaGRd_0_AaGRd_1_AaGRd_2_AaGRd_3_AaGRd_4_AaGRd_5_AaGRd_6_AEQyd_0_AFRSAEQyd_1_AHRSAEQyd_2_AIRSAEQyd_3_AJRSAEQyd_4_AKRSAEQyd_5_ALRSAEQyd_6_AMRSr6_lFZ',
        's:7SwiftUI17TabContentBuilderV10buildBlockyQrqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_t0C5ValueQyd__RszAA0cD0Rd__AaGRd_0_AaGRd_1_AaGRd_2_AaGRd_3_AaGRd_4_AaGRd_5_AEQyd_0_AFRSAEQyd_1_AHRSAEQyd_2_AIRSAEQyd_3_AJRSAEQyd_4_AKRSAEQyd_5_ALRSr5_lFZ',
        's:7SwiftUI17TabContentBuilderV10buildBlockyQrqd___qd_0_qd_1_qd_2_qd_3_qd_4_t0C5ValueQyd__RszAA0cD0Rd__AaGRd_0_AaGRd_1_AaGRd_2_AaGRd_3_AaGRd_4_AEQyd_0_AFRSAEQyd_1_AHRSAEQyd_2_AIRSAEQyd_3_AJRSAEQyd_4_AKRSr4_lFZ',
        's:7SwiftUI17TabContentBuilderV10buildBlockyQrqd___qd_0_qd_1_qd_2_qd_3_t0C5ValueQyd__RszAA0cD0Rd__AaGRd_0_AaGRd_1_AaGRd_2_AaGRd_3_AEQyd_0_AFRSAEQyd_1_AHRSAEQyd_2_AIRSAEQyd_3_AJRSr3_lFZ',
        's:7SwiftUI17TabContentBuilderV10buildBlockyQrqd___qd_0_qd_1_qd_2_t0C5ValueQyd__RszAA0cD0Rd__AaGRd_0_AaGRd_1_AaGRd_2_AEQyd_0_AFRSAEQyd_1_AHRSAEQyd_2_AIRSr2_lFZ',
        's:7SwiftUI17TabContentBuilderV10buildBlockyQrqd___qd_0_qd_1_t0C5ValueQyd__RszAA0cD0Rd__AaGRd_0_AaGRd_1_AEQyd_0_AFRSAEQyd_1_AHRSr1_lFZ',
        's:7SwiftUI17TabContentBuilderV10buildBlockyQrqd___qd_0_t0C5ValueQyd__RszAA0cD0Rd__AaGRd_0_AEQyd_0_AFRSr0_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxq_qd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_qd_7_qd_8_tGqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_qd_7_qd_8_t0C8RowValueQyd__RszAA0cdI0Rd__AaJRd_0_AaJRd_1_AaJRd_2_AaJRd_3_AaJRd_4_AaJRd_5_AaJRd_6_AaJRd_7_AaJRd_8_AHQyd_0_AIRSAHQyd_1_AKRSAHQyd_2_ALRSAHQyd_3_AMRSAHQyd_4_ANRSAHQyd_5_AORSAHQyd_6_APRSAHQyd_7_AQRSAHQyd_8_ARRSr8_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxq_qd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_qd_7_tGqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_qd_7_t0C8RowValueQyd__RszAA0cdI0Rd__AaJRd_0_AaJRd_1_AaJRd_2_AaJRd_3_AaJRd_4_AaJRd_5_AaJRd_6_AaJRd_7_AHQyd_0_AIRSAHQyd_1_AKRSAHQyd_2_ALRSAHQyd_3_AMRSAHQyd_4_ANRSAHQyd_5_AORSAHQyd_6_APRSAHQyd_7_AQRSr7_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxq_qd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_tGqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_t0C8RowValueQyd__RszAA0cdI0Rd__AaJRd_0_AaJRd_1_AaJRd_2_AaJRd_3_AaJRd_4_AaJRd_5_AaJRd_6_AHQyd_0_AIRSAHQyd_1_AKRSAHQyd_2_ALRSAHQyd_3_AMRSAHQyd_4_ANRSAHQyd_5_AORSAHQyd_6_APRSr6_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxq_qd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_tGqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_t0C8RowValueQyd__RszAA0cdI0Rd__AaJRd_0_AaJRd_1_AaJRd_2_AaJRd_3_AaJRd_4_AaJRd_5_AHQyd_0_AIRSAHQyd_1_AKRSAHQyd_2_ALRSAHQyd_3_AMRSAHQyd_4_ANRSAHQyd_5_AORSr5_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxq_qd___qd_0_qd_1_qd_2_qd_3_qd_4_tGqd___qd_0_qd_1_qd_2_qd_3_qd_4_t0C8RowValueQyd__RszAA0cdI0Rd__AaJRd_0_AaJRd_1_AaJRd_2_AaJRd_3_AaJRd_4_AHQyd_0_AIRSAHQyd_1_AKRSAHQyd_2_ALRSAHQyd_3_AMRSAHQyd_4_ANRSr4_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxq_qd___qd_0_qd_1_qd_2_qd_3_tGqd___qd_0_qd_1_qd_2_qd_3_t0C8RowValueQyd__RszAA0cdI0Rd__AaJRd_0_AaJRd_1_AaJRd_2_AaJRd_3_AHQyd_0_AIRSAHQyd_1_AKRSAHQyd_2_ALRSAHQyd_3_AMRSr3_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxq_qd___qd_0_qd_1_qd_2_tGqd___qd_0_qd_1_qd_2_t0C8RowValueQyd__RszAA0cdI0Rd__AaJRd_0_AaJRd_1_AaJRd_2_AHQyd_0_AIRSAHQyd_1_AKRSAHQyd_2_ALRSr2_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxq_qd___qd_0_qd_1_tGqd___qd_0_qd_1_t0C8RowValueQyd__RszAA0cdI0Rd__AaJRd_0_AaJRd_1_AHQyd_0_AIRSAHQyd_1_AKRSr1_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxq_qd___qd_0_tGqd___qd_0_t0C8RowValueQyd__RszAA0cdI0Rd__AaJRd_0_AHQyd_0_AIRSr0_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxs5NeverOqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_qd_7_qd_8_tGqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_qd_7_qd_8_t0C8RowValueQyd__RszAA0cdI0Rd__AaLRd_0_AaLRd_1_AaLRd_2_AaLRd_3_AaLRd_4_AaLRd_5_AaLRd_6_AaLRd_7_AaLRd_8_AH0cD14SortComparatorRtd__AJQyd_0_AKRSAhMRtd_0_AJQyd_1_AORSAhMRtd_1_AJQyd_2_AQRSAhMRtd_2_AJQyd_3_ASRSAhMRtd_3_AJQyd_4_AURSAhMRtd_4_AJQyd_5_AWRSAhMRtd_5_AJQyd_6_AYRSAhMRtd_6_AJQyd_7_A_RSAhMRtd_7_AJQyd_8_A1_RSAhMRtd_8_r8_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxs5NeverOqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_qd_7_tGqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_qd_7_t0C8RowValueQyd__RszAA0cdI0Rd__AaLRd_0_AaLRd_1_AaLRd_2_AaLRd_3_AaLRd_4_AaLRd_5_AaLRd_6_AaLRd_7_AH0cD14SortComparatorRtd__AJQyd_0_AKRSAhMRtd_0_AJQyd_1_AORSAhMRtd_1_AJQyd_2_AQRSAhMRtd_2_AJQyd_3_ASRSAhMRtd_3_AJQyd_4_AURSAhMRtd_4_AJQyd_5_AWRSAhMRtd_5_AJQyd_6_AYRSAhMRtd_6_AJQyd_7_A_RSAhMRtd_7_r7_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxs5NeverOqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_tGqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_qd_6_t0C8RowValueQyd__RszAA0cdI0Rd__AaLRd_0_AaLRd_1_AaLRd_2_AaLRd_3_AaLRd_4_AaLRd_5_AaLRd_6_AH0cD14SortComparatorRtd__AJQyd_0_AKRSAhMRtd_0_AJQyd_1_AORSAhMRtd_1_AJQyd_2_AQRSAhMRtd_2_AJQyd_3_ASRSAhMRtd_3_AJQyd_4_AURSAhMRtd_4_AJQyd_5_AWRSAhMRtd_5_AJQyd_6_AYRSAhMRtd_6_r6_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxs5NeverOqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_tGqd___qd_0_qd_1_qd_2_qd_3_qd_4_qd_5_t0C8RowValueQyd__RszAA0cdI0Rd__AaLRd_0_AaLRd_1_AaLRd_2_AaLRd_3_AaLRd_4_AaLRd_5_AH0cD14SortComparatorRtd__AJQyd_0_AKRSAhMRtd_0_AJQyd_1_AORSAhMRtd_1_AJQyd_2_AQRSAhMRtd_2_AJQyd_3_ASRSAhMRtd_3_AJQyd_4_AURSAhMRtd_4_AJQyd_5_AWRSAhMRtd_5_r5_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxs5NeverOqd___qd_0_qd_1_qd_2_qd_3_qd_4_tGqd___qd_0_qd_1_qd_2_qd_3_qd_4_t0C8RowValueQyd__RszAA0cdI0Rd__AaLRd_0_AaLRd_1_AaLRd_2_AaLRd_3_AaLRd_4_AH0cD14SortComparatorRtd__AJQyd_0_AKRSAhMRtd_0_AJQyd_1_AORSAhMRtd_1_AJQyd_2_AQRSAhMRtd_2_AJQyd_3_ASRSAhMRtd_3_AJQyd_4_AURSAhMRtd_4_r4_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxs5NeverOqd___qd_0_qd_1_qd_2_qd_3_tGqd___qd_0_qd_1_qd_2_qd_3_t0C8RowValueQyd__RszAA0cdI0Rd__AaLRd_0_AaLRd_1_AaLRd_2_AaLRd_3_AH0cD14SortComparatorRtd__AJQyd_0_AKRSAhMRtd_0_AJQyd_1_AORSAhMRtd_1_AJQyd_2_AQRSAhMRtd_2_AJQyd_3_ASRSAhMRtd_3_r3_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxs5NeverOqd___qd_0_qd_1_qd_2_tGqd___qd_0_qd_1_qd_2_t0C8RowValueQyd__RszAA0cdI0Rd__AaLRd_0_AaLRd_1_AaLRd_2_AH0cD14SortComparatorRtd__AJQyd_0_AKRSAhMRtd_0_AJQyd_1_AORSAhMRtd_1_AJQyd_2_AQRSAhMRtd_2_r2_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxs5NeverOqd___qd_0_qd_1_tGqd___qd_0_qd_1_t0C8RowValueQyd__RszAA0cdI0Rd__AaLRd_0_AaLRd_1_AH0cD14SortComparatorRtd__AJQyd_0_AKRSAhMRtd_0_AJQyd_1_AORSAhMRtd_1_r1_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyAA05TuplecD7ContentVyxs5NeverOqd___qd_0_tGqd___qd_0_t0C8RowValueQyd__RszAA0cdI0Rd__AaLRd_0_AH0cD14SortComparatorRtd__AJQyd_0_AKRSAhMRtd_0_r0_lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyqd__qd__0C8RowValueQyd__Rsz0cD14SortComparatorQyd__Rs_AA0cD7ContentRd__lFZ',
        's:7SwiftUI18TableColumnBuilderV10buildBlockyqd__qd__0C8RowValueQyd__RszAA0cD7ContentRd__s5NeverO0cD14SortComparatorRtd__lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrxAA012CustomizablecD0RzlFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrxAA0cD0RzlFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_q0_q1_q2_q3_q4_q5_q6_q7_tAA012CustomizablecD0RzAaER_AaER0_AaER1_AaER2_AaER3_AaER4_AaER5_AaER6_AaER7_r8_lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_q0_q1_q2_q3_q4_q5_q6_q7_tAA0cD0RzAaER_AaER0_AaER1_AaER2_AaER3_AaER4_AaER5_AaER6_AaER7_r8_lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_q0_q1_q2_q3_q4_q5_q6_tAA012CustomizablecD0RzAaER_AaER0_AaER1_AaER2_AaER3_AaER4_AaER5_AaER6_r7_lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_q0_q1_q2_q3_q4_q5_q6_tAA0cD0RzAaER_AaER0_AaER1_AaER2_AaER3_AaER4_AaER5_AaER6_r7_lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_q0_q1_q2_q3_q4_q5_tAA012CustomizablecD0RzAaER_AaER0_AaER1_AaER2_AaER3_AaER4_AaER5_r6_lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_q0_q1_q2_q3_q4_q5_tAA0cD0RzAaER_AaER0_AaER1_AaER2_AaER3_AaER4_AaER5_r6_lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_q0_q1_q2_q3_q4_tAA012CustomizablecD0RzAaER_AaER0_AaER1_AaER2_AaER3_AaER4_r5_lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_q0_q1_q2_q3_q4_tAA0cD0RzAaER_AaER0_AaER1_AaER2_AaER3_AaER4_r5_lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_q0_q1_q2_q3_tAA012CustomizablecD0RzAaER_AaER0_AaER1_AaER2_AaER3_r4_lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_q0_q1_q2_q3_tAA0cD0RzAaER_AaER0_AaER1_AaER2_AaER3_r4_lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_q0_q1_q2_tAA012CustomizablecD0RzAaER_AaER0_AaER1_AaER2_r3_lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_q0_q1_q2_tAA0cD0RzAaER_AaER0_AaER1_AaER2_r3_lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_q0_q1_tAA012CustomizablecD0RzAaER_AaER0_AaER1_r2_lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_q0_q1_tAA0cD0RzAaER_AaER0_AaER1_r2_lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_q0_tAA012CustomizablecD0RzAaER_AaER0_r1_lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_q0_tAA0cD0RzAaER_AaER0_r1_lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_tAA012CustomizablecD0RzAaER_r0_lFZ',
        's:7SwiftUI21ToolbarContentBuilderV10buildBlockyQrx_q_tAA0cD0RzAaER_r0_lFZ',
    ],
    'CoreGraphics boolean paths, CTM and pixel readback': [
        'c:@F@CGBitmapContextGetAlphaInfo',
        'c:@F@CGBitmapContextGetBitsPerComponent',
        'c:@F@CGBitmapContextGetBitsPerPixel',
        'c:@F@CGBitmapContextGetColorSpace',
        'c:@F@CGColorSpaceCreateDeviceGray',
        'c:@F@CGColorSpaceGetModel',
        'c:@F@CGContextAddCurveToPoint',
        'c:@F@CGContextAddEllipseInRect',
        'c:@F@CGContextAddLineToPoint',
        'c:@F@CGContextAddLines',
        'c:@F@CGContextAddPath',
        'c:@F@CGContextAddQuadCurveToPoint',
        'c:@F@CGContextAddRects',
        'c:@F@CGContextBeginPath',
        'c:@F@CGContextClip',
        'c:@F@CGContextClipToRect',
        'c:@F@CGContextClipToRects',
        'c:@F@CGContextClosePath',
        'c:@F@CGContextConvertPointToDeviceSpace',
        'c:@F@CGContextConvertPointToUserSpace',
        'c:@F@CGContextConvertRectToDeviceSpace',
        'c:@F@CGContextConvertRectToUserSpace',
        'c:@F@CGContextConvertSizeToDeviceSpace',
        'c:@F@CGContextConvertSizeToUserSpace',
        'c:@F@CGContextCopyPath',
        'c:@F@CGContextDrawImage',
        'c:@F@CGContextDrawPath',
        'c:@F@CGContextDrawTiledImage',
        'c:@F@CGContextEOFillPath',
        'c:@F@CGContextFillEllipseInRect',
        'c:@F@CGContextFillPath',
        'c:@F@CGContextFillRects',
        'c:@F@CGContextFlush',
        'c:@F@CGContextGetCTM',
        'c:@F@CGContextGetClipBoundingBox',
        'c:@F@CGContextGetInterpolationQuality',
        'c:@F@CGContextGetPathBoundingBox',
        'c:@F@CGContextGetPathCurrentPoint',
        'c:@F@CGContextIsPathEmpty',
        'c:@F@CGContextMoveToPoint',
        'c:@F@CGContextPathContainsPoint',
        'c:@F@CGContextReplacePathWithStrokedPath',
        'c:@F@CGContextResetClip',
        'c:@F@CGContextRotateCTM',
        'c:@F@CGContextScaleCTM',
        'c:@F@CGContextSetAllowsAntialiasing',
        'c:@F@CGContextSetAlpha',
        'c:@F@CGContextSetBlendMode',
        'c:@F@CGContextSetFillColorSpace',
        'c:@F@CGContextSetFlatness',
        'c:@F@CGContextSetInterpolationQuality',
        'c:@F@CGContextSetLineDash',
        'c:@F@CGContextSetLineWidth',
        'c:@F@CGContextSetMiterLimit',
        'c:@F@CGContextSetRGBStrokeColor',
        'c:@F@CGContextSetShouldAntialias',
        'c:@F@CGContextSetStrokeColorSpace',
        'c:@F@CGContextStrokeEllipseInRect',
        'c:@F@CGContextStrokeLineSegments',
        'c:@F@CGContextStrokePath',
        'c:@F@CGContextStrokeRect',
        'c:@F@CGContextStrokeRectWithWidth',
        'c:@F@CGContextTranslateCTM',
        'c:@F@CGImageCreateCopyWithColorSpace',
        'c:@F@CGImageCreateWithImageInRect',
        'c:@F@CGImageGetAlphaInfo',
        'c:@F@CGImageGetColorSpace',
        'c:@F@CGImageIsMask',
        'c:@F@CGPathAddArc',
        'c:@F@CGPathAddArcToPoint',
        'c:@F@CGPathAddCurveToPoint',
        'c:@F@CGPathAddLineToPoint',
        'c:@F@CGPathAddLines',
        'c:@F@CGPathAddPath',
        'c:@F@CGPathAddQuadCurveToPoint',
        'c:@F@CGPathAddRects',
        'c:@F@CGPathAddRelativeArc',
        'c:@F@CGPathAddRoundedRect',
        'c:@F@CGPathCloseSubpath',
        'c:@F@CGPathContainsPoint',
        'c:@F@CGPathCreateCopyByDashingPath',
        'c:@F@CGPathCreateCopyByFlattening',
        'c:@F@CGPathCreateCopyByIntersectingPath',
        'c:@F@CGPathCreateCopyByNormalizing',
        'c:@F@CGPathCreateCopyBySubtractingPath',
        'c:@F@CGPathCreateCopyBySymmetricDifferenceOfPath',
        'c:@F@CGPathCreateCopyByTransformingPath',
        'c:@F@CGPathCreateCopyByUnioningPath',
        'c:@F@CGPathGetCurrentPoint',
        'c:@F@CGPathGetPathBoundingBox',
        'c:@F@CGPathIntersectsPath',
        'c:@F@CGPathIsRect',
        'c:@F@CGPathMoveToPoint',
    ],
    'SwiftUI 40 share initializers and label release': [
        's:7SwiftUI12SharePreviewVAAs5NeverORs_rlE_5imageACyxAEG10Foundation23LocalizedStringResourceV_xtcfc',
        's:7SwiftUI12SharePreviewVAAs5NeverORs_rlE_5imageACyxAEGAA18LocalizedStringKeyV_xtcfc',
        's:7SwiftUI12SharePreviewVAAs5NeverORs_rlE_5imageACyxAEGAA4TextV_xtcfc',
        's:7SwiftUI12SharePreviewVAAs5NeverORs_rlE_5imageACyxAEGqd___xtcSyRd__lufc',
        's:7SwiftUI12SharePreviewVAAs5NeverORszAERs_rlEyACyA2EG10Foundation23LocalizedStringResourceVcfc',
        's:7SwiftUI12SharePreviewVAAs5NeverORszAERs_rlEyACyA2EGAA18LocalizedStringKeyVcfc',
        's:7SwiftUI12SharePreviewVAAs5NeverORszAERs_rlEyACyA2EGAA4TextVcfc',
        's:7SwiftUI12SharePreviewVAAs5NeverORszAERs_rlEyACyA2EGqd__cSyRd__lufc',
        's:7SwiftUI12SharePreviewVAAs5NeverORszrlE_4iconACyAEq_G10Foundation23LocalizedStringResourceV_q_tcfc',
        's:7SwiftUI12SharePreviewVAAs5NeverORszrlE_4iconACyAEq_GAA18LocalizedStringKeyV_q_tcfc',
        's:7SwiftUI12SharePreviewVAAs5NeverORszrlE_4iconACyAEq_GAA4TextV_q_tcfc',
        's:7SwiftUI12SharePreviewVAAs5NeverORszrlE_4iconACyAEq_Gqd___q_tcSyRd__lufc',
        's:7SwiftUI12SharePreviewV_5image4iconACyxq_G10Foundation23LocalizedStringResourceV_xq_tcfc',
        's:7SwiftUI12SharePreviewV_5image4iconACyxq_GAA18LocalizedStringKeyV_xq_tcfc',
        's:7SwiftUI12SharePreviewV_5image4iconACyxq_GAA4TextV_xq_tcfc',
        's:7SwiftUI12SharePreviewV_5image4iconACyxq_Gqd___xq_tcSyRd__lufc',
        's:7SwiftUI9ShareLinkV4item7subject7message7preview5labelACys15CollectionOfOneVyqd__Gq_q0_q1_Gqd___AA4TextVSgAoA0C7PreviewVyq_q0_Gq1_yXEtcAKRsz16CoreTransferable0P0Rd__lufc',
        's:7SwiftUI9ShareLinkV5items7subject7message7preview5labelACyxq_q0_q1_Gx_AA4TextVSgAlA0C7PreviewVyq_q0_G7ElementQzcq1_yXEtcfc',
        's:7SwiftUI9ShareLinkVA2A07DefaultcD5LabelVRs1_rlE4item7subject7message7previewACys15CollectionOfOneVyqd__Gq_q0_AEGqd___AA4TextVSgApA0C7PreviewVyq_q0_GtcALRsz16CoreTransferable0Q0Rd__lufc',
        's:7SwiftUI9ShareLinkVA2A07DefaultcD5LabelVRs1_rlE5items7subject7message7previewACyxq_q0_AEGx_AA4TextVSgAmA0C7PreviewVyq_q0_G7ElementQzctcfc',
        's:7SwiftUI9ShareLinkVA2A07DefaultcD5LabelVRs1_rlE_4item7subject7message7previewACys15CollectionOfOneVyqd_0_Gq_q0_AEGqd___qd_0_AA4TextVSgApA0C7PreviewVyq_q0_GtcALRszSyRd__16CoreTransferable0Q0Rd_0_r0_lufc',
        's:7SwiftUI9ShareLinkVA2A07DefaultcD5LabelVRs1_rlE_4item7subject7message7previewACys15CollectionOfOneVyqd__Gq_q0_AEG10Foundation23LocalizedStringResourceV_qd__AA4TextVSgAsA0C7PreviewVyq_q0_GtcALRsz16CoreTransferable0U0Rd__lufc',
        's:7SwiftUI9ShareLinkVA2A07DefaultcD5LabelVRs1_rlE_4item7subject7message7previewACys15CollectionOfOneVyqd__Gq_q0_AEGAA18LocalizedStringKeyV_qd__AA4TextVSgArA0C7PreviewVyq_q0_GtcALRsz16CoreTransferable0T0Rd__lufc',
        's:7SwiftUI9ShareLinkVA2A07DefaultcD5LabelVRs1_rlE_4item7subject7message7previewACys15CollectionOfOneVyqd__Gq_q0_AEGAA4TextV_qd__AOSgApA0C7PreviewVyq_q0_GtcALRsz16CoreTransferable0Q0Rd__lufc',
        's:7SwiftUI9ShareLinkVA2A07DefaultcD5LabelVRs1_rlE_5items7subject7message7previewACyxq_q0_AEG10Foundation23LocalizedStringResourceV_xAA4TextVSgApA0C7PreviewVyq_q0_G7ElementQzctcfc',
        's:7SwiftUI9ShareLinkVA2A07DefaultcD5LabelVRs1_rlE_5items7subject7message7previewACyxq_q0_AEGAA18LocalizedStringKeyV_xAA4TextVSgAoA0C7PreviewVyq_q0_G7ElementQzctcfc',
        's:7SwiftUI9ShareLinkVA2A07DefaultcD5LabelVRs1_rlE_5items7subject7message7previewACyxq_q0_AEGAA4TextV_xALSgAmA0C7PreviewVyq_q0_G7ElementQzctcfc',
        's:7SwiftUI9ShareLinkVA2A07DefaultcD5LabelVRs1_rlE_5items7subject7message7previewACyxq_q0_AEGqd___xAA4TextVSgAmA0C7PreviewVyq_q0_G7ElementQzctcSyRd__lufc',
        's:7SwiftUI9ShareLinkVAAs5NeverORs_AERs0_10Foundation3URLV7ElementRtzrlE5items7subject7message5labelACyxA2Eq1_Gx_AA4TextVSgARq1_yXEtcfc',
        's:7SwiftUI9ShareLinkVAAs5NeverORs_AERs0_AA07DefaultcD5LabelVRs1_10Foundation3URLV7ElementRtzrlE5items7subject7messageACyxA2eGGx_AA4TextVSgAStcfc',
        's:7SwiftUI9ShareLinkVAAs5NeverORs_AERs0_AA07DefaultcD5LabelVRs1_10Foundation3URLV7ElementRtzrlE_5items7subject7messageACyxA2eGGAA18LocalizedStringKeyV_xAA4TextVSgAUtcfc',
        's:7SwiftUI9ShareLinkVAAs5NeverORs_AERs0_AA07DefaultcD5LabelVRs1_10Foundation3URLV7ElementRtzrlE_5items7subject7messageACyxA2eGGAA4TextV_xARSgAStcfc',
        's:7SwiftUI9ShareLinkVAAs5NeverORs_AERs0_AA07DefaultcD5LabelVRs1_10Foundation3URLV7ElementRtzrlE_5items7subject7messageACyxA2eGGAH23LocalizedStringResourceV_xAA4TextVSgAUtcfc',
        's:7SwiftUI9ShareLinkVAAs5NeverORs_AERs0_AA07DefaultcD5LabelVRs1_10Foundation3URLV7ElementRtzrlE_5items7subject7messageACyxA2eGGqd___xAA4TextVSgAStcSyRd__lufc',
        's:7SwiftUI9ShareLinkVAAs5NeverORs_AERs0_AA07DefaultcD5LabelVRs1_SS7ElementRtzrlE5items7subject7messageACyxA2eGGx_AA4TextVSgAPtcfc',
        's:7SwiftUI9ShareLinkVAAs5NeverORs_AERs0_AA07DefaultcD5LabelVRs1_SS7ElementRtzrlE_5items7subject7messageACyxA2eGG10Foundation23LocalizedStringResourceV_xAA4TextVSgAStcfc',
        's:7SwiftUI9ShareLinkVAAs5NeverORs_AERs0_AA07DefaultcD5LabelVRs1_SS7ElementRtzrlE_5items7subject7messageACyxA2eGGAA18LocalizedStringKeyV_xAA4TextVSgARtcfc',
        's:7SwiftUI9ShareLinkVAAs5NeverORs_AERs0_AA07DefaultcD5LabelVRs1_SS7ElementRtzrlE_5items7subject7messageACyxA2eGGAA4TextV_xAOSgAPtcfc',
        's:7SwiftUI9ShareLinkVAAs5NeverORs_AERs0_AA07DefaultcD5LabelVRs1_SS7ElementRtzrlE_5items7subject7messageACyxA2eGGqd___xAA4TextVSgAPtcSyRd__lufc',
        's:7SwiftUI9ShareLinkVAAs5NeverORs_AERs0_SS7ElementRtzrlE5items7subject7message5labelACyxA2Eq1_Gx_AA4TextVSgAOq1_yXEtcfc',
    ],
    'ARKit coordinate provider and anchor timestamp paths': [
        's:5ARKit0A24CoordinateSpaceProvidingP010coordinateC010correctionAA0abC0VAG10CorrectionO_tF',
        's:5ARKit15TrackableAnchorP9isTrackedSbvp',
        's:5ARKit6AnchorP010originFromB9TransformSo13simd_float4x4avp',
        's:5ARKit6AnchorP2id10Foundation4UUIDVvp',
        's:5ARKit6AnchorP9timestampSdvp',
        's:5ARKit6AnchorPAAE9timestampSdvp',
    ],
    'ARKit WorldAnchor update events and native hashing': [
        's:5ARKit12AnchorUpdateV5EventO11descriptionSSvp',
        's:5ARKit12AnchorUpdateV5EventO2eeoiySbAEyx_G_AGtFZ',
        's:5ARKit12AnchorUpdateV5EventO4hash4intoys6HasherVz_tF',
        's:5ARKit12AnchorUpdateV5EventO5addedyAEyx_GAGmAA0B0RzlF',
        's:5ARKit12AnchorUpdateV5EventO7removedyAEyx_GAGmAA0B0RzlF',
        's:5ARKit12AnchorUpdateV5EventO7updatedyAEyx_GAGmAA0B0RzlF',
        's:5ARKit12AnchorUpdateV5EventO9hashValueSivp',
    ],
    'AVFoundation local URL asset and format queries': [
        'c:objc(cs)AVURLAsset(cm)audiovisualMIMETypes',
        'c:objc(cs)AVURLAsset(cm)isPlayableExtendedMIMEType:',
        'c:objc(cs)AVURLAsset(im)initWithURL:options:',
        'c:objc(cs)AVURLAsset(py)URL',
        'c:objc(cs)AVURLAsset(py)resourceLoader',
    ],
    'Core Image QR descriptor and UIKit image orientation': [
        'c:objc(cs)CIQRCodeDescriptor(im)initWithPayload:symbolVersion:maskPattern:errorCorrectionLevel:',
        'c:objc(cs)CIQRCodeDescriptor(py)errorCorrectedPayload',
        'c:objc(cs)CIQRCodeDescriptor(py)errorCorrectionLevel',
        'c:objc(cs)CIQRCodeDescriptor(py)maskPattern',
        'c:objc(cs)CIQRCodeDescriptor(py)symbolVersion',
        'c:objc(cs)UIColor(cm)colorWithCIColor:',
        'c:objc(cs)UIColor(im)initWithCIColor:',
        'c:objc(cs)UIColor(py)CIColor',
        'c:objc(cs)UIImage(cm)imageWithCIImage:',
        'c:objc(cs)UIImage(cm)imageWithCIImage:scale:orientation:',
        'c:objc(cs)UIImage(im)initWithCIImage:',
        'c:objc(cs)UIImage(im)initWithCIImage:scale:orientation:',
        'c:objc(cs)UIImage(py)CIImage',
    ],
    'Foundation input stream factories and file URL bytes': [
        'c:objc(cs)NSInputStream(cm)inputStreamWithData:',
        'c:objc(cs)NSInputStream(cm)inputStreamWithFileAtPath:',
        'c:objc(cs)NSInputStream(cm)inputStreamWithURL:',
        'c:objc(cs)NSInputStream(im)initWithFileAtPath:',
        'c:objc(cs)NSInputStream(im)initWithURL:',
    ],
    'Foundation ordered differences and native transform block': [
        'c:objc(cs)NSOrderedCollectionChange(cm)changeWithObject:type:index:',
        'c:objc(cs)NSOrderedCollectionChange(cm)changeWithObject:type:index:associatedIndex:',
        'c:objc(cs)NSOrderedCollectionChange(im)initWithObject:type:index:',
        'c:objc(cs)NSOrderedCollectionChange(im)initWithObject:type:index:associatedIndex:',
        'c:objc(cs)NSOrderedCollectionChange(py)associatedIndex',
        'c:objc(cs)NSOrderedCollectionChange(py)changeType',
        'c:objc(cs)NSOrderedCollectionChange(py)index',
        'c:objc(cs)NSOrderedCollectionChange(py)object',
        'c:objc(cs)NSOrderedCollectionDifference(im)differenceByTransformingChangesWithBlock:',
        'c:objc(cs)NSOrderedCollectionDifference(im)initWithChanges:',
        'c:objc(cs)NSOrderedCollectionDifference(im)initWithInsertIndexes:insertedObjects:removeIndexes:removedObjects:',
        'c:objc(cs)NSOrderedCollectionDifference(im)initWithInsertIndexes:insertedObjects:removeIndexes:removedObjects:additionalChanges:',
        'c:objc(cs)NSOrderedCollectionDifference(im)inverseDifference',
        'c:objc(cs)NSOrderedCollectionDifference(py)hasChanges',
        'c:objc(cs)NSOrderedCollectionDifference(py)insertions',
        'c:objc(cs)NSOrderedCollectionDifference(py)removals',
    ],
    'UIKit hierarchical snapshots and expansion': [
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)appendItems:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)appendItems:intoParentItem:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)collapseItems:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)containsItem:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)deleteAllItems',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)deleteItems:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)expandItems:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)expandedItems',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)indexOfItem:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)init',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)insertItems:afterItem:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)insertItems:beforeItem:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)insertSnapshot:afterItem:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)insertSnapshot:beforeItem:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)isExpanded:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)isVisible:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)levelOfItem:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)parentOfChildItem:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)replaceChildrenOfParentItem:withSnapshot:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)snapshotOfParentItem:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)snapshotOfParentItem:includingParentItem:',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(im)visualDescription',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(py)items',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(py)rootItems',
        'c:objc(cs)NSDiffableDataSourceSectionSnapshot(py)visibleItems',
    ],
    'UIKit diffable item and section identifiers': [
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)appendItemsWithIdentifiers:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)appendItemsWithIdentifiers:intoSectionWithIdentifier:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)appendSectionsWithIdentifiers:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)deleteAllItems',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)deleteItemsWithIdentifiers:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)deleteSectionsWithIdentifiers:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)indexOfItemIdentifier:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)indexOfSectionIdentifier:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)insertItemsWithIdentifiers:afterItemWithIdentifier:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)insertItemsWithIdentifiers:beforeItemWithIdentifier:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)insertSectionsWithIdentifiers:afterSectionWithIdentifier:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)insertSectionsWithIdentifiers:beforeSectionWithIdentifier:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)itemIdentifiersInSectionWithIdentifier:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)moveItemWithIdentifier:afterItemWithIdentifier:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)moveItemWithIdentifier:beforeItemWithIdentifier:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)moveSectionWithIdentifier:afterSectionWithIdentifier:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)moveSectionWithIdentifier:beforeSectionWithIdentifier:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)numberOfItemsInSection:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)reconfigureItemsWithIdentifiers:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)reloadItemsWithIdentifiers:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)reloadSectionsWithIdentifiers:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(im)sectionIdentifierForSectionContainingItemIdentifier:',
        'c:objc(cs)NSDiffableDataSourceSnapshot(py)itemIdentifiers',
        'c:objc(cs)NSDiffableDataSourceSnapshot(py)numberOfItems',
        'c:objc(cs)NSDiffableDataSourceSnapshot(py)numberOfSections',
        'c:objc(cs)NSDiffableDataSourceSnapshot(py)reconfiguredItemIdentifiers',
        'c:objc(cs)NSDiffableDataSourceSnapshot(py)reloadedItemIdentifiers',
        'c:objc(cs)NSDiffableDataSourceSnapshot(py)reloadedSectionIdentifiers',
        'c:objc(cs)NSDiffableDataSourceSnapshot(py)sectionIdentifiers',
    ],
    'UIKit diffable table and collection native cell providers': [
        'c:objc(cs)UICollectionView(im)initWithFrame:collectionViewLayout:',
        'c:objc(cs)UICollectionView(im)registerClass:forCellWithReuseIdentifier:',
        'c:objc(cs)UICollectionView(py)numberOfSections',
        'c:objc(cs)UICollectionViewDiffableDataSource(im)applySnapshot:animatingDifferences:',
        'c:objc(cs)UICollectionViewDiffableDataSource(im)applySnapshot:toSection:animatingDifferences:',
        'c:objc(cs)UICollectionViewDiffableDataSource(im)applySnapshotUsingReloadData:',
        'c:objc(cs)UICollectionViewDiffableDataSource(im)indexForSectionIdentifier:',
        'c:objc(cs)UICollectionViewDiffableDataSource(im)indexPathForItemIdentifier:',
        'c:objc(cs)UICollectionViewDiffableDataSource(im)initWithCollectionView:cellProvider:',
        'c:objc(cs)UICollectionViewDiffableDataSource(im)itemIdentifierForIndexPath:',
        'c:objc(cs)UICollectionViewDiffableDataSource(im)sectionIdentifierForIndex:',
        'c:objc(cs)UICollectionViewDiffableDataSource(im)snapshot',
        'c:objc(cs)UICollectionViewDiffableDataSource(im)snapshotForSection:',
        'c:objc(cs)UITableView(im)indexPathsForRowsInRect:',
        'c:objc(cs)UITableView(im)registerClass:forCellReuseIdentifier:',
        'c:objc(cs)UITableView(py)numberOfSections',
        'c:objc(cs)UITableViewDiffableDataSource(im)applySnapshot:animatingDifferences:',
        'c:objc(cs)UITableViewDiffableDataSource(im)applySnapshotUsingReloadData:',
        'c:objc(cs)UITableViewDiffableDataSource(im)indexForSectionIdentifier:',
        'c:objc(cs)UITableViewDiffableDataSource(im)indexPathForItemIdentifier:',
        'c:objc(cs)UITableViewDiffableDataSource(im)initWithTableView:cellProvider:',
        'c:objc(cs)UITableViewDiffableDataSource(im)itemIdentifierForIndexPath:',
        'c:objc(cs)UITableViewDiffableDataSource(im)sectionIdentifierForIndex:',
        'c:objc(cs)UITableViewDiffableDataSource(im)snapshot',
        'c:objc(cs)UITableViewDiffableDataSource(py)defaultRowAnimation',
    ],
    'RealityKit skeletal array processing and Swift errors': [
        's:17RealityFoundation16SampledAnimationVA2A15JointTransformsVRszrlE016processAndCreateD03for10operations4nameAA0D10Definition_pAA16SkeletonResourceCSg_SayAcaERszrlE08SkeletalD9OperationVyAE_GGSStKF',
        's:17RealityFoundation16SampledAnimationVA2A15JointTransformsVRszrlE08SkeletalD9OperationV06removeD03forAGyAE_GSS_tFZ',
        's:17RealityFoundation16SampledAnimationVA2A15JointTransformsVRszrlE08SkeletalD9OperationV17convertToAdditive04baseD0AGyAE_GAA0D8ResourceC_tFZ',
        's:17RealityFoundation16SampledAnimationVA2A15JointTransformsVRszrlE08SkeletalD9OperationV17extractRootMotion9jointName7options12lockPositionAGyAE_GSS_AG0jK7OptionsVyAE__GAA9TransformVSgtFZ',
        's:17RealityFoundation16SampledAnimationVA2A15JointTransformsVRszrlE08SkeletalD9OperationV30convertToAdditiveUsingRestPoseAGyAE_GyFZ',
        's:17RealityFoundation16SampledAnimationVA2A15JointTransformsVRszrlE08SkeletalD9OperationV33convertToAdditiveUsingFirstSampleAGyAE_GyFZ',
    ],
    'RealityKit sequence constructors and root motion masks': [
        's:17RealityFoundation11RenderLayerV3SetVyAExcSTRzAC7ElementRtzlufc',
        's:17RealityFoundation15JointTransformsVyACxcSTRzAA9TransformV7ElementRtzlufc',
        's:17RealityFoundation16SampledAnimationVA2A15JointTransformsVRszrlE08SkeletalD9OperationV17RootMotionOptionsV10extractAllAIyAE__GvpZ',
        's:17RealityFoundation16SampledAnimationVA2A15JointTransformsVRszrlE08SkeletalD9OperationV17RootMotionOptionsV12translationXAIyAE__GvpZ',
        's:17RealityFoundation16SampledAnimationVA2A15JointTransformsVRszrlE08SkeletalD9OperationV17RootMotionOptionsV12translationYAIyAE__GvpZ',
        's:17RealityFoundation16SampledAnimationVA2A15JointTransformsVRszrlE08SkeletalD9OperationV17RootMotionOptionsV12translationZAIyAE__GvpZ',
        's:17RealityFoundation16SampledAnimationVA2A15JointTransformsVRszrlE08SkeletalD9OperationV17RootMotionOptionsV13translationXZAIyAE__GvpZ',
        's:17RealityFoundation16SampledAnimationVA2A15JointTransformsVRszrlE08SkeletalD9OperationV17RootMotionOptionsV8rawValueAIyAE__Gs6UInt16V_tcfc',
        's:17RealityFoundation16SampledAnimationVA2A15JointTransformsVRszrlE08SkeletalD9OperationV17RootMotionOptionsV8rawValues6UInt16Vvp',
        's:17RealityFoundation16SampledAnimationVA2A15JointTransformsVRszrlE08SkeletalD9OperationV17RootMotionOptionsV9rotationXAIyAE__GvpZ',
        's:17RealityFoundation16SampledAnimationVA2A15JointTransformsVRszrlE08SkeletalD9OperationV17RootMotionOptionsV9rotationYAIyAE__GvpZ',
        's:17RealityFoundation16SampledAnimationVA2A15JointTransformsVRszrlE08SkeletalD9OperationV17RootMotionOptionsV9rotationZAIyAE__GvpZ',
        's:17RealityFoundation17BlendShapeWeightsVyACxcSTRzSf7ElementRtzlufc',
    ],
    'Symbols factories, directions and repeat options': [
        'c:objc(cs)NSSymbolAppearEffect(cm)appearDownEffect',
        'c:objc(cs)NSSymbolAppearEffect(cm)appearUpEffect',
        'c:objc(cs)NSSymbolAppearEffect(cm)effect',
        'c:objc(cs)NSSymbolAppearEffect(im)effectWithByLayer',
        'c:objc(cs)NSSymbolAppearEffect(im)effectWithWholeSymbol',
        'c:objc(cs)NSSymbolAutomaticContentTransition(cm)transition',
        'c:objc(cs)NSSymbolBounceEffect(cm)bounceDownEffect',
        'c:objc(cs)NSSymbolBounceEffect(cm)bounceUpEffect',
        'c:objc(cs)NSSymbolBounceEffect(cm)effect',
        'c:objc(cs)NSSymbolBounceEffect(im)effectWithByLayer',
        'c:objc(cs)NSSymbolBounceEffect(im)effectWithWholeSymbol',
        'c:objc(cs)NSSymbolBreatheEffect(cm)breathePlainEffect',
        'c:objc(cs)NSSymbolBreatheEffect(cm)breathePulseEffect',
        'c:objc(cs)NSSymbolBreatheEffect(cm)effect',
        'c:objc(cs)NSSymbolBreatheEffect(im)effectWithByLayer',
        'c:objc(cs)NSSymbolBreatheEffect(im)effectWithWholeSymbol',
        'c:objc(cs)NSSymbolDisappearEffect(cm)disappearDownEffect',
        'c:objc(cs)NSSymbolDisappearEffect(cm)disappearUpEffect',
        'c:objc(cs)NSSymbolDisappearEffect(cm)effect',
        'c:objc(cs)NSSymbolDisappearEffect(im)effectWithByLayer',
        'c:objc(cs)NSSymbolDisappearEffect(im)effectWithWholeSymbol',
        'c:objc(cs)NSSymbolDrawOffEffect(cm)effect',
        'c:objc(cs)NSSymbolDrawOffEffect(im)effectWithByLayer',
        'c:objc(cs)NSSymbolDrawOffEffect(im)effectWithIndividually',
        'c:objc(cs)NSSymbolDrawOffEffect(im)effectWithNonReversed',
        'c:objc(cs)NSSymbolDrawOffEffect(im)effectWithReversed',
        'c:objc(cs)NSSymbolDrawOffEffect(im)effectWithWholeSymbol',
        'c:objc(cs)NSSymbolDrawOnEffect(cm)effect',
        'c:objc(cs)NSSymbolDrawOnEffect(im)effectWithByLayer',
        'c:objc(cs)NSSymbolDrawOnEffect(im)effectWithIndividually',
        'c:objc(cs)NSSymbolDrawOnEffect(im)effectWithWholeSymbol',
        'c:objc(cs)NSSymbolEffectOptions(cm)options',
        'c:objc(cs)NSSymbolEffectOptions(cm)optionsWithNonRepeating',
        'c:objc(cs)NSSymbolEffectOptions(cm)optionsWithRepeatBehavior:',
        'c:objc(cs)NSSymbolEffectOptions(cm)optionsWithSpeed:',
        'c:objc(cs)NSSymbolEffectOptions(im)optionsWithNonRepeating',
        'c:objc(cs)NSSymbolEffectOptions(im)optionsWithRepeatBehavior:',
        'c:objc(cs)NSSymbolEffectOptions(im)optionsWithSpeed:',
        'c:objc(cs)NSSymbolEffectOptionsRepeatBehavior(cm)behaviorContinuous',
        'c:objc(cs)NSSymbolEffectOptionsRepeatBehavior(cm)behaviorPeriodic',
        'c:objc(cs)NSSymbolEffectOptionsRepeatBehavior(cm)behaviorPeriodicWithCount:',
        'c:objc(cs)NSSymbolEffectOptionsRepeatBehavior(cm)behaviorPeriodicWithCount:delay:',
        'c:objc(cs)NSSymbolEffectOptionsRepeatBehavior(cm)behaviorPeriodicWithDelay:',
        'c:objc(cs)NSSymbolPulseEffect(cm)effect',
        'c:objc(cs)NSSymbolPulseEffect(im)effectWithByLayer',
        'c:objc(cs)NSSymbolPulseEffect(im)effectWithWholeSymbol',
        'c:objc(cs)NSSymbolReplaceContentTransition(cm)magicTransitionWithFallback:',
        'c:objc(cs)NSSymbolReplaceContentTransition(cm)replaceDownUpTransition',
        'c:objc(cs)NSSymbolReplaceContentTransition(cm)replaceOffUpTransition',
        'c:objc(cs)NSSymbolReplaceContentTransition(cm)replaceUpUpTransition',
        'c:objc(cs)NSSymbolReplaceContentTransition(cm)transition',
        'c:objc(cs)NSSymbolReplaceContentTransition(im)transitionWithByLayer',
        'c:objc(cs)NSSymbolReplaceContentTransition(im)transitionWithWholeSymbol',
        'c:objc(cs)NSSymbolRotateEffect(cm)effect',
        'c:objc(cs)NSSymbolRotateEffect(cm)rotateClockwiseEffect',
        'c:objc(cs)NSSymbolRotateEffect(cm)rotateCounterClockwiseEffect',
        'c:objc(cs)NSSymbolRotateEffect(im)effectWithByLayer',
        'c:objc(cs)NSSymbolRotateEffect(im)effectWithWholeSymbol',
        'c:objc(cs)NSSymbolScaleEffect(cm)effect',
        'c:objc(cs)NSSymbolScaleEffect(cm)scaleDownEffect',
        'c:objc(cs)NSSymbolScaleEffect(cm)scaleUpEffect',
        'c:objc(cs)NSSymbolScaleEffect(im)effectWithByLayer',
        'c:objc(cs)NSSymbolScaleEffect(im)effectWithWholeSymbol',
        'c:objc(cs)NSSymbolVariableColorEffect(cm)effect',
        'c:objc(cs)NSSymbolVariableColorEffect(im)effectWithCumulative',
        'c:objc(cs)NSSymbolVariableColorEffect(im)effectWithDimInactiveLayers',
        'c:objc(cs)NSSymbolVariableColorEffect(im)effectWithHideInactiveLayers',
        'c:objc(cs)NSSymbolVariableColorEffect(im)effectWithIterative',
        'c:objc(cs)NSSymbolVariableColorEffect(im)effectWithNonReversing',
        'c:objc(cs)NSSymbolVariableColorEffect(im)effectWithReversing',
        'c:objc(cs)NSSymbolWiggleEffect(cm)effect',
        'c:objc(cs)NSSymbolWiggleEffect(cm)wiggleBackwardEffect',
        'c:objc(cs)NSSymbolWiggleEffect(cm)wiggleClockwiseEffect',
        'c:objc(cs)NSSymbolWiggleEffect(cm)wiggleCounterClockwiseEffect',
        'c:objc(cs)NSSymbolWiggleEffect(cm)wiggleCustomAngleEffect:',
        'c:objc(cs)NSSymbolWiggleEffect(cm)wiggleDownEffect',
        'c:objc(cs)NSSymbolWiggleEffect(cm)wiggleForwardEffect',
        'c:objc(cs)NSSymbolWiggleEffect(cm)wiggleLeftEffect',
        'c:objc(cs)NSSymbolWiggleEffect(cm)wiggleRightEffect',
        'c:objc(cs)NSSymbolWiggleEffect(cm)wiggleUpEffect',
        'c:objc(cs)NSSymbolWiggleEffect(im)effectWithByLayer',
        'c:objc(cs)NSSymbolWiggleEffect(im)effectWithWholeSymbol',
    ],
    'UIKit bar item, button and image view symbol transitions': [
        'c:objc(cs)UIBarButtonItem(im)addSymbolEffect:',
        'c:objc(cs)UIBarButtonItem(im)addSymbolEffect:options:',
        'c:objc(cs)UIBarButtonItem(im)addSymbolEffect:options:animated:',
        'c:objc(cs)UIBarButtonItem(im)removeAllSymbolEffectsWithOptions:',
        'c:objc(cs)UIBarButtonItem(im)removeAllSymbolEffectsWithOptions:animated:',
        'c:objc(cs)UIBarButtonItem(im)removeSymbolEffectOfType:',
        'c:objc(cs)UIBarButtonItem(im)removeSymbolEffectOfType:options:',
        'c:objc(cs)UIBarButtonItem(im)removeSymbolEffectOfType:options:animated:',
        'c:objc(cs)UIBarButtonItem(im)setSymbolImage:withContentTransition:',
        'c:objc(cs)UIBarButtonItem(im)setSymbolImage:withContentTransition:options:',
        'c:objc(cs)UIButtonConfiguration(py)symbolContentTransition',
        'c:objc(cs)UIImageView(im)addSymbolEffect:',
        'c:objc(cs)UIImageView(im)addSymbolEffect:options:',
        'c:objc(cs)UIImageView(im)addSymbolEffect:options:animated:',
        'c:objc(cs)UIImageView(im)initWithImage:highlightedImage:',
        'c:objc(cs)UIImageView(im)removeAllSymbolEffectsWithOptions:',
        'c:objc(cs)UIImageView(im)removeAllSymbolEffectsWithOptions:animated:',
        'c:objc(cs)UIImageView(im)removeSymbolEffectOfType:',
        'c:objc(cs)UIImageView(im)removeSymbolEffectOfType:options:',
        'c:objc(cs)UIImageView(im)removeSymbolEffectOfType:options:animated:',
        'c:objc(cs)UIImageView(im)setSymbolImage:withContentTransition:',
        'c:objc(cs)UIImageView(im)setSymbolImage:withContentTransition:options:',
        'c:objc(cs)UISymbolContentTransition(cm)transitionWithContentTransition:',
        'c:objc(cs)UISymbolContentTransition(cm)transitionWithContentTransition:options:',
        'c:objc(cs)UISymbolContentTransition(py)contentTransition',
        'c:objc(cs)UISymbolContentTransition(py)options',
    ],
    'UIKit symbol completion context and release': [
        'c:objc(cs)UIImageView(im)addSymbolEffect:options:animated:completion:',
        'c:objc(cs)UIImageView(im)initWithImage:',
        'c:objc(cs)UIImageView(im)removeSymbolEffectOfType:options:animated:completion:',
        'c:objc(cs)UIImageView(im)setSymbolImage:withContentTransition:options:completion:',
        'c:objc(cs)UISymbolEffectCompletionContext(py)contentTransition',
        'c:objc(cs)UISymbolEffectCompletionContext(py)effect',
    ],
    'SwiftUI 36 string and comparator columns with cell release': [
        's:7SwiftUI11TableColumnVAA10Foundation17KeyPathComparatorVyxGRs_AA4TextVRs1_rlE_5value10comparator7contentACyxAGq0_AIGAA015LocalizedStringF0V_s0fG0Cyxqd__Gqd_0_q0_xctc8ComparedQyd_0_Rsd__AD04SortH0Rd_0_r0_lufc',
        's:7SwiftUI11TableColumnVAA10Foundation17KeyPathComparatorVyxGRs_AA4TextVRs1_rlE_5value10comparator7contentACyxAGq0_AIGAD23LocalizedStringResourceV_s0fG0Cyxqd__Gqd_0_q0_xctc8ComparedQyd_0_Rsd__AD04SortH0Rd_0_r0_lufc',
        's:7SwiftUI11TableColumnVAA10Foundation17KeyPathComparatorVyxGRs_AA4TextVRs1_rlE_5value10comparator7contentACyxAGq0_AIGAI_s0fG0Cyxqd__Gqd_0_q0_xctc8ComparedQyd_0_Rsd__AD04SortH0Rd_0_r0_lufc',
        's:7SwiftUI11TableColumnVAA10Foundation17KeyPathComparatorVyxGRs_AA4TextVRs1_rlE_5value10comparator7contentACyxAGq0_AIGqd___s0fG0Cyxqd_0_Gqd_1_q0_xctcSyRd__8ComparedQyd_1_Rsd_0_AD04SortH0Rd_1_r1_lufc',
        's:7SwiftUI11TableColumnVAA10Foundation17KeyPathComparatorVyxGRs_AA4TextVRs1_rlE_5value10comparatorACyxAg2IGAA015LocalizedStringF0V_s0fG0CyxSSGSSADE08StandardH0VtcAIRs0_rlufc',
        's:7SwiftUI11TableColumnVAA10Foundation17KeyPathComparatorVyxGRs_AA4TextVRs1_rlE_5value10comparatorACyxAg2IGAD23LocalizedStringResourceV_s0fG0CyxSSGSSADE08StandardH0VtcAIRs0_rlufc',
        's:7SwiftUI11TableColumnVAA10Foundation17KeyPathComparatorVyxGRs_AA4TextVRs1_rlE_5value10comparatorACyxAg2IGAI_s0fG0CyxSSGSSADE08StandardH0VtcAIRs0_rlufc',
        's:7SwiftUI11TableColumnVAA10Foundation17KeyPathComparatorVyxGRs_AA4TextVRs1_rlE_5value10comparatorACyxAg2IGqd___s0fG0CyxSSGSSADE08StandardH0VtcAIRs0_SyRd__lufc',
        's:7SwiftUI11TableColumnVAA10Foundation17KeyPathComparatorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAGq0_AIGAA015LocalizedStringF0V_s0fG0Cyxqd__Gq0_xctcSLRd__lufc',
        's:7SwiftUI11TableColumnVAA10Foundation17KeyPathComparatorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAGq0_AIGAD23LocalizedStringResourceV_s0fG0Cyxqd__Gq0_xctcSLRd__lufc',
        's:7SwiftUI11TableColumnVAA10Foundation17KeyPathComparatorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAGq0_AIGAI_s0fG0Cyxqd__Gq0_xctcSLRd__lufc',
        's:7SwiftUI11TableColumnVAA10Foundation17KeyPathComparatorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAGq0_AIGqd___s0fG0Cyxqd_0_Gq0_xctcSyRd__SLRd_0_r0_lufc',
        's:7SwiftUI11TableColumnVAA8ComparedQy_RszAA4TextVRs1_rlE_9sortUsing7contentACyxq_q0_AGG10Foundation23LocalizedStringResourceV_q_q0_xctcfc',
        's:7SwiftUI11TableColumnVAA8ComparedQy_RszAA4TextVRs1_rlE_9sortUsing7contentACyxq_q0_AGGAA18LocalizedStringKeyV_q_q0_xctcfc',
        's:7SwiftUI11TableColumnVAA8ComparedQy_RszAA4TextVRs1_rlE_9sortUsing7contentACyxq_q0_AGGAG_q_q0_xctcfc',
        's:7SwiftUI11TableColumnVAA8ComparedQy_RszAA4TextVRs1_rlE_9sortUsing7contentACyxq_q0_AGGqd___q_q0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value10comparator7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0O4PathCyxSSGSSAFE18StandardComparatorVq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value10comparator7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0O4PathCyxSSSgGSSAFE18StandardComparatorVq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value10comparator7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxSSGSSAFE18StandardComparatorVq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value10comparator7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxSSSgGSSAFE18StandardComparatorVq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value10comparator7contentACyxAIq0_AKGAK_s7KeyPathCyxSSGSSAFE18StandardComparatorVq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value10comparator7contentACyxAIq0_AKGAK_s7KeyPathCyxSSSgGSSAFE18StandardComparatorVq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value10comparator7contentACyxAIq0_AKGqd___s7KeyPathCyxSSGSSAFE18StandardComparatorVq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value10comparator7contentACyxAIq0_AKGqd___s7KeyPathCyxSSSgGSSAFE18StandardComparatorVq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value10comparatorACyxAi2KGAA18LocalizedStringKeyV_s0N4PathCyxSSGSSAFE18StandardComparatorVtcAKRs0_rlufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value10comparatorACyxAi2KGAF23LocalizedStringResourceV_s7KeyPathCyxSSGSSAFE18StandardComparatorVtcAKRs0_rlufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value10comparatorACyxAi2KGAK_s7KeyPathCyxSSGSSAFE18StandardComparatorVtcAKRs0_rlufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value10comparatorACyxAi2KGqd___s7KeyPathCyxSSGSSAFE18StandardComparatorVtcAKRs0_SyRd__lufc',
        's:7SwiftUI11TableColumnVAAs5NeverORs_AA4TextVRs1_rlE_5valueACyxAe2GG10Foundation23LocalizedStringResourceV_s7KeyPathCyxSSGtcAGRs0_rlufc',
        's:7SwiftUI11TableColumnVAAs5NeverORs_AA4TextVRs1_rlE_5valueACyxAe2GGAA18LocalizedStringKeyV_s0J4PathCyxSSGtcAGRs0_rlufc',
        's:7SwiftUI11TableColumnVAAs5NeverORs_AA4TextVRs1_rlE_5valueACyxAe2GGAG_s7KeyPathCyxSSGtcAGRs0_rlufc',
        's:7SwiftUI11TableColumnVAAs5NeverORs_AA4TextVRs1_rlE_5valueACyxAe2GGqd___s7KeyPathCyxSSGtcAGRs0_SyRd__lufc',
        's:7SwiftUI11TableColumnVAAs5NeverORs_AA4TextVRs1_rlE_7contentACyxAEq0_AGG10Foundation23LocalizedStringResourceV_q0_xctcfc',
        's:7SwiftUI11TableColumnVAAs5NeverORs_AA4TextVRs1_rlE_7contentACyxAEq0_AGGAA18LocalizedStringKeyV_q0_xctcfc',
        's:7SwiftUI11TableColumnVAAs5NeverORs_AA4TextVRs1_rlE_7contentACyxAEq0_AGGAG_q0_xctcfc',
        's:7SwiftUI11TableColumnVAAs5NeverORs_AA4TextVRs1_rlE_7contentACyxAEq0_AGGqd___q0_xctcSyRd__lufc',
    ],
    'MPS matrix multiplication, vector storage and buffer offsets': [
        'c:objc(cs)MPSMatrix(im)initWithBuffer:descriptor:',
        'c:objc(cs)MPSMatrix(im)initWithBuffer:offset:descriptor:',
        'c:objc(cs)MPSMatrix(im)initWithDevice:descriptor:',
        'c:objc(cs)MPSMatrix(im)resourceSize',
        'c:objc(cs)MPSMatrix(py)columns',
        'c:objc(cs)MPSMatrix(py)data',
        'c:objc(cs)MPSMatrix(py)dataType',
        'c:objc(cs)MPSMatrix(py)device',
        'c:objc(cs)MPSMatrix(py)matrices',
        'c:objc(cs)MPSMatrix(py)matrixBytes',
        'c:objc(cs)MPSMatrix(py)offset',
        'c:objc(cs)MPSMatrix(py)rowBytes',
        'c:objc(cs)MPSMatrix(py)rows',
        'c:objc(cs)MPSMatrixDescriptor(cm)matrixDescriptorWithRows:columns:rowBytes:dataType:',
        'c:objc(cs)MPSMatrixDescriptor(cm)rowBytesForColumns:dataType:',
        'c:objc(cs)MPSMatrixDescriptor(py)columns',
        'c:objc(cs)MPSMatrixDescriptor(py)dataType',
        'c:objc(cs)MPSMatrixDescriptor(py)matrices',
        'c:objc(cs)MPSMatrixDescriptor(py)matrixBytes',
        'c:objc(cs)MPSMatrixDescriptor(py)rowBytes',
        'c:objc(cs)MPSMatrixDescriptor(py)rows',
        'c:objc(cs)MPSMatrixMultiplication(im)encodeToCommandBuffer:leftMatrix:rightMatrix:resultMatrix:',
        'c:objc(cs)MPSMatrixMultiplication(im)initWithDevice:resultRows:resultColumns:interiorColumns:',
        'c:objc(cs)MPSVector(im)initWithDevice:descriptor:',
        'c:objc(cs)MPSVector(py)data',
        'c:objc(cs)MPSVector(py)dataType',
        'c:objc(cs)MPSVector(py)device',
        'c:objc(cs)MPSVector(py)length',
        'c:objc(cs)MPSVector(py)offset',
        'c:objc(cs)MPSVector(py)vectorBytes',
        'c:objc(cs)MPSVector(py)vectors',
        'c:objc(cs)MPSVectorDescriptor(cm)vectorBytesForLength:dataType:',
        'c:objc(cs)MPSVectorDescriptor(cm)vectorDescriptorWithLength:vectors:vectorBytes:dataType:',
        'c:objc(cs)MPSVectorDescriptor(py)dataType',
        'c:objc(cs)MPSVectorDescriptor(py)length',
        'c:objc(cs)MPSVectorDescriptor(py)vectorBytes',
        'c:objc(cs)MPSVectorDescriptor(py)vectors',
    ],
    'MPS image channel layout round trip': [
        'c:objc(cs)MPSImage(im)initWithDevice:imageDescriptor:',
        'c:objc(cs)MPSImage(im)readBytes:dataLayout:imageIndex:',
        'c:objc(cs)MPSImage(im)writeBytes:dataLayout:imageIndex:',
        'c:objc(cs)MPSImage(py)device',
        'c:objc(cs)MPSImage(py)featureChannelFormat',
        'c:objc(cs)MPSImage(py)featureChannels',
        'c:objc(cs)MPSImage(py)height',
        'c:objc(cs)MPSImage(py)label',
        'c:objc(cs)MPSImage(py)numberOfImages',
        'c:objc(cs)MPSImage(py)texture',
        'c:objc(cs)MPSImage(py)width',
        'c:objc(cs)MPSImageDescriptor(cm)imageDescriptorWithChannelFormat:width:height:featureChannels:',
        'c:objc(cs)MPSImageDescriptor(py)channelFormat',
        'c:objc(cs)MPSImageDescriptor(py)featureChannels',
        'c:objc(cs)MPSImageDescriptor(py)height',
        'c:objc(cs)MPSImageDescriptor(py)numberOfImages',
        'c:objc(cs)MPSImageDescriptor(py)storageMode',
        'c:objc(cs)MPSImageDescriptor(py)width',
    ],
    'RealityKit typed action animation and event snapshots': [
        's:17RealityFoundation15ActionAnimationV10bindTargetAA04BindF0Ovp',
        's:17RealityFoundation15ActionAnimationV10blendLayers5Int32Vvp',
        's:17RealityFoundation15ActionAnimationV10repeatModeAA0d6RepeatF0Ovp',
        's:17RealityFoundation15ActionAnimationV12trimDurationSdSgvp',
        's:17RealityFoundation15ActionAnimationV16eventDefinitionsSayAA0C15EventDefinitionVyxGGvp',
        's:17RealityFoundation15ActionAnimationV3for6events4name10bindTarget10blendLayer10repeatMode04fillM09trimStart0O3End0O8Duration6offset5delay5speedACyxGx_SayAA0C15EventDefinitionVyxGGSSAA04BindI0OSgs5Int32VAA0d6RepeatM0OAA0d4FillM0VSdSgA3_A3_S2dSftcfc',
        's:17RealityFoundation15ActionAnimationV4nameSSvp',
        's:17RealityFoundation15ActionAnimationV5delaySdvp',
        's:17RealityFoundation15ActionAnimationV5speedSfvp',
        's:17RealityFoundation15ActionAnimationV6actionxSgvp',
        's:17RealityFoundation15ActionAnimationV6offsetSdvp',
        's:17RealityFoundation15ActionAnimationV7trimEndSdSgvp',
        's:17RealityFoundation15ActionAnimationV8durationSdvp',
        's:17RealityFoundation15ActionAnimationV8fillModeAA0d4FillF0Vvp',
        's:17RealityFoundation15ActionAnimationV9trimStartSdSgvp',
        's:17RealityFoundation21ActionEventDefinitionV8durationSdvp',
        's:17RealityFoundation21ActionEventDefinitionV9startTime8duration9parameterACyxGSd_Sd0D13ParameterTypeQzSgtcfc',
        's:17RealityFoundation21ActionEventDefinitionV9startTimeSdvp',
    ],
    'audio unit buses, layout factories and presets': [
        'c:objc(cs)AUAudioUnit(py)component',
        'c:objc(cs)AUAudioUnit(py)componentDescription',
        'c:objc(cs)AUAudioUnit(py)inputBusses',
        'c:objc(cs)AUAudioUnit(py)outputBusses',
        'c:objc(cs)AUAudioUnitBus(im)initWithFormat:error:',
        'c:objc(cs)AUAudioUnitBus(py)busType',
        'c:objc(cs)AUAudioUnitBus(py)format',
        'c:objc(cs)AUAudioUnitBus(py)index',
        'c:objc(cs)AUAudioUnitBus(py)ownerAudioUnit',
        'c:objc(cs)AUAudioUnitBusArray(im)objectAtIndexedSubscript:',
        'c:objc(cs)AUAudioUnitBusArray(py)busType',
        'c:objc(cs)AUAudioUnitBusArray(py)count',
        'c:objc(cs)AUAudioUnitBusArray(py)ownerAudioUnit',
        'c:objc(cs)AUAudioUnitPreset(py)name',
        'c:objc(cs)AUAudioUnitPreset(py)number',
        'c:objc(cs)AVAudioChannelLayout(cm)layoutWithLayout:',
        'c:objc(cs)AVAudioChannelLayout(cm)layoutWithLayoutTag:',
        'c:objc(cs)AVAudioNode(py)AUAudioUnit',
        'c:objc(cs)AVAudioUnit(py)AUAudioUnit',
    ],
    'parameter tree, Unicode callback and observer removal': [
        'c:objc(cs)AUParameter(im)setValue:originator:',
        'c:objc(cs)AUParameter(im)stringFromValue:',
        'c:objc(cs)AUParameter(im)valueFromString:',
        'c:objc(cs)AUParameter(py)address',
        'c:objc(cs)AUParameter(py)flags',
        'c:objc(cs)AUParameter(py)maxValue',
        'c:objc(cs)AUParameter(py)minValue',
        'c:objc(cs)AUParameter(py)unit',
        'c:objc(cs)AUParameter(py)value',
        'c:objc(cs)AUParameterGroup(py)allParameters',
        'c:objc(cs)AUParameterGroup(py)children',
        'c:objc(cs)AUParameterNode(im)removeParameterObserver:',
        'c:objc(cs)AUParameterNode(im)tokenByAddingParameterObserver:',
        'c:objc(cs)AUParameterNode(py)displayName',
        'c:objc(cs)AUParameterNode(py)identifier',
        'c:objc(cs)AUParameterNode(py)implementorStringFromValueCallback',
        'c:objc(cs)AUParameterNode(py)implementorValueFromStringCallback',
        'c:objc(cs)AUParameterNode(py)implementorValueObserver',
        'c:objc(cs)AUParameterNode(py)implementorValueProvider',
        'c:objc(cs)AUParameterTree(cm)createGroupWithIdentifier:name:children:',
        'c:objc(cs)AUParameterTree(cm)createParameterWithIdentifier:name:address:min:max:unit:unitName:flags:valueStrings:dependentParameters:',
        'c:objc(cs)AUParameterTree(cm)createTreeWithChildren:',
        'c:objc(cs)AUParameterTree(im)parameterWithAddress:',
    ],
    'spatial audio size and anchoring': [
        'c:objc(cs)CAAutomaticAnchoringStrategy(im)init',
        'c:objc(cs)CAAutomaticSpatialAudio(im)init',
        'c:objc(cs)CABypassedSpatialAudio(cm)new',
        'c:objc(cs)CAFixedSpatialAudio(im)initWithSoundStageSize:',
        'c:objc(cs)CAFixedSpatialAudio(py)soundStageSize',
        'c:objc(cs)CAFrontAnchoringStrategy(cm)new',
        'c:objc(cs)CAHeadTrackedSpatialAudio(im)initWithSoundStageSize:anchoringStrategy:',
        'c:objc(cs)CAHeadTrackedSpatialAudio(py)anchoringStrategy',
        'c:objc(cs)CAHeadTrackedSpatialAudio(py)soundStageSize',
        'c:objc(cs)CASceneAnchoringStrategy(im)initWithSceneIdentifier:',
        'c:objc(cs)CASceneAnchoringStrategy(py)sceneIdentifier',
    ],
    'MPSGraph matrix shape operation and executable identity': [
        'c:objc(cs)MPSGraph(im)additionWithPrimaryTensor:secondaryTensor:name:',
        'c:objc(cs)MPSGraph(im)compileWithDevice:feeds:targetTensors:targetOperations:compilationDescriptor:',
        'c:objc(cs)MPSGraph(im)constantWithScalar:dataType:',
        'c:objc(cs)MPSGraph(im)init',
        'c:objc(cs)MPSGraph(im)multiplicationWithPrimaryTensor:secondaryTensor:name:',
        'c:objc(cs)MPSGraph(im)placeholderWithShape:dataType:name:',
        'c:objc(cs)MPSGraph(py)placeholderTensors',
        'c:objc(cs)MPSGraphExecutable(py)feedTensors',
        'c:objc(cs)MPSGraphExecutable(py)targetTensors',
        'c:objc(cs)MPSGraphOperation(py)graph',
        'c:objc(cs)MPSGraphOperation(py)inputTensors',
        'c:objc(cs)MPSGraphOperation(py)name',
        'c:objc(cs)MPSGraphOperation(py)outputTensors',
        'c:objc(cs)MPSGraphShapedType(im)initWithShape:dataType:',
        'c:objc(cs)MPSGraphTensor(py)dataType',
        'c:objc(cs)MPSGraphTensor(py)operation',
        'c:objc(cs)MPSGraphTensor(py)shape',
    ],
    'SwiftUI 84 accessibility attachment overloads and release': [
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE017accessibilityTextD4TypeyACyxAEGAA0eidJ0VF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE019accessibilityCustomD0__10importanceACyxAEG10Foundation23LocalizedStringResourceV_AA4TextVSo08AXCustomD10ImportanceVtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE019accessibilityCustomD0__10importanceACyxAEG10Foundation23LocalizedStringResourceV_AKSo08AXCustomD10ImportanceVtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE019accessibilityCustomD0__10importanceACyxAEGAA0eiD3KeyV_10Foundation23LocalizedStringResourceVSo08AXCustomD10ImportanceVtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE019accessibilityCustomD0__10importanceACyxAEGAA0eiD3KeyV_AA015LocalizedStringK0VSo08AXCustomD10ImportanceVtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE019accessibilityCustomD0__10importanceACyxAEGAA0eiD3KeyV_AA4TextVSgSo08AXCustomD10ImportanceVtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE019accessibilityCustomD0__10importanceACyxAEGAA0eiD3KeyV_qd__So08AXCustomD10ImportanceVtSyRd__lF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE019accessibilityCustomD0__10importanceACyxAEGAA18LocalizedStringKeyV_AA4TextVSo08AXCustomD10ImportanceVtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE019accessibilityCustomD0__10importanceACyxAEGAA18LocalizedStringKeyV_AJSo08AXCustomD10ImportanceVtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE019accessibilityCustomD0__10importanceACyxAEGAA18LocalizedStringKeyV_qd__So08AXCustomD10ImportanceVtSyRd__lF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE019accessibilityCustomD0__10importanceACyxAEGAA4TextV_AJSo08AXCustomD10ImportanceVtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE17accessibilityHint_9isEnabledACyxAEG10Foundation23LocalizedStringResourceV_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE17accessibilityHint_9isEnabledACyxAEGAA18LocalizedStringKeyV_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE17accessibilityHint_9isEnabledACyxAEGAA4TextV_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE17accessibilityHint_9isEnabledACyxAEGqd___SbtSyRd__lF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE17accessibilityHintyACyxAEG10Foundation23LocalizedStringResourceVF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE17accessibilityHintyACyxAEGAA18LocalizedStringKeyVF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE17accessibilityHintyACyxAEGAA4TextVF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE17accessibilityHintyACyxAEGqd__SyRd__lF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE18accessibilityLabel_9isEnabledACyxAEG10Foundation23LocalizedStringResourceV_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE18accessibilityLabel_9isEnabledACyxAEGAA18LocalizedStringKeyV_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE18accessibilityLabel_9isEnabledACyxAEGAA4TextV_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE18accessibilityLabel_9isEnabledACyxAEGqd___SbtSyRd__lF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE18accessibilityLabelyACyxAEG10Foundation23LocalizedStringResourceVF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE18accessibilityLabelyACyxAEGAA18LocalizedStringKeyVF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE18accessibilityLabelyACyxAEGAA4TextVF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE18accessibilityLabelyACyxAEGqd__SyRd__lF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE18accessibilityValue_9isEnabledACyxAEG10Foundation23LocalizedStringResourceV_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE18accessibilityValue_9isEnabledACyxAEGAA18LocalizedStringKeyV_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE18accessibilityValue_9isEnabledACyxAEGAA4TextV_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE18accessibilityValue_9isEnabledACyxAEGqd___SbtSyRd__lF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE18accessibilityValueyACyxAEG10Foundation23LocalizedStringResourceVF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE18accessibilityValueyACyxAEGAA18LocalizedStringKeyVF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE18accessibilityValueyACyxAEGAA4TextVF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE18accessibilityValueyACyxAEGqd__SyRd__lF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE19accessibilityAction5named_ACyxAEG10Foundation23LocalizedStringResourceV_yyctF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE19accessibilityAction5named_ACyxAEGAA18LocalizedStringKeyV_yyctF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE19accessibilityAction5named_ACyxAEGAA4TextV_yyctF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE19accessibilityAction5named_ACyxAEGqd___yyctSyRd__lF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE19accessibilityActionyACyxAEGAA0eI4KindV_yyctF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE19accessibilityHidden_9isEnabledACyxAEGSb_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE19accessibilityHiddenyACyxAEGSbF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE20accessibilityHeadingyACyxAEGAA0eI5LevelOF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE22accessibilityAddTraitsyACyxAEGAA0eJ0VF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE22accessibilityDragPoint_11description9isEnabledACyxAEGAA04UnitJ0V_10Foundation23LocalizedStringResourceVSbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE22accessibilityDragPoint_11description9isEnabledACyxAEGAA04UnitJ0V_AA18LocalizedStringKeyVSbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE22accessibilityDragPoint_11description9isEnabledACyxAEGAA04UnitJ0V_AA4TextVSbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE22accessibilityDragPoint_11description9isEnabledACyxAEGAA04UnitJ0V_qd__SbtSyRd__lF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE22accessibilityDragPoint_11descriptionACyxAEGAA04UnitJ0V_10Foundation23LocalizedStringResourceVtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE22accessibilityDragPoint_11descriptionACyxAEGAA04UnitJ0V_AA18LocalizedStringKeyVtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE22accessibilityDragPoint_11descriptionACyxAEGAA04UnitJ0V_AA4TextVtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE22accessibilityDragPoint_11descriptionACyxAEGAA04UnitJ0V_qd__tSyRd__lF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE22accessibilityDropPoint_11description9isEnabledACyxAEGAA04UnitJ0V_10Foundation23LocalizedStringResourceVSbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE22accessibilityDropPoint_11description9isEnabledACyxAEGAA04UnitJ0V_AA18LocalizedStringKeyVSbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE22accessibilityDropPoint_11description9isEnabledACyxAEGAA04UnitJ0V_AA4TextVSbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE22accessibilityDropPoint_11description9isEnabledACyxAEGAA04UnitJ0V_qd__SbtSyRd__lF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE22accessibilityDropPoint_11descriptionACyxAEGAA04UnitJ0V_10Foundation23LocalizedStringResourceVtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE22accessibilityDropPoint_11descriptionACyxAEGAA04UnitJ0V_AA18LocalizedStringKeyVtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE22accessibilityDropPoint_11descriptionACyxAEGAA04UnitJ0V_AA4TextVtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE22accessibilityDropPoint_11descriptionACyxAEGAA04UnitJ0V_qd__tSyRd__lF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE23accessibilityIdentifier_9isEnabledACyxAEGSS_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE23accessibilityIdentifieryACyxAEGSSF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE23accessibilityZoomActionyACyxAEGyAA0ei7GestureJ0VcF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE24accessibilityDirectTouch_7optionsACyxAEGSb_AA0eiJ7OptionsVtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE24accessibilityInputLabels_9isEnabledACyxAEGSayAA18LocalizedStringKeyVG_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE24accessibilityInputLabels_9isEnabledACyxAEGSayAA4TextVG_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE24accessibilityInputLabels_9isEnabledACyxAEGSayqd__G_SbtSyRd__lF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE24accessibilityInputLabelsyACyxAEGSayAA18LocalizedStringKeyVGF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE24accessibilityInputLabelsyACyxAEGSayAA4TextVGF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE24accessibilityInputLabelsyACyxAEGSayqd__GSyRd__lF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE25accessibilityRemoveTraitsyACyxAEGAA0eJ0VF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE25accessibilityScrollActionyACyxAEGyAA4EdgeOcF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE25accessibilityScrollStatus_9isEnabledACyxAEG10Foundation23LocalizedStringResourceV_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE25accessibilityScrollStatus_9isEnabledACyxAEGAA18LocalizedStringKeyV_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE25accessibilityScrollStatus_9isEnabledACyxAEGAA4TextV_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE25accessibilityScrollStatus_9isEnabledACyxAEGqd___SbtSyRd__lF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE25accessibilitySortPriorityyACyxAEGSdF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE28accessibilityActivationPoint_9isEnabledACyxAEGAA04UnitJ0V_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE28accessibilityActivationPoint_9isEnabledACyxAEGSo7CGPointV_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE28accessibilityActivationPointyACyxAEGAA04UnitJ0VF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE28accessibilityActivationPointyACyxAEGSo7CGPointVF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE29accessibilityAdjustableActionyACyxAEGyAA0E19AdjustmentDirectionOcF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE38accessibilityRespondsToUserInteraction_9isEnabledACyxAEGSb_SbtF',
        's:7SwiftUI15ModifiedContentVA2A31AccessibilityAttachmentModifierVRs_rlE38accessibilityRespondsToUserInteractionyACyxAEGSbF',
    ],
    'Matter write timeout and data version': [
        'c:objc(cs)MTRWriteParams(py)dataVersion',
        'c:objc(cs)MTRWriteParams(py)timedWriteTimeout',
    ],
    'Matter read filters and subscription intervals': [
        'c:objc(cs)MTRReadParams(py)assumeUnknownAttributesReportable',
        'c:objc(cs)MTRReadParams(py)filterByFabric',
        'c:objc(cs)MTRReadParams(py)minEventNumber',
        'c:objc(cs)MTRSubscribeParams(im)initWithMinInterval:maxInterval:',
        'c:objc(cs)MTRSubscribeParams(py)maxInterval',
        'c:objc(cs)MTRSubscribeParams(py)minInterval',
        'c:objc(cs)MTRSubscribeParams(py)replaceExistingSubscriptions',
        'c:objc(cs)MTRSubscribeParams(py)reportEventsUrgently',
        'c:objc(cs)MTRSubscribeParams(py)resubscribeAutomatically',
    ],
    'SwiftUI 120 mounted sortable table columns with typed cells and release': [
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxAF4DateVGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxAF4DateVSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxAF4UUIDVGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxAF4UUIDVSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxSbGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxSbSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxSdGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxSdSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxSfGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxSfSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxSiGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxSiSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxSuGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxSuSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxs4Int8VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxs4Int8VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxs5Int16VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxs5Int16VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxs5Int32VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxs5Int32VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxs5Int64VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxs5Int64VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxs5UInt8VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxs5UInt8VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxs6UInt16VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxs6UInt16VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxs6UInt32VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxs6UInt32VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxs6UInt64VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAA18LocalizedStringKeyV_s0N4PathCyxs6UInt64VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxAF4DateVGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxAF4DateVSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxAF4UUIDVGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxAF4UUIDVSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxSbGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxSbSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxSdGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxSdSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxSfGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxSfSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxSiGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxSiSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxSuGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxSuSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxs4Int8VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxs4Int8VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxs5Int16VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxs5Int16VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxs5Int32VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxs5Int32VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxs5Int64VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxs5Int64VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxs5UInt8VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxs5UInt8VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxs6UInt16VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxs6UInt16VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxs6UInt32VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxs6UInt32VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxs6UInt64VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAF23LocalizedStringResourceV_s7KeyPathCyxs6UInt64VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxAF4DateVGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxAF4DateVSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxAF4UUIDVGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxAF4UUIDVSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxSbGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxSbSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxSdGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxSdSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxSfGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxSfSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxSiGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxSiSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxSuGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxSuSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxs4Int8VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxs4Int8VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxs5Int16VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxs5Int16VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxs5Int32VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxs5Int32VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxs5Int64VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxs5Int64VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxs5UInt8VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxs5UInt8VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxs6UInt16VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxs6UInt16VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxs6UInt32VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxs6UInt32VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxs6UInt64VGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGAK_s7KeyPathCyxs6UInt64VSgGq0_xctcfc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxAF4DateVGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxAF4DateVSgGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxAF4UUIDVGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxAF4UUIDVSgGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxSbGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxSbSgGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxSdGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxSdSgGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxSfGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxSfSgGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxSiGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxSiSgGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxSuGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxSuSgGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxs4Int8VGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxs4Int8VSgGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxs5Int16VGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxs5Int16VSgGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxs5Int32VGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxs5Int32VSgGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxs5Int64VGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxs5Int64VSgGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxs5UInt8VGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxs5UInt8VSgGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxs6UInt16VGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxs6UInt16VSgGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxs6UInt32VGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxs6UInt32VSgGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxs6UInt64VGq0_xctcSyRd__lufc',
        's:7SwiftUI11TableColumnVAASo8NSObjectCRbz10Foundation14SortDescriptorVyxGRs_AA4TextVRs1_rlE_5value7contentACyxAIq0_AKGqd___s7KeyPathCyxs6UInt64VSgGq0_xctcSyRd__lufc',
    ],
    'SwiftUI 41 mounted list and for each callbacks and release': [
        's:7SwiftUI4ListV9selection7contentACyxq_GAA7BindingVyShyxGGSg_q_yXEtcfc',
        's:7SwiftUI4ListV9selection7contentACyxq_GAA7BindingVyxSgGSg_q_yXEtcfc',
        's:7SwiftUI4ListVAAs5NeverORszrlE_10rowContentACyAeA7ForEachVySnySiGSiqd__GGAI_qd__SictcAJRs_AA4ViewRd__lufc',
        's:7SwiftUI4ListVAAs5NeverORszrlE_10rowContentACyAeA7ForEachVyqd__7Element_2IDQYd__qd_0_GGqd___qd_0_AIQyd__ctcALRs_SkRd__AA4ViewRd_0_s12IdentifiableANRQr0_lufc',
        's:7SwiftUI4ListVAAs5NeverORszrlE_10rowContentACyAeA7ForEachVys15LazyMapSequenceVy7IndicesSlQyd__5IndexSlQyd___7ElementST_2IDQYd__tGAQqd_0_GGAA7BindingVyqd__G_qd_0_AVyAOSTQyd__GctcASRs_SMRd__SkRd__AA4ViewRd_0_s12IdentifiableAXRQSHANRQr0_lufc',
        's:7SwiftUI4ListVAAs5NeverORszrlE_11editActions10rowContentACyAeA7ForEachVyAA27IndexedIdentifierCollectionVyqd__7ElementST_2IDQYd__GAnA08EditablemH0Vyqd_0_qd__GGGAA7BindingVyqd__G_AA04EditF0Vyqd__Gqd_0_AVyALSTQyd__GctcASRs_SMRd__SkRd__AA4ViewRd_0_s12IdentifiableA_RQSH5IndexSlRpd__r0_lufc',
        's:7SwiftUI4ListVAAs5NeverORszrlE_2id10rowContentACyAeA7ForEachVyqd__qd_0_qd_1_GGqd___s7KeyPathCy7ElementQyd__qd_0_Gqd_1_AOctcAJRs_SkRd__SHRd_0_AA4ViewRd_1_r1_lufc',
        's:7SwiftUI4ListVAAs5NeverORszrlE_2id10rowContentACyAeA7ForEachVys15LazyMapSequenceVy7IndicesSlQyd__5IndexSlQyd___qd_0_tGqd_0_qd_1_GGAA7BindingVyqd__G_s7KeyPathCy7ElementSTQyd__qd_0_Gqd_1_ATyAYGctcAQRs_SMRd__SkRd__SHRd_0_AA4ViewRd_1_SHAORQr1_lufc',
        's:7SwiftUI4ListVAAs5NeverORszrlE_2id11editActions10rowContentACyAeA7ForEachVyAA27IndexedIdentifierCollectionVyqd__qd_0_Gqd_0_AA08EditablenI0Vyqd_1_qd__GGGAA7BindingVyqd__G_s7KeyPathCy7ElementSTQyd__qd_0_GAA04EditG0Vyqd__Gqd_1_ATyAYGctcAQRs_SMRd__SkRd__SHRd_0_AA4ViewRd_1_SH5IndexSlRpd__r1_lufc',
        's:7SwiftUI4ListVAAs5NeverORszrlE_2id8children10rowContentACyAeA12OutlineGroupVyAA7BindingVyqd__Gqd_0_qd_1_qd_1_AA010DisclosureJ0Vyqd_1_AA0I16SubgroupChildrenVGGGAM_s7KeyPathCy7ElementSTQyd__qd_0_Gs08WritableoP0CyAXqd__SgGqd_1_ALyAXGctcASRs_SMRd__SkRd__SHRd_0_AA4ViewRd_1_r1_lufc',
        's:7SwiftUI4ListVAAs5NeverORszrlE_2id8children10rowContentACyAeA12OutlineGroupVyqd__qd_0_qd_1_qd_1_AA010DisclosureJ0Vyqd_1_AA0I16SubgroupChildrenVGGGqd___s7KeyPathCy7ElementQyd__qd_0_GASyAUqd__SgGqd_1_AUctcAPRs_SkRd__SHRd_0_AA4ViewRd_1_r1_lufc',
        's:7SwiftUI4ListVAAs5NeverORszrlE_8children10rowContentACyAeA12OutlineGroupVyAA7BindingVyqd__G7ElementST_2IDQYd__qd_0_qd_0_AA010DisclosureI0Vyqd_0_AA0H16SubgroupChildrenVGGGAL_s15WritableKeyPathCyAMSTQyd__qd__SgGqd_0_AKyAYGctcAURs_SMRd__SkRd__AA4ViewRd_0_s12IdentifiableAYRQr0_lufc',
        's:7SwiftUI4ListVAAs5NeverORszrlE_8children10rowContentACyAeA12OutlineGroupVyqd__7Element_2IDQYd__qd_0_qd_0_AA010DisclosureI0Vyqd_0_AA0H16SubgroupChildrenVGGGqd___s7KeyPathCyAJQyd__qd__SgGqd_0_AVctcARRs_SkRd__AA4ViewRd_0_s12IdentifiableAVRQr0_lufc',
        's:7SwiftUI4ListV_11editActions9selection10rowContentACyxAA7ForEachVyAA27IndexedIdentifierCollectionVyqd__7ElementST_2IDQYd__GAmA08EditablemH0Vyqd_0_qd__GGGAA7BindingVyqd__G_AA04EditE0Vyqd__GAUyShyxGGSgqd_0_AUyAKSTQyd__GctcARRs_SMRd__SkRd__AA4ViewRd_0_s12IdentifiableA1_RQSH5IndexSlRpd__r0_lufc',
        's:7SwiftUI4ListV_11editActions9selection10rowContentACyxAA7ForEachVyAA27IndexedIdentifierCollectionVyqd__7ElementST_2IDQYd__GAmA08EditablemH0Vyqd_0_qd__GGGAA7BindingVyqd__G_AA04EditE0Vyqd__GAUyxSgGSgqd_0_AUyAKSTQyd__GctcARRs_SMRd__SkRd__AA4ViewRd_0_s12IdentifiableA1_RQSH5IndexSlRpd__r0_lufc',
        's:7SwiftUI4ListV_2id11editActions9selection10rowContentACyxAA7ForEachVyAA27IndexedIdentifierCollectionVyqd__qd_0_Gqd_0_AA08EditablenI0Vyqd_1_qd__GGGAA7BindingVyqd__G_s7KeyPathCy7ElementSTQyd__qd_0_GAA04EditF0Vyqd__GASyShyxGGSgqd_1_ASyAXGctcAPRs_SMRd__SkRd__SHRd_0_AA4ViewRd_1_SH5IndexSlRpd__r1_lufc',
        's:7SwiftUI4ListV_2id11editActions9selection10rowContentACyxAA7ForEachVyAA27IndexedIdentifierCollectionVyqd__qd_0_Gqd_0_AA08EditablenI0Vyqd_1_qd__GGGAA7BindingVyqd__G_s7KeyPathCy7ElementSTQyd__qd_0_GAA04EditF0Vyqd__GASyxSgGSgqd_1_ASyAXGctcAPRs_SMRd__SkRd__SHRd_0_AA4ViewRd_1_SH5IndexSlRpd__r1_lufc',
        's:7SwiftUI4ListV_2id8children9selection10rowContentACyxAA12OutlineGroupVyAA7BindingVyqd__Gqd_0_qd_1_qd_1_AA010DisclosureJ0Vyqd_1_AA0I16SubgroupChildrenVGGGAL_s7KeyPathCy7ElementSTQyd__qd_0_Gs08WritableoP0CyAWqd__SgGAKyShyxGGSgqd_1_AKyAWGctcARRs_SMRd__SkRd__SHRd_0_AA4ViewRd_1_r1_lufc',
        's:7SwiftUI4ListV_2id8children9selection10rowContentACyxAA12OutlineGroupVyAA7BindingVyqd__Gqd_0_qd_1_qd_1_AA010DisclosureJ0Vyqd_1_AA0I16SubgroupChildrenVGGGAL_s7KeyPathCy7ElementSTQyd__qd_0_Gs08WritableoP0CyAWqd__SgGAKyxSgGSgqd_1_AKyAWGctcARRs_SMRd__SkRd__SHRd_0_AA4ViewRd_1_r1_lufc',
        's:7SwiftUI4ListV_2id8children9selection10rowContentACyxAA12OutlineGroupVyqd__qd_0_qd_1_qd_1_AA010DisclosureJ0Vyqd_1_AA0I16SubgroupChildrenVGGGqd___s7KeyPathCy7ElementQyd__qd_0_GARyATqd__SgGAA7BindingVyShyxGGSgqd_1_ATctcAORs_SkRd__SHRd_0_AA4ViewRd_1_r1_lufc',
        's:7SwiftUI4ListV_2id8children9selection10rowContentACyxAA12OutlineGroupVyqd__qd_0_qd_1_qd_1_AA010DisclosureJ0Vyqd_1_AA0I16SubgroupChildrenVGGGqd___s7KeyPathCy7ElementQyd__qd_0_GARyATqd__SgGAA7BindingVyxSgGSgqd_1_ATctcAORs_SkRd__SHRd_0_AA4ViewRd_1_r1_lufc',
        's:7SwiftUI4ListV_2id9selection10rowContentACyxAA7ForEachVyqd__qd_0_qd_1_GGqd___s7KeyPathCy7ElementQyd__qd_0_GAA7BindingVyShyxGGSgqd_1_ANctcAIRs_SkRd__SHRd_0_AA4ViewRd_1_r1_lufc',
        's:7SwiftUI4ListV_2id9selection10rowContentACyxAA7ForEachVyqd__qd_0_qd_1_GGqd___s7KeyPathCy7ElementQyd__qd_0_GAA7BindingVyxSgGSgqd_1_ANctcAIRs_SkRd__SHRd_0_AA4ViewRd_1_r1_lufc',
        's:7SwiftUI4ListV_2id9selection10rowContentACyxAA7ForEachVys15LazyMapSequenceVy7IndicesSlQyd__5IndexSlQyd___qd_0_tGqd_0_qd_1_GGAA7BindingVyqd__G_s7KeyPathCy7ElementSTQyd__qd_0_GASyShyxGGSgqd_1_ASyAXGctcAPRs_SMRd__SkRd__SHRd_0_AA4ViewRd_1_SHANRQr1_lufc',
        's:7SwiftUI4ListV_2id9selection10rowContentACyxAA7ForEachVys15LazyMapSequenceVy7IndicesSlQyd__5IndexSlQyd___qd_0_tGqd_0_qd_1_GGAA7BindingVyqd__G_s7KeyPathCy7ElementSTQyd__qd_0_GASyxSgGSgqd_1_ASyAXGctcAPRs_SMRd__SkRd__SHRd_0_AA4ViewRd_1_SHANRQr1_lufc',
        's:7SwiftUI4ListV_8children9selection10rowContentACyxAA12OutlineGroupVyAA7BindingVyqd__G7ElementST_2IDQYd__qd_0_qd_0_AA010DisclosureI0Vyqd_0_AA0H16SubgroupChildrenVGGGAK_s15WritableKeyPathCyALSTQyd__qd__SgGAJyShyxGGSgqd_0_AJyAXGctcATRs_SMRd__SkRd__AA4ViewRd_0_s12IdentifiableAXRQr0_lufc',
        's:7SwiftUI4ListV_8children9selection10rowContentACyxAA12OutlineGroupVyAA7BindingVyqd__G7ElementST_2IDQYd__qd_0_qd_0_AA010DisclosureI0Vyqd_0_AA0H16SubgroupChildrenVGGGAK_s15WritableKeyPathCyALSTQyd__qd__SgGAJyxSgGSgqd_0_AJyAXGctcATRs_SMRd__SkRd__AA4ViewRd_0_s12IdentifiableAXRQr0_lufc',
        's:7SwiftUI4ListV_8children9selection10rowContentACyxAA12OutlineGroupVyqd__7Element_2IDQYd__qd_0_qd_0_AA010DisclosureI0Vyqd_0_AA0H16SubgroupChildrenVGGGqd___s7KeyPathCyAIQyd__qd__SgGAA7BindingVyShyxGGSgqd_0_AUctcAQRs_SkRd__AA4ViewRd_0_s12IdentifiableAURQr0_lufc',
        's:7SwiftUI4ListV_8children9selection10rowContentACyxAA12OutlineGroupVyqd__7Element_2IDQYd__qd_0_qd_0_AA010DisclosureI0Vyqd_0_AA0H16SubgroupChildrenVGGGqd___s7KeyPathCyAIQyd__qd__SgGAA7BindingVyxSgGSgqd_0_AUctcAQRs_SkRd__AA4ViewRd_0_s12IdentifiableAURQr0_lufc',
        's:7SwiftUI4ListV_9selection10rowContentACyxAA7ForEachVySnySiGSiAA6HStackVyqd__GGGAH_AA7BindingVyShyxGGSgqd__SictcALRs_AA4ViewRd__lufc',
        's:7SwiftUI4ListV_9selection10rowContentACyxAA7ForEachVySnySiGSiqd__GGAH_AA7BindingVyxSgGSgqd__SictcAIRs_AA4ViewRd__lufc',
        's:7SwiftUI4ListV_9selection10rowContentACyxAA7ForEachVyqd__7Element_2IDQYd__qd_0_GGqd___AA7BindingVyShyxGGSgqd_0_AHQyd__ctcAKRs_SkRd__AA4ViewRd_0_s12IdentifiableARRQr0_lufc',
        's:7SwiftUI4ListV_9selection10rowContentACyxAA7ForEachVyqd__7Element_2IDQYd__qd_0_GGqd___AA7BindingVyxSgGSgqd_0_AHQyd__ctcAKRs_SkRd__AA4ViewRd_0_s12IdentifiableARRQr0_lufc',
        's:7SwiftUI4ListV_9selection10rowContentACyxAA7ForEachVys15LazyMapSequenceVy7IndicesSlQyd__5IndexSlQyd___7ElementST_2IDQYd__tGAPqd_0_GGAA7BindingVyqd__G_AUyShyxGGSgqd_0_AUyANSTQyd__GctcARRs_SMRd__SkRd__AA4ViewRd_0_s12IdentifiableAZRQSHAMRQr0_lufc',
        's:7SwiftUI4ListV_9selection10rowContentACyxAA7ForEachVys15LazyMapSequenceVy7IndicesSlQyd__5IndexSlQyd___7ElementST_2IDQYd__tGAPqd_0_GGAA7BindingVyqd__G_AUyxSgGSgqd_0_AUyANSTQyd__GctcARRs_SMRd__SkRd__AA4ViewRd_0_s12IdentifiableAZRQSHAMRQr0_lufc',
        's:7SwiftUI7ForEachVAA7Element_2IDQZRs_s12IdentifiableADRpzrlE_7contentACyxq_q0_Gx_q0_AHctcfc',
        's:7SwiftUI7ForEachVAAE_11editActions7contentACyAA27IndexedIdentifierCollectionVyqd__q_Gq_AA08EditableJ7ContentVyqd_0_qd__GGAA7BindingVyqd__G_AA04EditF0Vyqd__Gqd_0_ANy7ElementSTQyd__GctcAHRszASST_2IDQYd__Rs_AKRs0_SMRd__SkRd__AA4ViewRd_0_s12IdentifiableATRQSH5IndexSlRpd__r0_lufc',
        's:7SwiftUI7ForEachVAAE_2id11editActions7contentACyAA27IndexedIdentifierCollectionVyqd__q_Gq_AA08EditableK7ContentVyqd_0_qd__GGAA7BindingVyqd__G_s7KeyPathCy7ElementSTQyd__q_GAA04EditG0Vyqd__Gqd_0_AOyATGctcAIRszALRs0_SMRd__SkRd__AA4ViewRd_0_SH5IndexSlRpd__r0_lufc',
        's:7SwiftUI7ForEachVAASnySiGRszSiRs_rlE_7contentACyADSiq0_GAD_q0_Sictcfc',
        's:7SwiftUI7ForEachV_2id7contentACys15LazyMapSequenceVy7IndicesSlQyd__5IndexSlQyd___q_tGq_q0_GAA7BindingVyqd__G_s7KeyPathCy7ElementSTQyd__q_Gq0_AOyATGctcALRszSMRd__SkRd__SHAKRQlufc',
        's:7SwiftUI7ForEachV_7contentACys15LazyMapSequenceVy7IndicesSlQyd__5IndexSlQyd___q_tGq_q0_GAA7BindingVyqd__G_q0_ANy7ElementSTQyd__GctcAKRszAPST_2IDQYd__Rs_SMRd__SkRd__s12IdentifiableAQRQSHAJRQlufc',
    ],
    'RealityKit animation definition snapshots and repeats': [
        's:17RealityFoundation19AnimationDefinitionP10bindTargetAA04BindF0Ovp',
        's:17RealityFoundation19AnimationDefinitionP10blendLayers5Int32Vvp',
        's:17RealityFoundation19AnimationDefinitionP10repeatModeAA0c6RepeatF0Ovp',
        's:17RealityFoundation19AnimationDefinitionP12trimDurationSdSgvp',
        's:17RealityFoundation19AnimationDefinitionP4nameSSvp',
        's:17RealityFoundation19AnimationDefinitionP5delaySdvp',
        's:17RealityFoundation19AnimationDefinitionP5speedSfvp',
        's:17RealityFoundation19AnimationDefinitionP6offsetSdvp',
        's:17RealityFoundation19AnimationDefinitionP7trimEndSdSgvp',
        's:17RealityFoundation19AnimationDefinitionP8durationSdvp',
        's:17RealityFoundation19AnimationDefinitionP8fillModeAA0c4FillF0Vvp',
        's:17RealityFoundation19AnimationDefinitionP9trimStartSdSgvp',
        's:17RealityFoundation19AnimationDefinitionPAAE16repeatingForeverxyF',
        's:17RealityFoundation19AnimationDefinitionPAAE7trimmed5start3end8durationxSdSg_A2HtF',
        's:17RealityFoundation19AnimationDefinitionPAAE8repeated5countxSd_tF',
        's:17RealityFoundation19AnimationDefinitionPAAE8repeated5countxSi_tF',
    ],
    'RealityKit blend tree arrays and generated resource': [
        's:17RealityFoundation09BlendTreeC4NodeV7sources4name6weight10isAdditiveACSayAA0cdE0_pG_SSAA0C6WeightOSbtcfc',
        's:17RealityFoundation09BlendTreeC4NodeV7sourcesSayAA0cdE0_pGvp',
        's:17RealityFoundation13BlendTreeNodeP4nameSSvp',
        's:17RealityFoundation13BlendTreeNodeP6weightAA0C6WeightOvp',
        's:17RealityFoundation17AnimationResourceC10definitionAA0C10Definition_pvp',
        's:17RealityFoundation17AnimationResourceC8generate4withAcA0C10Definition_p_tKFZ',
        's:17RealityFoundation18BlendTreeAnimationV10bindTargetAA04BindG0Ovp',
        's:17RealityFoundation18BlendTreeAnimationV10blendLayers5Int32Vvp',
        's:17RealityFoundation18BlendTreeAnimationV10isAdditiveSbvp',
        's:17RealityFoundation18BlendTreeAnimationV10repeatModeAA0e6RepeatG0Ovp',
        's:17RealityFoundation18BlendTreeAnimationV12trimDurationSdSgvp',
        's:17RealityFoundation18BlendTreeAnimationV4nameSSvp',
        's:17RealityFoundation18BlendTreeAnimationV4rootAA0cD4Node_pvp',
        's:17RealityFoundation18BlendTreeAnimationV5delaySdvp',
        's:17RealityFoundation18BlendTreeAnimationV5speedSfvp',
        's:17RealityFoundation18BlendTreeAnimationV6offsetSdvp',
        's:17RealityFoundation18BlendTreeAnimationV7trimEndSdSgvp',
        's:17RealityFoundation18BlendTreeAnimationV8durationSdvp',
        's:17RealityFoundation18BlendTreeAnimationV8fillModeAA0e4FillG0Vvp',
        's:17RealityFoundation18BlendTreeAnimationV9trimStartSdSgvp',
        's:17RealityFoundation18BlendTreeAnimationV_4name10isAdditive10bindTarget10blendLayer10repeatMode04fillN09trimStart0P3End0P8Duration6offset5delay5speedACyxGAA0cD4Node_p_SSSbAA04BindJ0OSgs5Int32VAA0e6RepeatN0OAA0e4FillN0VSdSgA_A_S2dSftcfc',
        's:17RealityFoundation19BlendTreeSourceNodeV6source4name6weightAcA19AnimationDefinition_p_SSAA0C6WeightOtcfc',
        's:17RealityFoundation19BlendTreeSourceNodeV6sourceAA19AnimationDefinition_pSgvp',
    ],
    'SwiftUI date picker range overloads and release': [
        's:7SwiftUI10DatePickerV9selection19displayedComponents5labelACyxGAA7BindingVy10Foundation0C0VG_AA0cdG0VxyXEtcfc',
        's:7SwiftUI10DatePickerV9selection2in19displayedComponents5labelACyxGAA7BindingVy10Foundation0C0VG_SNyAMGAA0cdH0VxyXEtcfc',
        's:7SwiftUI10DatePickerV9selection2in19displayedComponents5labelACyxGAA7BindingVy10Foundation0C0VG_s16PartialRangeFromVyAMGAA0cdH0VxyXEtcfc',
        's:7SwiftUI10DatePickerV9selection2in19displayedComponents5labelACyxGAA7BindingVy10Foundation0C0VG_s19PartialRangeThroughVyAMGAA0cdH0VxyXEtcfc',
        's:7SwiftUI10DatePickerVA2A4TextVRszrlE_9selection19displayedComponentsACyAEG10Foundation23LocalizedStringResourceV_AA7BindingVyAI0C0VGAA0cdH0Vtcfc',
        's:7SwiftUI10DatePickerVA2A4TextVRszrlE_9selection19displayedComponentsACyAEGAA18LocalizedStringKeyV_AA7BindingVy10Foundation0C0VGAA0cdH0Vtcfc',
        's:7SwiftUI10DatePickerVA2A4TextVRszrlE_9selection19displayedComponentsACyAEGqd___AA7BindingVy10Foundation0C0VGAA0cdH0VtcSyRd__lufc',
        's:7SwiftUI10DatePickerVA2A4TextVRszrlE_9selection2in19displayedComponentsACyAEG10Foundation23LocalizedStringResourceV_AA7BindingVyAJ0C0VGSNyAPGAA0cdI0Vtcfc',
        's:7SwiftUI10DatePickerVA2A4TextVRszrlE_9selection2in19displayedComponentsACyAEG10Foundation23LocalizedStringResourceV_AA7BindingVyAJ0C0VGs16PartialRangeFromVyAPGAA0cdI0Vtcfc',
        's:7SwiftUI10DatePickerVA2A4TextVRszrlE_9selection2in19displayedComponentsACyAEG10Foundation23LocalizedStringResourceV_AA7BindingVyAJ0C0VGs19PartialRangeThroughVyAPGAA0cdI0Vtcfc',
        's:7SwiftUI10DatePickerVA2A4TextVRszrlE_9selection2in19displayedComponentsACyAEGAA18LocalizedStringKeyV_AA7BindingVy10Foundation0C0VGSNyAPGAA0cdI0Vtcfc',
        's:7SwiftUI10DatePickerVA2A4TextVRszrlE_9selection2in19displayedComponentsACyAEGAA18LocalizedStringKeyV_AA7BindingVy10Foundation0C0VGs16PartialRangeFromVyAPGAA0cdI0Vtcfc',
        's:7SwiftUI10DatePickerVA2A4TextVRszrlE_9selection2in19displayedComponentsACyAEGAA18LocalizedStringKeyV_AA7BindingVy10Foundation0C0VGs19PartialRangeThroughVyAPGAA0cdI0Vtcfc',
        's:7SwiftUI10DatePickerVA2A4TextVRszrlE_9selection2in19displayedComponentsACyAEGqd___AA7BindingVy10Foundation0C0VGSNyANGAA0cdI0VtcSyRd__lufc',
        's:7SwiftUI10DatePickerVA2A4TextVRszrlE_9selection2in19displayedComponentsACyAEGqd___AA7BindingVy10Foundation0C0VGs16PartialRangeFromVyANGAA0cdI0VtcSyRd__lufc',
        's:7SwiftUI10DatePickerVA2A4TextVRszrlE_9selection2in19displayedComponentsACyAEGqd___AA7BindingVy10Foundation0C0VGs19PartialRangeThroughVyANGAA0cdI0VtcSyRd__lufc',
    ],
    'SwiftUI date text and timeline iteration': [
        's:7SwiftUI16TimelineSchedulePA2A08PeriodiccD0VRszrlE8periodic4from2byAE10Foundation4DateV_SdtFZ',
        's:7SwiftUI24PeriodicTimelineScheduleV4from2byAC10Foundation4DateV_Sdtcfc',
        's:7SwiftUI24PeriodicTimelineScheduleV7EntriesV4next10Foundation4DateVSgyF',
        's:7SwiftUI24PeriodicTimelineScheduleV7entries4from4modeAC7EntriesV10Foundation4DateV_AA0dE4ModeOtF',
        's:7SwiftUI27EveryMinuteTimelineScheduleV7EntriesV4next10Foundation4DateVSgyF',
        's:7SwiftUI27EveryMinuteTimelineScheduleV7entries4from4modeAC7EntriesV10Foundation4DateV_AA0eF4ModeOtF',
        's:7SwiftUI4TextV_5styleAC10Foundation4DateV_AC0F5StyleVtcfc',
    ],
    'AAC format, audio records and controller inline arrays': [
        'c:@S@AVAudio3DPoint',
        'c:@S@AVAudio3DPoint@FI@x',
        'c:@S@AVAudio3DPoint@FI@y',
        'c:@S@AVAudio3DPoint@FI@z',
        'c:@S@AVAudio3DVectorOrientation',
        'c:@S@AVAudio3DVectorOrientation@FI@forward',
        'c:@S@AVAudio3DVectorOrientation@FI@up',
        'c:@S@AudioBuffer',
        'c:@S@AudioBuffer@FI@mData',
        'c:@S@AudioBuffer@FI@mDataByteSize',
        'c:@S@AudioBuffer@FI@mNumberChannels',
        'c:@S@AudioBufferList',
        'c:@S@AudioBufferList@FI@mBuffers',
        'c:@S@AudioBufferList@FI@mNumberBuffers',
        'c:@S@AudioStreamBasicDescription',
        'c:@S@AudioStreamBasicDescription@FI@mChannelsPerFrame',
        'c:@S@AudioStreamBasicDescription@FI@mFormatID',
        'c:@S@AudioStreamBasicDescription@FI@mFramesPerPacket',
        'c:@S@AudioStreamBasicDescription@FI@mSampleRate',
        'c:@SA@GCDualSenseAdaptiveTriggerPositionalAmplitudes',
        'c:@SA@GCDualSenseAdaptiveTriggerPositionalAmplitudes@FI@values',
    ],
    'SwiftUI control image and multi-source toggle overloads': [
        's:7SwiftUI12ControlGroupV_5image7contentACyAA07LabeledcD7ContentVyqd__AA5LabelVyAA4TextVAA5ImageVGGG10Foundation23LocalizedStringResourceV_21DeveloperToolsSupport0kO0Vqd__yXEtcAORszAA4ViewRd__lufc',
        's:7SwiftUI12ControlGroupV_5image7contentACyAA07LabeledcD7ContentVyqd__AA5LabelVyAA4TextVAA5ImageVGGGAA18LocalizedStringKeyV_21DeveloperToolsSupport0K8ResourceVqd__yXEtcAORszAA4ViewRd__lufc',
        's:7SwiftUI12ControlGroupV_5image7contentACyAA07LabeledcD7ContentVyqd__AA5LabelVyAA4TextVAA5ImageVGGGqd_0__21DeveloperToolsSupport0K8ResourceVqd__yXEtcAORszAA4ViewRd__SyRd_0_r0_lufc',
        's:7SwiftUI4MenuVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image7content13primaryActionACyAJq_G10Foundation23LocalizedStringResourceV_21DeveloperToolsSupport0fN0Vq_yXEyyctcfc',
        's:7SwiftUI4MenuVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image7content13primaryActionACyAJq_GAA18LocalizedStringKeyV_21DeveloperToolsSupport0F8ResourceVq_yXEyyctcfc',
        's:7SwiftUI4MenuVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image7contentACyAJq_G10Foundation23LocalizedStringResourceV_21DeveloperToolsSupport0fL0Vq_yXEtcfc',
        's:7SwiftUI4MenuVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image7contentACyAJq_GAA18LocalizedStringKeyV_21DeveloperToolsSupport0F8ResourceVq_yXEtcfc',
        's:7SwiftUI4MenuVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image7contentACyAJq_Gqd___21DeveloperToolsSupport0F8ResourceVq_yXEtcSyRd__lufc',
        's:7SwiftUI5LabelVA2A4TextVRszAA5ImageVRs_rlE_5imageACyAeGG10Foundation23LocalizedStringResourceV_21DeveloperToolsSupport0eJ0Vtcfc',
        's:7SwiftUI5LabelVA2A4TextVRszAA5ImageVRs_rlE_5imageACyAeGGAA18LocalizedStringKeyV_21DeveloperToolsSupport0E8ResourceVtcfc',
        's:7SwiftUI5LabelVA2A4TextVRszAA5ImageVRs_rlE_5imageACyAeGGqd___21DeveloperToolsSupport0E8ResourceVtcSyRd__lufc',
        's:7SwiftUI6ButtonVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image4role6actionACyAJG10Foundation23LocalizedStringResourceV_21DeveloperToolsSupport0fM0VAA0C4RoleVSgyyctcfc',
        's:7SwiftUI6ButtonVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image4role6actionACyAJGAA18LocalizedStringKeyV_21DeveloperToolsSupport0F8ResourceVAA0C4RoleVSgyyctcfc',
        's:7SwiftUI6ButtonVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image4role6actionACyAJGqd___21DeveloperToolsSupport0F8ResourceVAA0C4RoleVSgyyctcSyRd__lufc',
        's:7SwiftUI6ButtonVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image6actionACyAJG10Foundation23LocalizedStringResourceV_21DeveloperToolsSupport0fL0Vyyctcfc',
        's:7SwiftUI6ButtonVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image6actionACyAJGAA18LocalizedStringKeyV_21DeveloperToolsSupport0F8ResourceVyyctcfc',
        's:7SwiftUI6ButtonVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image6actionACyAJGqd___21DeveloperToolsSupport0F8ResourceVyyctcSyRd__lufc',
        's:7SwiftUI6ToggleV7sources4isOn5labelACyxGqd___s7KeyPathCy7ElementQyd__AA7BindingVySbGGxyXEtcSkRd__lufc',
        's:7SwiftUI6ToggleVA2A4TextVRszrlE_7sources4isOnACyAEG10Foundation23LocalizedStringResourceV_qd__s7KeyPathCy7ElementQyd__AA7BindingVySbGGtcSkRd__lufc',
        's:7SwiftUI6ToggleVA2A4TextVRszrlE_7sources4isOnACyAEGAA18LocalizedStringKeyV_qd__s0J4PathCy7ElementQyd__AA7BindingVySbGGtcSkRd__lufc',
        's:7SwiftUI6ToggleVA2A4TextVRszrlE_7sources4isOnACyAEGqd___qd_0_s7KeyPathCy7ElementQyd_0_AA7BindingVySbGGtcSyRd__SkRd_0_r0_lufc',
        's:7SwiftUI6ToggleVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_06systemF07sources4isOnACyAJG10Foundation23LocalizedStringResourceV_SSqd__s7KeyPathCy7ElementQyd__AA7BindingVySbGGtcSkRd__lufc',
        's:7SwiftUI6ToggleVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_06systemF07sources4isOnACyAJGAA18LocalizedStringKeyV_SSqd__s0M4PathCy7ElementQyd__AA7BindingVySbGGtcSkRd__lufc',
        's:7SwiftUI6ToggleVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_06systemF07sources4isOnACyAJGqd___SSqd_0_s7KeyPathCy7ElementQyd_0_AA7BindingVySbGGtcSyRd__SkRd_0_r0_lufc',
        's:7SwiftUI6ToggleVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image4isOnACyAJG10Foundation23LocalizedStringResourceV_21DeveloperToolsSupport0fM0VAA7BindingVySbGtcfc',
        's:7SwiftUI6ToggleVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image4isOnACyAJGAA18LocalizedStringKeyV_21DeveloperToolsSupport0F8ResourceVAA7BindingVySbGtcfc',
        's:7SwiftUI6ToggleVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image4isOnACyAJGqd___21DeveloperToolsSupport0F8ResourceVAA7BindingVySbGtcSyRd__lufc',
        's:7SwiftUI6ToggleVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image7sources4isOnACyAJG10Foundation23LocalizedStringResourceV_21DeveloperToolsSupport0fN0Vqd__s7KeyPathCy7ElementQyd__AA7BindingVySbGGtcSkRd__lufc',
        's:7SwiftUI6ToggleVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image7sources4isOnACyAJGAA18LocalizedStringKeyV_21DeveloperToolsSupport0F8ResourceVqd__s0M4PathCy7ElementQyd__AA7BindingVySbGGtcSkRd__lufc',
        's:7SwiftUI6ToggleVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image7sources4isOnACyAJGqd___21DeveloperToolsSupport0F8ResourceVqd_0_s7KeyPathCy7ElementQyd_0_AA7BindingVySbGGtcSyRd__SkRd_0_r0_lufc',
    ],
    'SwiftUI picker source and image overloads': [
        's:7SwiftUI6PickerV7sources9selection7content5label17currentValueLabelACyxq_q0_Gqd___s7KeyPathCy7ElementQyd__AA7BindingVyq_GGq0_yXExyXEqd_0_yXEtcSkRd__AA4ViewRd_0_r0_lufc',
        's:7SwiftUI6PickerV7sources9selection7content5labelACyxq_q0_Gqd___s7KeyPathCy7ElementQyd__AA7BindingVyq_GGq0_yXExyXEtcSkRd__lufc',
        's:7SwiftUI6PickerVA2A4TextVRszrlE_7sources9selection7content17currentValueLabelACyAEq_q0_G10Foundation23LocalizedStringResourceV_qd__s7KeyPathCy7ElementQyd__AA7BindingVyq_GGq0_yXEqd_0_yXEtcSkRd__AA4ViewRd_0_r0_lufc',
        's:7SwiftUI6PickerVA2A4TextVRszrlE_7sources9selection7content17currentValueLabelACyAEq_q0_GAA18LocalizedStringKeyV_qd__s0M4PathCy7ElementQyd__AA7BindingVyq_GGq0_yXEqd_0_yXEtcSkRd__AA4ViewRd_0_r0_lufc',
        's:7SwiftUI6PickerVA2A4TextVRszrlE_7sources9selection7content17currentValueLabelACyAEq_q0_Gqd_0__qd__s7KeyPathCy7ElementQyd__AA7BindingVyq_GGq0_yXEqd_1_yXEtcSkRd__SyRd_0_AA4ViewRd_1_r1_lufc',
        's:7SwiftUI6PickerVA2A4TextVRszrlE_7sources9selection7contentACyAEq_q0_G10Foundation23LocalizedStringResourceV_qd__s7KeyPathCy7ElementQyd__AA7BindingVyq_GGq0_yXEtcSkRd__lufc',
        's:7SwiftUI6PickerVA2A4TextVRszrlE_7sources9selection7contentACyAEq_q0_GAA18LocalizedStringKeyV_qd__s0J4PathCy7ElementQyd__AA7BindingVyq_GGq0_yXEtcSkRd__lufc',
        's:7SwiftUI6PickerVA2A4TextVRszrlE_7sources9selection7contentACyAEq_q0_Gqd_0__qd__s7KeyPathCy7ElementQyd__AA7BindingVyq_GGq0_yXEtcSkRd__SyRd_0_r0_lufc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_06systemF07sources9selection7content012currentValueD0ACyAJq_q0_G10Foundation23LocalizedStringResourceV_SSqd__s7KeyPathCyAA7BindingVyq_GAXGq0_yXEqd_0_yXEtcSkRd__AA4ViewRd_0_AX7ElementRtd__r0_lufc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_06systemF07sources9selection7content012currentValueD0ACyAJq_q0_GAA18LocalizedStringKeyV_SSqd__s0O4PathCyAA7BindingVyq_GAWGq0_yXEqd_0_yXEtcSkRd__AA4ViewRd_0_AW7ElementRtd__r0_lufc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_06systemF07sources9selection7content012currentValueD0ACyAJq_q0_Gqd_0__SSqd__s7KeyPathCyAA7BindingVyq_GAUGq0_yXEqd_1_yXEtcSkRd__SyRd_0_AA4ViewRd_1_AU7ElementRtd__r1_lufc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_06systemF07sources9selection7contentACyAJq_q0_G10Foundation23LocalizedStringResourceV_SSqd__s7KeyPathCyAA7BindingVyq_GAWGq0_yXEtcSkRd__AW7ElementRtd__lufc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_06systemF07sources9selection7contentACyAJq_q0_GAA18LocalizedStringKeyV_SSqd__s0M4PathCyAA7BindingVyq_GAVGq0_yXEtcSkRd__AV7ElementRtd__lufc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_06systemF07sources9selection7contentACyAJq_q0_Gqd_0__SSqd__s7KeyPathCyAA7BindingVyq_GATGq0_yXEtcSkRd__SyRd_0_AT7ElementRtd__r0_lufc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image7sources9selection7content012currentValueD0ACyAJq_q0_G10Foundation23LocalizedStringResourceV_21DeveloperToolsSupport0fP0Vqd__s7KeyPathCyAA7BindingVyq_GA_Gq0_yXEqd_0_yXEtcSkRd__AA4ViewRd_0_A_7ElementRtd__r0_lufc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image7sources9selection7content012currentValueD0ACyAJq_q0_GAA18LocalizedStringKeyV_21DeveloperToolsSupport0F8ResourceVqd__s0O4PathCyAA7BindingVyq_GAZGq0_yXEqd_0_yXEtcSkRd__AA4ViewRd_0_AZ7ElementRtd__r0_lufc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image7sources9selection7content012currentValueD0ACyAJq_q0_Gqd_0__21DeveloperToolsSupport0F8ResourceVqd__s7KeyPathCyAA7BindingVyq_GAXGq0_yXEqd_1_yXEtcSkRd__SyRd_0_AA4ViewRd_1_AX7ElementRtd__r1_lufc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image7sources9selection7contentACyAJq_q0_G10Foundation23LocalizedStringResourceV_21DeveloperToolsSupport0fN0Vqd__s7KeyPathCyAA7BindingVyq_GAZGq0_yXEtcSkRd__AZ7ElementRtd__lufc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image7sources9selection7contentACyAJq_q0_GAA18LocalizedStringKeyV_21DeveloperToolsSupport0F8ResourceVqd__s0M4PathCyAA7BindingVyq_GAYGq0_yXEtcSkRd__AY7ElementRtd__lufc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image7sources9selection7contentACyAJq_q0_Gqd_0__21DeveloperToolsSupport0F8ResourceVqd__s7KeyPathCyAA7BindingVyq_GAWGq0_yXEtcSkRd__SyRd_0_AW7ElementRtd__r0_lufc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image9selection7content012currentValueD0ACyAJq_q0_G10Foundation23LocalizedStringResourceV_21DeveloperToolsSupport0fO0VAA7BindingVyq_Gq0_yXEqd__yXEtcAA4ViewRd__lufc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image9selection7content012currentValueD0ACyAJq_q0_GAA18LocalizedStringKeyV_21DeveloperToolsSupport0F8ResourceVAA7BindingVyq_Gq0_yXEqd__yXEtcAA4ViewRd__lufc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image9selection7content012currentValueD0ACyAJq_q0_Gqd___21DeveloperToolsSupport0F8ResourceVAA7BindingVyq_Gq0_yXEqd_0_yXEtcSyRd__AA4ViewRd_0_r0_lufc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image9selection7contentACyAJq_q0_G10Foundation23LocalizedStringResourceV_21DeveloperToolsSupport0fM0VAA7BindingVyq_Gq0_yXEtcfc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image9selection7contentACyAJq_q0_GAA18LocalizedStringKeyV_21DeveloperToolsSupport0F8ResourceVAA7BindingVyq_Gq0_yXEtcfc',
        's:7SwiftUI6PickerVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_5image9selection7contentACyAJq_q0_Gqd___21DeveloperToolsSupport0F8ResourceVAA7BindingVyq_Gq0_yXEtcSyRd__lufc',
    ],
    'RealityKit associated labels, arrays, ownership and coding': [
        's:17RealityFoundation10BindTargetO9parameteryACSScACmF',
        's:17RealityFoundation11BlendWeightO10bindTargetyAcA04BindF0O_SftcACmF',
        's:17RealityFoundation14MeshDescriptorV10PrimitivesO17trianglesAndQuadsyAESays6UInt32VG_AItcAEmF',
        's:17RealityFoundation14MeshDescriptorV10PrimitivesO8polygonsyAESays5UInt8VG_Says6UInt32VGtcAEmF',
        's:17RealityFoundation14MeshDescriptorV9MaterialsO8allFacesyAEs6UInt32VcAEmF',
        's:17RealityFoundation18AnchoringComponentV6TargetO4handyA2E9ChiralityO_AE12HandLocationVtcAEmF',
        's:17RealityFoundation18MaterialParametersV5ValueO3intyAEs5Int32VcAEmF',
        's:17RealityFoundation18MaterialParametersV5ValueO4boolyAESbcAEmF',
        's:17RealityFoundation18MaterialParametersV5ValueO5floatyAESfcAEmF',
        's:17RealityFoundation22ActionEntityResolutionO11entityNamedyACSScACmF',
        's:17RealityFoundation23MaterialScalarParameterO5floatyACSfcACmF',
        's:17RealityFoundation24ParticleEmitterComponentV0A3KitE6TimingO4onceyAFSdSg_AF16VariableDurationVtcAFmF',
        's:17RealityFoundation24ParticleEmitterComponentV0A3KitE6TimingO9repeatingyAFSdSg_AF16VariableDurationVAJSgtcAFmF',
        's:17RealityFoundation24ParticleEmitterComponentV0cD0V13BillboardModeO4freeyAGs5SIMD3VySfG_SftcAGmF',
    ],
    'SwiftUI associated layout, hover and image values': [
        's:7SwiftUI10HoverPhaseO6activeyACSo7CGPointVcACmF',
        's:7SwiftUI12MeshGradientV6ColorsO6colorsyAESayAA5ColorVGcAEmF',
        's:7SwiftUI15AsyncImagePhaseO7successyAcA0D0VcACmF',
        's:7SwiftUI23PopoverAttachmentAnchorO5pointyAcA9UnitPointVcACmF',
        's:7SwiftUI8GridItemV4SizeO5fixedyAE14CoreFoundation7CGFloatVcAEmF',
        's:7SwiftUI8GridItemV4SizeO8adaptiveyAE14CoreFoundation7CGFloatV_AItcAEmF',
        's:7SwiftUI8GridItemV4SizeO8flexibleyAE14CoreFoundation7CGFloatV_AItcAEmF',
    ],
    'IK collections, solver, writeback and error rollback': [
        's:17RealityFoundation11IKComponentV15JointCollectionV10startIndexSivp',
        's:17RealityFoundation11IKComponentV15JointCollectionV5index5afterS2i_tF',
        's:17RealityFoundation11IKComponentV15JointCollectionV8containsySbAA5IKRigV0D0V2IDVF',
        's:17RealityFoundation11IKComponentV15JointCollectionV8endIndexSivp',
        's:17RealityFoundation11IKComponentV15JointCollectionVyAC0D0CSgAA5IKRigVAFV2IDVcip',
        's:17RealityFoundation11IKComponentV15JointCollectionVyAC0D0CSgSScip',
        's:17RealityFoundation11IKComponentV15JointCollectionVyAC0D0CSicip',
        's:17RealityFoundation11IKComponentV16SolverCollectionV10startIndexSivp',
        's:17RealityFoundation11IKComponentV16SolverCollectionV5index5afterS2i_tF',
        's:17RealityFoundation11IKComponentV16SolverCollectionV8containsySbAC0D0C2IDVF',
        's:17RealityFoundation11IKComponentV16SolverCollectionV8endIndexSivp',
        's:17RealityFoundation11IKComponentV16SolverCollectionVyAC0D0CSgAG2IDVcip',
        's:17RealityFoundation11IKComponentV16SolverCollectionVyAC0D0CSicip',
        's:17RealityFoundation11IKComponentV20ConstraintCollectionV10startIndexSivp',
        's:17RealityFoundation11IKComponentV20ConstraintCollectionV5index5afterS2i_tF',
        's:17RealityFoundation11IKComponentV20ConstraintCollectionV8containsySbAA5IKRigV0D0V2IDVF',
        's:17RealityFoundation11IKComponentV20ConstraintCollectionV8endIndexSivp',
        's:17RealityFoundation11IKComponentV20ConstraintCollectionVyAC0D0CSgAA5IKRigVAFV2IDVcip',
        's:17RealityFoundation11IKComponentV20ConstraintCollectionVyAC0D0CSgSScip',
        's:17RealityFoundation11IKComponentV20ConstraintCollectionVyAC0D0CSicip',
        's:17RealityFoundation5IKRigV15JointCollectionV10startIndexSivp',
        's:17RealityFoundation5IKRigV15JointCollectionV5index5afterS2i_tF',
        's:17RealityFoundation5IKRigV15JointCollectionV7forEach12descendantOf9inclusive6updateySS_SbyAC0D0VzXEtF',
        's:17RealityFoundation5IKRigV15JointCollectionV8containsySbAC0D0V2IDVF',
        's:17RealityFoundation5IKRigV15JointCollectionV8endIndexSivp',
        's:17RealityFoundation5IKRigV15JointCollectionVyAC0D0VSgAG2IDVcip',
        's:17RealityFoundation5IKRigV15JointCollectionVyAC0D0VSgSScip',
        's:17RealityFoundation5IKRigV15JointCollectionVyAC0D0VSicip',
        's:17RealityFoundation5IKRigV21ConstraintsCollectionV10startIndexSivp',
        's:17RealityFoundation5IKRigV21ConstraintsCollectionV5index5afterS2i_tF',
        's:17RealityFoundation5IKRigV21ConstraintsCollectionV8containsySbAC10ConstraintV2IDVF',
        's:17RealityFoundation5IKRigV21ConstraintsCollectionV8endIndexSivp',
        's:17RealityFoundation5IKRigV21ConstraintsCollectionVyAC10ConstraintVSgAG2IDVcip',
        's:17RealityFoundation5IKRigV21ConstraintsCollectionVyAC10ConstraintVSgSScip',
        's:17RealityFoundation5IKRigV21ConstraintsCollectionVyAC10ConstraintVSicip',
        's:17RealityFoundation5IKRigV21ConstraintsCollectionVyAESayAC10ConstraintVGcfc',
    ],
    'RealityKit orientation and material SIMD cases': [
        's:17RealityFoundation18MaterialParametersV5ValueO10simd2FloatyAEs5SIMD2VySfGcAEmF',
        's:17RealityFoundation18MaterialParametersV5ValueO10simd3FloatyAEs5SIMD3VySfGcAEmF',
        's:17RealityFoundation18MaterialParametersV5ValueO10simd4FloatyAEs5SIMD4VySfGcAEmF',
        's:17RealityFoundation18MaterialParametersV5ValueO8float4x4yAESo05simd_F0acAEmF',
        's:17RealityFoundation5IKRigV10ConstraintV19IKOrientationDemandV4ModeO14absoluteLookAtyAIs5SIMD3VySfG_tcAImF',
        's:17RealityFoundation5IKRigV10ConstraintV19IKOrientationDemandV4ModeO14additiveLookAtyAIs5SIMD3VySfG_tcAImF',
    ],
    'Core Image typed inputs and render': [
        'c:objc(pl)CIAreaReductionFilter(py)extent',
        'c:objc(pl)CIAreaReductionFilter(py)inputImage',
        'c:objc(pl)CIGaussianBlur(py)inputImage',
        'c:objc(pl)CIGaussianBlur(py)radius',
    ],
    'SwiftUI reference document bytes cancellation and release': [
        's:7SwiftUI17NewDocumentButtonVA2A4TextVRszrlE_3for11contentType07prepareD0ACyAEG10Foundation23LocalizedStringResourceV_qd__m07UniformI11Identifiers6UTTypeVSgqd__SgyYaKctcAA013ReferenceFileD0Rd__lufc',
        's:7SwiftUI17NewDocumentButtonVA2A4TextVRszrlE_3for11contentType07prepareD0ACyAEGAA18LocalizedStringKeyV_qd__m07UniformI11Identifiers6UTTypeVSgqd__SgyYaKctcAA013ReferenceFileD0Rd__lufc',
        's:7SwiftUI17NewDocumentButtonVA2A4TextVRszrlE_3for11contentType07prepareD0ACyAEGAESg_qd__m07UniformI11Identifiers6UTTypeVSgqd__SgyYaKctcAA013ReferenceFileD0Rd__lufc',
        's:7SwiftUI17NewDocumentButtonVA2A4TextVRszrlE_3for11contentType07prepareD0ACyAEGqd_0__qd__m07UniformI11Identifiers6UTTypeVSgqd__SgyYaKctcAA013ReferenceFileD0Rd__SyRd_0_r0_lufc',
    ],
    'spatial world gesture and listener release': [
        's:7Spatial17CoordinateSpace3DPA2A014WorldReferenceB5SpaceVRszrlE05worldE0AEvpZ',
        's:7SwiftUI19SpatialEventGestureV17coordinateSpace3DACx_tc0C0010CoordinateG1DRzlufc',
    ],
    'SwiftUI tab content label and role factories': [
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE5value4role7content5labelACyqd__Sgq_q0_Gqd___AA0C4RoleVSgq_yXEq0_yXEtcAIRszSHRd__lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE5value4role7content5labelACyxq_q0_Gx_AA0C4RoleVSgq_yXEq0_yXEtcfc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE5value4role7contentACyqd__Sgq_AA07DefaultC5LabelVGqd___AA0C4RoleVSgq_yXEtcAHRszAJRs0_SHRd__lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE5value4role7contentACyxq_AA07DefaultC5LabelVGx_AA0C4RoleVSgq_yXEtcAIRs0_rlufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE5value7content5labelACyqd__Sgq_q0_Gqd___q_yXEq0_yXEtcAHRszSHRd__lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE5value7content5labelACyxq_q0_Gx_q_yXEq0_yXEtcfc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE5value7contentACyqd__Sgq_AA05EmptyD0VGqd___q_yXEtcAGRszAIRs0_SHRd__lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE5value7contentACyxq_AA05EmptyD0VGx_q_yXEtcAHRs0_rlufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_11systemImage5value4role7contentACyqd_0_Sgq_AA07DefaultC5LabelVGqd___SSqd_0_AA0C4RoleVSgq_yXEtcAIRszAKRs0_SyRd__SHRd_0_r0_lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_11systemImage5value4role7contentACyqd__Sgq_AA07DefaultC5LabelVG10Foundation23LocalizedStringResourceV_SSqd__AA0C4RoleVSgq_yXEtcAIRszAKRs0_SHRd__lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_11systemImage5value4role7contentACyqd__Sgq_AA07DefaultC5LabelVGAA18LocalizedStringKeyV_SSqd__AA0C4RoleVSgq_yXEtcAIRszAKRs0_SHRd__lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_11systemImage5value4role7contentACyxq_AA07DefaultC5LabelVG10Foundation23LocalizedStringResourceV_SSxAA0C4RoleVSgq_yXEtcAJRs0_rlufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_11systemImage5value4role7contentACyxq_AA07DefaultC5LabelVGAA18LocalizedStringKeyV_SSxAA0C4RoleVSgq_yXEtcAJRs0_rlufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_11systemImage5value4role7contentACyxq_AA07DefaultC5LabelVGqd___SSxAA0C4RoleVSgq_yXEtcAJRs0_SyRd__lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_11systemImage5value7contentACyqd_0_Sgq_AA07DefaultC5LabelVGqd___SSqd_0_q_yXEtcAHRszAJRs0_SyRd__SHRd_0_r0_lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_11systemImage5value7contentACyqd__Sgq_AA07DefaultC5LabelVG10Foundation23LocalizedStringResourceV_SSqd__q_yXEtcAHRszAJRs0_SHRd__lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_11systemImage5value7contentACyqd__Sgq_AA07DefaultC5LabelVGAA18LocalizedStringKeyV_SSqd__q_yXEtcAHRszAJRs0_SHRd__lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_11systemImage5value7contentACyxq_AA07DefaultC5LabelVG10Foundation23LocalizedStringResourceV_SSxq_yXEtcAIRs0_rlufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_11systemImage5value7contentACyxq_AA07DefaultC5LabelVGAA18LocalizedStringKeyV_SSxq_yXEtcAIRs0_rlufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_11systemImage5value7contentACyxq_AA07DefaultC5LabelVGqd___SSxq_yXEtcAIRs0_SyRd__lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_5image5value4role7contentACyqd_0_Sgq_AA07DefaultC5LabelVGqd___SSqd_0_AA0C4RoleVSgq_yXEtcAIRszAKRs0_SyRd__SHRd_0_r0_lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_5image5value4role7contentACyqd__Sgq_AA07DefaultC5LabelVG10Foundation23LocalizedStringResourceV_SSqd__AA0C4RoleVSgq_yXEtcAIRszAKRs0_SHRd__lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_5image5value4role7contentACyqd__Sgq_AA07DefaultC5LabelVGAA18LocalizedStringKeyV_SSqd__AA0C4RoleVSgq_yXEtcAIRszAKRs0_SHRd__lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_5image5value4role7contentACyxq_AA07DefaultC5LabelVG10Foundation23LocalizedStringResourceV_SSxAA0C4RoleVSgq_yXEtcAJRs0_rlufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_5image5value4role7contentACyxq_AA07DefaultC5LabelVGAA18LocalizedStringKeyV_SSxAA0C4RoleVSgq_yXEtcAJRs0_rlufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_5image5value4role7contentACyxq_AA07DefaultC5LabelVGqd___SSxAA0C4RoleVSgq_yXEtcAJRs0_SyRd__lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_5image5value7contentACyqd_0_Sgq_AA07DefaultC5LabelVGqd___SSqd_0_q_yXEtcAHRszAJRs0_SyRd__SHRd_0_r0_lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_5image5value7contentACyqd__Sgq_AA07DefaultC5LabelVG10Foundation23LocalizedStringResourceV_SSqd__q_yXEtcAHRszAJRs0_SHRd__lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_5image5value7contentACyqd__Sgq_AA07DefaultC5LabelVGAA18LocalizedStringKeyV_SSqd__q_yXEtcAHRszAJRs0_SHRd__lufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_5image5value7contentACyxq_AA07DefaultC5LabelVG10Foundation23LocalizedStringResourceV_SSxq_yXEtcAIRs0_rlufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_5image5value7contentACyxq_AA07DefaultC5LabelVGAA18LocalizedStringKeyV_SSxq_yXEtcAIRs0_rlufc',
        's:7SwiftUI3TabVAASHRzAA4ViewR_AaDR0_rlE_5image5value7contentACyxq_AA07DefaultC5LabelVGqd___SSxq_yXEtcAIRs0_SyRd__lufc',
        's:7SwiftUI3TabVAAs5NeverORszAA4ViewR_AaFR0_rlE4role7content5labelACyAEq_q0_GAA0C4RoleVSg_q_yXEq0_yXEtcfc',
        's:7SwiftUI3TabVAAs5NeverORszAA4ViewR_AaFR0_rlE4role7contentACyAEq_AA07DefaultC5LabelVGAA0C4RoleVSg_q_yXEtcAJRs0_rlufc',
        's:7SwiftUI3TabVAAs5NeverORszAA4ViewR_AaFR0_rlE7content5labelACyAEq_q0_Gq_yXE_q0_yXEtcfc',
        's:7SwiftUI3TabVAAs5NeverORszAA4ViewR_AaFR0_rlE7contentACyAEq_AA05EmptyE0VGq_yXE_tcAIRs0_rlufc',
        's:7SwiftUI3TabVAAs5NeverORszAA4ViewR_AaFR0_rlE_11systemImage4role7contentACyAEq_AA07DefaultC5LabelVG10Foundation23LocalizedStringResourceV_SSAA0C4RoleVSgq_yXEtcAKRs0_rlufc',
        's:7SwiftUI3TabVAAs5NeverORszAA4ViewR_AaFR0_rlE_11systemImage4role7contentACyAEq_AA07DefaultC5LabelVGAA18LocalizedStringKeyV_SSAA0C4RoleVSgq_yXEtcAKRs0_rlufc',
        's:7SwiftUI3TabVAAs5NeverORszAA4ViewR_AaFR0_rlE_11systemImage4role7contentACyAEq_AA07DefaultC5LabelVGqd___SSAA0C4RoleVSgq_yXEtcAKRs0_SyRd__lufc',
        's:7SwiftUI3TabVAAs5NeverORszAA4ViewR_AaFR0_rlE_11systemImage7contentACyAEq_AA07DefaultC5LabelVG10Foundation23LocalizedStringResourceV_SSq_yXEtcAJRs0_rlufc',
        's:7SwiftUI3TabVAAs5NeverORszAA4ViewR_AaFR0_rlE_11systemImage7contentACyAEq_AA07DefaultC5LabelVGAA18LocalizedStringKeyV_SSq_yXEtcAJRs0_rlufc',
        's:7SwiftUI3TabVAAs5NeverORszAA4ViewR_AaFR0_rlE_11systemImage7contentACyAEq_AA07DefaultC5LabelVGqd___SSq_yXEtcAJRs0_SyRd__lufc',
        's:7SwiftUI3TabVAAs5NeverORszAA4ViewR_AaFR0_rlE_5image4role7contentACyAEq_AA07DefaultC5LabelVG10Foundation23LocalizedStringResourceV_SSAA0C4RoleVSgq_yXEtcAKRs0_rlufc',
        's:7SwiftUI3TabVAAs5NeverORszAA4ViewR_AaFR0_rlE_5image4role7contentACyAEq_AA07DefaultC5LabelVGAA18LocalizedStringKeyV_SSAA0C4RoleVSgq_yXEtcAKRs0_rlufc',
        's:7SwiftUI3TabVAAs5NeverORszAA4ViewR_AaFR0_rlE_5image4role7contentACyAEq_AA07DefaultC5LabelVGqd___SSAA0C4RoleVSgq_yXEtcAKRs0_SyRd__lufc',
        's:7SwiftUI3TabVAAs5NeverORszAA4ViewR_AaFR0_rlE_5image7contentACyAEq_AA07DefaultC5LabelVG10Foundation23LocalizedStringResourceV_SSq_yXEtcAJRs0_rlufc',
        's:7SwiftUI3TabVAAs5NeverORszAA4ViewR_AaFR0_rlE_5image7contentACyAEq_AA07DefaultC5LabelVGAA18LocalizedStringKeyV_SSq_yXEtcAJRs0_rlufc',
        's:7SwiftUI3TabVAAs5NeverORszAA4ViewR_AaFR0_rlE_5image7contentACyAEq_AA07DefaultC5LabelVGqd___SSq_yXEtcAJRs0_SyRd__lufc',
    ],
    'SwiftUI tab host and selection changes': [
        's:7SwiftUI7TabViewV7contentACys5NeverOAA0C14ContentBuilderV0G0VyAF_qd__GGqd__yXE_tcAFRszAKRs_AA0cG0Rd__lufc',
        's:7SwiftUI7TabViewV9selection7contentACyxAA0C14ContentBuilderV0G0Vyx_qd__GGAA7BindingVyxG_qd__yXEtcAJRs_AA0cG0Rd__lufc',
    ],
    'RealityKit typed mesh array sequence and indices': [
        's:17RealityFoundation10MeshBufferVA2A0C14JointInfluenceVRszlE8elements7indicesACyAEGSayAEG_Says6UInt32VGtcfc',
        's:17RealityFoundation10MeshBufferVA2A0C14JointInfluenceVRszlEyACyAEGSayAEGcfc',
        's:17RealityFoundation10MeshBufferVA2A0C14JointInfluenceVRszlEyACyAEGqd__cSTRd__AE7ElementRtd__lufc',
        's:17RealityFoundation10MeshBufferVAASdRszlE8elements7indicesACySdGSaySdG_Says6UInt32VGtcfc',
        's:17RealityFoundation10MeshBufferVAASdRszlEyACySdGSaySdGcfc',
        's:17RealityFoundation10MeshBufferVAASdRszlEyACySdGqd__cSTRd__Sd7ElementRtd__lufc',
        's:17RealityFoundation10MeshBufferVAASfRszlE8elements7indicesACySfGSaySfG_Says6UInt32VGtcfc',
        's:17RealityFoundation10MeshBufferVAASfRszlEyACySfGSaySfGcfc',
        's:17RealityFoundation10MeshBufferVAASfRszlEyACySfGqd__cSTRd__Sf7ElementRtd__lufc',
        's:17RealityFoundation10MeshBufferVAAs4Int8VRszlE8elements7indicesACyAEGSayAEG_Says6UInt32VGtcfc',
        's:17RealityFoundation10MeshBufferVAAs4Int8VRszlEyACyAEGSayAEGcfc',
        's:17RealityFoundation10MeshBufferVAAs4Int8VRszlEyACyAEGqd__cSTRd__AE7ElementRtd__lufc',
        's:17RealityFoundation10MeshBufferVAAs5Int16VRszlE8elements7indicesACyAEGSayAEG_Says6UInt32VGtcfc',
        's:17RealityFoundation10MeshBufferVAAs5Int16VRszlEyACyAEGSayAEGcfc',
        's:17RealityFoundation10MeshBufferVAAs5Int16VRszlEyACyAEGqd__cSTRd__AE7ElementRtd__lufc',
        's:17RealityFoundation10MeshBufferVAAs5Int32VRszlE8elements7indicesACyAEGSayAEG_Says6UInt32VGtcfc',
        's:17RealityFoundation10MeshBufferVAAs5Int32VRszlEyACyAEGSayAEGcfc',
        's:17RealityFoundation10MeshBufferVAAs5Int32VRszlEyACyAEGqd__cSTRd__AE7ElementRtd__lufc',
        's:17RealityFoundation10MeshBufferVAAs5SIMD2VySfGRszlE8elements7indicesACyAFGSayAFG_Says6UInt32VGtcfc',
        's:17RealityFoundation10MeshBufferVAAs5SIMD2VySfGRszlEyACyAFGSayAFGcfc',
        's:17RealityFoundation10MeshBufferVAAs5SIMD2VySfGRszlEyACyAFGqd__cSTRd__AF7ElementRtd__lufc',
        's:17RealityFoundation10MeshBufferVAAs5SIMD3VySfGRszlE8elements7indicesACyAFGSayAFG_Says6UInt32VGtcfc',
        's:17RealityFoundation10MeshBufferVAAs5SIMD3VySfGRszlEyACyAFGSayAFGcfc',
        's:17RealityFoundation10MeshBufferVAAs5SIMD3VySfGRszlEyACyAFGqd__cSTRd__AF7ElementRtd__lufc',
        's:17RealityFoundation10MeshBufferVAAs5SIMD4VySfGRszlE8elements7indicesACyAFGSayAFG_Says6UInt32VGtcfc',
        's:17RealityFoundation10MeshBufferVAAs5SIMD4VySfGRszlEyACyAFGSayAFGcfc',
        's:17RealityFoundation10MeshBufferVAAs5SIMD4VySfGRszlEyACyAFGqd__cSTRd__AF7ElementRtd__lufc',
        's:17RealityFoundation10MeshBufferVAAs5UInt8VRszlE8elements7indicesACyAEGSayAEG_Says6UInt32VGtcfc',
        's:17RealityFoundation10MeshBufferVAAs5UInt8VRszlEyACyAEGSayAEGcfc',
        's:17RealityFoundation10MeshBufferVAAs5UInt8VRszlEyACyAEGqd__cSTRd__AE7ElementRtd__lufc',
        's:17RealityFoundation10MeshBufferVAAs6UInt16VRszlE8elements7indicesACyAEGSayAEG_Says6UInt32VGtcfc',
        's:17RealityFoundation10MeshBufferVAAs6UInt16VRszlEyACyAEGSayAEGcfc',
        's:17RealityFoundation10MeshBufferVAAs6UInt16VRszlEyACyAEGqd__cSTRd__AE7ElementRtd__lufc',
        's:17RealityFoundation10MeshBufferVAAs6UInt32VRszlE8elements7indicesACyAEGSayAEG_AItcfc',
        's:17RealityFoundation10MeshBufferVAAs6UInt32VRszlEyACyAEGSayAEGcfc',
        's:17RealityFoundation10MeshBufferVAAs6UInt32VRszlEyACyAEGqd__cSTRd__AE7ElementRtd__lufc',
    ],
    'MetalKit vertex descriptor and format conversions': [
        'c:@F@MTKMetalVertexDescriptorFromModelIO',
        'c:@F@MTKMetalVertexDescriptorFromModelIOWithError',
        'c:@F@MTKModelIOVertexDescriptorFromMetal',
        'c:@F@MTKModelIOVertexDescriptorFromMetalWithError',
        'c:@F@MTKMetalVertexFormatFromModelIO',
        'c:@F@MTKModelIOVertexFormatFromMetal',
    ],
    'QuartzCore frame ranges matrices and clock': [
        'c:@F@CACurrentMediaTime',
        'c:@F@CAFrameRateRangeMake',
        'c:@F@CAFrameRateRangeIsEqualToRange',
        'c:@F@CATransform3DConcat',
        'c:@F@CATransform3DEqualToTransform',
        'c:@F@CATransform3DGetAffineTransform',
        'c:@F@CATransform3DInvert',
        'c:@F@CATransform3DIsAffine',
        'c:@F@CATransform3DIsIdentity',
        'c:@F@CATransform3DMakeAffineTransform',
        'c:@F@CATransform3DMakeRotation',
        'c:@F@CATransform3DMakeScale',
        'c:@F@CATransform3DMakeTranslation',
        'c:@F@CATransform3DRotate',
        'c:@F@CATransform3DScale',
        'c:@F@CATransform3DTranslate',
    ],
    'replicated layer and collection matrices': [
        'c:objc(cs)CAReplicatorLayer(py)instanceTransform',
        'c:objc(cs)UICollectionViewLayoutAttributes(py)transform3D',
    ],
    'SwiftUI protocol color equality': [
        's:7SwiftUI10ShapeStylePA2A5ColorVRszrlE3redAEvpZ',
        's:7SwiftUI10ShapeStylePA2A5ColorVRszrlE4blueAEvpZ',
        's:7SwiftUI10ShapeStylePA2A5ColorVRszrlE4cyanAEvpZ',
        's:7SwiftUI10ShapeStylePA2A5ColorVRszrlE4grayAEvpZ',
        's:7SwiftUI10ShapeStylePA2A5ColorVRszrlE4mintAEvpZ',
        's:7SwiftUI10ShapeStylePA2A5ColorVRszrlE4pinkAEvpZ',
        's:7SwiftUI10ShapeStylePA2A5ColorVRszrlE4tealAEvpZ',
        's:7SwiftUI10ShapeStylePA2A5ColorVRszrlE5blackAEvpZ',
        's:7SwiftUI10ShapeStylePA2A5ColorVRszrlE5brownAEvpZ',
        's:7SwiftUI10ShapeStylePA2A5ColorVRszrlE5clearAEvpZ',
        's:7SwiftUI10ShapeStylePA2A5ColorVRszrlE5greenAEvpZ',
        's:7SwiftUI10ShapeStylePA2A5ColorVRszrlE5whiteAEvpZ',
        's:7SwiftUI10ShapeStylePA2A5ColorVRszrlE6indigoAEvpZ',
        's:7SwiftUI10ShapeStylePA2A5ColorVRszrlE6orangeAEvpZ',
        's:7SwiftUI10ShapeStylePA2A5ColorVRszrlE6purpleAEvpZ',
        's:7SwiftUI10ShapeStylePA2A5ColorVRszrlE6yellowAEvpZ',
    ],
    'SwiftUI fifteen gradient factories': [
        's:7SwiftUI10ShapeStylePA2A14LinearGradientVRszrlE06linearF05stops10startPoint03endJ0AESayAA0F0V4StopVG_AA04UnitJ0VAPtFZ',
        's:7SwiftUI10ShapeStylePA2A14LinearGradientVRszrlE06linearF06colors10startPoint03endJ0AESayAA5ColorVG_AA04UnitJ0VANtFZ',
        's:7SwiftUI10ShapeStylePA2A14LinearGradientVRszrlE06linearF0_10startPoint03endI0AeA0F0V_AA04UnitI0VALtFZ',
        's:7SwiftUI10ShapeStylePA2A14RadialGradientVRszrlE06radialF05stops6center11startRadius03endK0AESayAA0F0V4StopVG_AA9UnitPointV14CoreFoundation7CGFloatVATtFZ',
        's:7SwiftUI10ShapeStylePA2A14RadialGradientVRszrlE06radialF06colors6center11startRadius03endK0AESayAA5ColorVG_AA9UnitPointV14CoreFoundation7CGFloatVARtFZ',
        's:7SwiftUI10ShapeStylePA2A14RadialGradientVRszrlE06radialF0_6center11startRadius03endJ0AeA0F0V_AA9UnitPointV14CoreFoundation7CGFloatVAPtFZ',
        's:7SwiftUI10ShapeStylePA2A15AngularGradientVRszrlE05conicF05stops6center5angleAESayAA0F0V4StopVG_AA9UnitPointVAA5AngleVtFZ',
        's:7SwiftUI10ShapeStylePA2A15AngularGradientVRszrlE05conicF06colors6center5angleAESayAA5ColorVG_AA9UnitPointVAA5AngleVtFZ',
        's:7SwiftUI10ShapeStylePA2A15AngularGradientVRszrlE05conicF0_6center5angleAeA0F0V_AA9UnitPointVAA5AngleVtFZ',
        's:7SwiftUI10ShapeStylePA2A15AngularGradientVRszrlE07angularF05stops6center10startAngle03endK0AESayAA0F0V4StopVG_AA9UnitPointVAA0K0VAStFZ',
        's:7SwiftUI10ShapeStylePA2A15AngularGradientVRszrlE07angularF06colors6center10startAngle03endK0AESayAA5ColorVG_AA9UnitPointVAA0K0VAQtFZ',
        's:7SwiftUI10ShapeStylePA2A15AngularGradientVRszrlE07angularF0_6center10startAngle03endJ0AeA0F0V_AA9UnitPointVAA0J0VAOtFZ',
        's:7SwiftUI10ShapeStylePA2A18EllipticalGradientVRszrlE010ellipticalF05stops6center19startRadiusFraction03endkL0AESayAA0F0V4StopVG_AA9UnitPointV14CoreFoundation7CGFloatVATtFZ',
        's:7SwiftUI10ShapeStylePA2A18EllipticalGradientVRszrlE010ellipticalF06colors6center19startRadiusFraction03endkL0AESayAA5ColorVG_AA9UnitPointV14CoreFoundation7CGFloatVARtFZ',
        's:7SwiftUI10ShapeStylePA2A18EllipticalGradientVRszrlE010ellipticalF0_6center19startRadiusFraction03endjK0AeA0F0V_AA9UnitPointV14CoreFoundation7CGFloatVAPtFZ',
    ],
    'SwiftUI style schedule and text factory calls': [
        's:7SwiftUI10ShapeStylePA2A010BackgroundD0VRszrlE10backgroundAEvpZ',
        's:7SwiftUI10ShapeStylePA2A010ForegroundD0VRszrlE10foregroundAEvpZ',
        's:7SwiftUI10ShapeStylePA2A012HierarchicalcD0VRszrlE10quaternaryAEvpZ',
        's:7SwiftUI10ShapeStylePA2A012HierarchicalcD0VRszrlE7primaryAEvpZ',
        's:7SwiftUI10ShapeStylePA2A012HierarchicalcD0VRszrlE7quinaryAEvpZ',
        's:7SwiftUI10ShapeStylePA2A012HierarchicalcD0VRszrlE8tertiaryAEvpZ',
        's:7SwiftUI10ShapeStylePA2A012HierarchicalcD0VRszrlE9secondaryAEvpZ',
        's:7SwiftUI10ShapeStylePA2A015PlaceholderTextcD0VRszrlE11placeholderAEvpZ',
        's:7SwiftUI10ShapeStylePA2A04FillcD0VRszrlE4fillAEvpZ',
        's:7SwiftUI10ShapeStylePA2A04LinkcD0VRszrlE4linkAEvpZ',
        's:7SwiftUI10ShapeStylePA2A04TintcD0VRszrlE4tintAEvpZ',
        's:7SwiftUI10ShapeStylePA2A09SelectioncD0VRszrlE9selectionAEvpZ',
        's:7SwiftUI10ShapeStylePA2A09SeparatorcD0VRszrlE9separatorAEvpZ',
        's:7SwiftUI10ShapeStylePA2A10ImagePaintVRszrlE5image_10sourceRect5scaleAeA0E0V_So6CGRectV14CoreFoundation7CGFloatVtFZ',
        's:7SwiftUI10ShapeStylePA2A8MaterialVRszrlE010ultraThickE0AEvpZ',
        's:7SwiftUI10ShapeStylePA2A8MaterialVRszrlE04thinE0AEvpZ',
        's:7SwiftUI10ShapeStylePA2A8MaterialVRszrlE05thickE0AEvpZ',
        's:7SwiftUI10ShapeStylePA2A8MaterialVRszrlE07regularE0AEvpZ',
        's:7SwiftUI10ShapeStylePA2A8MaterialVRszrlE09ultraThinE0AEvpZ',
        's:7SwiftUI10ShapeStylePA2A8MaterialVRszrlE3barAEvpZ',
        's:7SwiftUI16TimelineSchedulePA2A011EveryMinutecD0VRszrlE05everyF0AEvpZ',
        's:7SwiftUI16TimelineSchedulePA2A09AnimationcD0VRszrlE9animation15minimumInterval6pausedAESdSg_SbtFZ',
        's:7SwiftUI16TimelineSchedulePA2A09AnimationcD0VRszrlE9animationAEvpZ',
        's:7SwiftUI21TextVariantPreferencePA2A013SizeDependentcD0VRszrlE04sizeG0AEvpZ',
        's:7SwiftUI21TextVariantPreferencePA2A05FixedcD0VRszrlE5fixedAEvpZ',
    ],
    'RealityKit double vector and quaternion animation values': [
        's:17RealityFoundation16SampledAnimationVAASdRszrlE6framesSaySdGvp',
        's:17RealityFoundation16SampledAnimationVAASo10simd_quatfaRszrlE6framesSayAEGvp',
        's:17RealityFoundation16SampledAnimationVAAs5SIMD2VySfGRszrlE6framesSayAFGvp',
        's:17RealityFoundation16SampledAnimationVAAs5SIMD3VySfGRszrlE6framesSayAFGvp',
        's:17RealityFoundation16SampledAnimationVAAs5SIMD4VySfGRszrlE6framesSayAFGvp',
        's:17RealityFoundation17FromToByAnimationVAASdRszrlE7byValueSdSgvp',
        's:17RealityFoundation17FromToByAnimationVAASdRszrlE7toValueSdSgvp',
        's:17RealityFoundation17FromToByAnimationVAASdRszrlE9fromValueSdSgvp',
        's:17RealityFoundation17FromToByAnimationVAASo10simd_quatfaRszrlE7byValueAESgvp',
        's:17RealityFoundation17FromToByAnimationVAASo10simd_quatfaRszrlE7toValueAESgvp',
        's:17RealityFoundation17FromToByAnimationVAASo10simd_quatfaRszrlE9fromValueAESgvp',
        's:17RealityFoundation17FromToByAnimationVAAs5SIMD2VySfGRszrlE7byValueAFSgvp',
        's:17RealityFoundation17FromToByAnimationVAAs5SIMD2VySfGRszrlE7toValueAFSgvp',
        's:17RealityFoundation17FromToByAnimationVAAs5SIMD2VySfGRszrlE9fromValueAFSgvp',
        's:17RealityFoundation17FromToByAnimationVAAs5SIMD3VySfGRszrlE7byValueAFSgvp',
        's:17RealityFoundation17FromToByAnimationVAAs5SIMD3VySfGRszrlE7toValueAFSgvp',
        's:17RealityFoundation17FromToByAnimationVAAs5SIMD3VySfGRszrlE9fromValueAFSgvp',
        's:17RealityFoundation17FromToByAnimationVAAs5SIMD4VySfGRszrlE7byValueAFSgvp',
        's:17RealityFoundation17FromToByAnimationVAAs5SIMD4VySfGRszrlE7toValueAFSgvp',
        's:17RealityFoundation17FromToByAnimationVAAs5SIMD4VySfGRszrlE9fromValueAFSgvp',
    ],
    'RealityKit copied transform frames': [
        's:17RealityFoundation16SampledAnimationVA2A9TransformVRszrlE6framesSayAEGvp',
    ],
    'RealityKit joint name and channel round trip': [
        's:17RealityFoundation17FromToByAnimationVA2A15JointTransformsVRszrlE10jointNames4name15isScaleAnimated0l8RotationN00l11TranslationN04from2to2by8duration6timing0L8Additive10bindTarget10blendLayer10repeatMode8fillMode9trimStart7trimEnd12trimDuration6offset5delay5speedACyAEGSaySSG_SSS3bAESgA1_A1_SdAA0F14TimingFunctionVSbAA04BindX0OSgs5Int32VAA0F10RepeatModeOAA0F8FillModeVSdSgA13_A13_S2dSftcfc',
        's:17RealityFoundation17FromToByAnimationVA2A15JointTransformsVRszrlE10jointNamesSaySSGvp',
        's:17RealityFoundation17FromToByAnimationVA2A15JointTransformsVRszrlE15isScaleAnimatedSbvp',
        's:17RealityFoundation17FromToByAnimationVA2A15JointTransformsVRszrlE18isRotationAnimatedSbvp',
        's:17RealityFoundation17FromToByAnimationVA2A15JointTransformsVRszrlE21isTranslationAnimatedSbvp',
    ],
    'RealityKit blend shape names and empty array': [
        's:17RealityFoundation17FromToByAnimationVA2A17BlendShapeWeightsVRszrlE11weightNames4name4from2to2by8duration6timing10isAdditive10bindTarget10blendLayer10repeatMode04fillY09trimStart7trimEnd12trimDuration6offset5delay5speedACyAEGSaySSG_SSAESgA2ZSdAA0F14TimingFunctionVSbAA04BindU0OSgs5Int32VAA0f6RepeatY0OAA0f4FillY0VSdSgA10_A10_S2dSftcfc',
        's:17RealityFoundation17FromToByAnimationVA2A17BlendShapeWeightsVRszrlE11weightNamesSaySSGvp',
    ],
    'Spatial double angle functions': [
        's:7Spatial3cosySdSo7SPAngleaF',
        's:7Spatial3sinySdSo7SPAngleaF',
        's:7Spatial3tanySdSo7SPAngleaF',
        's:7Spatial4coshySdSo7SPAngleaF',
        's:7Spatial4sinhySdSo7SPAngleaF',
        's:7Spatial4tanhySdSo7SPAngleaF',
    ],
    'Spatial float angle functions': [
        's:7Spatial3cosySfSo12SPAngleFloataF',
        's:7Spatial3sinySfSo12SPAngleFloataF',
        's:7Spatial3tanySfSo12SPAngleFloataF',
        's:7Spatial4coshySfSo12SPAngleFloataF',
        's:7Spatial4sinhySfSo12SPAngleFloataF',
        's:7Spatial4tanhySfSo12SPAngleFloataF',
    ],
    'SwiftUI four gradient host sizes': [
        's:7SwiftUI14LinearGradientV6colors10startPoint03endG0ACSayAA5ColorVG_AA04UnitG0VAKtcfc',
        's:7SwiftUI14RadialGradientV6colors6center11startRadius03endH0ACSayAA5ColorVG_AA9UnitPointV14CoreFoundation7CGFloatVAOtcfc',
        's:7SwiftUI15AngularGradientV6colors6center5angleACSayAA5ColorVG_AA9UnitPointVAA5AngleVtcfc',
        's:7SwiftUI18EllipticalGradientV6colors6center19startRadiusFraction03endhI0ACSayAA5ColorVG_AA9UnitPointV14CoreFoundation7CGFloatVAOtcfc',
    ],
    'SwiftUI mesh gradient copy and writeback': [
        's:7SwiftUI12MeshGradientV13smoothsColorsSbvp',
        's:7SwiftUI12MeshGradientV5width6height6points6colors10background13smoothsColors10colorSpaceACSi_SiSays5SIMD2VySfGGSayAA5ColorVGAPSbAA0D0V0oM0Vtcfc',
        's:7SwiftUI12MeshGradientV5widthSivp',
        's:7SwiftUI12MeshGradientV6heightSivp',
        's:7SwiftUI12MeshGradientV9LocationsO2eeoiySbAE_AEtFZ',
        's:7SwiftUI12MeshGradientV9LocationsO6pointsyAESays5SIMD2VySfGGcAEmF',
        's:7SwiftUI12MeshGradientV9locationsAC9LocationsOvp',
    ],
    'SwiftUI document button source constructors': [
        's:7SwiftUI17NewDocumentButtonVA2A4TextVRszrlE_11contentType07prepareD3URLACyAEGqd___07UniformH11Identifiers6UTTypeV10Foundation0J0VSgyYaKctcSyRd__lufc',
        's:7SwiftUI17NewDocumentButtonVA2A4TextVRszrlE_11contentType6sourceACyAEGqd___07UniformH11Identifiers6UTTypeVSgAA0D14CreationSourceVtcSyRd__lufc',
        's:7SwiftUI17NewDocumentButtonVA2A4TextVRszrlE_11contentType6source_ACyAEGAESg_07UniformH11Identifiers6UTTypeVAA0D14CreationSourceV10Foundation3URLVSgyYaKctcfc',
        's:7SwiftUI17NewDocumentButtonVA2A4TextVRszrlE_11contentTypeACyAEGAESg_07UniformH11Identifiers6UTTypeVSgtcfc'],
    'SwiftUI progress labels timer range and release': [
        's:7SwiftUI6ButtonVA2A5LabelVyAA4TextVAA5ImageVGRszrlE_06systemF04role6actionACyAJGqd___SSAA0C4RoleVSgyyScMYcctcSyRd__lufc',
        's:7SwiftUI22ContentUnavailableViewVA2A5LabelVyAA4TextVAA5ImageVGRszAGSgRs_AA05EmptyE0VRs0_rlE_06systemH011descriptionACyAjkMGqd___SSAKtcSyRd__lufc',
        's:7SwiftUI5LabelVA2A4TextVRszAA5ImageVRs_rlE_06systemE0ACyAeGGqd___SStcSyRd__lufc',
        's:7SwiftUI12ProgressViewVA2A05EmptyD0VRszAA011DefaultDateC5LabelVRs_rlE13timerInterval10countsDownACyAeGGSNy10Foundation0G0VG_Sbtcfc',
        's:7SwiftUI12ProgressViewV5value5totalACyAA05EmptyD0VAGGqd__Sg_qd__tcAGRszAGRs_SBRd__lufc',
        's:7SwiftUI12ProgressViewV5value5total5label17currentValueLabelACyxq_Gqd__Sg_qd__xyXEq_yXEtcSBRd__lufc',
        's:7SwiftUI9ShareLinkVAAs5NeverORs_AERs0_AA07DefaultcD5LabelVRs1_rlE_4item7subject7messageACys15CollectionOfOneVySSGA2eGGqd___SSAA4TextVSgAQtcAMRszSyRd__lufc'],
    'SwiftUI bound toggle update and callback release': [
        's:7SwiftUI6ToggleV4isOn5labelACyxGAA7BindingVySbG_xyXEtcfc'],
    'cross-framework enum metadata and values': [
        'c:@E@AVAssetExportSessionStatus@AVAssetExportSessionStatusCompleted',
        'c:@E@AVAudioSessionErrorCode@AVAudioSessionErrorCodeBadParam',
        'c:@E@CHHapticEngineStoppedReason@CHHapticEngineStoppedReasonGameControllerDisconnect',
        'c:@E@CTLineBreakMode@kCTLineBreakByTruncatingTail', 'c:@E@MTRAccessControlChangeType@MTRAccessControlChangeTypeAdded',
        'c:@E@CNAuthorizationStatus@CNAuthorizationStatusAuthorized', 'c:@E@cp_drawable_state@cp_drawable_state_rendering'],
    'accessibility trait roundtrip and layout notification': [
        'c:@UIAccessibilityTraitButton', 'c:@UIAccessibilityTraitSelected', 'c:@UIAccessibilityTraitNone',
        'c:@GCKeyCodeKeyA', 'c:@F@UIAccessibilityIsVoiceOverRunning', 'c:@UIAccessibilityLayoutChangedNotification',
        'c:@F@UIAccessibilityPostNotification', 'c:objc(cs)UIAccessibilityElement(py)accessibilityTraits',
        'c:objc(cs)UIAccessibilityElement(py)accessibilityLabel', 'c:objc(cs)UIAccessibilityElement(im)initWithAccessibilityContainer:'],
    'RealityKit float animation frames and trim': [
        's:17RealityFoundation17FromToByAnimationVAASfRszrlE7byValueSfSgvp',
        's:17RealityFoundation17FromToByAnimationV8durationSdvp',
        's:17RealityFoundation17FromToByAnimationVAASfRszrlE9fromValueSfSgvp',
        's:17RealityFoundation17FromToByAnimationV4name4from2to2by8duration6timing10isAdditive10bindTarget10blendLayer10repeatMode04fillT09trimStart0V3End0V8Duration6offset5delay5speedACyxGSS_xSgA2VSdAA0F14TimingFunctionVSbAA04BindP0OSgs5Int32VAA0f6RepeatT0OAA0f4FillT0VSdSgA6_A6_S2dSftcfc',
        's:17RealityFoundation17FromToByAnimationV4nameSSvp',
        's:17RealityFoundation17FromToByAnimationVAASfRszrlE7toValueSfSgvp',
        's:17RealityFoundation17FromToByAnimationV9trimStartSdSgvp',
        's:17RealityFoundation16SampledAnimationV13frameIntervalSfvp',
        's:17RealityFoundation16SampledAnimationVAASfRszrlE6framesSaySfGvp',
        's:17RealityFoundation16SampledAnimationV6frames4name9tweenMode13frameInterval10isAdditive10bindTarget10blendLayer06repeatH004fillH09trimStart0S3End0S8Duration6offset5delay5speedACyxGSayxG_SSAA05TweenH0OSfSbAA04BindN0OSgs5Int32VAA0d6RepeatH0OAA0d4FillH0VSdSgA4_A4_S2dSftcfc'],
    'RealityKit Metal descriptors and resource ownership': [
        's:17RealityFoundation14LowLevelBufferC10DescriptorV8capacity12sizeMultipleAESi_Sitcfc',
        's:17RealityFoundation14LowLevelBufferC10descriptorA2C10DescriptorV_tKcfc',
        's:17RealityFoundation14LowLevelBufferC4read5usingSo9MTLBuffer_pSo010MTLCommandE0_p_tF',
        's:17RealityFoundation12LowLevelMeshC10DescriptorV9indexTypeSo08MTLIndexH0Vvp',
        's:17RealityFoundation12LowLevelMeshC10DescriptorV14vertexCapacity0G10Attributes0G7Layouts05indexH00K4Type08instanceH0AESi_SayAC9AttributeVGSayAC6LayoutVGSiSo08MTLIndexL0VSitcfc',
        's:17RealityFoundation12LowLevelMeshC6LayoutV11bufferIndex0G6Offset0G6Stride12stepFunction0K4RateAESi_S2iSo013MTLVertexStepL0VSitcfc',
        's:17RealityFoundation12LowLevelMeshC6LayoutV12stepFunctionSo013MTLVertexStepH0Vvp',
        's:17RealityFoundation15LowLevelTextureC10DescriptorV11textureType11pixelFormat5width6height5depth06mipmapD5Count11arrayLength0G5Usage7swizzleAESo010MTLTextureH0V_So08MTLPixelJ0VS5iSo0tR0VSo0T15SwizzleChannelsatcfc',
        's:17RealityFoundation15LowLevelTextureC10DescriptorV11pixelFormatSo08MTLPixelH0Vvp',
        's:17RealityFoundation15LowLevelTextureC10DescriptorV7swizzleSo25MTLTextureSwizzleChannelsavp',
        's:17RealityFoundation15LowLevelTextureC10DescriptorV11textureTypeSo010MTLTextureH0Vvp',
        's:17RealityFoundation15LowLevelTextureC10DescriptorV12textureUsageSo010MTLTextureH0Vvp',
        's:17RealityFoundation15LowLevelTextureC10descriptorA2C10DescriptorV_tKcfc',
        's:17RealityFoundation15LowLevelTextureC4readSo10MTLTexture_pyF'],
    'NativeAOT enum names and raw values': [
        'c:@E@AVAudioSessionRouteChangeReason@AVAudioSessionRouteChangeReasonNewDeviceAvailable',
        'c:@E@GCDeviceBatteryState@GCDeviceBatteryStateUnknown',
        'c:@E@MTLLoadAction@MTLLoadActionClear',
        'c:@E@UIImageOrientation@UIImageOrientationRight',
        'c:@E@UIKeyboardHIDUsage@UIKeyboardHIDUsageKeyboardLeftGUI',
        'c:@E@UNNotificationActionOptions@UNNotificationActionOptionForeground'],
    'RealityKit float action': [
        's:17RealityFoundation14FromToByActionV2byxSgvp',
        's:17RealityFoundation14FromToByActionV4fromxSgvp',
        's:17RealityFoundation14FromToByActionV4from2to6timing10isAdditiveACyxGxSg_xAA23AnimationTimingFunctionVSbtcfc',
        's:17RealityFoundation14FromToByActionV10isAdditiveSbvp',
        's:17RealityFoundation14FromToByActionV2toxSgvp'],
    'SwiftUI nested content builders and release': [
        's:7SwiftUI5GroupV7contentACyxGxyXE_tcfc',
        's:7SwiftUI6ButtonV6action5labelACyxGyyc_xyXEtcfc',
        's:7SwiftUI8GroupBoxVA2A4TextVRszrlE_7contentACyAEq_Gqd___q_yXEtcSyRd__lufc',
        's:7SwiftUI4MenuV_7contentACyAA4TextVq_Gqd___q_yXEtcAFRszSyRd__lufc',
        's:7SwiftUI14NavigationLinkVA2A4TextVRszrlE_11destinationACyAEq_Gqd___q_yXEtcSyRd__lufc',
        's:7SwiftUI7SectionV7content6header6footerACyxq_q0_Gq_yXE_xyXEq0_yXEtcfc'],
    'ImageIO URL data decode and lifetime': [
        'c:@F@CGImageSourceCreateWithData', 'c:@F@CGImageSourceCreateWithURL',
        'c:@F@CGImageSourceCreateImageAtIndex', 'c:@F@CGImageSourceGetCount', 'c:@F@CGImageSourceGetTypeID'],
    'RealityKit asynchronous image source': [
        's:17RealityFoundation26ImagePresentationComponentV11imageSourceACSo07CGImageG3Refa_tYaKcfc',
        's:17RealityFoundation26ImagePresentationComponentV06screenC9Dimensions5SIMD2VySfGvp'],
    'SwiftUI graphics context color matrix': [
        's:7SwiftUI11ColorMatrixV2eeoiySbAC_ACtFZ', 's:7SwiftUI11ColorMatrixVACycfc',
        's:7SwiftUI11ColorMatrixV2r1Sfvp', 's:7SwiftUI15GraphicsContextV6FilterV11colorMatrixyAeA05ColorG0VFZ'],
    'RealityKit asynchronous texture slices and ownership': [
        's:17RealityFoundation15TextureResourceC11arrayLengthSivp',
        's:17RealityFoundation15TextureResourceC6heightSivp',
        's:17RealityFoundation15TextureResourceC5widthSivp',
        's:17RealityFoundation15TextureResourceC5image8withName7optionsACSo10CGImageRefa_SSSgAC13CreateOptionsVtYaKcfc',
        's:17RealityFoundation15TextureResourceC14texture2DArray6slices5named7optionsACSaySo10CGImageRefaG_SSSgAC13CreateOptionsVtYaKFZ'],
    'RealityKit asynchronous audio resource ownership': [
        's:17RealityFoundation17AudioFileResourceC13ConfigurationV10shouldLoopSbvp',
        's:17RealityFoundation17AudioFileResourceC13configurationAC13ConfigurationVvp',
        's:17RealityFoundation17AudioFileResourceC8durations8DurationVvp',
        's:17RealityFoundation17AudioFileResourceC4from13configurationAC0B04DataV_AC13ConfigurationVtYaKcfc'],
}


def field_exercised(members, contents):
    # The executable emits a fingerprint only after reading every projected
    # value. Changing even one property invalidates that batch's evidence.
    digest = hashlib.sha256(json.dumps(members, sort_keys=True).encode()).hexdigest()
    # Old SDKs generated a string-only probe. Require the typed probe when
    # uniform type objects are present so a string receipt cannot certify them.
    suite = 'linked object fields' if any(m.startswith('UniformTypeIdentifiers.UTTypes.')
                                          for m in members.values()) else 'linked string fields'
    marker = f'{suite} {len(members)} {digest}'
    if 'macios ' + marker + ' PASS' not in contents:
        return {}
    return {'c:@' + symbol: marker for symbol in members}


def payload_exercised(members, contents, suite='Matter payloads'):
    # Only the specific batch named by the receipt can claim a successful
    # exercise. Filter factory receipts do not certify every property.
    digest = hashlib.sha256(json.dumps(members, sort_keys=True).encode()).hexdigest()
    marker = f'{suite} {len(members)} {digest}'
    if 'macios ' + marker + ' PASS' not in contents:
        return {}
    return {key: marker for key in members}


def window_exercised(obj):
    receipt = obj / 'hosting.sha256'
    if not receipt.is_file():
        return {}
    probe = obj.parent / 'WindowProbe'
    log, dll = obj / 'simulator.log', obj / 'Microsoft.visionOS.dll'
    paths = [log, dll, obj.parent / 'SwiftBridge.cs', probe / 'Program.cs',
             probe / 'Hosting.cs', probe / 'HostingOverrides.cs']
    for rid in TARGETS:
        folder = probe / 'bin/Release' / (FRAMEWORK + '-visionos') / rid
        if (folder / dll.name).read_bytes() != dll.read_bytes():
            return {}
        paths.extend([folder / 'WindowProbe.dll', obj / rid / 'WindowProbe.app/WindowProbe'])
    digest = hashlib.sha256(b''.join(hashlib.sha256(path.read_bytes()).digest() for path in paths))
    if digest.hexdigest() != receipt.read_text().strip():
        return {}
    contents = log.read_text(errors='replace')
    exercised = {key: marker for marker, ids in WINDOW_EXERCISES.items()
                 if 'macios ' + marker + ' PASS' in contents for key in ids}
    fields = obj / 'field-members.json'
    if fields.is_file():
        exercised.update(field_exercised(read(fields), contents))
    payloads = obj / 'payload-members.json'
    if payloads.is_file():
        exercised.update(payload_exercised(read(payloads), contents))
    cache = obj / 'cache-members.json'
    if cache.is_file():
        exercised.update(payload_exercised(read(cache), contents, 'Matter empty cache readers'))
    filters = obj / 'filter-members.json'
    if filters.is_file():
        exercised.update(payload_exercised(read(filters), contents, 'Core Image factories'))
    return exercised


def reason(language, row, candidate, known):
    if row['status'] in ('deprecated', 'unavailable'):
        return row['status']
    if known:
        return known
    kind = row['kind'].split('.', 1)[-1]
    if language == 'clang':
        if candidate:
            return 'macios-definition-needs-review'
        if kind in ('var', 'func', 'function', 'macro', 'enum.case', 'enum', 'struct', 'typedef', 'typealias', 'union'):
            return 'no-audited-' + kind + '-mapping'
        return 'no-audited-objc-mapping'
    declaration = row['declaration']
    if ' async' in declaration:
        return 'unselected-async'
    if '@escaping' in declaration or (' -> ' in declaration and ') -> ' in declaration.rpartition(')')[0]):
        return 'unselected-closure'
    if row.get('generic'):
        return 'unselected-generic'
    return 'no-swift-projection'


def verify_swift_inventory(inventory, metadata):
    if inventory.get('managedExportsSHA256') != hashlib.sha256(metadata).hexdigest():
        raise ValueError('Swift inventory and managed exports differ. Run visionos/swift_audit.py before reporting.')


def mappings(obj, rid, headers, modules):
    swift = read(obj / rid / 'swift-inventory.json')
    verify_swift_inventory(swift, (obj / 'swift-exports.json').read_bytes())
    if (headers['minimum'], swift['minimum'], swift['target'], swift['sdk']) != (
            MINIMUM, MINIMUM, TARGETS[rid][1], headers['sdk']):
        raise ValueError('Rebuild mismatching projection inputs for ' + rid)
    exports, gaps = {}, {}
    for row in headers['symbols']:
        key = 'clang', row['framework'], row['id']
        if row.get('exports'):
            exports[key] = row['exports']
        if row.get('unboundReason'):
            gaps[key] = row['unboundReason']
    aliases = {}
    for label, spec in modules.items():
        for module in (spec.get('module', label), *spec.get('index', [])):
            aliases[module] = label
    for key, item in swift['bound'].items():
        module, precise = key.split(':', 1)
        exports['swift', module, precise] = [item['managed']]
    for key, item in swift['notGenerated'].items():
        module, precise = key.split(':', 1)
        gaps['swift', module, precise] = item['reason']
    return exports, gaps, aliases


def match_key(lang, module, precise, aliases, reexports):
    if lang == 'swift':
        module = aliases.get(module, module)
    else:
        for owner, mappings in reexports.items():
            for name, definition in mappings.items():
                if module != definition['import'].split('/')[0]:
                    continue
                if definition.get('kind') == 'enum' and precise.startswith('c:@E@' + name + '@'):
                    return lang, owner, precise
                if precise.startswith('c:objc(pl)' + name + '(') or precise in (
                        'c:objc(pl)' + name, 'c:@E@' + name):
                    return lang, owner, precise
    return lang, module, precise


def classify(lang, row, names, proof, access, candidate, known):
    if not names:
        return dict(state='unmapped', reason=reason(lang, row, candidate, known))
    if row['status'] in ('unavailable', 'deprecated'):
        return dict(state='review', managed=names, reason='availability-' + row['status'])
    if access:
        return dict(state='restricted', managed=names, reason=access['kind'])
    if proof:
        return dict(state='simulator-tested', managed=names, marker=proof)
    return dict(state='generated', managed=names)


def summary_text(totals):
    lines = ['# visionOS SDK 公开符号覆盖', '',
             '按目标、语言和模块分别统计，每行只计可用或带最低版本要求的符号。'
             '同一声明可能在不同模块重导出，也可能同时出现在 Clang 和 Swift 中。请勿跨行累加。', '',
             '“仅生成”指已有绑定和产物审计证据，尚无对应的逐符号模拟器运行记录。'
             '“模拟器已测”只说明探针触发了对应路径。真机仅验证发布产物。'
             '“受限”指存在访问限制的映射。以上三类互斥。', '',
             '每个目标旁的 JSONL 文件列出公开符号 ID、引入版本、托管名称或缺口原因。'
             '完整原因计数见 [summary.json](summary.json)。']
    for rid, info in totals.items():
        lines.extend(['', f"## [{rid}]({rid}.jsonl) · SDK {info['sdk']} ({info['build']})", ''])
        rows = list(info['summary'].items()) + sorted(info['byModule'].items())
        lines.extend(['| 语言或模块 | 可用 | 仅生成 | 模拟器已测 | 受限 | 未映射 | 最常见缺口 |',
                      '| --- | ---: | ---: | ---: | ---: | ---: | --- |'])
        for module, data in rows:
            if 'empty' in data:
                continue
            counts = Counter(data['eligible'])
            if not sum(counts.values()):
                continue
            if counts.keys() - {'generated', 'simulator-tested', 'restricted', 'unmapped'}:
                raise ValueError('Unexpected eligible state for ' + module)
            reasons = data['missingReasons']
            if sum(reasons.values()) != counts['unmapped']:
                raise ValueError('Missing reason counts for ' + module)
            top = max(reasons, key=reasons.get) if reasons and counts['unmapped'] else ''
            label = f'{top} ({reasons[top]})' if top else ''
            lines.append(f"| {module} | {sum(counts.values())} | {counts['generated']} | "
                         f"{counts['simulator-tested']} | {counts['restricted']} | {counts['unmapped']} | {label} |")
    return '\n'.join(lines) + '\n'


def fingerprint(symbols):
    # Freeze IDs and availability, independent of managed support and compiler order.
    data = [(key, item['status'], item['introduced']) for key, item in sorted(symbols.items())]
    return hashlib.sha256(json.dumps(data, separators=(',', ':')).encode()).hexdigest()


def compare(previous, current):
    for rid, snapshot in previous.items():
        graph = current.get(rid, {})
        if graph != snapshot:
            old, new = snapshot['modules'], graph.get('modules', {})
            changed = sorted(k for k in old.keys() | new.keys() if old.get(k) != new.get(k))
            raise ValueError(f'SDK index changed for {rid}. Review build and modules: {changed[:12]}')
    if current.keys() != previous.keys():
        raise ValueError('SDK target list changed')


def report(index, obj, output, *, record=False):
    jobs, catalog = read(index / 'modules.json'), read(obj / 'inventory.json')
    spec = read(HERE / 'swift/platform.json')
    reexports = read(obj.parent / 'reexports.json')
    host = read(obj / 'host/coverage.json')
    candidates = {(r['framework'], r['owner'] + '.' + r['selector'], r['isStatic'])
                  for r in read(obj / 'candidates.json')}
    tested = {'clang': {**exercised(obj), **scene_exercised(obj)},
              'swift': probe_exercised(obj, 'storage', 'StorageProbe', STORAGE_EXERCISES)}
    for key, marker in window_exercised(obj).items():
        tested['clang' if key.startswith('c:') else 'swift'][key] = marker
    output.mkdir(exist_ok=True, parents=True)
    totals, snapshot = {}, {}
    for rid in TARGETS:
        exports, gaps, aliases = mappings(obj, rid, catalog[rid], spec)
        specializations = {k: d['specialization'] for k, d in
                           read(obj / rid / 'swift-inventory.json')['boundDeclarations'].items()
                           if 'specialization' in d}
        peer, = (target for target in TARGETS if target != rid)
        peer_jobs = {(j['language'], j['module']) for j in jobs if j['target'] == peer and not j.get('empty')}
        jobs_for_target = [j for j in jobs if j['target'] == rid]
        if not jobs_for_target or any(j.get('error') or (j['sdk'], j['minimum'], j['triple']) !=
                                      (catalog[rid]['sdk'], MINIMUM, TARGETS[rid][1]) for j in jobs_for_target):
            raise ValueError('Refresh incomplete or mismatching SDK index for ' + rid)
        modules = {}
        snapshot[rid] = dict(build=jobs_for_target[0]['build'], sdk=catalog[rid]['sdk'], modules=modules)
        by_module, matched = {}, set()
        path = output / (rid + '.jsonl')
        temp = path.with_suffix('.tmp')
        with temp.open('w') as stream:
            for job in jobs_for_target:
                lang, module = job['language'], job['module']
                label = lang + '/' + module
                if label in modules or job['build'] != snapshot[rid]['build']:
                    raise ValueError('Duplicate module or inconsistent SDK build at ' + label)
                if 'empty' in job:
                    modules[label] = 'empty'
                    by_module[lang + '/' + module] = {'empty': job['empty']}
                    continue
                graph = read(index / rid / lang / (module + '.json'))
                if dict(**graph['source'], counts=graph['counts']) != job:
                    raise ValueError('Mixed SDK inputs at ' + str(job))
                modules[label] = fingerprint(graph['symbols'])
                other = (read(index / peer / lang / (module + '.json'))['symbols']
                         if (lang, module) in peer_jobs else {})
                counts, eligible, reasons, missing = Counter(), Counter(), Counter(), Counter()
                for precise, row in graph['symbols'].items():
                    key = match_key(lang, module, precise, aliases, reexports)
                    if key in exports:
                        matched.add(key)
                    access = host['members'].get(key[1] + ':' + precise, {}).get('targets', {}).get(rid, {}).get('access')
                    proof = tested[lang].get(precise) if TARGETS[rid][0] == 'xrsimulator' else None
                    candidate = (module, row['name'], '.type.' in row['kind']) in candidates
                    result = classify(lang, row, exports.get(key), proof, access, candidate, gaps.get(key))
                    if lang == 'clang' and module == 'CoreMIDI' and precise.startswith('c:@kMIDIProperty') and key in exports:
                        result['requiresClient'] = 'CoreMIDI.MidiClient'
                    if lang == 'swift' and key in exports and key[1] + ':' + precise in specializations:
                        result['specialization'] = specializations[key[1] + ':' + precise]
                    peer_status = other.get(precise, {}).get('status', 'absent')
                    if peer_status not in ('available', 'introduced-later'):
                        result['otherTarget'] = peer_status
                    counts[result['state']] += 1
                    if row['status'] in ('available', 'introduced-later'):
                        eligible[result['state']] += 1
                        if 'reason' in result:
                            reasons[result['reason']] += 1
                        if result['state'] == 'unmapped':
                            missing[result['reason']] += 1
                    stream.write(json.dumps(dict(module=module, language=lang, id=precise,
                                                 name=row['name'], kind=row['kind'], availability=row['status'],
                                                 introduced=row['introduced'], **result), ensure_ascii=False) + '\n')
                by_module[lang + '/' + module] = dict(all=counts, eligible=eligible, reasons=reasons, missingReasons=missing)
        temp.replace(path)
        unmatched = sorted(exports.keys() - matched)
        summary = {}
        for lang in ('clang', 'swift'):
            group = [r for name, r in by_module.items() if name.startswith(lang + '/') and 'empty' not in r]
            counts = {field: sum((r[field] for r in group), Counter()) for field in ('all', 'eligible', 'reasons', 'missingReasons')}
            summary[lang] = counts
            print(rid, lang, sum(counts['eligible'].values()), 'eligible module entries', dict(counts['eligible']))
        print(rid, len(unmatched), 'audited exports outside full index')
        totals[rid] = dict(sdk=catalog[rid]['sdk'], build=jobs_for_target[0]['build'], summary=summary,
                           byModule=by_module, outsideIndex=unmatched)
    (output / 'summary.json').write_text(json.dumps(totals, sort_keys=True, indent=2) + '\n')
    if any(t['outsideIndex'] for t in totals.values()):
        raise ValueError('Review audited mappings missing from the full index in summary.json')
    if record:
        BASELINE.write_text(json.dumps(snapshot, sort_keys=True, indent=2) + '\n')
    else:
        compare(read(BASELINE), snapshot)
    (output / 'summary.md').write_text(summary_text(totals))
    return totals


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, default=OUTPUT)
    parser.add_argument('--obj', type=Path, required=True, help='macios visionos/obj after successful check.py')
    parser.add_argument('--output', type=Path, default=OUTPUT / 'coverage')
    parser.add_argument('--record-index', action='store_true', help='Pin reviewed SDK IDs after an Xcode upgrade')
    args = parser.parse_args()
    report(args.index, args.obj.resolve(), args.output, record=args.record_index)
