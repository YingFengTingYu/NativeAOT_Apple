"""Lower supported Swift declarations to typed C# imports and Swift-ABI entry points."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import re

import numerics
import foundation_keys
import menu_builders
import value_bindings
import mesh_inputs
import placeholder
import visual_effects
import focus
import triggers
import environment
import preferences
import view_tasks
import tuple_result
import view_protocols as ui
from symbols import KINDS, MEMBERS, identifier, version

HERE = Path(__file__).resolve().parent
SCALARS = {'CGFloat': 'double', 'Int': 'nint', 'UInt': 'nuint', 'Double': 'double', 'Float': 'float',
           'Int8': 'sbyte', 'UInt8': 'byte', 'Int16': 'short', 'UInt16': 'ushort',
           'Int32': 'int', 'UInt32': 'uint', 'Int64': 'long', 'UInt64': 'ulong'}
SPECIAL = {'Bool': 'bool', 'String': 'string', 'String?': 'string?', 'UUID': 'global::System.Guid', 'Void': 'void', '()': 'void'}
LINE_ENUMS = {'CoreGraphics.CGLineCap', 'CoreGraphics.CGLineJoin'}
OPTIONAL_SCALARS = {t + '?' for t in (*SCALARS, 'Bool')}
METRIC_TYPES = {'UnitLength': 'UnitLength', **{name: 'global::SwiftBindings.Spatial.' + name
                for name in ('Size3D', 'Rect3D', 'Point3D')}}
SCENE_TYPES = {
    'UnitLength': 'UnitLength',
    'CGSize': 'global::CoreGraphics.CGSize', 'Size3D': 'global::SwiftBindings.Spatial.Size3D',
    'WindowStyle': 'IWindowStyle', 'UserDefaults': 'global::Foundation.NSUserDefaults', 'Set<String>': 'string[]',
}
RANGES = {f'{kind}<{scalar}>': (kind, scalar)
          for kind in ('ClosedRange', 'PartialRangeFrom', 'PartialRangeThrough') for scalar in ('Int', 'Double')}


# The Swift importer redirects the four Clang printing constants to
# UIPrintError.Code. Keep the original USR and expose its integer value.
PRINT_CODES = {
    'UIPrintJobFailedError': 'jobFailed',
    'UIPrintNoContentError': 'noContent',
    'UIPrintingNotAvailableError': 'notAvailable',
    'UIPrintUnknownImageFormatError': 'unknownImageFormat',
}


# SDK globals and signature aliases share the following widths. Swift must accept
# each expression directly as the concrete result, without a numeric cast.
CONSTANT_ALIASES = {
    name: scalar for scalar, names in {
        'Double': 'CFTimeInterval CLLocationDegrees CLLocationDistance TimeInterval',
        'Int32': (
            'CMBufferQueueTriggerCondition CMPersistentTrackID CVReturn MIDIUniqueID OSStatus '
            'PHAssetResourceDataRequestID PHImageRequestID PHLivePhotoRequestID'),
        'Int64': 'AUEventSampleTime',
        'Int8': 'CMTextJustificationValue',
        'UInt16': 'CGFontIndex MIDIUInteger14',
        'UInt32': (
            'AudioCodecPropertyID AudioConverterPropertyID AudioFilePropertyID '
            'AudioFileStreamPropertyID AudioFileTypeID AudioFormatPropertyID AudioQueueParameterID '
            'AudioQueuePropertyID AudioServicesPropertyID AudioUnitParameterID AudioUnitPropertyID '
            'AudioUnitScope CFStringEncoding CMAttachmentMode CMAudioCodecType '
            'CMAudioFormatDescriptionMask CMBlockBufferFlags CMClosedCaptionFormatType CMMediaType '
            'CMMetadataFormatType CMMuxedStreamType CMPixelFormatType CMSubtitleFormatType '
            'CMTextDisplayFlags CMTextFormatType CMTimeCodeFormatType CMVideoCodecType '
            'MIDIUInteger28 OSType SystemSoundID'),
        'UInt64': 'NSTextCheckingTypes',
        'UInt8': 'MIDICIDeviceID MIDIChannelNumber MIDIUInteger2 MIDIUInteger4 MIDIUInteger7',
    }.items() for name in names.split()
}


# These are type identities. The generated bridge checks both argument
# and result types with the target Swift compiler, without numeric casts.
SIGNATURE_ALIASES = {
    **CONSTANT_ALIASES,
    **{name: scalar for scalar, names in {
        'Float': 'Float32 AudioUnitParameterValue AudioQueueParameterValue',
        'Double': ('Float64 AVMusicTimeStamp CLLocationSpeed CLLocationDirection CLLocationAccuracy '
                   'CLLocationDirectionAccuracy CLLocationSpeedAccuracy CFAbsoluteTime'),
        'Int': 'CFIndex CMItemCount CMItemIndex AVAudioNodeBus',
        'UInt': 'CFTypeID CFOptionFlags CFHashCode',
        'Int32': 'AudioUnitSampleType',
        'Int64': 'AVAudioFramePosition',
        'UInt32': ('FourCharCode AudioUnitElement AVAudioFrameCount AVAudioChannelCount AVAudioPacketCount '
                   'AudioFormatID AudioFormatFlags AudioChannelLabel AudioChannelLayoutTag MIDIObjectRef '
                   'MIDIEndpointRef MIDIEntityRef MIDIDeviceRef MIDIPortRef MIDIClientRef MIDIThruConnectionRef'),
        'UInt64': 'MIDITimeStamp',
    }.items() for name in names.split()},
}


def sdk_scalars(rows, types):
    # A same-named nested nominal type or app type cannot acquire a platform ABI.
    names = {t.rstrip('?') for row in rows for t in (*row.get('parameters', ()), row.get('result', ''))}
    aliases = {}
    for name in sorted((names & SIGNATURE_ALIASES.keys()) - set(types)):
        aliases[name] = SIGNATURE_ALIASES[name]
        aliases[name + '?'] = SIGNATURE_ALIASES[name] + '?'
    return aliases


def check_sdk_scalars(aliases):
    return [f'private func _checkSDK{name}(_ x: {name}, _ y: {scalar}) -> ({scalar}, {name}) {{ (x, y) }}'
            for name, scalar in sorted(aliases.items()) if not name.endswith('?')]


def sdk_constant(row):
    if (row['kind'] != 'var' or row['generic'] or len(row['path']) != 1
            or row['parameters'] or not re.fullmatch(r'[A-Za-z]\w*', row['name'], re.ASCII)):
        return False
    name, typ = row['name'], row['result']
    return ((typ in SCALARS or typ in CONSTANT_ALIASES or typ in ('String', 'CFString', 'Bool'))
            and row['declaration'] in (f'let {name}: {typ}', f'var {name}: {typ} {{ get }}'))


def native_not_found(module, row):
    # Foundation also exports a Swift-native NSNotFound. A qualified Swift
    # expression resolves to the overlay's getter, never the C declaration.
    return (module == 'Foundation' and row.get('constant_type') == 'Int'
            and row['name'] == 'NSNotFound' and row['id'] == 'c:@NSNotFound')


def metal_stride(module, row):
    return (module == 'Metal' and row.get('constant_type') == 'Int'
            and row['name'] in ('MTLAttributeStrideStatic', 'MTLBufferLayoutStrideDynamic')
            and row['id'] == 'c:@' + row['name'])


def dispatch_macro(module, row):
    return (module == 'Dispatch' and row.get('constant_type') in ('Int32', 'UInt32', 'UInt64')
            and row['id'] == 'c:@macro@' + row['name'] and row['name'].startswith('DISPATCH_'))


def constant_value(module, row, callee):
    typ, name = row['constant_type'], row['name']
    if typ == 'CFString':
        return f'({callee} as String)'
    if module == 'UIKit' and name in PRINT_CODES and typ == 'Int':
        return f'UIKit.UIPrintError.Code.{PRINT_CODES[name]}.rawValue'
    # Swift's replacement for DISPATCH_TIME_NOW evaluates a clock.
    # Read the SDK's integer macros directly, including both sentinels.
    if dispatch_macro(module, row) or metal_stride(module, row) or native_not_found(module, row):
        return f'VSBSDKConstants.vsb_{name}()'
    return callee


def pascal(value):
    return value[:1].upper() + value[1:]


def labels(row):
    if row.get('web_call'):
        return ['_'] * len(row['parameters'])
    if row.get('visible_ids'):
        return ['threshold', '_']
    if row.get('menu_builder'):
        return ['_'] * len(row['parameters'])
    if row.get('destination_type'):
        return ['destination']
    if 'preview_fields' in row or row.get('focus_value'):
        return ['_'] * len(row['parameters'])
    if row.get('component_pair'):
        return ['_', '_']
    if row.get('drag_item') or row.get('transfer'):
        return ['_'] * len(row['parameters'])
    if row.get('preference'):
        return ['_'] * len(row['parameters'])
    if row.get('size_range'):
        return ['_', '_']
    if row.get('size_change') or row.get('scroll_geometry') or row.get('environment_setting'):
        return ['_']
    if row.get('rotor'):
        return ['_', 'textRanges' if row['parameters'][1] == 'RotorRanges' else 'entries']
    if row.get('coding') == 'EncodeJson':
        return []
    text = row['path'][-1].partition('(')[2].rstrip(')')
    result = text.rstrip(':').split(':') if text else []
    return result[1:] if row.get('scroll_id_type') or row.get('scroll_text_id') else result


OPERATORS = {'+': 'Add', '-': 'Subtract', '*': 'Multiply', '/': 'Divide',
             '==': 'AreEqual', '<': 'LessThan', '>': 'GreaterThan',
             '<=': 'LessThanOrEqual', '>=': 'GreaterThanOrEqual', '+=': 'AddAssign', '-=': 'SubtractAssign',
             '*=': 'MultiplyAssign', '/=': 'DivideAssign'}


def lower_entity(row):
    decl = row['declaration'].strip()
    actor = '@MainActor @preconcurrency '
    if row['name'] == 'Entity.init(components:)' and row['kind'] == 'init':
        if (row['parameters'] == ['[any Component]']
                and decl == actor + 'convenience init(components: [any Component])'):
            return dict(row, parameters=['IComponent[]'], component_list=True)
        if (row['parameters'] == ['repeat each T'] and decl == actor +
                'convenience init<each T>(components: repeat each T) where repeat each T : Component'):
            return dict(row, parameters=['IComponent', 'IComponent'], generic=False, component_pair=True)
    if row['kind'] != 'property':
        return row
    name = row['path'][-1]
    types = {'accessibilityLabelKey': 'LocalizedStringResource?', 'accessibilityValue': 'LocalizedStringResource?',
             'accessibilityTraits': 'UIAccessibilityTraits'}
    if (name not in types or row['result'] != types[name] or
            decl != actor + f'var {name}: {types[name]} {{ get set }}'):
        return row
    if name == 'accessibilityTraits':
        return dict(row, result='UInt64', accessibility_traits=True)
    return dict(row, entity_resource=True)


def raw_operands(rows, types):
    # An associated type depends on the owner. Never infer one global
    # RawValue width from a spelling shared by unrelated overloads.
    candidates = defaultdict(set)
    for row in rows:
        if (row['kind'] != 'init' or row['status'] not in ('available', 'introduced-later')
                or owner_name(row) not in types or row['path'][-1] != 'init(rawValue:)'):
            continue
        if len(row['parameters']) == 1 and row['declaration'] == 'init(rawValue: ' + row['parameters'][0] + ')':
            candidates[owner_name(row)].add(row['parameters'][0])
    return {name: next(iter(values)) for name, values in candidates.items() if len(values) == 1 and values <= SCALARS.keys()}


def concrete_operands(row, owner, raw):
    signature = [*row['parameters'], row['result']]
    if ('Self.RawValue' not in signature or owner not in raw or row['generic'] or
            any(t not in ('Self', 'Self.RawValue', 'Void', '()') for t in signature)):
        return row
    aliases = {'Self': owner, 'Self.RawValue': raw[owner]}
    return dict(row, parameters=[aliases.get(t, t) for t in row['parameters']],
                result=aliases.get(row['result'], row['result']))


def lower_operator(row):
    op = row['path'][-1].split('(')[0]
    if op not in OPERATORS or len(row['parameters']) not in (1, 2):
        return row
    mutating = OPERATORS[op].endswith('Assign')
    if mutating != ('inout' in row['declaration'].split()):
        # The declaration spells the first argument as "lhs: inout Type".
        return row
    if mutating and not re.search(r'\(\w+: inout \w+,', row['declaration']):
        return row
    api = OPERATORS[op] if len(row['parameters']) == 2 else {'+': 'UnaryPlus', '-': 'Negate'}.get(op)
    if not api:
        return row
    return dict(row, kind='type.method', operator=op, mutating_operand=mutating,
                declaration=row['declaration'].replace('inout ', '', 1),
                path=[*row['path'][:-1], row['path'][-1].replace(op, api, 1)])


def lower_case(row, owner):
    # Associated values have no functionSignature. Check declaration labels
    # against the symbol path. Defaults never cross the ABI: callers supply
    # every argument, including explicit nil and infinity.
    spelling = row['declaration'].strip().partition('(')
    if not spelling[1]:
        return dict(row, kind='type.property', result=owner)
    if not spelling[2].endswith(')'):
        return row
    args = spelling[2][:-1].split(', ')
    names = labels(row)
    if len(names) != len(args):
        return row
    params = []
    for name, arg in zip(names, args):
        label, _, payload = arg.rpartition(': ')
        if (label or '_') != name or (label and not re.fullmatch(r'[A-Za-z]\w*', label)):
            return row
        payload, eq, default = payload.partition(' = ')
        if eq and not re.fullmatch(r'nil|\.infinity|-?\d+(?:\.\d+)?', default):
            return row
        base = payload.removesuffix('?')
        if not (base in numerics.TYPES or value_array(base) or array_element(base)
                or re.fullmatch(r'[A-Za-z]\w*(?:\.[A-Za-z]\w*)*', base)):
            return row
        params.append(payload)
    return dict(row, kind='type.method', result=owner, parameters=params, associated_case=True)


def value_array(t):
    # Arrays of scalar lanes are never passed through the retained-object list.
    if not t.startswith('[') or not t.endswith(']'):
        return None
    element = t[1:-1]
    if element == 'UUID' or element in numerics.TYPES or element in SCALARS:
        return element
    return None


def write_array(element, code):
    if element == 'UUID':
        return f'vsbCopyIdentifiers({code})'
    if element in SCALARS:
        return (f'vsbCopyValues({code}, MemoryLayout<{element}>.stride) {{ item, p in '
                f'p.storeBytes(of: item, as: {element}.self) }}')
    scalar = numerics.scalar(element)
    count = numerics.TYPES[element][1]
    size = count * (8 if scalar in ('Double', 'Int') else 4)
    return (f'vsbCopyValues({code}, {size}) {{ item, p in '
            f'let output = p.bindMemory(to: {scalar}.self, capacity: {count}); '
            + numerics.write(element, 'item') + ' }')


def lower_sets(row, types):
    # Keep the platform's native equality and hashing rules. A set of
    # wrappers cannot use C# reference identity to deduplicate input.
    if row['generic'] or row.get('shared_settings') or row.get('view_sets') or row.get('tracking_set'):
        return row
    def array(t):
        match = re.fullmatch(r'Set<([A-Za-z]\w*(?:\.[A-Za-z]\w*)*)>(\??)', t)
        if not match or (match[1] not in types and match[1] != 'String'):
            return t
        return f'[{match[1]}]{match[2]}'
    args = [array(t) for t in row['parameters']]
    changed = tuple(i for i, t in enumerate(args) if t != row['parameters'][i])
    result = array(row['result'])
    if changed or result != row['result']:
        return dict(row, parameters=args, result=result, set_inputs=changed, set_result=result != row['result'])
    return row


def convert_collection(expression, destination, optional):
    return (f'({expression}).map {{ Swift.{destination}($0) }}' if optional else
            f'Swift.{destination}({expression})')


def array_element(typ):
    if typ.removesuffix('?') in OBJC_ARRAYS:
        return None
    match = re.fullmatch(r'\[([A-Za-z]\w*(?:\.[A-Za-z]\w*)*)\]\??', typ)
    return match[1] if match else None


# Both SDKs must accept K(rawValue: String) -> K and K.rawValue -> String.
OPTION_KEYS = frozenset((
    'AVContentKeySessionServerPlaybackContextOption AVMetadataExtraAttributeKey CIContextOption '
    'CIImageAutoAdjustmentOption CIImageOption CIImageRepresentationOption FileAttributeKey '
    'HTTPCookiePropertyKey MAFlashingLightsProcessor.OptionKey MLFeatureValue.ImageOption '
    'MLModelMetadataKey MTKTextureLoader.Option NLContextualEmbeddingKey '
    'NSAttributedString.DocumentAttributeKey NSAttributedString.DocumentReadingOptionKey '
    'NSAttributedString.Key NSKeyValueChangeKey NSTextTab.OptionKey PDFDocumentWriteOption '
    'PDFPage.ImageInitializationOption ProgressUserInfoKey SCNHitTestOption SCNPhysicsShape.Option '
    'SCNPhysicsWorld.TestOption SCNSceneSource.LoadingOption SHMediaItemProperty '
    'StringEncodingDetectionOptionsKey UIApplication.LaunchOptionsKey '
    'UIApplication.OpenExternalURLOptionsKey UIFontDescriptor.AttributeName UIImagePickerController.InfoKey '
    'UIPageViewController.OptionsKey UIPasteboard.OptionsKey URLResourceKey VNImageOption '
    'VSCheckAccessOption '
).split())
HASHABLE_MAP = '[AnyHashable : Any]'


def option_key(typ):
    key, sep, member = typ.removesuffix('?').partition(' : ')
    if sep and member == 'SwiftAny]' and key.startswith('[') and key[1:] in OPTION_KEYS:
        return key[1:]
    return None


def map_value(typ):
    if option_key(typ):
        return 'SwiftAny'
    match = re.fullmatch(r'\[String\s*:\s*([A-Za-z]\w*(?:\.[A-Za-z]\w*)*)\]\??', typ)
    return match[1] if match else None


def read_map(typ):
    element = map_value(typ)
    if element == 'String':
        return 'SwiftHandle.UnpackMap<string>(data)'
    return f'SwiftHandle.UnpackMap(data, static item => new {managed_name(element)}(item))'


def boxed(typ, types):
    if typ.removesuffix('?') in ('[SwiftAny]', '[String : SwiftAny]') or option_key(typ):
        return True
    if element := map_value(typ):
        return element == 'String' or element in types
    return array_element(typ) in types or typ.removesuffix('?') in types


# Only for SwiftUI.View modifiers, whose result keeps the callback alive.
FILE_ACTIONS = {
    '(URL) -> ()': ('Action<SwiftFoundationUrl>', 'openURL'),
    '(Result<URL, any Error>) -> Void': ('Action<SwiftFoundationUrl?, global::Foundation.NSError?>', 'fileResult'),
    '(Result<[URL], any Error>) -> Void': ('Action<SwiftFoundationUrl[]?, global::Foundation.NSError?>', 'fileResults'),
}
SIZE_ACTIONS = {
    'SizeChange': ('CGSize', 'sizeChanged', 'Action<global::CoreGraphics.CGSize>'),
    'SizeTransition': ('CGSize', 'sizeChanged', 'Action<global::CoreGraphics.CGSize, global::CoreGraphics.CGSize>'),
    'VolumeChange': ('Spatial.Size3D', 'volumeChanged', 'Action<global::SwiftBindings.Spatial.Size3D>'),
    'VolumeTransition': ('Spatial.Size3D', 'volumeChanged',
                         'Action<global::SwiftBindings.Spatial.Size3D, global::SwiftBindings.Spatial.Size3D>'),
}


def lower_geometry_change(row):
    if not row['generic'] or row['kind'] != 'method' or row['result'] != 'some View':
        return row
    if row['name'] == 'View.onScrollGeometryChange(for:of:action:)':
        expected = ('nonisolated func onScrollGeometryChange<T>(for type: T.Type, of transform: '
                    '@escaping (ScrollGeometry) -> T, action: @escaping (T, T) -> Void) -> some View where T : Equatable')
        if (row['parameters'] == ['T.Type', '(ScrollGeometry) -> T', '(T, T) -> Void']
                and row['declaration'].strip() == expected):
            return dict(row, parameters=['(ScrollGeometry, ScrollGeometry) -> Void'],
                        generic=False, scroll_geometry=True)
        return row
    if row['name'] == 'View.onGeometryChange(for:of:action:)':
        signature = '@preconcurrency nonisolated func onGeometryChange<T>'
        transform = '@Sendable (GeometryProxy) -> T'
        constraints, category = 'T : Equatable, T : Sendable', 'Size'
    elif row['name'] == 'View.onGeometryChange3D(for:of:action:)':
        signature = '@MainActor @preconcurrency func onGeometryChange3D<T>'
        transform = '(GeometryProxy3D) -> T'
        constraints, category = 'T : Equatable', 'Volume'
    else:
        return row
    for action, suffix in [('(T) -> Void', 'Change'), ('(T, T) -> Void', 'Transition')]:
        expected = (signature + '(for type: T.Type, of transform: @escaping ' + transform +
                    ', action: @escaping ' + action + ') -> some View where ' + constraints)
        if (row['parameters'] == ['T.Type', transform, action] and
                row['declaration'].strip().removeprefix('@export(implementation) ') == expected):
            return dict(row, parameters=[category + suffix], generic=False, size_change=True)
    return row


VIEW_QUERIES = {
    '@Sendable (ViewDimensions) -> CGFloat': ('Func<ViewDimensions, double>', 'guide'),
    '(ViewDimensions3D) -> CGFloat': ('Func<ViewDimensions3D, double>', 'depth'),
    '(CGFloat, Axis) -> CGFloat': ('Func<double, Axis, double>', 'length'),
    '() -> KeyPress.Result': ('Func<KeyPressResult>', 'key'),
    '(KeyPress) -> KeyPress.Result': ('Func<KeyPress, KeyPressResult>', 'press'),
}
# These recognizers can outlive the view when SwiftUI installs
# a drag coordinator. Keep their managed target on the view.
VIEW_LISTENERS = {
    'View.onWorldRecenter(action:)': 'WorldRecenterPhase',
    'View.onPencilDoubleTap(perform:)': 'PencilDoubleTapGestureValue',
    'View.onPencilSqueeze(perform:)': 'PencilSqueezeGesturePhase',
    'View.onDragSessionUpdated(_:)': 'DragSession',
    'View.onDropSessionUpdated(_:)': 'DropSession',
    'View.onContinuousHover(coordinateSpace:perform:)': 'HoverPhase',
}

VIEW_ACTIONS = {**{key: value[0] for key, value in VIEW_QUERIES.items()},
                '(CGPoint) -> Void': 'Action<global::CoreGraphics.CGPoint>',
                **{key: value[2] for key, value in SIZE_ACTIONS.items()},
                **{key: value[0] for key, value in FILE_ACTIONS.items()},
                '() -> Void': 'Action', '@MainActor () -> Void': 'Action',
                '(() -> Void)?': 'Action?', '((Bool) -> Void)?': 'Action<bool>?', '(Bool) -> Void': 'Action<bool>',
                '(ImmersionChangeContext, ImmersionChangeContext) -> Void': 'Action<ImmersionChangeContext, ImmersionChangeContext>'}


def equatable_modifier(row):
    # Text has value equality. Erase the result only after applying the
    # constrained overload to a concrete SwiftUI.Text receiver.
    return (row.get('required_conformance') == 's:SQ' and row['path'][0] == 'View'
            and row['declaration'].strip() in {
                'nonisolated func equatable() -> EquatableView<Self>',
                'nonisolated func animation(_ animation: Animation?) -> some View',
            })


def lower_content_builders(row):
    # A nullable view parameter can carry an AnyView value directly.
    if (row['generic'] and row['parameters'] == ['V?'] and row['result'] == 'some View'
            and re.fullmatch(r'nonisolated func \w+<V>\(_ \w+: V\?\) -> some View where V : View',
                             row['declaration'].strip())):
        return dict(row, parameters=['AnyView?'], generic=False)
    # An opaque result on the builder itself can also be erased to AnyView.
    if (row['name'] == 'View.swipeActions(edge:allowsFullSwipe:content:onPresentationChanged:)'
            and row['parameters'] == ['HorizontalEdge', 'Bool', '() -> some View', '(Bool) -> Void']
            and row['declaration'].strip() == (
                'nonisolated func swipeActions(edge: HorizontalEdge = .trailing, allowsFullSwipe: Bool = true, '
                '@ContentBuilder content: () -> some View, onPresentationChanged: @escaping (Bool) -> Void) -> some View')):
        return dict(row, parameters=['HorizontalEdge', 'Bool', 'AnyView', '(Bool) -> Void'],
                    generic=False, content_builders=(2,))
    # An opaque view result in a nonescaping builder isn't always marked generic.
    if (row['kind'] == 'method' and row['path'][0] == 'View' and row['result'] == 'some View'
            and row['parameters'][-1:] == ['() -> some View']
            and row['declaration'].count('@ContentBuilder') == 1
            and re.fullmatch(r'nonisolated func \w+\([^<>]*@ContentBuilder \w+: \(\) -> some View\) -> some View',
                             row['declaration'].strip())):
        return dict(row, parameters=row['parameters'][:-1] + ['AnyView'],
                    generic=False, content_builders=(len(row['parameters']) - 1,))
    # A synchronous, nonescaping @ContentBuilder whose only constraint is
    # Content : View can be specialized to AnyView. Never lower ToolbarContent,
    # data-dependent builders, opaque results in parameters or escaping factories.
    if (not row['generic'] or row['kind'] != 'method' or row['path'][0] != 'View'
            or row['result'] != 'some View' or '@ContentBuilder' not in row['declaration']):
        return row
    declaration = row['declaration'].strip()
    signature = re.fullmatch(r'(?:@export\(implementation\) )?(?:nonisolated )?func \w+<([\w, ]+)>'
                             r'\((.*)\) -> some View where (.+)', declaration)
    if not signature:
        return row
    names = signature[1].split(', ')
    if signature[3] != ', '.join(n + ' : View' for n in names):
        return row
    params = list(row['parameters'])
    indexes = []
    for name in names:
        closure = '() -> ' + name
        # Match the full builder argument. Type names alone lose its attributes.
        if (params.count(closure) != 1 or not re.search(
                r'(?:^|, )@ContentBuilder (?:\w+ )?\w+: \(\) -> ' + name + r'(?:, |$)', signature[2])):
            return row
        index = params.index(closure)
        indexes.append(index)
        params[index] = 'AnyView'
    if len(names) != declaration.count('@ContentBuilder'):
        return row
    return dict(row, generic=False, parameters=params, content_builders=tuple(indexes))


def lower_coding(row):
    """Expose Swift's coding requirements using Foundation JSON coders."""
    if row['generic']:
        return row
    if (row['kind'] == 'method' and row['path'][-1] == 'encode(to:)' and row['result'] == '()'
            and row['parameters'] == ['any Encoder']
            and row['declaration'].strip() == 'func encode(to encoder: any Encoder) throws'):
        return dict(row, coding='EncodeJson', parameters=[], result='String')
    if (row['kind'] == 'init' and row['path'][-1] == 'init(from:)' and row['result'] == 'Void'
            and row['parameters'] == ['any Decoder']
            and row['declaration'].strip() == 'init(from decoder: any Decoder) throws'):
        return dict(row, coding='DecodeJson', parameters=['String'])
    return row


def coding_body(kind, base):
    # A concrete proxy calls the SDK declaration directly with a live Encoder
    # or Decoder. Never serialize the object's in-memory representation.
    if kind == 'EncodeJson':
        return f'''struct Payload: Encodable {{
        let value: {base}
        func encode(to encoder: any Encoder) throws {{ try value.encode(to: encoder) }}
    }}
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.sortedKeys]
    let payload = Payload(value: vsbBorrow(me, {base}.self).value)
    return vsbCopy(String(decoding: try encoder.encode(payload), as: UTF8.self))
'''
    return f'''struct Payload: Decodable {{
        let value: {base}
        init(from decoder: any Decoder) throws {{ value = try {base}(from: decoder) }}
    }}
    let data = Data(UnsafeRawBufferPointer(start: a0, count: n0))
    return vsbRetain(try JSONDecoder().decode(Payload.self, from: data).value)
'''


ROTOR_TYPES = {
    'RotorModels': 'AccessibilityRotorItem[]',
    'RotorEntries': 'AccessibilityRotorEntry[]',
    'RotorRanges': 'AccessibilityTextRanges',
}


def lower_text_transfer(row):
    if row['kind'] != 'method' or row['path'][0] != 'View' or row['result'] != 'some View':
        return row
    name, params, decl = row['name'], row['parameters'], row['declaration'].strip()
    if name.startswith('View.reorderContainer('):
        keyed, grouped = 'itemID:' in name, 'in:' in name
        selector = ('View.reorderContainer(for:' + ('itemID:' if keyed else '') +
                    ('in:' if grouped else '') + 'isEnabled:move:)')
        generics = 'Item' + (', ItemID' if keyed else '') + (', CollectionID' if grouped else '')
        item = 'ItemID' if keyed else 'Item.ID'
        scope = 'CollectionID' if grouped else 'ReorderableSingleCollectionIdentifier'
        move = f'(ReorderDifference<{item}, {scope}>) -> ()'
        args = ['Item.Type'] + (['KeyPath<Item, ItemID>'] if keyed else [])
        args += (['CollectionID.Type'] if grouped else []) + ['Bool', move]
        key = 'itemID: KeyPath<Item, ItemID>, ' if keyed else ''
        collection = 'in collectionID: CollectionID.Type, ' if grouped else ''
        constraints = 'ItemID : Hashable, ItemID : Sendable' if keyed else 'Item : Identifiable'
        if grouped:
            constraints += ', CollectionID : Hashable, CollectionID : Sendable'
        if not keyed:
            constraints += ', Item.ID : Sendable'
        expected = (f'nonisolated func reorderContainer<{generics}>(for item: Item.Type, {key}{collection}'
                    f'isEnabled: Bool = true, move: @escaping {move}) -> some View where {constraints}')
        if name != selector or decl != expected or params != args:
            return row
        member = 'ReorderText' + ('Collections' if grouped else 'Container') + ('ByText' if keyed else '')
        return dict(row, parameters=['Bool', 'TriggerReorderGroup' if grouped else 'TriggerReorder'],
                    generic=False, transfer=member, trigger=True, reorder_group=grouped, drag_keyed=keyed, owned_trigger=1)
    if (name == 'View.dragContainerSelection(_:containerNamespace:)' and
            params == ['() -> Array<ItemID>', 'Namespace.ID?'] and
            decl == ('nonisolated func dragContainerSelection<ItemID>(_ selection: @autoclosure @escaping () -> Array<ItemID>, '
                     'containerNamespace: Namespace.ID? = nil) -> some View where ItemID : Hashable, ItemID : Sendable')):
        return dict(row, generic=False, transfer='DragContainerSelection', trigger=True,
                    parameters=['TriggerDragIDs', 'Namespace.ID?'])
    if (name == 'View.dropConfiguration(_:)' and params == ['(DropSession) -> DropConfiguration'] and
            decl == 'nonisolated func dropConfiguration(_ configuration: @escaping (DropSession) -> DropConfiguration) -> some View'):
        return dict(row, transfer='DropConfiguration', trigger=True, parameters=['TriggerDropConfiguration'], owned_trigger=0)
    if (name == 'View.contextMenu(forSelectionType:menu:primaryAction:)' and
            params == ['I.Type', '(Set<I>) -> M', '((Set<I>) -> Void)?'] and
            decl == ('nonisolated func contextMenu<I, M>(forSelectionType itemType: I.Type = I.self, '
                     '@ContentBuilder menu: @escaping (Set<I>) -> M, primaryAction: ((Set<I>) -> Void)? = nil) '
                     '-> some View where I : Hashable, M : View')):
        return dict(row, generic=False, transfer='ContextMenuForSelection', trigger=True,
                    parameters=['TriggerSelectionMenu', 'TriggerPrimary?'])
    if name.startswith('View.dragContainer('):
        keyed = 'itemID:' in name
        if name != ('View.dragContainer(for:itemID:in:_:)' if keyed else 'View.dragContainer(for:in:_:)'):
            return row
        identifier = 'ItemID' if keyed else 'Item.ID'
        multiple = params and params[-1] == f'(Array<{identifier}>) -> Data'
        callback = f'(Array<{identifier}>) -> Data' if multiple else f'({identifier}) -> Data'
        arguments = ['Item.Type'] + (['KeyPath<Item, ItemID>'] if keyed else []) + ['Namespace.ID?', callback]
        prefix = 'ItemID, ' if keyed else ''
        key = 'itemID: KeyPath<Item, ItemID>, ' if keyed else ''
        constraints = ('ItemID : Hashable, ItemID : Sendable, Item : Transferable, Item == Data.Element, Data : Collection'
                       if keyed else 'Item : Transferable, Item : Identifiable, Item == Data.Element, Data : Collection, Item.ID : Sendable')
        expected = (f'nonisolated func dragContainer<{prefix}Item, Data>(for itemType: Item.Type = Item.self, '
                    f'{key}in namespace: Namespace.ID? = nil, _ payload: @escaping {callback}) -> some View where {constraints}')
        if decl != expected or params != arguments:
            return row
        member = ('DragTextSelection' if multiple else 'DragTextContainer') + ('ByText' if keyed else '')
        return dict(row, parameters=['TextDragContainer', 'Namespace.ID?'], generic=False, transfer=member,
                    resolver='dragSelection' if multiple else 'dragSingle', drag_keyed=keyed)
    if not name.startswith('View.dropDestination('):
        return row
    session = name == 'View.dropDestination(for:isEnabled:action:)'
    if not session and name != 'View.dropDestination(for:action:isTargeted:)':
        return row
    expected_args = (['T.Type', 'Bool', '([T], DropSession) -> Void'] if session else
                     ['T.Type', '([T], CGPoint) -> Bool', '(Bool) -> Void'])
    payload = ('for type: T.Type = T.self, isEnabled: Bool = true, action: @escaping ([T], DropSession) -> Void'
               if session else 'for payloadType: T.Type = T.self, action: @escaping ([T], CGPoint) -> Bool, '
               'isTargeted: @escaping (Bool) -> Void = { _ in }')
    expected = f'nonisolated func dropDestination<T>({payload}) -> some View where T : Transferable'
    if decl != expected or params != expected_args:
        return row
    return dict(row, generic=False, transfer='DropTextDestination', trigger=True, drop_session=session,
                owned_trigger=1 if session else None,
                parameters=['Bool', 'TriggerDropSession'] if session else ['TriggerDropPoint', 'TriggerDropTargeted'])


def text_transfer_call(row, callee, expr):
    # SwiftUI can keep a drag coordinator after its hosting view has gone.
    # Retain the delegate in the view and let late system callbacks expire.
    if row.get('owned_trigger') is not None:
        index = row['owned_trigger']
        handler = expr[index]
        method = triggers.CALLBACKS[row['parameters'][index]][1]
        fallback = ' ?? SwiftUI.DropConfiguration(operation: .cancel)' if method == 'configureDrop' else ''
        expr = list(expr)
        args = '$0, $1' if method == 'dropInSession' else '$0'
        expr[index] = f'{{ [weak handler] in handler?.{method}({args}){fallback} }}'
    if 'reorder_group' in row:
        key = r'itemID: \.text, ' if row['drag_keyed'] else ''
        group = 'in: String.self, ' if row['reorder_group'] else ''
        args = f'for: VSBTextDragItem.self, {key}{group}isEnabled: {expr[0]}, move: {expr[1]}'
    elif row['transfer'] == 'DragContainerSelection':
        # The autoclosure outlives P/Invoke. Capture the method, never its borrowed pointer.
        return (f'let selection = {expr[0]}; return vsbRetain(SwiftUI.AnyView('
                f'{callee}(selection(), containerNamespace: {expr[1]})))')
    elif row['transfer'] == 'DropConfiguration':
        args = expr[0]
    elif row['transfer'] == 'ContextMenuForSelection':
        args = f'forSelectionType: String.self, menu: {expr[0]}, primaryAction: {expr[1]}'
    elif row.get('resolver'):
        key = r'itemID: \.text, ' if row['drag_keyed'] else ''
        args = f'for: VSBTextDragItem.self, {key}in: {expr[1]}, {expr[0]}.{row["resolver"]}'
    elif row['drop_session']:
        args = f'for: VSBTextDrop.self, isEnabled: {expr[0]}, action: {expr[1]}'
    else:
        args = f'for: VSBTextDrop.self, action: {expr[0]}, isTargeted: {expr[1]}'
    if row.get('owned_trigger') is not None:
        return (f'let handler = {handler}; return vsbRetain(SwiftUI.AnyView('
                f'VSBActionLifetime(handler: handler, content: {callee}({args}))))')
    return f'vsbRetain(SwiftUI.AnyView({callee}({args})))'


def lower_drag_item(row):
    if row['kind'] != 'method' or row['path'][0] != 'View' or row['result'] != 'some View':
        return row
    decl = row['declaration'].strip()
    if not decl.startswith('nonisolated func draggable<Item'):
        return row
    keyed = 'KeyPath<Item, ItemID>' in row['parameters']
    auto = '@autoclosure' in decl
    prefix = ('nonisolated func draggable<Item, ItemID>(_ itemType: Item.Type = Item.self, id: KeyPath<Item, ItemID>, '
              if keyed else 'nonisolated func draggable<Item>(_ itemType: Item.Type = Item.self, ')
    constraints = ('ItemID : Hashable, ItemID : Sendable' if keyed else 'Item : Identifiable, Item.ID : Sendable')
    scope = 'containerNamespace: Namespace.ID? = nil'
    value = ('item: @autoclosure @escaping () -> Item?, ' + scope if auto else
             scope + ', _ ' + ('payload' if keyed else 'item') + ': @escaping () -> Item?')
    expected = prefix + value + ') -> some View where Item : Transferable, ' + constraints
    selector = ('View.draggable(_:' + ('id:' if keyed else '') +
                ('item:containerNamespace:)' if auto else 'containerNamespace:_:)'))
    args = ['Item.Type'] + (['KeyPath<Item, ItemID>'] if keyed else [])
    args += (['() -> Item?', 'Namespace.ID?'] if auto else ['Namespace.ID?', '() -> Item?'])
    if decl != expected or row['name'] != selector or row['parameters'] != args:
        return row
    item = 'TextDragItem?' if auto else 'TextDragSource'
    member = ('DraggableTextItem' if auto else 'DraggableTextSource') + ('ByText' if keyed else '')
    return dict(row, parameters=[item, 'Namespace.ID?'], generic=False, drag_item=member, drag_keyed=keyed)


def drag_item_call(row, callee, expr):
    keyed = r'id: \.text, ' if row['drag_keyed'] else ''
    scope = 'containerNamespace: ' + expr[1]
    if row['parameters'][0] == 'TextDragSource':
        # Capture the bound method, never the borrowed Swift storage pointer.
        capture = 'let handler = ' + expr[0]
        arguments = scope + ', { [weak handler] in handler?.dragItem() }'
    else:
        capture = 'let value = ' + expr[0]
        arguments = 'item: value, ' + scope
    applied = f'{callee}(VSBTextDragItem.self, {keyed}{arguments})'
    if row['parameters'][0] == 'TextDragSource':
        applied = f'VSBActionLifetime(handler: handler, content: {applied})'
    return f'{capture}; return vsbRetain(SwiftUI.AnyView({applied}))'


def lower_drag_text(row):
    # String conforms to Transferable. Copy this value while the P/Invoke
    # arguments are pinned, before SwiftUI takes the escaping autoclosure.
    if row['kind'] != 'method' or row['path'][0] != 'View' or row['result'] != 'some View':
        return row
    decl = row['declaration'].strip()
    if (row['name'] == 'View.draggable(_:)' and row['parameters'] == ['() -> T']
            and decl == 'nonisolated func draggable<T>(_ payload: @autoclosure @escaping () -> T) -> some View where T : Transferable'):
        return dict(row, generic=False, parameters=['String'], drag_text=True)
    if (row['name'] == 'View.draggable(_:preview:)' and row['parameters'] == ['() -> T', '() -> V']
            and decl == ('nonisolated func draggable<V, T>(_ payload: @autoclosure @escaping () -> T, '
                         '@ContentBuilder preview: () -> V) -> some View where V : View, T : Transferable')):
        return dict(row, generic=False, parameters=['String', 'AnyView'], drag_text=True)
    return row


def lower_namespace(row):
    """Use a string as the Hashable ID in SwiftUI namespace modifiers."""
    if row['kind'] != 'method' or row['path'][0] != 'View' or row['result'] != 'some View':
        return row
    decl = row['declaration'].strip().removeprefix('@export(implementation) ')
    params = row['parameters']
    if not any(t in ('Namespace.ID', 'Namespace.ID?') for t in params):
        return row
    if (decl.endswith(' -> some View where ID : Hashable') and params.count('ID') == 1
            and params.count('Namespace.ID') == 1 and '<ID>(' in decl
            and row['name'] in ('View.accessibilityLabeledPair(role:id:in:)', 'View.accessibilityLinkedGroup(id:in:)',
                                'View.accessibilityRotorEntry(id:in:)', 'View.matchedGeometryEffect(id:in:properties:anchor:isSource:)')):
        return dict(row, generic=False, parameters=['String' if t == 'ID' else t for t in params])
    if (row['name'] == 'View.matchedTransitionSource(id:in:)' and params == ['some Hashable', 'Namespace.ID']
            and decl == 'nonisolated func matchedTransitionSource(id: some Hashable, in namespace: Namespace.ID) -> some View'):
        return dict(row, generic=False, parameters=['String', 'Namespace.ID'])
    if (row['name'] == 'View.draggable(containerItemID:containerNamespace:)' and params == ['ItemID', 'Namespace.ID?']
            and decl == 'nonisolated func draggable<ItemID>(containerItemID: ItemID, containerNamespace: Namespace.ID? = nil) -> some View where ItemID : Hashable, ItemID : Sendable'):
        return dict(row, generic=False, parameters=['String', 'Namespace.ID?'])
    return row


def lower_rotor(row):
    # Only specialize the public item model and range overloads. Keep each
    # original Swift label type to prevent accidentally using a localized key.
    if row['kind'] != 'method' or row['path'][0] != 'View' or row['result'] != 'some View':
        return row
    decl = row['declaration'].strip().removeprefix('@export(implementation) ')
    params = row['parameters']
    if row['name'] == 'View.id(_:)' and params == ['ID'] and decl == (
            'nonisolated func id<ID>(_ id: ID) -> some View where ID : Hashable'):
        return dict(row, generic=False, parameters=['String'])
    if not decl.startswith('nonisolated func accessibilityRotor') or not params:
        return row
    label = params[0]
    if label not in ('L', 'Text', 'AccessibilitySystemRotor', 'LocalizedStringKey', 'LocalizedStringResource'):
        return row
    types, constraints = (['L'], ['L : StringProtocol']) if label == 'L' else ([], [])
    selector = row['path'][-1]
    if selector == 'accessibilityRotor(_:textRanges:)' and params[1:] == ['[Range<String.Index>]']:
        code, member = 'RotorRanges', 'AccessibilityRotor'
    elif (selector == 'accessibilityRotor(_:entries:)' and params[1:] == ['() -> Content']
          and '@ContentBuilder entries: @escaping () -> Content' in decl):
        types.append('Content')
        constraints.append('Content : AccessibilityRotorContent')
        code, member = 'RotorEntries', 'AccessibilityRotorContent'
    elif (selector == 'accessibilityRotor(_:entries:entryLabel:)' and
          params[1:] == ['[EntryModel]', 'KeyPath<EntryModel, String>']):
        types.append('EntryModel')
        constraints.append('EntryModel : Identifiable')
        code, member = 'RotorModels', 'AccessibilityRotor'
    elif (selector == 'accessibilityRotor(_:entries:entryID:entryLabel:)' and
          params[1:] == ['[EntryModel]', 'KeyPath<EntryModel, ID>', 'KeyPath<EntryModel, String>']):
        types.extend(['EntryModel', 'ID'])
        constraints.append('ID : Hashable')
        code, member = 'RotorModels', 'AccessibilityRotorById'
    else:
        return row
    generic = '<' + ', '.join(types) + '>' if types else ''
    suffix = ' where ' + ', '.join(constraints) if constraints else ''
    if (not decl.startswith('nonisolated func accessibilityRotor' + generic + '(')
            or not decl.endswith(' -> some View' + suffix)):
        return row
    return dict(row, generic=False, rotor=member,
                parameters=['String' if label == 'L' else label, code])


VIEW_RESULTS = ('some View', 'ModifiedContent<Self, AccessibilityAttachmentModifier>',
                'ModifiedContent<Self, _Rotation3DEffectAngleAxis>', 'ModifiedContent<Self, _UniformScaleEffect>')


def lower_binary_float(row, owner):
    # Use the other precision to force the public generic initializer. Keep
    # existing C# overload resolution intact for integer and floating literals.
    if row['kind'] != 'init' or not row['generic'] or row['result'] != 'Void':
        return row
    name = owner.removesuffix('Float')
    if name not in ('Vector3D', 'Point3D', 'Angle2D', 'Size3D', 'RotationAxis3D'):
        return row
    args = labels(row)
    if not args or row['parameters'] != ['T'] * len(args):
        return row
    expected = 'init<T>(' + ', '.join(f'{arg}: T' for arg in args) + ') where T : BinaryFloatingPoint'
    if row['declaration'].strip() != expected:
        return row
    scalar = 'Double' if owner.endswith('Float') else 'Float'
    return dict(row, generic=False, parameters=[scalar] * len(args), binary_float=scalar)


def spatial_references(row, spatial, local):
    # Swift's symbol graph abbreviates the module name. Only borrow a handle
    # for a concrete type selected from this SDK, outside the local module.
    if not spatial or row['generic'] or 'async' in row['declaration'].split():
        return row
    used = {t for t in (*row['parameters'], row['result'])
            if t.rstrip('?') in spatial and t.rstrip('?') not in local}
    if not used:
        return row
    requirements = [version(spatial[t.rstrip('?')]) for t in used if spatial[t.rstrip('?')]]
    if requirements:
        minimum = max(version(row.get('requires', '0.0')), *requirements)
        row = dict(row, requires='.'.join(map(str, minimum)))
    return dict(row, spatial_types=used, spatial_result=row['result'] in used)


def lower_size_range(row):
    sizes = {'View.controlSize(_:)': 'ControlSize', 'View.dynamicTypeSize(_:)': 'DynamicTypeSize'}
    size = sizes.get(row['name'])
    if (size and row['kind'] == 'method' and row['parameters'] == ['T'] and row['result'] == 'some View' and
            row['declaration'].strip() == (f'nonisolated func {row["path"][-1].split("(")[0]}<T>(_ range: T) -> some View '
                                           f'where T : RangeExpression, T.Bound == {size}')):
        return dict(row, generic=False, parameters=[size, size], size_range=size)
    return row


def lower_toolbar(row, placements):
    # Swift has no array spread at a variadic call site. Permit one argument
    # for each public placement discovered on this target, including zero.
    args = row['parameters']
    if (placements and row['kind'] == 'method' and row['name'].startswith('View.toolbar') and
            row['name'].endswith('(_:for:)') and row['result'] == 'some View' and not row['generic'] and
            len(args) == 2 and args[1] == 'ToolbarPlacement...' and
            'for bars: ToolbarPlacement...) -> some View' in row['declaration']):
        return dict(row, parameters=[args[0], '[ToolbarPlacement]'], toolbar_arity=placements)
    return row


def toolbar_call(callee, value, placements, limit):
    result = [f'let bars = {placements}; switch bars.count {{']
    for count in range(limit + 1):
        args = ', for: ' + ', '.join(f'bars[{i}]' for i in range(count)) if count else ''
        result.append(f'case {count}: return vsbRetain(SwiftUI.AnyView({callee}({value}{args})));')
    result.append('default: preconditionFailure("Invalid number of toolbar placements") }')
    return ' '.join(result)


def lower_styles(row):
    # Do not pass a Color to the generic tint overload: SwiftUI makes the
    # Color overload less preferred. Erase ShapeStyle in Swift first.
    decl = row['declaration'].strip()
    params = list(row['parameters'])
    if row['name'] == 'AnyShapeStyle.init(_:)' and decl == 'init<S>(_ style: S) where S : ShapeStyle' and params == ['S']:
        return dict(row, generic=False, parameters=['Color'])
    if row['kind'] != 'method' or row['path'][0] != 'View' or row['result'] != 'some View':
        return row
    if row['name'] == 'View.tint(_:)' and not row['generic'] and params == ['Color?']:
        return dict(row, color_tint=True)
    if not row['generic']:
        return row
    match = re.fullmatch(r'nonisolated func \w+<(\w+(?:, \w+)*)>\(.*\) -> some View where (.*)', decl)
    if not match:
        return row
    names = match[1].split(', ')
    if match[2].split(', ') != [name + ' : ShapeStyle' for name in names]:
        return row
    for name in names:
        matching = [i for i, p in enumerate(params) if p in (name, name + '?')]
        if len(matching) != 1:
            return row
        index, = matching
        params[index] = 'AnyShapeStyle' + params[index][len(name):]
    return dict(row, generic=False, parameters=params, shape_style=True)


def lower_text(row):
    # Specialize only a single unconstrained StringProtocol input. A Swift
    # String here differs from the LocalizedStringKey and Resource overloads.
    params = list(row['parameters'])
    if row['generic']:
        decl = row['declaration'].strip()
        if params == ['some StringProtocol', 'Bool'] and re.fullmatch(
                r'nonisolated func \w+\(_ \w+: some StringProtocol, isEnabled: Bool = true\) -> ModifiedContent<Self, AccessibilityAttachmentModifier>',
                decl):
            return dict(row, generic=False, parameters=['String', 'Bool'], swiftui_text=True)
        match = re.fullmatch(r'(?:@export\(implementation\) )?(?:nonisolated )?(?:func \w+|init)<(\w+)>'
                             r'\(.*\)(?: -> .+)? where (\w+) : StringProtocol', decl)
        if match and match[1] == match[2]:
            generic = match[1]
            spellings = {generic: 'String', generic + '?': 'String?', f'[{generic}]': '[String]'}
            if sum(arg in spellings for arg in params) == 1 and row['result'] not in spellings:
                params = [spellings.get(t, t) for t in params]
                row = dict(row, generic=False, parameters=params)
    return dict(row, swiftui_text=True)


def lower_error_dialog(row):
    if (row['kind'] != 'method' or not row['generic'] or row['result'] != 'some View'
            or not row['name'].startswith(('View.alert(error:', 'View.alert(isPresented:error:'))):
        return row
    presented = row['name'].startswith('View.alert(isPresented:')
    message = row['name'].endswith('message:)')
    decl = row['declaration'].strip().removeprefix('@export(implementation) ')
    error = 'LocalizedError' if 'E : LocalizedError' in decl else 'Error'
    if presented and error != 'LocalizedError':
        return row
    params = ['Binding<Bool>', 'E?'] if presented else ['Binding<E?>']
    first = 'isPresented: Binding<Bool>, error: E?' if presented else 'error: Binding<E?>'
    if message:
        expected = (f'nonisolated func alert<E, A, M>({first}, @ContentBuilder actions: (E) -> A, '
                    f'@ContentBuilder message: (E) -> M) -> some View where E : {error}, A : View, M : View')
        params.extend(['(E) -> A', '(E) -> M'])
    else:
        expected = (f'nonisolated func alert<E, A>({first}, @ContentBuilder actions: () -> A) '
                    f'-> some View where E : {error}, A : View')
        params.append('() -> A')
    if row['parameters'] != params or decl != expected:
        return row
    inputs = ['Binding<Bool>', 'String?'] if presented else ['Binding<String?>']
    start = len(inputs)
    return dict(row, generic=False, parameters=inputs + ['AnyView'] * (2 if message else 1),
                observed_binding=0, dialog_error=error,
                data_factories=(start, start + 1) if message else (),
                presentation_factory=None if message else start)


def lower_data_dialog(row):
    # Only the data payload T is unconstrained. The title and the two builders
    # each have independent overloads, including one absent combination on Xcode.
    params = list(row['parameters'])
    method = row['path'][-1].partition('(')[0]
    if (row['path'][0] != 'View' or row['kind'] != 'method' or not row['generic']
            or row['result'] != 'some View' or method not in ('alert', 'confirmationDialog')
            or len(params) < 3 or params[0] not in ('S', 'LocalizedStringKey', 'LocalizedStringResource', 'Text')):
        return row
    title = params[0]
    label = {'LocalizedStringKey': 'titleKey', 'LocalizedStringResource': 'titleResource'}.get(title, 'title')
    item = params[1] == 'Binding<T?>'
    message = params[-1] == '(T) -> M'
    generics = (['S'] if title == 'S' else []) + ['A'] + (['M'] if message else []) + ['T']
    constraints = (['S : StringProtocol'] if title == 'S' else []) + ['A : View'] + (['M : View'] if message else [])
    parts = [f'_ {label}: {title}', 'item data: Binding<T?>' if item else 'isPresented: Binding<Bool>']
    expected = [title, 'Binding<T?>' if item else 'Binding<Bool>']
    if method == 'confirmationDialog':
        parts.append('titleVisibility: Visibility = .automatic')
        expected.append('Visibility')
    if not item:
        parts.append('presenting data: T?')
        expected.append('T?')
    start = len(expected)
    for key, typ in [('actions', 'A'), ('message', 'M')][:1 + message]:
        parts.append(f'@ContentBuilder {key}: (T) -> {typ}')
        expected.append(f'(T) -> {typ}')
    signature = (f'nonisolated func {method}<{", ".join(generics)}>({", ".join(parts)})'
                 f' -> some View where {", ".join(constraints)}')
    if params != expected or row['declaration'].strip().removeprefix('@export(implementation) ') != signature:
        return row
    specialize = {'S': 'String', 'Binding<T?>': 'Binding<String?>', 'T?': 'String?',
                  '(T) -> A': 'AnyView', '(T) -> M': 'AnyView'}
    return dict(row, generic=False, parameters=[specialize.get(p, p) for p in params],
                observed_binding=1, data_factories=tuple(range(start, len(params))))


OBSERVED = {
    'Binding<Bool>': ('BoolBinding', 'VSBBoolState'),
    **value_bindings.observed(),
    'Binding<String?>': ('OptionalStringBinding', 'VSBOptionalStringState'),
    'Binding<String>': ('StringBinding', 'VSBStringState'),
    'Binding<[SearchToken]>': ('SearchTokensBinding', 'VSBSearchTokensState'),
}


SELECTION_MODIFIERS = {
    'View.scrollPosition(_:anchor:)': (
        'nonisolated func scrollPosition(_ position: Binding<ScrollPosition>, anchor: UnitPoint? = nil) -> some View',
        ['Binding<ScrollPosition>', 'UnitPoint?'], 0),
    'View.tabViewCustomization(_:)': (
        'nonisolated func tabViewCustomization(_ customization: Binding<TabViewCustomization>?) -> some View',
        ['Binding<TabViewCustomization>?'], 0),
    'View.presentationDetents(_:selection:)': (
        'nonisolated func presentationDetents(_ detents: Set<PresentationDetent>, '
        'selection: Binding<PresentationDetent>) -> some View',
        ['[PresentationDetent]', 'Binding<PresentationDetent>'], 1),
    'View.scrollPosition(id:anchor:)': (
        'nonisolated func scrollPosition(id: Binding<(some Hashable)?>, anchor: UnitPoint? = nil) -> some View',
        ['Binding<(some Hashable)?>', 'UnitPoint?'], 0),
}


def lower_selection(row):
    signature, params, index = SELECTION_MODIFIERS[row['name']]
    if row['declaration'].strip() != signature or row['parameters'] != params:
        return row
    if params[index] == 'Binding<(some Hashable)?>':
        # Preserve nil and empty IDs as distinct scroll positions.
        params = ['Binding<String?>', *params[1:]]
    elif params[index] == 'Binding<PresentationDetent>' and row.get('view_sets') != (0,):
        return row
    return dict(row, generic=False, parameters=params, observed_binding=index)


def lower_search_tokens(row):
    """Specialize a collection of Identifiable tokens without erasing builder ownership."""
    if not row['generic'] or row['kind'] != 'method' or row['result'] != 'some View':
        return row
    decl = row['declaration'].strip().removeprefix('@export(implementation) ')
    if (row['name'] == 'View.searchCompletion(_:)' and row['parameters'] == ['T'] and
            decl == 'nonisolated func searchCompletion<T>(_ token: T) -> some View where T : Identifiable'):
        return dict(row, generic=False, parameters=['SearchToken'], token_completion=True)
    if (row['name'] == 'View.tag(_:includeOptional:)' and row['parameters'] == ['V', 'Bool'] and
            decl == 'nonisolated func tag<V>(_ tag: V, includeOptional: Bool = true) -> some View where V : Hashable'):
        return dict(row, generic=False, parameters=['String', 'Bool'])
    if not row['name'].startswith('View.searchable('):
        return row
    params = row['parameters']
    names = labels(row)
    editing = 'editableTokens' in names
    suggestions = 'suggestedTokens' in names
    if editing and suggestions:
        return row
    arguments = [('text', 'Binding<String>'), ('editableTokens' if editing else 'tokens', 'Binding<C>')]
    constraints = ['C : RandomAccessCollection', 'C : RangeReplaceableCollection']
    if suggestions:
        # Only some SDK overloads impose the additional mutable requirement.
        if 'C : MutableCollection' in decl:
            constraints.insert(0, 'C : MutableCollection')
        arguments.append(('suggestedTokens', 'Binding<C>'))
    if 'isPresented' in names:
        arguments.append(('isPresented', 'Binding<Bool>'))
    generic = ['C']
    if not editing:
        generic.append('T')
        constraints.append('T : View')
    if len(params) != len(arguments) + 3:
        return row
    prompt = params[-2]
    if not editing and prompt == 'S':
        generic.append('S')
        constraints.append('S : StringProtocol')
    elif prompt not in ('LocalizedStringKey', 'LocalizedStringResource', 'Text?') and not (
            editing and prompt == 'some StringProtocol'):
        return row
    constraints.append('C.Element : Identifiable')
    builder = '(Binding<C.Element>) -> some View' if editing else '(C.Element) -> T'
    signature = arguments + [('placement', 'SearchFieldPlacement'), ('prompt', prompt), ('token', builder)]
    if list(zip(names, params)) != signature:
        return row
    fields = [key + ': ' + typ for key, typ in arguments]
    fields += ['placement: SearchFieldPlacement = .automatic', 'prompt: ' + prompt + (' = nil' if prompt == 'Text?' else ''),
               '@ContentBuilder token: @escaping ' + builder]
    if decl != ('nonisolated func searchable<' + ', '.join(generic) + '>(' + ', '.join(fields)
                + ') -> some View where ' + ', '.join(constraints)):
        return row
    types = ['Binding<[SearchToken]>' if arg == 'Binding<C>' else arg for _, arg in arguments]
    types += ['SearchFieldPlacement', 'String' if prompt in ('S', 'some StringProtocol') else prompt, 'AnyView']
    return dict(row, generic=False, parameters=types, observed_binding=0, observed_bindings=tuple(range(len(arguments))),
                token_factory=len(types) - 1, editable_tokens=editing)


def lower_observed(row):
    """Specialize observable text, optional Bool peers and synchronous view builders.

    Swift's graph erases @escaping and @ContentBuilder from parameter types.
    Require an exact match between the generic constraints and every use.
    """
    if (row['kind'] != 'method' or row['path'][0] != 'View' or row['result'] != 'some View'
            or not any(arg.startswith('Binding<') for arg in row['parameters'])):
        return row
    params = list(row['parameters'])
    decl = row['declaration'].strip().removeprefix('@export(implementation) ')
    signature = re.fullmatch(r'nonisolated func \w+(?:<([\w, ]+)>)?\((.*)\) -> some View(?: where (.+))?', decl)
    if not signature or '@escaping' in decl:
        return row
    builders = []
    names = signature[1].split(', ') if signature[1] else []
    constraints = signature[3].split(', ') if signature[3] else []
    if bool(names) != row['generic'] or len(names) != len(constraints):
        return row
    for name, clause in zip(names, constraints):
        if clause == name + ' : View':
            arg = '() -> ' + name
            if (params.count(arg) != 1 or not re.search(
                    r'(?:^|, )@ContentBuilder (?:\w+ )?\w+: \(\) -> ' + name + r'(?:, |$)', signature[2])):
                return row
            builders.append(params.index(arg))
            params[params.index(arg)] = 'AnyView'
        elif clause == name + ' : Hashable' and params.count(f'Binding<{name}>') == 1:
            params[params.index(f'Binding<{name}>')] = 'Binding<String>'
        elif clause == name + ' : StringProtocol' and params.count(name) == 1:
            params[params.index(name)] = 'String'
        else:
            return row
    if len(builders) != decl.count('@ContentBuilder') or 'Binding<String>' not in params:
        return row
    if any('->' in p or ('Binding<' in p and p not in OBSERVED) for p in params):
        return row
    bindings = tuple(i for i, p in enumerate(params) if p in OBSERVED)
    return dict(row, generic=False, parameters=params, observed_binding=bindings[0],
                observed_bindings=bindings, content_builders=tuple(builders))


def lower_text_document(row):
    if row['kind'] != 'method' or row['path'][0] != 'View' or row['result'] != 'some View':
        return row
    params = row['parameters']
    decl = row['declaration'].strip()
    if row['name'].startswith('View.navigationDocument('):
        if not params or params[0] != 'D':
            return row
        tag = params[1] if len(params) == 2 else ''
        variants = {
            '': ('', '', ()),
            'SharePreview<Never, Never>': ('', '', ('title',)),
            'SharePreview<I, Never>': (', I', 'WithImage', ('title', 'image')),
            'SharePreview<Never, I>': (', I', 'WithIcon', ('title', 'icon')),
            'SharePreview<I1, I2>': (', I1, I2', 'WithImageAndIcon', ('title', 'image', 'icon')),
        }
        if tag not in variants or len(params) > 2:
            return row
        generic, suffix, fields = variants[tag]
        preview = ', preview: ' + tag if tag else ''
        bounds = ', '.join(t + ' : Transferable' for t in ('D' + generic).split(', '))
        if (row['name'] != ('View.navigationDocument(_:preview:)' if tag else 'View.navigationDocument(_:)')
                or decl != f'nonisolated func navigationDocument<D{generic}>(_ document: D{preview}) -> some View where {bounds}'):
            return row
        args = ['String'] + ['String' if f == 'title' else 'Image' for f in fields]
        return dict(row, parameters=args, generic=False, document_member='NavigationTextDocument' + suffix, preview_fields=fields)
    if not row['name'].startswith('View.fileExporter('):
        return row
    document = ':document' in row['name']
    multiple = ':documents:' in row['name'] or ':items:' in row['name']
    parameter = ('document' if document else 'item') + ('s' if multiple else '')
    content = 'contentType' if document and not multiple else 'contentTypes'
    filename = '' if multiple else 'defaultFilename:'
    if row['name'] != f'View.fileExporter(isPresented:{parameter}:{content}:{filename}onCompletion:onCancellation:)':
        return row
    if document:
        generic = 'C' if multiple else 'D'
        bound = 'C.Element' if multiple else 'D'
        constraints = f'{bound} : WritableDocument, {bound}.Writer.Destination == URL'
        cancel, cancellation = '(() -> Void)?', '(() -> Void)? = nil'
    else:
        generic = 'C, T' if multiple else 'T'
        constraints = 'T : Transferable' + (', T == C.Element' if multiple else '')
        cancel, cancellation = '() -> Void', '@escaping () -> Void = { }'
    if multiple:
        constraints = 'C : Collection, ' + constraints
    payload = 'C' if multiple else generic + '?'
    types = 'UTType?' if content == 'contentType' else '[UTType]'
    default = 'nil' if content == 'contentType' else '[]'
    name_arg = '' if multiple else 'defaultFilename: String? = nil, '
    result = '(Result<' + ('[URL]' if multiple else 'URL') + ', any Error>) -> Void'
    expected = (f'nonisolated func fileExporter<{generic}>(isPresented: Binding<Bool>, {parameter}: {payload}, '
                f'{content}: {types} = {default}, {name_arg}onCompletion: @escaping {result}, '
                f'onCancellation: {cancellation}) -> some View where {constraints}')
    args = ['Binding<Bool>', payload, types] + ([] if multiple else ['String?']) + [result, cancel]
    if decl != expected or params != args:
        return row
    args[1] = '[String]' if multiple else 'String?'
    args[2] = FILE_TYPE + '?' if types == 'UTType?' else '[' + FILE_TYPE + ']'
    name = 'FileExporterText' + ('Document' if document else 'Item') + ('s' if multiple else '')
    return dict(row, parameters=args, generic=False, observed_binding=0, view_action=True, file_modifier=True,
                document_member=name, writable_text=document, swiftui_text=multiple)


def navigation_document_call(row, callee, expr):
    if not row['preview_fields']:
        return f'{callee}({expr[0]})'
    args = [expr[1]] + [f'{field}: {value}' for field, value in zip(row['preview_fields'][1:], expr[2:])]
    return f'{callee}({expr[0]}, preview: SwiftUI.SharePreview({", ".join(args)}))'


def lower_file_modifier(row):
    # These escaping callbacks survive multiple evaluations of the bound
    # content. Narrow the collection specialization to arrays of file URLs.
    if row['kind'] != 'method' or row['path'][0] != 'View' or row['result'] != 'some View':
        return row
    name = row['path'][-1].partition('(')[0]
    params = list(row['parameters'])
    decl = row['declaration'].strip()
    if name == 'onOpenURL' and params == ['(URL) -> ()'] and decl == (
            'nonisolated func onOpenURL(perform action: @escaping (URL) -> ()) -> some View'):
        return dict(row, file_modifier=True, view_action=True)
    if name not in ('fileImporter', 'fileMover') or params[:1] != ['Binding<Bool>']:
        return row
    multiple = params[1:3] == ['[UTType]', 'Bool'] if name == 'fileImporter' else params[1:2] == ['C']
    argument = 'allowedContentTypes: [UTType]' if name == 'fileImporter' else ('files: C' if multiple else 'file: URL?')
    if name == 'fileImporter' and multiple:
        argument += ', allowsMultipleSelection: Bool'
    result = '[URL]' if multiple else 'URL'
    collection = name == 'fileMover' and multiple
    generic = '<C>' if collection else ''
    constraints = ' where C : Collection, C.Element == URL' if collection else ''
    cancel = ', onCancellation: @escaping () -> Void' if params[-1] == '() -> Void' else ''
    expected = (f'nonisolated func {name}{generic}(isPresented: Binding<Bool>, {argument}, '
                f'onCompletion: @escaping (Result<{result}, any Error>) -> Void{cancel}) -> some View{constraints}')
    types = ['Binding<Bool>', '[UTType]' if name == 'fileImporter' else ('C' if collection else 'URL?')]
    if name == 'fileImporter' and multiple:
        types.append('Bool')
    types.append(f'(Result<{result}, any Error>) -> Void')
    if cancel:
        types.append('() -> Void')
    if decl != expected or params != types:
        return row
    if collection:
        params[1] = '[Foundation.URL]'
    elif name == 'fileImporter':
        params[1] = '[UniformTypeIdentifiers.UTType]'
    return dict(row, parameters=params, generic=False, observed_binding=0, view_action=True, file_modifier=True)


def lower_item_presentation(row):
    """Keep the native presentation and its escaping factory alive across binding writes."""
    selector = row['path'][-1]
    name = selector.partition('(')[0]
    decl = row['declaration'].strip().removeprefix('@export(implementation) ')
    args = row['parameters']
    if row['kind'] != 'method' or row['path'][0] != 'View' or row['result'] != 'some View' or not row['generic']:
        return row
    if name in ('sheet', 'fullScreenCover'):
        if (selector != name + '(item:onDismiss:content:)' or
                args != ['Binding<Item?>', '(() -> Void)?', '(Item) -> Content'] or
                decl != f'nonisolated func {name}<Item, Content>(item: Binding<Item?>, onDismiss: (() -> Void)? = nil, '
                        '@ContentBuilder content: @escaping (Item) -> Content) -> some View where Item : Identifiable, Content : View'):
            return row
        return dict(row, parameters=['Binding<String?>', args[1], 'AnyView'], generic=False,
                    observed_binding=0, presentation_item=True, data_factories=(2,))
    if name == 'popover':
        item = args[0:1] == ['Binding<Item?>']
        generic, binding, payload, bounds, label = (
            ('Item, Content', 'Binding<Item?>', '(Item)', 'Item : Identifiable, ', 'item')
            if item else ('Content', 'Binding<Bool>', '()', '', 'isPresented'))
        if (selector != f'popover({label}:attachmentAnchor:arrowEdge:content:)' or
                args != [binding, 'PopoverAttachmentAnchor', 'Edge?', payload + ' -> Content'] or
                decl != f'nonisolated func popover<{generic}>({label}: {binding}, '
                        'attachmentAnchor: PopoverAttachmentAnchor = .rect(.bounds), arrowEdge: Edge? = nil, '
                        f'@ContentBuilder content: @escaping {payload} -> Content) -> some View where {bounds}Content : View'):
            return row
        # nil is the SDK default (.rect(.bounds)), a UnitPoint selects .point.
        return dict(row, parameters=['Binding<String?>' if item else binding, 'UnitPoint?', 'Edge?', 'AnyView'],
                    generic=False, observed_binding=0, presentation_item=item, popover=True,
                    data_factories=(3,) if item else (), presentation_factory=None if item else 3)
    if name == 'navigationDestination':
        value = selector == 'navigationDestination(for:destination:)'
        param = 'for data: D.Type' if value else 'item: Binding<Optional<D>>'
        if (selector not in ('navigationDestination(item:destination:)', 'navigationDestination(for:destination:)') or
                args != ['D.Type' if value else 'Binding<Optional<D>>', '(D) -> C'] or
                decl != f'nonisolated func navigationDestination<D, C>({param}, '
                        '@ContentBuilder destination: @escaping (D) -> C) -> some View where D : Hashable, C : View'):
            return row
        if value:
            return dict(row, parameters=['AnyView'], generic=False, destination_type='String', data_factories=(0,))
        return dict(row, parameters=['Binding<String?>', 'AnyView'], generic=False, observed_binding=0, data_factories=(1,))
    return row


def lower_bool_modifier(row):
    # Bind exactly one observed Bool. The native body can be recomputed long
    # after this call, so only permit signatures with known capture semantics.
    if (row['kind'] != 'method' or row['path'][0] != 'View' or row['result'] != 'some View'
            or row['parameters'].count('Binding<Bool>') != 1):
        return row
    name = row['path'][-1].partition('(')[0]
    params = list(row['parameters'])
    decl = row['declaration'].strip().removeprefix('@export(implementation) ')
    if name in ('sheet', 'fullScreenCover'):
        if (params != ['Binding<Bool>', '(() -> Void)?', '() -> Content'] or
                decl != f'nonisolated func {name}<Content>(isPresented: Binding<Bool>, onDismiss: (() -> Void)? = nil, '
                        '@ContentBuilder content: @escaping () -> Content) -> some View where Content : View'):
            return row
        params[2] = 'AnyView'
        return dict(row, generic=False, parameters=params, observed_binding=0, presentation_factory=2)
    if name not in ('alert', 'confirmationDialog', 'dialogSuppressionToggle', 'findNavigator', 'navigationDestination'):
        return row
    if params[0] == 'S':
        # Specialize only a StringProtocol title, with no other use of S.
        if not decl.startswith(f'nonisolated func {name}<S') or params.count('S') != 1 or '(_ title: S, ' not in decl:
            return row
        if decl.endswith(' where S : StringProtocol') and '<S>(' in decl:
            decl = decl.replace('<S>(', '(').removesuffix(' where S : StringProtocol')
        elif '<S, ' in decl and ' where S : StringProtocol, ' in decl:
            decl = decl.replace('<S, ', '<', 1).replace(' where S : StringProtocol, ', ' where ', 1)
        else:
            return row
        params[0] = 'String'
        row = dict(row, parameters=params, declaration=decl.replace('(_ title: S, ', '(_ title: String, '),
                   generic=' where ' in decl)
    lowered = lower_content_builders(row)
    if lowered['generic'] or any(p not in ('String', 'Text', 'LocalizedStringKey', 'LocalizedStringResource', 'Visibility', 'Binding<Bool>', 'AnyView')
                                 for p in lowered['parameters']):
        return row
    return dict(lowered, observed_binding=params.index('Binding<Bool>'))


def hash_method(row):
    # Only project the standard Hashable requirement. Other inout signatures
    # still need a lifetime and exclusivity model of their own.
    return (row['kind'] == 'method' and row['path'][-1] == 'hash(into:)' and
            row['parameters'] == ['Hasher'] and row['result'] in ('()', 'Void') and
            re.fullmatch(r'(?:(?:nonisolated|final) )*func hash\(into \w+: inout Hasher\)', row['declaration']) is not None)


HARMONICS = '(GaussianSplatResource.BufferDescriptor, GaussianSplatResource.SphericalHarmonicDegree)'
HARMONIC_TYPES = HARMONICS[1:-1].split(', ')


TYPED_FAILURES = {
    'RealityKit': {'LowLevelRenderContextError', 'LowLevelRendererError'},
    'CoreVideo': {'CVError'},
    'System': {'Errno'},
}


def typed_throws(row, module):
    # Only the outer, synchronous throws clause is widened to Error in
    # the exported Swift function. The SDK call retains its exact type.
    if module not in TYPED_FAILURES or row['kind'] not in ('init', 'method', 'type.method') or row['generic']:
        return row
    text = row['declaration']
    failure = re.search(r'\) throws\((\w+)\)(?: -> [^()]+)?$', text)
    if not failure or failure[1] not in TYPED_FAILURES[module] or text.count('throws') != 1:
        return row
    if any('->' in t or 'Pointer' in t for t in row['parameters']):
        return row
    return dict(row, typed_failure=failure[1])


def reason(row, owner, types):
    if row['status'] != 'available':
        return row['status']
    if row['kind'] not in KINDS or (row['kind'] == 'func' and len(row['path']) != 1):
        return 'unsupported-declaration'
    if row['kind'] != 'func' and not owner:
        return 'unsupported-owner'
    if owner and len(row['path']) != len(owner['path']) + 1:
        return 'unsupported-declaration'
    if not row.get('sdk_projection'):
        # App modules cannot use the platform's internal NSObject adapters.
        if any(external_value(p) for p in row['parameters']):
            return 'unsupported-parameter'
        if external_value(row['result']):
            return 'unsupported-result'
    if row['generic'] or (owner and owner['generic']):
        return 'generic'
    if not re.fullmatch(r'[A-Za-z]\w*', row['path'][-1].split('(')[0], re.ASCII):
        return 'operator'
    if row.get('isolated_write'):
        return 'actor-isolated-setter'
    if row.get('actor_call') or 'async' in row['declaration'].split():
        result = row['result']
        if ('mutating' in row['declaration'].split() or
                (result not in (*SCALARS, 'Bool', 'String', 'String?', 'Void', '()') and not value_array(result)
                 and not (row.get('string_list') and result in ('[String]', '[String]?'))
                 and not boxed(result, types) and result.removesuffix('?') not in OBJC_OBJECTS
                 and result.removesuffix('?') not in MEDIA_VALUES and result.removesuffix('?') != 'SwiftAny') or
                any(p not in (*SCALARS, 'String', 'String?', 'Bool', 'UUID') and not external_value(p)
                    and p not in numerics.TYPES and p not in numerics.OPTIONAL and p not in OPTIONAL_SCALARS
                    and not (row.get('string_list') and p in ('[String]', '[String]?'))
                    and not value_array(p) and not boxed(p, types) for p in row['parameters'])):
            return 'unsupported-async-signature'
    if row.get('hash_into') and hash_method(row):
        return None
    if row.get('transform_environment'):
        row = dict(row, declaration=row['declaration'].replace('(inout V)', '(V)'))
    if row.get('preference') in ('AnchorEdit', 'PreferenceEdit'):
        row = dict(row, declaration=row['declaration'].replace('(inout K.Value', '(K.Value'))
    if row.get('trigger') and 'TriggerTransaction' in row['parameters']:
        # Only the inner Transaction parameter uses inout.
        row = dict(row, declaration=row['declaration'].replace('(inout Transaction) -> Void', '(Transaction) -> Void'))
    # Only the isolation modifier is an effect. The SDK also uses the
    # identifier in enum cases and dot-qualified default arguments.
    effects = re.sub(r'\.isolated\b|(?<=\bcase )isolated\b', '', row['declaration'])
    if failure := row.get('typed_failure'):
        effects = effects.replace('throws(' + failure + ')', 'throws')
    if re.search(r'\b(rethrows|consuming|borrowing|isolated|inout)\b|init!|throws\s*\(|@\w+Actor\b(?<!@MainActor)', effects):
        return 'unsupported-effects'
    if len(labels(row)) != len(row['parameters']):
        return 'parameter-labels'
    if any(p in FILE_ACTIONS for p in row['parameters']) and not row.get('file_modifier'):
        return 'unsupported-parameter'
    if any(not (row.get('view_action') and (p in VIEW_ACTIONS or p in row.get('payloads', {})))
           and p != row.get('focus_binding')
           and not ((row.get('focus_value') or row.get('environment_object')) and p in focus.OBJECTS)
           and not (row.get('resolver') and p == 'TextDragContainer')
           and not (row.get('drag_item') and p in ('TextDragItem?', 'TextDragSource'))
           and not (row.get('preference') and p == row['preference'])
           and not (row.get('environment_setting') and p == 'EnvironmentSetting')
           and not (row.get('transform_environment') and p == 'EnvironmentTransform')
           and not (row.get('view_task') and p in view_tasks.PARAMETERS)
           and not (row.get('trigger') and p in triggers.CALLBACKS)
           and not (row.get('file_modifier') and p in ('[Foundation.URL]', '[UniformTypeIdentifiers.UTType]', FILE_TYPE + '?'))
           and not (row.get('rotor') and p in ROTOR_TYPES)
           and not (row.get('optional_pair') and p == '(Float, Float)?')
           and not (row.get('component_pair') and p == 'IComponent')
           and not (row.get('component_list') and p == 'IComponent[]')
           and not (row.get('material_list') and p == '[any Material]')
           and p not in row.get('ui_params', ())
           and p not in row.get('spatial_types', ())
           and not (row.get('string_list') and p in ('[String]', '[String]?'))
           and not (row.get('mesh_skeleton') and p in ('[String]', '[Int?]?'))
           and not (row.get('mesh_text') and p in mesh_inputs.TEXT_ENUMS)
           and not (row.get('keyboard_type') and p == 'UIKit.UIKeyboardType')
           and not (row.get('custom_content') and p == 'AXCustomContent.Importance')
           and not (row.get('swiftui_text') and p in ('LocalizedStringResource', 'LocalizedStringResource?', '[String]'))
           and p != row.get('live_binding')
           and not ('observed_binding' in row and p in OBSERVED)
           and not (row.get('token_completion') and p == 'SearchToken')
           and not ((row.get('scene_modifier') or row.get('shared_settings')) and p in SCENE_TYPES)
           and not (row.get('metric_conversion') and p in METRIC_TYPES)
           and not (row.get('swiftui_ranges') and p in RANGES)
           and not (p == HARMONICS and set(HARMONIC_TYPES) <= types and row['kind'] == 'init')
           and not (row['kind'] == 'init' and p == ORIENTATION + '?')
           and p not in LINE_ENUMS and not external_value(p) and not value_array(p) and not boxed(p, types)
           and p not in numerics.TYPES and p not in numerics.OPTIONAL and p not in OPTIONAL_SCALARS
           and p not in SCALARS and p not in ('Bool', 'String', 'String?', 'UUID') for p in row['parameters']):
        return 'unsupported-parameter'
    result = row['result']
    if row.get('string_list') and result in ('[String]', '[String]?'):
        return None
    if row.get('optional_labels') or result == row.get('live_binding'):
        return None
    if row.get('pixel_buffer') or row.get('custom_mirror') or row.get('tuple_fields') or row.get('optional_provider'):
        return None
    if (not row.get('component_type') and not row.get('anchor_type') and not row.get('provider_element')
            and not row.get('entity_resource') and not row.get('spatial_result') and result not in LINE_ENUMS and not external_value(result)
            and not value_array(result) and not boxed(result, types) and result not in numerics.TYPES
            and result not in numerics.OPTIONAL and result not in OPTIONAL_SCALARS
            and result not in SCALARS and result not in SPECIAL):
        return 'unsupported-result'
    return None


def actor_calls(rows):
    """Cross actor boundaries with the same owned inputs as native async calls."""
    actors = {r['name'] for r in rows if r['kind'] == 'class' and 'actor' in r['declaration'].split()}
    def project(r):
        if r['kind'] not in ('method', 'property') or '.'.join(r['path'][:-1]) not in actors:
            return r
        decl = r['declaration'].split()
        if 'nonisolated' in decl or 'async' in decl:
            return r
        # An actor's writable state cannot be assigned across isolation domains.
        if r['kind'] == 'property' and 'let' not in decl and not r['declaration'].endswith('{ get }'):
            return dict(r, isolated_write=True)
        return dict(r, actor_call=True)
    return [project(r) for r in rows]


def gap_reason(row, owner, types, attempted):
    """Describe a pending signature independently of its deployment guard."""
    if attempted and attempted != 'introduced-later':
        return attempted
    if row['status'] not in ('available', 'introduced-later'):
        raise ValueError('Not a pending public signature: ' + row['name'])
    if owner and owner['kind'] == 'protocol' and not owner.get('boxedProtocol'):
        return 'generic-protocol-member' if row['generic'] else 'protocol-member'
    # Inspect the raw shape without mutating the original availability. This is
    # diagnostic only. A supported shape still needs a compiled projection.
    return reason(dict(row, status='available'), owner, types) or 'unselected'


# Do not collapse these public Swift nested types into their distinct
# Clang imports. Preserve the flat spelling of existing nonconflicting APIs.
DISTINCT_NESTED = frozenset(['UIWindowScene.ResizingRestrictions', 'AXDataPoint.Value', 'NSManagedObjectContext.ConcurrencyType', 'PHPickerConfiguration.AssetRepresentationMode', 'PHPickerConfiguration.Selection', 'CKSyncEngine.SyncReason'])


def projected_method(owner, member, properties):
    if member == 'Finalize':
        return 'FinalizeNative'
    if (owner, member) in properties:
        return 'With' + member
    return member


def managed_module(module):
    return 'AppleSystem' if module == 'System' else module


def managed_name(typ):
    if typ.removesuffix('?') in DISTINCT_NESTED:
        return typ.replace('.', '_')
    # Swift allows a nested type and instance member of the same name
    # (HandSkeleton.Joint and joint). Keep Swift qualification in the ABI,
    # expose unambiguous top-level C# names and reject flattening collisions.
    # LayerRendererState is the stable enum exposed by the SwiftUI host.
    # The generated wrapper owns an internal SwiftHandle property named Handle.
    # LowLevelMesh.Part already owns the flattened name. The renderer's
    # distinct top-level class must keep its original spelling on the Swift side.
    if typ.removesuffix('?') == 'LowLevelMeshPart':
        return 'RendererLowLevelMeshPart' + ('?' if typ.endswith('?') else '')
    if typ.removesuffix('?') == 'Handle':
        return 'HandleValue' + ('?' if typ.endswith('?') else '')
    if typ.removesuffix('?') == 'LayerRenderer.State':
        return 'LayerRendererStateValue' + ('?' if typ.endswith('?') else '')
    return typ.replace('.', '')


def disambiguate_member(kind, owner, member, prior):
    if {kind, prior} == {'property', 'type.property'}:
        return 'Static' + member if kind == 'type.property' else member + 'Value'
    if prior is None and member in ('Handle', managed_name(owner)):
        if kind.endswith('property'):
            return member + 'Value'
        if kind == 'method':
            return 'Invoke' + member
    return None


def owner_name(row):
    return '.'.join(row['path'][:-1]) or 'Functions'


def payload_arguments(typ):
    # Only synchronous, non-optional closures of one to three concrete values.
    match = re.fullmatch(r'(?:@MainActor )?\(([A-Za-z]\w*(?:, [A-Za-z]\w*){0,2})\) -> Void', typ)
    return match[1].split(', ') if match else []


def payload_callback(types, slot, variable, steps, *, view_owned):
    # Capture the Swift action itself while its temporary handle is still valid.
    # Each typed argument owns one retained box until the callback exits.
    values = ', '.join(f'arg{n}: SwiftUI.{t}' for n, t in enumerate(types))
    boxes = ', '.join(f'vsbRetain(arg{n})' for n in range(len(types)))
    args = ', '.join(f'item{n}' for n in range(len(types)))
    adopt = ' '.join(f'using var item{n} = new {t}(items[{n}]);' for n, t in enumerate(types))
    steps.append(f'using var action{slot} = ViewAction.Retain((ViewAction.Payload)(items => {{ {adopt} {variable}({args}); }}));')
    if view_owned:
        return f'{{ [weak handler] ({values}) in handler?.forward({boxes}) }}'
    return (f'{{ [handler = vsbBorrow(a{slot}, VSBViewAction.self).value] '
            f'({values}) in handler.forward({boxes}) }}')


def discover_types(rows, spec):
    """Expand the platform seed types using concrete types from this target's own SDK."""
    seeds = spec['types']
    mode = spec.get('typeDiscovery')
    if not mode:
        return seeds
    if not isinstance(seeds, list) or mode not in ('referenced', 'all'):
        raise ValueError('Type discovery requires a type list and a supported discovery mode')
    # Adapters can encode a type as a C# enum or as part of a different class.
    # A second managed definition for that type would produce conflicting imports.
    reserved = {s.split('|')[0].rpartition('.')[0] for s in spec.get('adapters', {})}
    reserved.update(spec.get('scenes', {}).get('enums', {}))
    candidates = {r['name'] for r in rows if r['kind'] in ('struct', 'enum', 'class')
                  and not r['generic'] and not r['view'] and r['status'] in ('available', 'introduced-later')}
    selected = set(seeds)
    protocols = spec.get('viewProtocols', ())
    if protocols:
        selected.update(t for _, t in ui.conformers(rows, protocols) if t not in reserved)
    if spec.get('componentSets'):
        selected.update(r['name'] for r in rows if r.get('component') and r['name'] in candidates
                        and r['name'] in spec['commonComponents'])
    if mode == 'referenced':
        # One edge per seed signature keeps third-party framework types and
        # dependencies of dependencies out of the selected application surface.
        owners = selected.union(spec.get('modifiers', {}))
        requested = {t.strip('[]?') for r in rows if owner_name(r) in owners and not r['generic']
                     and r['status'] in ('available', 'introduced-later')
                     for t in (*r['parameters'], r['result'])}
        if protocols:
            for row in rows:
                lowered = ui.lower(row, protocols)
                if lowered.get('ui_args') and row['status'] in ('available', 'introduced-later'):
                    requested.update(lowered['parameters'])
                    requested.update(t for p in lowered['parameters'] for t in payload_arguments(p))
        if 'View' in spec.get('modifiers', {}):
            requested.update(t for r in rows if owner_name(r) == 'View' and not r['generic']
                             and r['kind'] == 'method' and r['status'] in ('available', 'introduced-later')
                             for p in r['parameters'] for t in payload_arguments(p))
    else:
        requested = candidates
    for name in requested & candidates:
        path = []
        while name and name not in selected and name in candidates and name not in reserved:
            path.append(name)
            name = name.rpartition('.')[0]
        if not name or name in selected:
            selected.update(path)
    # The SDK's adapters already own these managed type names. Exclude only
    # the exact owners, so nested values remain discoverable independently.
    adapters = set(spec.get('adapterTypes', ()))
    if adapters.intersection(seeds):
        raise ValueError('A seed type cannot also be an adapter type')
    blocked = set(spec.get('noncopyableTypes', ())) | set(spec.get('nonescapableTypes', ()))
    if blocked.intersection(seeds):
        raise ValueError('A noncopyable or nonescapable type cannot be a boxed seed')
    return sorted(selected - adapters - blocked)


def scalar_aliases(rows, types):
    aliases = {}
    for row in rows:
        if row['kind'] != 'typealias' or row['status'] != 'available' or owner_name(row) not in types:
            continue
        match = re.fullmatch(r'typealias (\w+) = (\w+)', row['declaration'].strip())
        if match and match[1] == row['path'][-1] and match[2] in SCALARS:
            aliases[row['name']] = match[2]
    return aliases


def concrete_aliases(rows, types):
    """Follow public typealiases to selected concrete owners, with cycle detection."""
    edges = defaultdict(set)
    for row in rows:
        if row['kind'] != 'typealias' or row['status'] not in ('available', 'introduced-later') or row['generic']:
            continue
        match = re.fullmatch(r'typealias (\w+) = (\w+(?:\.\w+)*)', row['declaration'].strip())
        if match and match[1] == row['path'][-1]:
            edges[row['name']].add(match[2])
    result = {}
    for name in edges:
        target, seen = name, set()
        while target in edges and target not in seen and len(edges[target]) == 1:
            seen.add(target)
            target, = edges[target]
        if target in types and name not in types:
            result[name] = target
            result[name + '?'] = target + '?'
    return result


# Keep platform values distinct from app-defined Swift types with the same
# spelling. Only SDK declarations pass through this qualification step.
# Swift protocol existentials have no stable pointer ABI. Only project
# read-only results, retaining the underlying Objective-C object once.
SWIZZLE = 'Metal.MTLTextureSwizzleChannels'
METAL_ENUMS = {'Metal.MTLAttributeFormat', 'Metal.MTLVertexFormat', 'Metal.MTLPixelFormat', 'Metal.MTLTextureUsage', 'Metal.MTLTextureType',
               'Metal.MTLVertexStepFunction', 'Metal.MTLPrimitiveType', 'Metal.MTLIndexType', 'Metal.MTLStorageMode'}
METAL_RESULTS = {
    'any MTLBuffer': 'Metal.MTLBuffer',
    '(any MTLTexture)?': 'Metal.MTLTexture?',
    'any MTLTexture': 'Metal.MTLTexture',
    '(any MTLCommandQueue)?': 'Metal.MTLCommandQueue?',
    'MTLVertexFormat': 'Metal.MTLVertexFormat',
    'MTLAttributeFormat': 'Metal.MTLAttributeFormat',
}
# Only protocols backed by a concrete macios static registrar factory.
# The same checked borrow is used for a method argument and a setter.
METAL_PROTOCOLS = {
    'Metal.' + name: 'global::Metal.I' + name for name in (
        'MTLBuffer', 'MTLCaptureScope', 'MTLCommandBuffer', 'MTLCommandQueue',
        'MTLComputeCommandEncoder', 'MTLCounterSampleBuffer', 'MTLCounterSet', 'MTLDevice',
        'MTLEvent', 'MTLFunction', 'MTLFunctionLog', 'MTLLibrary', 'MTLRasterizationRateMap',
        'MTLRenderCommandEncoder', 'MTLResidencySet', 'MTLResource', 'MTLSharedEvent', 'MTLTexture',
    )
}
METAL_PROTOCOLS.update({
    'QuartzCore.CAMetalDrawable': 'global::CoreAnimation.ICAMetalDrawable',
    'MetalKit.MTKViewDelegate': 'global::MetalKit.IMTKViewDelegate',
})
PROTOCOL_IMPORTS = {
    spelling: key + suffix
    for key in METAL_PROTOCOLS
    for name in [key.split('.')[1]]
    for spelling, suffix in (('any ' + name, ''), ('(any ' + name + ')?', '?'))
}
# Core Foundation references are not NSObject subclasses. Only use
# nominal types with a CFGetTypeID-checked factory in the macios runtime.
# A generic CVImageBuffer or CVBuffer cannot stand in for CVPixelBuffer.
CF_PEERS = {typ.rsplit('.', 1)[1]: typ for typ in (
    'CoreVideo.CVPixelBuffer', 'CoreMedia.CMFormatDescription', 'CoreGraphics.CGImage',
    'CoreGraphics.CGColorSpace', 'CoreGraphics.CGColor', 'CoreGraphics.CGPath',
    'CoreGraphics.CGContext', 'ImageIO.CGImageSource',
)}


def lower_cf_references(row, types):
    if re.search(r'\b(inout|borrowing|consuming|sending|isolated)\b', row['declaration']):
        return row
    def qualify(value):
        bare = value.removesuffix('?')
        if bare in types or bare not in CF_PEERS:
            return value
        return CF_PEERS[bare] + value[len(bare):]
    return dict(row, parameters=[qualify(t) for t in row['parameters']], result=qualify(row['result']))


OBJC_OBJECTS = {
    **{name: ('global::' + name, name, None) for name in CF_PEERS.values()},
    HASHABLE_MAP: ('global::Foundation.NSDictionary', 'Foundation.NSDictionary', 'AdoptDictionary'),
    **{key: (managed, 'AnyObject', None) for key, managed in METAL_PROTOCOLS.items()},
    **{'Metal.' + cls: ('global::Metal.' + cls, 'Metal.' + cls, None)
       for cls in ('MTLRenderPassDescriptor', 'MTL4RenderPassDescriptor')},
    'Foundation.NSObject': ('global::Foundation.NSObject', 'Foundation.NSObject', 'AdoptObject'),
    'Foundation.NSDictionary': ('global::Foundation.NSDictionary', 'Foundation.NSDictionary', 'AdoptDictionary'),
    'CoreGraphics.CGColorSpace': ('global::CoreGraphics.CGColorSpace', 'CoreGraphics.CGColorSpace', 'AdoptColorSpace'),
    'Metal.MTLBuffer': ('global::Metal.IMTLBuffer', 'AnyObject', 'AdoptMetalBuffer'),
    'Metal.MTLTexture': ('global::Metal.IMTLTexture', 'AnyObject', 'AdoptMetalTexture'),
    'Metal.MTLCommandQueue': ('global::Metal.IMTLCommandQueue', 'AnyObject', 'AdoptMetalCommandQueue'),
    'UIKit.UIColor': ('global::UIKit.UIColor', 'UIKit.UIColor', 'AdoptColor'),
    'Foundation.CharacterSet': ('global::Foundation.NSCharacterSet', 'Foundation.NSCharacterSet', 'AdoptCharacterSet'),
    'Foundation.Locale': ('global::Foundation.NSLocale', 'Foundation.NSLocale', 'AdoptLocale'),
    'Foundation.TimeZone': ('global::Foundation.NSTimeZone', 'Foundation.NSTimeZone', 'AdoptTimeZone'),
    'Foundation.NSCoder': ('global::Foundation.NSCoder', 'Foundation.NSCoder', 'AdoptCoder'),
    'Foundation.NSUserActivity': ('global::Foundation.NSUserActivity', 'Foundation.NSUserActivity', 'AdoptUserActivity'),
    'Foundation.IndexPath': ('global::Foundation.NSIndexPath', 'Foundation.NSIndexPath', 'AdoptIndexPath'),
    'Foundation.URLRequest': ('global::Foundation.NSUrlRequest', 'Foundation.NSURLRequest', 'AdoptRequest'),
    'Foundation.DateComponents': ('global::Foundation.NSDateComponents', 'Foundation.NSDateComponents', 'AdoptDateComponents'),
    'Foundation.NSPredicate': ('global::Foundation.NSPredicate', 'Foundation.NSPredicate', 'AdoptPredicate'),
    'Foundation.NSNumber': ('global::Foundation.NSNumber', 'Foundation.NSNumber', 'AdoptNumber'),
    'Foundation.URLResponse': ('global::Foundation.NSUrlResponse', 'Foundation.URLResponse', 'AdoptResponse'),
    'Foundation.HTTPURLResponse': ('global::Foundation.NSHttpUrlResponse', 'Foundation.HTTPURLResponse', 'AdoptHttpResponse'),
    'Foundation.Date': ('global::Foundation.NSDate', 'Foundation.NSDate', 'AdoptDate'),
    'Foundation.Calendar': ('global::Foundation.NSCalendar', 'Foundation.NSCalendar', 'AdoptCalendar'),
    'Foundation.UndoManager': ('global::Foundation.NSUndoManager', 'Foundation.UndoManager', 'AdoptUndoManager'),
    'Foundation.URL': ('SwiftFoundationUrl', 'Foundation.NSURL', 'AdoptUrl'),
    'Foundation.Bundle': ('global::Foundation.NSBundle', 'Foundation.Bundle', 'AdoptBundle'),
    'Foundation.Data': ('global::Foundation.NSData', 'Foundation.NSData', 'AdoptData'),
}
import objc_peers
objc_peers.register(OBJC_OBJECTS)

# Foundation arrays are shared with bgen. Copy the container and retain
# the actual objects instead of boxing Swift wrappers for every element.
OBJC_ARRAYS = {
    '[Foundation.' + native + ']': 'global::Foundation.' + managed
    for native, managed in {
        'NSNumber': 'NSNumber', 'NSValue': 'NSValue', 'NSSortDescriptor': 'NSSortDescriptor',
        'NSItemProvider': 'NSItemProvider', 'NSAttributedString': 'NSAttributedString',
        'IndexPath': 'NSIndexPath', 'Data': 'NSData', 'Date': 'NSDate',
        'Locale': 'NSLocale', 'DateComponents': 'NSDateComponents',
    }.items()
}
objc_peers.register_arrays(OBJC_ARRAYS)
OBJC_OBJECTS.update({
    key: (managed + '[]', 'Foundation.NSArray', f'AdoptArray<{managed}>')
    for key, managed in OBJC_ARRAYS.items()
})
FILE_TYPE = 'UniformTypeIdentifiers.UTType'
# These value handles share storage inside the SDK bridge. The public
# Swift owner is different from the consuming framework.
MESH_VALUES = {
    'Path': 'SwiftUI.Path',
    'MeshAnchor': 'ARKit.MeshAnchor',
    'PlaneAnchor': 'ARKit.PlaneAnchor',
}
DURATION = 'Swift.Duration'
LINE_HEIGHT = 'Foundation.AttributedString.LineHeight'
# CMTime carries flags, an epoch and a rational value. Always keep the
# original Swift storage across framework boundaries, including optional
# results and arguments captured for suspended calls.
MEDIA_VALUES = frozenset('CoreMedia.' + t for t in (
    'CMTime', 'CMTimeFlags', 'CMTimeRange', 'CMTimeMapping', 'CMTimeRoundingMethod', 'CMTimebase',
))
MEDIA_ALIASES = {'CMTimeScale': 'Int32', 'CMTimeEpoch': 'Int64', 'CMTimeValue': 'Int64'}
# Only share existing Swift owners. A borrowed handle must contain the
# exact Swift nominal type, including for optional arguments. Never treat
# a macios NSObject or CF peer as a VSBStorage box.
SHARED_OWNERS = {
    name: module + '.' + name for module, names in {
        'Foundation': ('AttributedString AttributeContainer LocalizedStringResource Decimal '
                       'PersonNameComponents DateInterval UnitLength IndexSet ComparisonResult '
                       'URLComponents URLQueryItem DateIntervalFormatter NumberFormatter '
                       'Progress OperationQueue Timer RunLoop'),
        'ObjectiveC': 'Selector ObjCBool',
        'CoreMedia': 'CMSampleBuffer CMClock',
        'Spatial': 'Pose3D Point3D Rect3D Rotation3D Angle2D Vector3D Size3D',
        'CoreGraphics': 'CGBlendMode',
        'UIKit': 'UIEdgeInsets UIUserInterfaceStyle UIAccessibilityTraits',
        'QuartzCore': 'CATransform3D',
        'AudioToolbox': 'AudioComponentDescription',
        'CoreML': 'MLComputeDevice',
        'Metal': 'MTLDataType',
    }.items() for name in names.split()
}


def share_owners(row, module, types):
    if re.search(r'\b(inout|borrowing|consuming|sending|isolated)\b', row['declaration']):
        return row

    def qualify(t):
        name = t.removesuffix('?')
        # Inputs to ARKit already use the public ImageIO uint enum. Keep
        # getter and setter representations identical, including mutable
        # orientation properties in PaperKit and CoreImage.
        if t == 'CGImagePropertyOrientation' and module != 'ImageIO' and name not in types:
            return ORIENTATION
        shared = SHARED_OWNERS.get(name)
        if not shared or name in types or shared.startswith(module + '.'):
            return t
        return shared + t[len(name):]

    args = [qualify(t) for t in row['parameters']]
    if (row.get('kind') == 'init' and module in ('Vision', 'FoundationModels') and args
            and args[-1] == 'CGImagePropertyOrientation?' and 'CGImagePropertyOrientation' not in types
            and row['declaration'].endswith('orientation: CGImagePropertyOrientation? = nil)')):
        args[-1] = ORIENTATION + '?'
    return dict(row, parameters=args, result=qualify(row['result']))


EXTERNAL_BOXES = frozenset(SHARED_OWNERS.values()) | MEDIA_VALUES | {'Metal.MTLClearColor', 'SwiftAny'} | frozenset(MESH_VALUES.values()) | {LINE_HEIGHT} | frozenset(foundation_keys.VALUES.values())


# Input-only Core Foundation and Objective-C values. Keep these separate
# from Swift-owned boxes and retained object results.
TRACKING_INPUTS = {
    'UIKit.UIFont': ('global::UIKit.UIFont', 'Borrow'),
    'Foundation.NSAttributedString': ('global::Foundation.NSAttributedString', 'Borrow'),
    'CoreGraphics.CGImage': ('global::CoreGraphics.CGImage', 'BorrowImage'),
    'ImageIO.CGImageSource': ('global::ImageIO.CGImageSource', 'BorrowImageSource'),
    'CoreVideo.CVPixelBuffer': ('global::CoreVideo.CVPixelBuffer', 'BorrowPixels'),
    'GameController.GCDevice': ('global::GameController.IGCDevice', 'BorrowDevice'),
    'any Metal.MTLTexture': ('global::Metal.IMTLTexture', 'BorrowTexture'),
    'any Metal.MTLBuffer': ('global::Metal.IMTLBuffer', 'BorrowBuffer'),
    '(any Metal.MTLDevice)?': ('global::Metal.IMTLDevice?', 'BorrowMetalDevice'),
    'any Metal.MTLCommandBuffer': ('global::Metal.IMTLCommandBuffer', 'BorrowCommandBuffer'),
    '(any Metal.MTLBuffer)?': ('global::Metal.IMTLBuffer?', 'BorrowBuffer'),
    '(any Metal.MTLTexture)?': ('global::Metal.IMTLTexture?', 'BorrowTexture'),
}
ORIENTATION = 'ImageIO.CGImagePropertyOrientation'


def tracking_inputs(row):
    if row['kind'] == 'init' and row['parameters'][1:] == ['CGSize', 'CGImagePropertyOrientation']:
        for label, typ in (('cgimage', 'CoreGraphics.CGImage'), ('pixelBuffer', 'CoreVideo.CVPixelBuffer')):
            native = typ.split('.')[1]
            if (row['name'] == f'ReferenceImage.init({label}:physicalSize:orientation:)'
                    and row['parameters'][0] == native
                    and row['declaration'] == f'init({label}: {native}, physicalSize: CGSize, orientation: CGImagePropertyOrientation = .up)'):
                return dict(row, parameters=[typ, 'CGSize', ORIENTATION], tracking='image')
    if (row['kind'] == 'init' and row['name'] == 'Accessory.init(device:)'
            and row['parameters'] == ['any GCDevice'] and row['declaration'] == 'init(device: any GCDevice) async throws'):
        return dict(row, parameters=['GameController.GCDevice'], tracking='accessory')
    if (row['kind'] == 'enum.case' and row['name'] == 'Accessory.Source.device(_:)'
            and not row['parameters'] and row['declaration'] == 'case device(any GCDevice)'):
        return dict(row, kind='type.method', parameters=['GameController.GCDevice'],
                    result='Accessory.Source', tracking='source')
    return row


def qualify_platform_types(row, module):
    # Objective-C null-unspecified strings can still return nil. Preserve
    # optionality in both directions without changing nested signatures.
    optional = {'String!': 'String?', '[String]!': '[String]?'}
    if row['result'] in optional or any(t in optional for t in row['parameters']):
        row = dict(row, parameters=[optional.get(t, t) for t in row['parameters']],
                   result=optional.get(row['result'], row['result']))
    def qualify(t):
        name = t.removesuffix('?')
        if module != 'Foundation' and name.startswith('[') and ('[Foundation.' + name[1:]) in OBJC_ARRAYS:
            return '[Foundation.' + t[1:]
        if name.removesuffix('!').endswith(' : Any]') and name[1:].partition(' : ')[0] in OPTION_KEYS:
            return t.replace(' : Any]', ' : SwiftAny]').replace('!', '?')
        if name in ('Any', '[Any]', '[String : Any]') and module != 'ObjectiveC':
            return t.replace('Any', 'SwiftAny')
        if t in PROTOCOL_IMPORTS and module in (
                'Metal', 'MetalKit', 'ComputeGraph', 'MetalPerformanceShadersGraph', 'RealityKit',
                'CoreImage', 'QuartzCore', 'SceneKit', 'ImmersiveMediaSupport', 'CoreML', 'SpriteKit'):
            # An MTLBuffer protocol check cannot prove the bounds or lifetime
            # of a texture initialized from a raw mip/slice byte range.
            if t == 'any MTLBuffer' and 'unsafeBuffer:' in row.get('name', ''):
                return t
            return PROTOCOL_IMPORTS[t]
        if module == 'MetalKit' and name in ('MTLClearColor', 'MTLRenderPassDescriptor', 'MTL4RenderPassDescriptor'):
            return 'Metal.' + t
        if name in ('NSRange', '[NSRange]'):
            return t.replace('NSRange', numerics.RANGE)
        if module != 'CoreMedia' and 'CoreMedia.' + name in MEDIA_VALUES:
            return 'CoreMedia.' + t
        if t in MEDIA_ALIASES:
            return MEDIA_ALIASES[t]
        if module == 'RealityKit' and name == 'CGColorSpace':
            return 'CoreGraphics.' + t
        if module == 'RealityKit' and t == 'MTLTextureSwizzleChannels':
            return SWIZZLE
        if module in ('CompositorServices', 'RealityKit', 'MetalKit') and 'Metal.' + t in METAL_ENUMS:
            return 'Metal.' + t
        if module in ('CompositorServices', 'RealityKit', 'SwiftUI') and name == 'Duration':
            return 'Swift.' + t
        if (module == 'SwiftUI' and t == 'AttributedString.LineHeight?' and
                row['name'] in ('View.lineHeight(_:)', 'EnvironmentValues.lineHeight')):
            return LINE_HEIGHT + '?'
        if module == 'SwiftUI' and 'CoreGraphics.' + t in LINE_ENUMS:
            return 'CoreGraphics.' + t
        if 'CoreGraphics.' + name in numerics.GEOMETRY and not row.get('scene_modifier'):
            return 'CoreGraphics.' + t
        if module == 'RealityKit' and name in MESH_VALUES:
            return MESH_VALUES[name] + t[len(name):]
        if name == 'UIColor' and module == 'RealityKit':
            return 'UIKit.' + t
        # Foundation owns its Swift value types. For inout operands,
        # borrowing a temporary NSDate conversion would discard the update.
        # Untyped Foundation objects need a reviewed ownership and result contract.
        if (module != 'Foundation' and name not in ('NSObject', 'NSDictionary')
                and objc_peers.MODULES.get(name) != 'Foundation' and 'Foundation.' + name in OBJC_OBJECTS):
            return 'Foundation.' + t
        if name in foundation_keys.VALUES:
            return foundation_keys.qualify(t, module)
        if name == 'UTType' and module != 'UniformTypeIdentifiers':
            return 'UniformTypeIdentifiers.' + t
        return t

    if (module == 'CompositorServices' and row['result'] == '[MTLPixelFormat]'
            and row['kind'] in ('property', 'method') and 'async' not in row['declaration'].split()
            and not re.search(r'\bset\b', row['declaration'])):
        row = dict(row, result='[UInt64]', pixel_formats=True)
    if module == 'SwiftUI' and row.get('name') == 'View.keyboardType(_:)' and row['parameters'] == ['UIKeyboardType']:
        row = dict(row, parameters=['UIKit.UIKeyboardType'], keyboard_type=True)
    if module == 'SwiftUI' and row.get('name') == 'View.textContentType(_:)' and row['parameters'] == ['UITextContentType?']:
        row = dict(row, parameters=['String?'], text_content_type=True)
    if (module in ('ARKit', 'RealityKit') and row.get('kind') == 'property'
            and not row['parameters'] and row['result'] in METAL_RESULTS
            and row['declaration'].endswith(': ' + row['result'] + ' { get }')):
        row = dict(row, metal_result=row['result'], result=METAL_RESULTS[row['result']])
    # Platform projections share the retained UTF-8 list adapter. Standalone
    # user modules cannot depend on the SDK's internal marshaling helpers.
    if any(t in ('[String]', '[String]?') for t in (*row['parameters'], row['result'])):
        row = dict(row, string_list=True)
    # Only rewrite input positions. A returned CF or protocol object has
    # different ownership and must go through the result adapters.
    inputs = {}
    if module == 'ImmersiveMediaSupport':
        inputs['(any MTLDevice)?'] = '(any Metal.MTLDevice)?'
    if module == 'RealityKit' and 'async' in row.get('declaration', '').split():
        inputs = {'CGImageSource': 'ImageIO.CGImageSource',
                  'CGImage': 'CoreGraphics.CGImage', '[CGImage]': '[CoreGraphics.CGImage]',
                  'any GCDevice': 'GameController.GCDevice', 'any MTLTexture': 'any Metal.MTLTexture'}
    if module == 'RealityKit' and 'async' not in row.get('declaration', '').split():
        inputs.update({'any MTLCommandBuffer': 'any Metal.MTLCommandBuffer',
                       'any MTLTexture': 'any Metal.MTLTexture',
                       '(any MTLTexture)?': '(any Metal.MTLTexture)?',
                       '(any MTLBuffer)?': '(any Metal.MTLBuffer)?'})
        # Unsafe mip/slice constructors require separate range and lifetime checks.
        if row.get('name', '').startswith('ComputeGraphResource.BufferInfo.init('):
            inputs['any MTLBuffer'] = 'any Metal.MTLBuffer'
        if row.get('kind') == 'method':
            results = {'any MTLBuffer': 'Metal.MTLBuffer', '(any MTLBuffer)?': 'Metal.MTLBuffer?',
                       'any MTLTexture': 'Metal.MTLTexture'}
            row = dict(row, result=results.get(row['result'], row['result']))
    return dict(row, sdk_projection=True, parameters=[inputs.get(t, qualify(t)) for t in row['parameters']],
                result=qualify(row['result']))


def external_value(t):
    return (t.removesuffix('?') == DURATION or t.removesuffix('?') in OBJC_OBJECTS
            or t in TRACKING_INPUTS or t == '[CoreGraphics.CGImage]' or t in METAL_ENUMS or t in (FILE_TYPE, ORIENTATION, SWIZZLE)
            or t.removesuffix('?') in EXTERNAL_BOXES)


def retain_object(t, code):
    native = OBJC_OBJECTS[t.removesuffix('?')][1]
    def retain(value):
        return f'Unmanaged.passRetained({value} as {native}).toOpaque()'
    return f'({code}).map {{ {retain("$0")} }}' if t.endswith('?') else retain(code)


def adopt_object(t):
    managed, _, adopt = OBJC_OBJECTS[t.removesuffix('?')]
    if adopt:
        result = f'global::Foundation.SwiftFoundation.{adopt}(data)'
    else:
        result = f'global::ObjCRuntime.Runtime.GetINativeObject<{managed}>(data, owns: true)!'
    return 'data == 0 ? null : ' + result if t.endswith('?') else result


def cs_type(typ, *, mesh_text=False, custom_content=False):
    if typ == HARMONICS:
        return '(' + ', '.join(cs_type(t) for t in HARMONIC_TYPES) + ')'
    if typ.removesuffix('?') == DURATION:
        return 'global::SwiftBindings.SwiftDuration' + ('?' if typ.endswith('?') else '')
    if typ in focus.BINDINGS:
        return focus.BINDINGS[typ]
    if typ in focus.OBJECTS:
        return focus.OBJECTS[typ][0]
    if typ == '[CoreGraphics.CGImage]':
        return 'global::CoreGraphics.CGImage[]'
    if typ in TRACKING_INPUTS:
        return TRACKING_INPUTS[typ][0]
    if typ.removesuffix('?') == ORIENTATION:
        return 'global::' + typ
    if typ == '[any Material]':
        return 'IMaterial[]'
    if typ == '(Float, Float)?':
        return '(float, float)?'
    if typ in ROTOR_TYPES:
        return ROTOR_TYPES[typ]
    if typ in LINE_ENUMS or typ in METAL_ENUMS or typ in ('UIKit.UIKeyboardType', SWIZZLE):
        return 'global::' + typ
    if element := value_array(typ):
        return cs_type(element) + '[]'
    if typ.removesuffix('?') in OBJC_OBJECTS:
        return OBJC_OBJECTS[typ.removesuffix('?')][0] + ('?' if typ.endswith('?') else '')
    if typ.removesuffix('?') == LINE_HEIGHT:
        return 'global::SwiftBindings.Foundation.AttributedStringLineHeight' + ('?' if typ.endswith('?') else '')
    if typ.removesuffix('?') in foundation_keys.VALUES.values():
        return 'global::SwiftBindings.Foundation.' + managed_name(typ.removeprefix('Foundation.'))
    if typ.removesuffix('?') == FILE_TYPE or typ.removesuffix('?') in EXTERNAL_BOXES:
        return 'global::SwiftBindings.' + typ
    if typ == '[UniformTypeIdentifiers.UTType]':
        return 'global::SwiftBindings.UniformTypeIdentifiers.UTType[]'
    if typ == '[Foundation.URL]':
        return 'SwiftFoundationUrl[]'
    if custom_content and typ == 'AXCustomContent.Importance':
        return 'AccessibilityCustomContentImportance'
    if mesh_text and typ in mesh_inputs.TEXT_ENUMS:
        return 'global::CoreText.' + typ
    if typ == '[Int?]?':
        return 'nint?[]?'
    if typ in ('[String]', '[String]?'):
        return 'string[]?' if typ.endswith('?') else 'string[]'
    if typ in value_bindings.LIVE_TYPES:
        return value_bindings.LIVE_TYPES[typ][0]
    if typ in OBSERVED:
        return OBSERVED[typ][0]
    if typ in RANGES:
        kind, scalar = RANGES[typ]
        return f'global::SwiftBindings.SwiftUI.{kind}<{SCALARS[scalar]}>'
    if element := map_value(typ):
        value = 'string' if element == 'String' else managed_name(element)
        return f'global::System.Collections.Generic.IReadOnlyDictionary<string, {value}>' + ('?' if typ.endswith('?') else '')
    if array_element(typ):
        return managed_name(array_element(typ)) + '[]' + ('?' if typ.endswith('?') else '')
    if typ in OPTIONAL_SCALARS or typ in numerics.OPTIONAL:
        return cs_type(typ[:-1]) + '?'
    if typ in numerics.TYPES:
        return numerics.managed(typ)
    return SCALARS.get(typ, SPECIAL.get(typ, managed_name(typ)))


def abi_type(typ):
    if typ in (SWIZZLE, ORIENTATION):
        return 'UInt32', 'uint'
    if typ in METAL_ENUMS:
        return 'UInt64', 'ulong'
    if typ in LINE_ENUMS:
        return 'Int32', 'int'
    if typ == 'Bool':
        return 'UInt8', 'byte'
    if typ in ('Void', '()'):
        return 'Void', 'void'
    if typ in SCALARS:
        return typ, SCALARS[typ]
    return 'UnsafeMutableRawPointer' + ('?' if typ.endswith('?') else ''), 'nint'


class Emitter:
    def __init__(self, bridge, exports):
        self.exports = exports
        self.swift = [(HERE / 'runtime.swift').read_text()]
        self.managed = [(HERE / 'runtime.cs.in').read_text().replace('@BRIDGE@', bridge)]
        self.hasher_emitted = False
        self.pixel_minimum = None
        self.verified_scalars = {}
        self.durations_emitted = False
        self.pixels_emitted = False
        self.mirror_emitted = False
        self.report = []
        self.specializations = []
        self.wrappers = {}
        self.discovered = {}
        self.spatial = {}

    def module(self, name, rows, selection=None, protocols=None, *, adapters=None, modifiers=None,
               prefer_methods=(), view_protocols=(), factory_protocols=()):
        identifier(name)
        self.swift.append('import ' + name)
        self.managed.append('namespace SwiftBindings.' + managed_module(name) + ' {')
        # Only specialize concrete nested types with a known non-generic
        # chain of parents. An open generic parent cannot be named in Swift.
        owners = {}
        for row in sorted((r for r in rows if r['kind'] in ('class', 'struct', 'enum') or r.get('boxedProtocol')),
                          key=lambda r: len(r['path'])):
            if row['generic'] or (len(row['path']) > 1 and owner_name(row) not in owners):
                continue
            if row['status'] == 'available' or (selection is not None and (not row['view'] or view_protocols)
                                                 and row['status'] == 'introduced-later'):
                owners[row['name']] = row
        # Clang's refined types can appear in signatures under a hidden
        # spelling. Only use a public alias chosen by the platform manifest.
        refined = {}
        for alias in rows:
            if (alias['kind'] != 'typealias' or alias['generic'] or alias['name'] not in (selection or ())
                    or alias['status'] not in ('available', 'introduced-later')
                    or len(alias['path']) != 2 or owner_name(alias) not in owners):
                continue
            target = re.fullmatch(r'typealias (\w+) = (__\w+)', alias['declaration'].strip())
            if not target or target[1] != alias['path'][-1]:
                continue
            if target[2] in refined or alias['name'] in owners:
                raise ValueError('Ambiguous refined Swift type ' + alias['name'])
            refined[target[2]] = alias['name']
            owners[alias['name']] = alias
        if name == 'RealityKit' and selection is not None:
            import reality_buffers
            for alias in reality_buffers.aliases(rows, selection):
                owners[alias['name']] = alias
        types = set(owners) if selection is None else set(selection) & set(owners)
        if selection is not None and types != set(selection):
            raise ValueError(f'{name}: missing or unsupported types {sorted(set(selection) - types)}')
        if view_protocols:
            ui.append(self, rows, types, view_protocols)
        if name == 'Spatial' and selection is not None:
            self.spatial = {t: owners[t]['introduced'] if owners[t]['status'] == 'introduced-later' else None
                            for t in types if owners[t]['kind'] == 'struct' and '.' not in t}
        aliases = {}
        for typ in sorted(types):
            alias = managed_name(typ)
            if alias in aliases:
                raise ValueError(f'{name}: ambiguous managed type {alias} for {aliases[alias]} and {typ}')
            aliases[alias] = typ
        # A platform type list opts every concrete type into public member
        # discovery. A dict still permits explicit requirements in focused builds.
        discover = isinstance(selection, list)
        required = set() if discover else {f'{k}.{member}' for k, members in (selection or {}).items()
                                          for member in members}
        # Swift declares members on protocols such as HasHierarchy. Expose the selected
        # requirements on concrete managed types and let swiftc verify their conformance.
        projection = {f'{proto}.{method}': owner for owner, groups in (protocols or {}).items()
                      for proto, methods in groups.items() for method in methods}
        required.update(projection)
        if name == 'SwiftUI' and ('SceneConfiguration' in (protocols or {}) or 'Scene' in (modifiers or {})):
            scene, = (r for r in rows if r['name'] == 'Scene' and r['kind'] == 'protocol' and r['status'] == 'available')
            # Keep the protocol ID for the audit. A configuration stores a transform,
            # not a concrete SwiftUI scene, and has no public type symbol of its own.
            owners['SceneConfiguration'] = scene
            types.add('SceneConfiguration')
        # Snapshot the required protocol members before adding optional candidates.
        # Select by symbol ID: overloads can differ in availability or constraints.
        automatic = set()
        # A static extension with a concrete Self doesn't need an existential
        # box. Check the exact protocol, including unconditional conformance.
        factory_owners = set(view_protocols) | set(factory_protocols)
        style_types = {(p, owners[t]['id']): t for t in types if t in owners
                       for p in set(owners[t].get('ui_protocols', ())).intersection(factory_owners)}
        factories = {}
        equatable = set()
        if discover:
            for row in rows:
                if row['kind'] not in MEMBERS or row['status'] not in ('available', 'introduced-later'):
                    continue
                if row['name'] in (adapters or {}):
                    continue
                parent = owner_name(row)
                if sdk_constant(row):
                    automatic.add(row['id'])
                elif (name == 'Spatial' and row['kind'] == 'func' and parent == 'Functions' and
                        row['parameters'] in (['Angle2D'], ['Angle2DFloat']) and
                        row['result'] == ('Double' if row['parameters'] == ['Angle2D'] else 'Float')):
                    automatic.add(row['id'])
                elif (parent in types or (name == 'CompositorServices' and row['id'] == 'c:@macro@CP_ARKIT_AVAILABLE'
                        and row['declaration'] == 'var CP_ARKIT_AVAILABLE: Bool { get }')):
                    automatic.add(row['id'])
                elif (row['kind'] in ('type.property', 'type.method')
                      and (parent, row.get('concrete_self')) in style_types):
                    # Several extensions can reuse a selector with different Self constraints.
                    factories[row['id']] = style_types[parent, row['concrete_self']]
                    automatic.add(row['id'])
                elif parent in (modifiers or {}) and row['kind'] == 'method':
                    if name == 'SwiftUI' and 'Text' in types and 'AnyView' in types and equatable_modifier(row):
                        equatable.add(row['id'])
                        automatic.add(row['id'])
                        continue
                    if (row['result'] not in (VIEW_RESULTS if parent == 'View' else ('some ' + parent,))
                            and not (name == 'SwiftUI' and placeholder.modifier(row))):
                        continue
                    if set(row['declaration'].split()) & {'async', 'throws', 'rethrows'} and not view_tasks.lower(row).get('view_task'):
                        continue
                    projection[row['name']] = modifiers[parent]
                    automatic.add(row['id'])
        methods = {(owner_name(r), pascal(r['path'][-1].split('(')[0]))
                   for r in rows if r['id'] in automatic and r['kind'].endswith('method')
                   and owner_name(r) in prefer_methods}
        properties = {(projection.get(r['name'], owner_name(r)), pascal(r['path'][-1]))
                      for r in rows if r['kind'].endswith('property') and (selection is None or r['name'] in required or r['id'] in automatic)}
        toolbar_arity = sum(1 for r in rows if r['id'] in automatic and r['kind'] == 'type.property' and
                            owner_name(r) == 'ToolbarPlacement' and r['result'] == 'ToolbarPlacement') if name == 'SwiftUI' else 0
        primitives = scalar_aliases(rows, types) if selection is not None else {}
        if discover:
            aliases = sdk_scalars(rows, types)
            for alias, scalar in aliases.items():
                if primitives.get(alias, scalar) != scalar:
                    raise ValueError(f'Conflicting SDK scalar alias {name}.{alias}')
            self.verified_scalars.update(aliases)
            primitives.update(aliases)
        raw = raw_operands(rows, types) if name == 'UIKit' and selection is not None else {}
        if name == 'RealityKit' and selection is not None:
            primitives.update(concrete_aliases(rows, types))
        # Swift permits identical static and instance selectors. Keep the original
        # instance spelling and disambiguate factories before resolving C# overloads.
        symbol_instances = {(r['name'], tuple(r['parameters'])) for r in rows
                            if r['kind'] in ('method', 'property') and r['id'] in automatic} if name == 'Symbols' else set()
        self_aliases = {owner_name(r) for r in rows if r['kind'] == 'typealias' and r['status'] == 'available'
                        and r['declaration'].strip() == 'typealias Element = ' + owner_name(r)}
        by_owner = defaultdict(list)
        seen = {}
        for row in rows:
            if selection is not None and row['name'] not in required and row['id'] not in automatic:
                continue
            owner = projection.get(row['name'], owner_name(row))
            if (name == 'CompositorServices' and row['kind'] == 'var' and row['id'] == 'c:@macro@CP_ARKIT_AVAILABLE'
                    and row['result'] == 'Bool' and owner == 'Functions'):
                row = dict(row, kind='func', constant=True)
            elif discover and sdk_constant(row):
                row = dict(row, kind='func', constant=True, constant_type=row['result'],
                           result='String' if row['result'] == 'CFString' else CONSTANT_ALIASES.get(row['result'], row['result']))
                # Swift reports an overflowing Int literal for NSUIntegerMax.
                # Return the unsigned, pointer-sized value from Metal.h.
                if metal_stride(name, row):
                    row = dict(row, result='UInt')
            if name == 'WebKit' and owner == 'WKWebView' and discover:
                import web_calls
                row = web_calls.lower(row)
                if row.get('web_call') and web_calls.SUPPORT not in self.swift:
                    self.swift.append(web_calls.SUPPORT)
            if row['id'] in equatable:
                owner = 'Text'
                row = dict(row, generic=False, result='AnyView', erase_view=True)
            if row['id'] in factories:
                owner = factories[row['id']]
                row = dict(row, generic=False)
                if owner_name(row) in factory_protocols:
                    row['factoryProtocol'] = owner_name(row)
            if view_protocols and row['kind'] == 'init' and owner in types:
                row = ui.lower_initializer(row, view_protocols)
            if (row['name'] in projection and owner in types and row['kind'] in ('type.method', 'type.property')
                    and row.get('concrete_self') == owners[owner]['id']):
                row = dict(row, generic=False)
            if name == 'Spatial' and selection is not None:
                row = lower_binary_float(row, owner)
            if name == 'RealityKit' and selection is not None:
                if owner in ('Entity.ChildCollection', 'RealityViewEntityCollection'):
                    from reality_collections import lower_sequence
                    row = lower_sequence(row, owner)
                if owner == 'Entity':
                    row = lower_entity(row)
                if (row['name'] == 'Entity.anchor' and row['kind'] == 'property'
                        and row['result'] == '(any HasAnchoring)?'
                        and row['declaration'].strip() == '@MainActor @preconcurrency var anchor: (any HasAnchoring)? { get }'):
                    row = dict(row, result='Entity?', optional_anchor=True)
                if (row['name'] == 'SceneEvents.AnchoredStateChanged.anchor' and row['kind'] == 'property'
                        and row['declaration'] == 'let anchor: any HasAnchoring'):
                    row = dict(row, result='Entity')
                if (owner.startswith('ComponentEvents.') and row['kind'] == 'property'
                        and row['declaration'] == 'let componentType: any Component.Type'):
                    row = dict(row, component_type=True)
            if name == 'SwiftUI' and owner in ('AnyView', 'SceneConfiguration') and row['name'] in projection:
                row = view_tasks.lower(triggers.lower(row))
            if name == 'SwiftUI' and selection is not None and owner in ('AnyView', 'SceneConfiguration', 'Text'):
                row = preferences.lower(environment.lower(row))
            if name == 'SwiftUI' and selection is not None and owner in ('AnyView', 'SceneConfiguration'):
                row = visual_effects.lower(placeholder.lower(menu_builders.lower(row, types)))
            if name == 'SwiftUI' and selection is not None and owner in ('EnvironmentValues', 'SceneConfiguration'):
                row = value_bindings.live(row)
            if name == 'SwiftUI' and owner == 'SceneConfiguration' and row['name'] in projection:
                if (row['kind'] != 'method' or row['path'][0] != 'Scene' or row['result'] != 'some Scene'
                        or 'async' in row['declaration'].split() or 'throws' in row['declaration'].split()):
                    raise ValueError('Expected a synchronous SwiftUI scene modifier: ' + row['name'])
                if (row['name'] == 'Scene.windowStyle(_:)' and row['parameters'] == ['S'] and
                        row['declaration'].strip() == 'nonisolated func windowStyle<S>(_ style: S) -> some Scene where S : WindowStyle'):
                    row = dict(row, generic=False, parameters=['WindowStyle'])
                row = dict(row, result=owner, scene_modifier=True)
            if (name == 'SwiftUI' and selection is not None and owner == 'PhysicalMetricsConverter'
                    and row['path'][-1] in ('convert(_:from:)', 'convert(_:to:)')
                    and row['result'] in ('CGFloat', 'Size3D', 'Rect3D', 'Point3D')
                    and row['parameters'] == [row['result'], 'UnitLength']):
                row = dict(row, metric_conversion=True, spatial_result=row['result'] != 'CGFloat')
            if name == 'SwiftUI' and selection is not None and owner == 'EnvironmentValues' and row['kind'] == 'property':
                if row['name'] == 'EnvironmentValues.immersiveSpaceDisplacement' and row['result'] == 'Pose3D':
                    row = dict(row, spatial_result=True)
                if row['name'] == 'EnvironmentValues.worldTrackingLimitations' and row['result'] == 'Set<WorldTrackingLimitation>':
                    row = dict(row, result='[WorldTrackingLimitation]', tracking_set=True)
            if name == 'SwiftUI' and selection is not None and owner in ('AnyView', 'AnyShapeStyle'):
                if owner == 'AnyView':
                    row = lower_geometry_change(row)
                    row = lower_drag_item(lower_drag_text(lower_namespace(row)))
                    row = lower_text_transfer(row)
                    row = lower_rotor(row)
                row = ui.lower(lower_styles(row), view_protocols)
                row = lower_toolbar(lower_size_range(row), toolbar_arity)
            if name == 'SwiftUI' and selection is not None and owner in ('AnyView', 'Text', 'AccessibilityView'):
                # Keep the entire generic signature intact until binding specialization.
                row = dict(row, swiftui_text=True) if "Binding<String>" in row["parameters"] else lower_text(row)
                if (owner in ('AnyView', 'AccessibilityView') and row['path'][-1] == 'accessibilityCustomContent(_:_:importance:)'
                        and len(row['parameters']) == 3 and row['parameters'][-1] == 'AXCustomContent.Importance'):
                    row = dict(row, custom_content=True)
            if name == 'SwiftUI' and selection is not None and any(t in RANGES for t in row['parameters']):
                row = dict(row, swiftui_ranges=True)
            # Clang newtypes inherit Hashable from a constrained Swift extension.
            # Only specialize the exact, concrete receiver in the SDK graph.
            if (selection is not None and owner in types and row['generic']
                    and row['id'].startswith('s:s20_SwiftNewtypeWrapperPsSHRzSH8RawValueSYRpzrlE')
                    and row['id'].endswith('::SYNTHESIZED::' + owners[owner]['id'])
                    and (hash_method(row) or (row['kind'] == 'property' and row['path'][-1] == 'hashValue'
                         and row['declaration'] == 'var hashValue: Int { get }' and row['result'] == 'Int'))):
                row = dict(row, generic=False)
            if selection is not None and owner in types and hash_method(row):
                row = dict(row, hash_into=True)
            if discover and owner in types and owners[owner]['kind'] in ('struct', 'enum'):
                row = lower_coding(row)
            if row['kind'] == 'func.op' and selection is not None and owner in types:
                row = lower_operator(concrete_operands(row, owner, raw))
            if row['kind'] == 'enum.case' and owner in types:
                row = lower_case(row, owner)
            if refined:
                row = dict(row, parameters=[refined.get(p, p) for p in row['parameters']],
                           result=refined.get(row['result'], row['result']))
            if row['result'] in primitives or any(p in primitives for p in row['parameters']):
                row = dict(row, parameters=[primitives.get(p, p) for p in row['parameters']],
                           result=primitives.get(row['result'], row['result']))
            intervals = {'TimeInterval': 'Double', 'TimeInterval?': 'Double?'}
            if any(t in intervals for t in (*row['parameters'], row['result'])):
                row = dict(row, parameters=[intervals.get(t, t) for t in row['parameters']],
                           result=intervals.get(row['result'], row['result']))
            if name == 'ARKit' and selection is not None and owners.get(owner, {}).get('provider'):
                # Only a concrete, nonthrowing stream can share the provider iterator ABI.
                updates = re.fullmatch(r'some AsyncSequence<([A-Za-z]\w*(?:\.[A-Za-z]\w*)*), Never>', row['result'])
                if (updates and updates[1] in types and row['kind'] == 'property'
                        and not row['parameters'] and row['declaration'].strip().endswith('{ get }')):
                    row = dict(row, provider_element=updates[1])
                # Only the two concrete provider signatures have an iterator adapter.
                match = re.fullmatch(r'AnchorUpdateSequence<([A-Za-z]\w*)>', row['result'])
                if match and match[1] in types and (
                        (row['kind'] == 'property' and row['path'][-1] == 'anchorUpdates' and
                         not row['parameters'] and 'set' not in row['declaration']) or
                        (row['kind'] == 'method' and row['path'][-1] == 'anchorUpdates(forID:)' and
                         row['parameters'] == ['UUID'])):
                    row = dict(row, anchor_type=match[1])
            if name == 'ARKit' and row['result'] == '[ARKitSession.AuthorizationType]' and row['kind'] == 'type.property':
                row = dict(row, result='UInt32', permissions=True)
            if name == 'SwiftUI' and owner == 'AnyView' and row['result'] in VIEW_RESULTS:
                if row['parameters'] in (['UserDefaults'], ['Set<String>', 'Set<String>']):
                    row = dict(row, shared_settings=True)
                # Pass boxes through the array ABI and deduplicate in Swift,
                # using the platform type's Hashable implementation.
                elements = {i: p[4:-1] for i, p in enumerate(row['parameters'])
                            if p.startswith('Set<') and p.endswith('>') and p[4:-1] in types}
                if elements and not row['generic']:
                    params = [f'[{elements[i]}]' if i in elements else p for i, p in enumerate(row['parameters'])]
                    row = dict(row, parameters=params, view_sets=tuple(elements))
                # Keep opaque modifier result types inside Swift. Every returned handle stores
                # exactly AnyView, even when the original view came from an app-specific module.
                if selection is not None and row['path'][-1].partition('(')[0] in ('fileImporter', 'fileMover', 'onOpenURL'):
                    lower = lower_file_modifier
                elif selection is not None and row['path'][-1].partition('(')[0] in ('navigationDocument', 'fileExporter'):
                    lower = lower_text_document
                elif selection is not None and (row['path'][-1].startswith('popover(') or
                        row['parameters'][:1] in (['Binding<Item?>'], ['Binding<Optional<D>>'], ['D.Type'])):
                    lower = lower_item_presentation
                elif selection is not None and row['path'][-1].partition('(')[0] in focus.VALUE_METHODS:
                    lower = focus.lower_value
                elif selection is not None and any('FocusState<' in p for p in row['parameters']):
                    lower = focus.lower
                elif 'Binding<C>' in row['parameters'] or row['name'] in ('View.searchCompletion(_:)', 'View.tag(_:includeOptional:)'):
                    lower = lower_search_tokens
                elif selection is not None and row['name'] in SELECTION_MODIFIERS:
                    lower = lower_selection
                elif 'Binding<String>' in row['parameters'] or 'Binding<V>' in row['parameters']:
                    lower = lower_observed
                elif 'Binding<E?>' in row['parameters'] or 'E?' in row['parameters']:
                    lower = lower_error_dialog
                elif 'Binding<T?>' in row['parameters'] or 'T?' in row['parameters']:
                    lower = lower_data_dialog
                else:
                    lower = lower_bool_modifier if 'Binding<Bool>' in row['parameters'] else lower_content_builders
                row = dict(lower(row), result='AnyView', erase_view=True)
            if name == 'SwiftUI' and (row.get('erase_view') or row.get('attachment')):
                if row['kind'] == 'method' and row['path'][0] in ('View', 'AccessibilityView'):
                    payloads = {p: fields for p in row['parameters'] if p not in VIEW_ACTIONS
                                and (fields := payload_arguments(p)) and set(fields) <= types}
                    if payloads or any(p in VIEW_ACTIONS for p in row['parameters']):
                        view_owned = (len(payloads) == 1 and row['parameters'][-1] in payloads and
                                      payloads[row['parameters'][-1]] == [VIEW_LISTENERS.get(row['name'])])
                        row = dict(row, view_action=True, payloads=payloads, view_owned=view_owned)
            if row['result'] in ('Self', 'Self?') and owner in owners:
                row = dict(row, result=row['result'].replace('Self', owner))
            if row['name'] in types and row['kind'] in ('struct', 'class', 'enum'):
                self.report.append(dict(module=name, name=row['name'], id=row['id'], status='type',
                                        managed=f'SwiftBindings.{managed_module(name)}.{managed_name(row["name"])}'))
                continue
            if selection is not None and row['status'] == 'introduced-later' and row['introduced']:
                row = dict(row, status='available', requires=row['introduced'])
            if owner in owners and owners[owner]['status'] == 'introduced-later' and row['status'] == 'available':
                minimum = max(version(owners[owner]['introduced']), version(row.get('requires', '0.0')))
                row = dict(row, requires='.'.join(map(str, minimum)))
            if selection is not None:
                if name == 'ARKit':
                    row = tracking_inputs(row)
                    if row.get('tracking'):
                        for framework in ('ImageIO', 'GameController', 'CoreVideo'):
                            if 'import ' + framework not in self.swift:
                                self.swift.append('import ' + framework)
                if name == 'RealityKit' and row['name'] in mesh_inputs.TARGETS:
                    row = mesh_inputs.lower(row)
                row = typed_throws(qualify_platform_types(lower_sets(row, types), name), name)
                if any('SwiftAny' in t or HASHABLE_MAP in t for t in (*row['parameters'], row['result'])):
                    import any_values
                    if any_values.SWIFT not in self.swift:
                        self.swift.append(any_values.SWIFT)
                        # Module generation has already opened its C# namespace.
                        # Keep the shared value in the root namespace, once.
                        self.managed.insert(1, any_values.MANAGED)
                if (name == 'ARKit' and self.pixel_minimum and row['kind'] == 'property'
                        and not row['parameters'] and row['result'].removesuffix('?') == 'CVReadOnlyPixelBuffer'
                        and row['declaration'].endswith(': ' + row['result'] + ' { get }')):
                    minimum = max(version(self.pixel_minimum), version(row.get('requires', '0.0')))
                    row = dict(row, pixel_buffer=True, requires='.'.join(map(str, minimum)))
                if owner in self_aliases:
                    row = tuple_result.element_alias(row, owner)
                if (name == 'RealityKit' and owner in ('ModelEntity', 'ModelComponent') and row['kind'] == 'init'
                        and '[any Material]' in row['parameters'] and 'async' not in row['declaration'].split()):
                    row = dict(row, material_list=True)
                if name == 'RealityKit' and row['parameters'].count('(Float, Float)?') == 1:
                    row = dict(row, optional_pair=True)
                if (name == 'ARKit' and row['kind'] == 'property' and row['result'] == '(any DataProvider)?'
                        and row['declaration'].startswith('let ') and 'DataProvider.state' in (adapters or {})):
                    row = dict(row, optional_provider=True)
                if name == 'ARKit' and row['name'] == 'CameraVideoFormat.pixelFormat' and row['result'] == 'OSType':
                    row = dict(row, result='UInt32')
                if (row['kind'] == 'property' and row['result'] == 'Mirror'
                        and row['path'][-1] == 'customMirror' and not row['parameters']
                        and row['declaration'].strip() == 'var customMirror: Mirror { get }'):
                    row = dict(row, custom_mirror=True)
                if name in ('SwiftUI', 'RealityKit', 'ARKit'):
                    row = spatial_references(row, self.spatial, owners)
                if 'import CoreGraphics' not in self.swift and any(
                        t.removesuffix('?') in numerics.GEOMETRY for t in [*row['parameters'], row['result']]):
                    self.swift.append('import CoreGraphics')
            if name == 'SwiftUI' and owner == 'ScrollPosition' and selection is not None:
                row = value_bindings.scroll_position(row)
            if name == 'SwiftUI' and owner.startswith('TabViewCustomization') and selection is not None:
                row = value_bindings.customization(row)
            row = tuple_result.lower(row, types)
            skip = reason(row, owners.get(owner), types)
            if selection is not None and skip in ('unsupported-parameter', 'unsupported-result'):
                # Preserve all existing value-type projections. Use the paired class
                # registry only for a previously unrepresentable signature.
                lowered = lower_cf_references(objc_peers.lower(row, name), types)
                if reason(lowered, owners.get(owner), types) in ('unsupported-parameter', 'unsupported-result'):
                    # PhysicalMetricsConverter overloads must preserve the input
                    # shape and UnitLength. Never bypass metric validation by
                    # independently qualifying the parameter and result types.
                    metric = (name == 'SwiftUI' and owner == 'PhysicalMetricsConverter'
                              and row['path'][-1] in ('convert(_:from:)', 'convert(_:to:)'))
                    if not metric or row['parameters'] == [row['result'], 'UnitLength']:
                        lowered = share_owners(lowered, name, types)
                if not reason(lowered, owners.get(owner), types):
                    row, skip = lowered, None
                    for typ in [*row['parameters'], row['result']]:
                        if (typ.removesuffix('?') in CF_PEERS.values() or typ.removesuffix('?') == ORIENTATION or
                                typ.removesuffix('?') in SHARED_OWNERS.values()):
                            dependency = 'import ' + typ.partition('.')[0]
                            if dependency not in self.swift:
                                self.swift.append(dependency)
                    for peer in row.get('objcPeers', ()):
                        dependency = 'import ' + objc_peers.MODULES[peer]
                        if dependency not in self.swift:
                            self.swift.append(dependency)
            entry = dict(module=name, name=row['name'], id=row['id'], status=skip)
            if row.get('objcPeers'):
                entry['objcPeers'] = row['objcPeers']
            self.report.append(entry)
            if skip:
                continue
            api = row['path'][-1].split('(')[0]
            if row['kind'] == 'init':
                api = 'Create' + ''.join(pascal(k) for k in labels(row) if k != '_')
            member = 'HashInto' if row.get('hash_into') else row.get('web_call', pascal(api))
            if row.get('attachmentFactory'):
                member = 'WithAccessibilityLabel'
            if native_not_found(name, row):
                member = 'NSNotFoundNative'
            if row.get('constant') and 'constant_type' not in row:
                member = 'IsARKitAvailable'
            if name == 'Spatial' and selection is not None and row['kind'] == 'init':
                import spatial_storage
                if plan := spatial_storage.projection(row):
                    if 'import VSBSpatialStorage' not in self.swift:
                        self.swift.append('import VSBSpatialStorage')
                    for t in row['parameters']:
                        if t in owners and owners[t]['status'] == 'introduced-later':
                            minimum = max(version(owners[t]['introduced']), version(row.get('requires', '0.0')))
                            row = dict(row, requires='.'.join(map(str, minimum)))
                    entry['spatialInit'] = dict(plan, minimum=row.get('requires'))
                    member = plan.get('member', member)
                    if 'function' in plan:
                        row = dict(row, spatial_factory=plan['function'])
            if row['id'] in factories:
                # Protocol factories often share a base name with a property or the
                # conforming type. Keep the Swift name on unambiguous properties.
                if row['kind'] == 'type.method':
                    member = 'Create' + member
                elif member == managed_name(owner) or (owner, member) in properties:
                    member = 'Default' + member
            if row.get('view_task') and row['name'].startswith('View.task(id:'):
                member = 'TaskWithId'
            if row.get('keyed'):
                member = 'Get' + pascal(row['keyed'])
            if row.get('scroll_text_id'):
                member = 'GetTextViewID'
            if name == 'SwiftUI' and row['name'] == 'ScrollPosition.scrollTo(x:)':
                member = 'ScrollToX'
            if name == 'SwiftUI' and row['name'] == 'ScrollPosition.scrollTo(y:)':
                member = 'ScrollToY'
            if row.get('size_change'):
                member = 'OnSizeChange3D' if '3D' in api else 'OnSizeChange'
            if row.get('rotor'):
                member = row['rotor']
            if row.get('drag_item'):
                member = row['drag_item']
            if row.get('transfer'):
                member = row['transfer']
            if row.get('document_member'):
                member = row['document_member']
            if row.get('component_pair'):
                member = 'CreateComponents'
            if row.get('drag_text'):
                member = 'DraggableText'
            # Preserve TransformMatrix(null) for the existing Entity? overload.
            if (name == 'RealityKit' and row['name'] == 'Entity.transformMatrix(relativeTo:)'
                    and row['parameters'] == ['Entity.CoordinateSpaceReference']):
                member = 'TransformMatrixInSpace'
            if row.get('tracking') == 'image':
                member = 'Create'
            if row.get('binary_float'):
                member += 'From' + row['binary_float']
            if row.get('entity_sequence') and 'preservingWorldTransforms:' in row['name']:
                member += 'Sequence'
            if row.get('coding'):
                member = row['coding']
            if member == 'Background' and 'IInsettableShape' in row.get('ui_params', ()):
                member += 'Insettable'
            if member == 'ContainerShape' and 'IRoundedRectangularShape' in row.get('ui_params', ()):
                member += 'Rounded'
            if member == 'KeyboardShortcut' and row['parameters'] == ['KeyboardShortcut?']:
                member += 'Optional'
            if row.get('focus_value'):
                member = row['focus_value']
            if row.get('environment_object'):
                member = row['environment_object']
            if row.get('shape_style') and member == 'Tint':
                member = 'TintStyle'
            if row.get('editable_tokens'):
                member += 'Editable'
            if row.get('dialog_error'):
                member += row['dialog_error']
            if row['kind'].startswith('type.') and (row['name'], tuple(row['parameters'])) in symbol_instances:
                member = ('Create' if row['kind'] == 'type.method' else 'Default') + member
            if owner == 'ProgressiveImmersionStyle' and row['kind'] == 'type.method' and member == 'Progressive':
                member = 'CreateProgressive'
            if owner == 'RotationAxis3D' and row['kind'] == 'type.property' and member in ('X', 'Y', 'Z'):
                member = 'Unit' + member
            if row.get('actor_call') or 'async' in row['declaration'].split():
                member = ('Get' if row['kind'].endswith('property') else '') + member + 'Async'
            key = (owner, member, tuple(cs_type(t).rstrip('?') for t in row['parameters']))
            if (owner, member) in methods and row['kind'].endswith('property'):
                member = 'Default' + member
                key = (owner, member, key[-1])
            if (owner, member) in properties and (owner, member) not in methods and not row['kind'].endswith('property'):
                member += ''.join(pascal(k) for k in labels(row) if k != '_') or 'Value'
                key = (owner, member, key[-1])
            # Appending Swift labels can produce another property name:
            # timeZone(separator:) and timeZoneSeparator can coexist in Swift.
            if row['kind'].endswith('method') and (name == 'Foundation' or member == 'Finalize'):
                member = projected_method(owner, member, properties)
                key = (owner, member, key[-1])
            if key in seen and row['kind'] != 'init':
                member += ''.join(pascal(k) for k in labels(row) if k != '_')
                key = (owner, member, key[-1])
            if row['path'][-1].startswith('convert('):
                member = 'Convert' + ''.join(pascal(k) for k in labels(row) if k != '_')
                key = (owner, member, key[-1])
            # Swift permits a static and instance property of the same
            # name. Keep the first public spelling stable. Disambiguate
            # only when dispatch is proven by the receiver's kind.
            if selection is not None and not (name == 'Spatial' and owner == 'RotationAxis3DFloat'):
                # The SIMD adapter already owns x/y/z on the float rotation axis.
                alias = disambiguate_member(row['kind'], owner, member, seen.get(key))
                if alias and (owner, alias) not in methods and (owner, alias) not in properties:
                    member, key = alias, (owner, alias, key[-1])
            if key in seen or member in ('Dispose', 'Handle', managed_name(owner)):
                entry['status'] = 'name-collision'
                continue
            seen[key] = row['kind']
            by_owner[owner].append((row, member, entry))
        if required:
            missing = required - {row['name'] for group in by_owner.values() for row, _, _ in group}
            if missing:
                raise ValueError(f'{name}: missing or unsupported selectors {sorted(missing)}')
        for owner in sorted(types | set(by_owner)):
            if owner == 'Functions':
                self.managed.append('public static class Functions {')
            else:
                for part in owner.split('.'):
                    identifier(part)
                alias = managed_name(owner)
                view = owners[owner]['view']
                base = 'global::SwiftBindings.SwiftUI.View' if view else 'IDisposable'
                if name == 'ARKit' and owners[owner]['provider']:
                    base = f'IDataProvider<{alias}>' if 'DataProvider.state' in (adapters or {}) else 'IDataProvider'
                body_source = view and name == 'SwiftUI' and 'View.body' in (adapters or {})
                if body_source:
                    base += ', IViewBodySource'
                override = 'override ' if view else ''
                self.managed.append(f'''public sealed partial class {alias} : {base} {{
    internal SwiftHandle Handle {{ get; }}
    internal {alias}(nint retained) => Handle = new SwiftHandle(retained);
    public {override}void Dispose() => Handle.Dispose();''')
                if name == 'WebKit' and discover and owner in ('WKWebView', 'WKFindConfiguration', 'WKPDFConfiguration'):
                    import web_calls
                    web_calls.peer(self, owner)
                if name == 'ARKit' and owners[owner]['provider']:
                    self.managed.append('SwiftHandle IDataProvider.ProviderHandle => Handle;')
                if body_source:
                    self.managed.append('SwiftHandle IViewBodySource.BodyHandle => Handle;')
                if view:
                    info = owners[owner]
                    self.host_view(name, info.get('specializedType', owner), info['introduced'] if info['status'] == 'introduced-later' else None)
            for row, member, entry in by_owner[owner]:
                start = len(self.managed)
                self.member(name, owner, owners.get(owner, {}), row, member, entry)
                if row['id'] in automatic and row['name'] not in required:
                    self.discovered[name, row['id']] = range(start, len(self.managed))
            self.managed.append('}')
        self.managed.append('}')

        if name == 'Spatial' and 'EulerAngles.Order' in types:
            # The SDK declares these public constants on the refined type, which
            # has no public path in the graph. Obtain them from Swift and keep
            # these helpers separate from the graph's coverage counts.
            self.managed.append('namespace SwiftBindings.Spatial { public sealed partial class EulerAnglesOrder {')
            for order in ('xyz', 'zxy'):
                symbol = 'vsbeulerorder' + order
                self.swift.append(f'public func {symbol}() -> UnsafeMutableRawPointer {{ vsbRetain(Spatial.EulerAngles.Order.{order}) }}')
                self.managed.append(f"""    [DllImport("__Internal", EntryPoint = "@{symbol}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {symbol}();
    public static EulerAnglesOrder {order.title()} => new EulerAnglesOrder({symbol}());""")
            self.managed.append('} }')

        if not self.durations_emitted and any(t.removesuffix('?') == DURATION for members in by_owner.values()
                                              for row, _, _ in members for t in (*row['parameters'], row['result'])):
            self.durations_emitted = True
            self.swift.append((HERE / 'adapters/Duration.swift').read_text())
            self.managed.append((HERE / 'adapters/Duration.cs.in').read_text())

        if not self.pixels_emitted and any(row.get('pixel_buffer') for members in by_owner.values()
                                           for row, _, _ in members):
            self.pixels_emitted = True
            floor = version(self.pixel_minimum)
            number = '.'.join(map(str, floor if floor[2] else floor[:2]))
            self.swift.append((HERE / 'adapters/PixelBuffer.swift').read_text().replace('@MINIMUM@', number))
            self.managed.append((HERE / 'adapters/PixelBuffer.cs.in').read_text()
                                .replace('@MINIMUM@', number).replace('@VERSION@', ', '.join(map(str, floor))))

        if not self.mirror_emitted and any(row.get('custom_mirror') for members in by_owner.values()
                                           for row, _, _ in members):
            self.mirror_emitted = True
            self.swift.append((HERE / 'adapters/Mirror.swift').read_text())
            self.managed.append((HERE / 'adapters/Mirror.cs.in').read_text())

        if not self.hasher_emitted and any(row.get('hash_into') for members in by_owner.values()
                                           for row, _, _ in members):
            self.hasher_emitted = True
            self.emit_hasher()

    def emit_hasher(self):
        self.swift.append('''public func vsbnewhasher() -> UnsafeMutableRawPointer { vsbRetain(Swift.Hasher()) }
public func vsbcurrenthash(_ me: UnsafeMutableRawPointer) -> Int {
    let snapshot = vsbBorrow(me, Swift.Hasher.self).value
    return snapshot.finalize()
}''')
        self.managed.append('''namespace SwiftBindings {
    /// <summary>Accumulates Swift Hashable values within the current process.</summary>
    public sealed class SwiftHasher : IDisposable {
        internal SwiftHandle Handle { get; } = new SwiftHandle(vsbnewhasher());
        [DllImport("__Internal", EntryPoint = "@vsbnewhasher@")]
        [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
        private static extern nint vsbnewhasher();
        [DllImport("__Internal", EntryPoint = "@vsbcurrenthash@")]
        [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
        private static extern nint vsbcurrenthash(SwiftHandle me);
        /// <summary>Finalize a copy so further values can be appended.</summary>
        public nint GetCurrentHash() { lock (Handle) return vsbcurrenthash(Handle); }
        public void Dispose() { lock (Handle) Handle.Dispose(); }
    }
}''')

    def host_view(self, module, owner, minimum=None):
        prefix = f'@available(visionOS {minimum}, *) ' if minimum else ''
        guard = 'global::VisionOS.Platform.Require(' + minimum.replace('.', ', ') + '); ' if minimum else ''
        # Specialize UIHostingController in Swift where the concrete View type is known.
        symbol = 'vsb' + sha256(f'hosting:{module}.{owner}'.encode()).hexdigest()[:16]
        if 'import SwiftUI' not in self.swift:
            self.swift.append('import SwiftUI')
        self.swift.append(f'''{prefix}@MainActor public func {symbol}(_ me: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {{
    let view = vsbBorrow(me, {module}.{owner}.self).value
    return Unmanaged.passRetained(UIHostingController(rootView: view)).toOpaque()
}}''')
        # AnyView is a Swift value type. Transfer an initialized, typed allocation to the
        # platform bridge. The two modules have distinct private VSBStorage definitions.
        export = 'vsb' + sha256(f'view:{module}.{owner}'.encode()).hexdigest()[:16]
        self.swift.append(f'''{prefix}@MainActor public func {export}(_ me: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {{
    let result = UnsafeMutablePointer<SwiftUI.AnyView>.allocate(capacity: 1)
    result.initialize(to: SwiftUI.AnyView(vsbBorrow(me, {module}.{owner}.self).value))
    return UnsafeMutableRawPointer(result)
}}''')
        self.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{export}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {export}(SwiftHandle me);
    protected override nint ExportView() {{ {guard}return {export}(Handle); }}

    [DllImport("__Internal", EntryPoint = "@{symbol}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {symbol}(SwiftHandle me);
    protected override nint CreateRetainedController() {{ {guard}return {symbol}(Handle); }}''')

    def member(self, module, owner, info, row, member, entry):
        if dispatch_macro(module, row) or metal_stride(module, row) or native_not_found(module, row):
            entry['nativeConstant'] = row['result']
            if 'import VSBSDKConstants' not in self.swift:
                self.swift.append('import VSBSDKConstants')
        kind, args = row['kind'], row['parameters']
        prop = kind.endswith('property') or row.get('constant', False)
        instance = kind in ('property', 'method')
        context = row['declaration'] + ' ' + info.get('declaration', '')
        main = ('@MainActor' in context or row.get('web_call') or row.get('erase_view', False)
                or row.get('scene_modifier', False) or (module == 'SwiftUI' and owner == 'EnvironmentValues'))
        if module == 'RealityKit' and owner == 'RealityViewEntityCollection':
            main = True
        asynchronous = row.get('actor_call') or 'async' in row['declaration'].split()
        throws = ('throws' in row['declaration'].split() or 'typed_failure' in row or
                  bool(row.get('web_call') and row['web_call'] != 'FindWithCompletion'))
        result = row['result']
        if kind == 'init':
            result = owner + ('?' if 'init?' in row['declaration'] else '')
        managed_type = 'ARKitSession.AuthorizationType[]' if row.get('permissions') else cs_type(result)
        if row.get('pixel_formats'):
            managed_type = 'global::Metal.MTLPixelFormat[]'
        if row.get('entity_resource'):
            managed_type = 'global::SwiftBindings.SwiftUI.' + managed_type
        if row.get('component_type'):
            managed_type = 'ComponentType'
        if element := row.get('provider_element'):
            managed_type = f'ProviderUpdates<{managed_name(element)}>'
        if row.get('optional_provider'):
            managed_type = 'IDataProvider?'
        fields = row.get('tuple_fields')
        if fields:
            managed_type = tuple_result.signature(fields, result.endswith('?'))
        if row.get('pixel_buffer'):
            managed_type = 'global::SwiftBindings.CoreVideo.' + result
        keyed = row.get('keyed')
        if row.get('optional_labels'):
            managed_type = 'string[]?'
        if row.get('custom_mirror'):
            managed_type = 'global::SwiftBindings.SwiftMirror'
        if row.get('spatial_result'):
            managed_type = 'global::SwiftBindings.Spatial.' + result
        if module == 'SwiftUI' and owner == 'EnvironmentValues' and prop:
            entry['environmentType'] = managed_type
        prefix = 'public ' + ('' if instance else 'static ') + managed_type + ' ' + member
        swift_name = 'vsb' + row['web_call'] if row.get('web_call') else row['path'][-1].split('(')[0]
        direct = '$s' + row['id'][2:]
        can_import = (kind == 'func' and not main and not asynchronous and row['id'].startswith('s:') and direct in self.exports
                      and all(p in SCALARS for p in args) and result in (*SCALARS, '()', 'Void'))
        entry.update(status='direct' if can_import else 'swift-wrapper',
                     managed=f'SwiftBindings.{managed_module(module)}.{managed_name(owner)}.{member}')
        if row.get('associated_case'):
            entry['associatedCase'] = True
        if row.get('pixel_buffer'):
            entry['pixelBuffer'] = True
        if row.get('tracking'):
            entry['trackingInput'] = row['tracking']
        if row.get('metal_result'):
            entry['metalResult'] = row['metal_result']
        if row.get('provider_element'):
            entry['providerElement'] = row['provider_element']
        if row.get('binary_float'):
            entry['binaryFloat'] = row['binary_float']
        if row.get('coding'):
            entry['coding'] = row['coding']
        if row.get('attachment'):
            entry['builderSpecialization'] = row['attachment']
        if row.get('anchorType'):
            entry['anchorType'] = row['anchorType']
        if row.get('sequenceElement'):
            entry['sequenceElement'] = row['sequenceElement']
        if row.get('animationValue'):
            entry['animationValue'] = row['animationValue']
        if factory_protocol := row.get('factoryProtocol'):
            entry['factoryProtocol'] = factory_protocol
        base = module + '.' + info.get('specializedType', owner)
        prefix_swift = module if kind == 'func' else base
        if instance:
            prefix_swift = 'receiver' if asynchronous else f'vsbBorrow(me, {base}.self).value'
        callee = base if kind == 'init' else prefix_swift + '.`' + swift_name + '`'
        if factory_protocol == 'ShapeStyle' and kind == 'type.property':
            # Color.red and ShapeStyle.red are distinct symbols. Give lookup
            # protocol context before recovering the concrete Self already
            # proven by the graph. The SIL audit checks the getter actually used.
            if owner != result:
                raise ValueError('Unexpected shape style factory result: ' + row['name'])
            callee = f'((.`{swift_name}` as any SwiftUI.ShapeStyle) as! {base})'
        formals = ', '.join(cs_type(p, mesh_text=row.get('mesh_text'), custom_content=row.get('custom_content')) +
                            f' arg{i}' for i, p in enumerate(args))
        if row.get('tracking') == 'image':
            formals += ' = global::ImageIO.CGImagePropertyOrientation.Up'
        elif args and args[-1] == ORIENTATION + '?':
            formals += ' = null'
        if row.get('preference'):
            role = row['preference']
            if role == 'PreferenceBuilder':
                formals = ', '.join(f'Func<ViewPreferences, View> arg{i}' if t == role else f'{cs_type(t)} arg{i}'
                                   for i, t in enumerate(args))
            elif role in preferences.CALLBACKS:
                formals = preferences.CALLBACKS[role][0] + ' arg0'
        if row.get('toolbar_arity'):
            entry['toolbarArity'] = row['toolbar_arity']
            formals = f'{cs_type(args[0])} arg0, params ToolbarPlacement[] arg1'
        if row.get('scene_modifier'):
            callee = 'scene.`' + swift_name + '`'
        if row.get('scene_modifier') or row.get('shared_settings'):
            formals = ', '.join(f'{SCENE_TYPES.get(p, cs_type(p))} arg{i}' for i, p in enumerate(args))
        if row.get('metric_conversion'):
            formals = ', '.join(f'{METRIC_TYPES.get(p, cs_type(p))} arg{i}' for i, p in enumerate(args))
        if row.get('spatial_types'):
            formals = ', '.join((f'global::SwiftBindings.Spatial.{p}' if p in row['spatial_types']
                                 else cs_type(p)) + f' arg{i}' for i, p in enumerate(args))
        if row.get('entity_sequence'):
            formals = formals.replace('Entity[] arg0', 'global::System.Collections.Generic.IEnumerable<Entity> arg0')
        builders = row.get('content_builders', ())
        factory = row.get('presentation_factory')
        token_factory = row.get('token_factory')
        if token_factory is not None:
            element = 'SearchTokenBinding' if row['editable_tokens'] else 'SearchToken'
            formals = formals.replace(f'AnyView arg{token_factory}', f'Func<{element}, View> arg{token_factory}')
        binding_index = row.get('observed_binding')
        bindings = row.get('observed_bindings', (binding_index,) if binding_index is not None else ())
        data_factories = row.get('data_factories', ())
        error = row.get('dialog_error')
        error_type = 'VSBLocalizedDialogError' if error == 'LocalizedError' else 'VSBDialogError'
        if binding_index is not None:
            callee = f'baseView.`{swift_name}`'
        if row.get('view_action') or builders or factory is not None or data_factories:
            actions = {**VIEW_ACTIONS, **{p: 'Action<' + ', '.join(fields) + '>'
                                         for p, fields in row.get('payloads', {}).items()}}
            formals = ', '.join(f'Func<string, View> arg{i}' if i in data_factories else
                                f'Func<View> arg{i}' if i in builders or i == factory else f'{actions.get(p, cs_type(p))} arg{i}'
                                for i, p in enumerate(args))
        if row.get('view_task'):
            formals = ', '.join(view_tasks.PARAMETERS.get(t, cs_type(t)) + f' arg{i}' for i, t in enumerate(args))
        if row.get('trigger'):
            formals = ', '.join((triggers.CALLBACKS[t][0] if t in triggers.CALLBACKS else cs_type(t))
                                + f' arg{i}' for i, t in enumerate(args))
        if row.get('visible_ids'):
            formals = 'double arg0, Action<string[]> arg1'
        if row.get('effect'):
            i = len(args) - 1
            formals = formals.replace(f'AnyView arg{i}', row['effect'][0] + f' arg{i}')
        if row.get('button_style'):
            formals = 'Func<ButtonStyleConfiguration, View> arg0'
        if 'placeholder' in row or row.get('custom_modifier'):
            i = row.get('placeholder', 0)
            formals = formals.replace(f'Func<View> arg{i}', f'Func<AnyView, View> arg{i}')
            formals = formals.replace(f'AnyView arg{i}', f'Func<AnyView, View> arg{i}')
        if builders:
            prefix = 'public unsafe ' + managed_type + ' ' + member
        if row.get('hash_into'):
            formals = 'global::SwiftBindings.SwiftHasher hasher'
        write = prop and ('get set' in row['declaration'] or
                          ('{' not in row['declaration'] and 'var ' in row['declaration'] and 'private(set)' not in context))
        bodies = []
        only_setter = row.get('write_only', False)
        if only_setter:
            if not write or keyed:
                raise ValueError('Expected a writable ordinary property: ' + row['name'])
            entry['writeOnly'] = True
        for setter in ([True] if only_setter else [False, True] if write else [False]):
            key = module + ':' + row['id'] + ('-set' if setter else '')
            symbol = 'vsb' + sha256(key.encode()).hexdigest()[:16]
            imp = direct if can_import else '@' + symbol + '@'
            role = 'set' if setter else ('get' if prop else 'call')
            entry.setdefault('imports', {})[role] = dict(method=symbol, entryPoint=imp)
            ret = 'Void' if setter else result
            native_ret, pinvoke_ret = abi_type(ret)
            swift_params, pinvoke_params, call, expr, steps = [], [], [], [], []
            copies = []
            if not can_import:
                steps.append('/*guard:' + symbol + '*/')
            if module == 'AVFAudio':
                # Swift audio counts become UInt32. Validate the bound as well
                # as the scalar width before entering an asserting native API.
                if setter and row['name'] == 'AVAudioPCMBuffer.frameLength':
                    steps.append('if (value > FrameCapacity) throw new ArgumentOutOfRangeException(nameof(value));')
                if setter and row['name'] == 'AVAudioCompressedBuffer.packetCount':
                    steps.append('if (value > PacketCapacity) throw new ArgumentOutOfRangeException(nameof(value));')
                if row['name'] == 'AVAudioFile.read(into:frameCount:)':
                    steps.extend(['ArgumentNullException.ThrowIfNull(arg0);',
                                  'if (arg1 > arg0.FrameCapacity) throw new ArgumentOutOfRangeException(nameof(arg1));'])
                if row['name'] == 'AVAudioEngine.renderOffline(_:to:)':
                    steps.extend(['ArgumentNullException.ThrowIfNull(arg1);',
                                  'if (arg0 > arg1.FrameCapacity) throw new ArgumentOutOfRangeException(nameof(arg0));'])
                if row['name'] == 'AVAudioCompressedBuffer.init(format:packetCapacity:maximumPacketSize:)':
                    steps.append('if (arg2 <= 0 || (arg1 > 0 && (nuint)arg2 > uint.MaxValue / arg1)) '
                                 'throw new ArgumentOutOfRangeException(nameof(arg2));')
            if row.get('meshCreation') == 'CreateIndexed':
                steps.extend(['ArgumentNullException.ThrowIfNull(arg0);', 'ArgumentNullException.ThrowIfNull(arg1);',
                              'foreach (uint index in arg1) if (index >= (uint)arg0.Length) throw new ArgumentOutOfRangeException(nameof(arg1));'])
            if module == 'CompositorServices' and owner == 'LayerRenderer.Configuration' and setter:
                if row['name'].endswith('.defaultDepthRange'):
                    steps.append('if (!(value.X > value.Y && value.Y > 0 && float.IsFinite(value.Y))) throw new ArgumentOutOfRangeException(nameof(value));')
                if row['name'].endswith('.maxRenderQuality'):
                    steps.append('ArgumentNullException.ThrowIfNull(value);')
                    steps.append('if (!(value.RawValue is >= 0 and <= 1)) throw new ArgumentOutOfRangeException(nameof(value));')
                if row['name'].endswith('.drawableRenderContextRasterSampleCount'):
                    steps.append('if (value < 0 || value > int.MaxValue) throw new ArgumentOutOfRangeException(nameof(value));')
            if module == 'CompositorServices' and owner == 'LayerRenderer.Clock':
                if row['name'] == 'LayerRenderer.Clock.wait(until:tolerance:)':
                    steps.append('if (global::UIKit.MainThread.IsMainThread) throw new InvalidOperationException("Use SleepAsync on the main thread.");')
                if args == ['LayerRenderer.Clock.Instant', 'Swift.Duration?']:
                    steps.append('if (arg1 is { IsNegative: true }) throw new ArgumentOutOfRangeException(nameof(arg1));')
            if main and not asynchronous:
                steps.append('if (!global::UIKit.MainThread.IsMainThread) throw new InvalidOperationException("Swift @MainActor requires the main thread.");')
            if (module == 'RealityKit' and owner == 'MeshResource.JointInfluences'
                    and row['path'][-1] == 'init(influences:influencesPerVertex:)'):
                steps.extend(['ArgumentNullException.ThrowIfNull(arg0);',
                              'if (arg1 <= 0 || arg0.Count % arg1 != 0) throw new ArgumentOutOfRangeException(nameof(arg1));'])
            if module == 'RealityKit' and owner in ('RealityViewEntityCollection', 'Entity.ChildCollection'):
                if row['path'][-1] in ('remove(at:)', 'remove(at:preservingWorldTransform:)', 'index(after:)'):
                    steps.append('if (arg0 < StartIndex || arg0 >= EndIndex) throw new ArgumentOutOfRangeException(nameof(arg0));')
            if instance:
                swift_params.append('_ me: UnsafeMutableRawPointer')
                pinvoke_params.append('SwiftHandle me')
                call.append('Handle')
                if binding_index is not None:
                    copies.append(f'let baseView = vsbBorrow(me, {base}.self).value')
                if asynchronous:
                    copies.append(f'let receiver = vsbBorrow(me, {base}.self).value')
            inputs = ([*args, result] if keyed else [result]) if setter else args
            for i, typ in enumerate(inputs):
                variable = 'value' if setter and i == len(inputs) - 1 else f'arg{i}'
                sw = f'a{i}'
                nullable = typ.endswith('?')
                if setter and fields:
                    sw = tuple_result.setter(fields, nullable, module, swift_params, pinvoke_params, call, steps)
                elif typ == HARMONICS:
                    pair = []
                    for slot, part in enumerate(HARMONIC_TYPES, 1):
                        field = f'{sw}_{slot}'
                        value = f'{variable}.Item{slot}'
                        steps.append(f'ArgumentNullException.ThrowIfNull({value});')
                        swift_params.append(f'_ {field}: UnsafeMutableRawPointer')
                        pinvoke_params.append(f'SwiftHandle {field}')
                        call.append(value + '.Handle')
                        pair.append(f'vsbBorrow({field}, RealityKit.{part}.self).value')
                    sw = '(' + ', '.join(pair) + ')'
                elif row.get('component_list'):
                    steps.append(f'using var components = EntityComponentSet.PackComponents({variable});')
                    call.append('components')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    sw = f'vsbBorrow({sw}, [any RealityKit.Component].self).value'
                elif row.get('component_pair'):
                    steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    call.append(variable + '.ComponentHandle')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    sw = f'vsbUnboxComponent({sw})'
                elif row.get('material_list') and typ == '[any Material]':
                    steps.append(f'using var materials{i} = ModelEntity.PackMaterials({variable});')
                    call.append(f'materials{i}')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    sw = f'vsbBorrow({sw}, [any RealityKit.Material].self).value'
                elif row.get('optional_pair') and typ == '(Float, Float)?':
                    sw = tuple_result.setter(tuple_result.FLOAT_PAIR, True, module, swift_params,
                                             pinvoke_params, call, steps, variable)
                elif i in bindings and typ.endswith('>?'):
                    call.append(variable + '?.Handle ?? SwiftHandle.Nil')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer?')
                    copies.append(f'let state = {sw}.map {{ vsbBorrow($0, {OBSERVED[typ][1]}.self).value }}')
                    sw = 'binding'
                elif i in bindings:
                    steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    call.append(variable + '.Handle')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    suffix = '' if i == binding_index else str(i)
                    copies.append(f'let state{suffix} = vsbBorrow({sw}, {OBSERVED[typ][1]}.self).value')
                    sw = 'binding' + suffix
                    if row.get('presentation_item'):
                        sw = f'vsbPresentationBinding({sw})'
                    if error and typ == 'Binding<String?>':
                        sw = f'vsbErrorBinding({sw}, {error_type}.self)'
                elif i == token_factory:
                    steps.append(f'using var factory{i} = PresentationFactory.Retain({variable});')
                    call.append(f'factory{i}')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    copies.append(f'let factory{i} = vsbBorrow({sw}, VSBPresentationFactory.self).value')
                    payload = 'value, in: state1' if row['editable_tokens'] else 'value'
                    sw = f'{{ value in factory{i}.buildToken({payload}) }}'
                elif row.get('token_completion'):
                    steps.append(f'var token = {variable}.Encode();')
                    call.extend(['token', 'token.Length'])
                    pinvoke_params.extend([f'[In] byte[] {sw}', f'nint {sw}Count'])
                    swift_params.extend([f'_ {sw}: UnsafeRawPointer', f'_ {sw}Count: Int'])
                    sw = f'VSBSearchToken({sw}, {sw}Count)'
                elif i in data_factories:
                    # The native modifier runs during body evaluation. Hold each
                    # managed builder until the last copy of that view is released.
                    steps.append(f'using var factory{i} = PresentationFactory.Retain({variable});')
                    call.append(f'factory{i}')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    copies.append(f'let factory{i} = vsbBorrow({sw}, VSBPresentationFactory.self).value')
                    payload = 'value.message' if error else 'value.id' if row.get('presentation_item') else 'value'
                    sw = f'{{ value in factory{i}.build({payload}) }}'
                elif i == factory:
                    steps.append(f'using var factory{i} = PresentationFactory.Retain({variable});')
                    call.append(f'factory{i}')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    copies.append(f'let factory = vsbBorrow({sw}, VSBPresentationFactory.self).value')
                    sw = '{ factory.build() }'
                elif row.get('visible_ids') and i == 1:
                    steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    steps.append(f'using var callback = ViewAction.Retain((ViewAction.Payload)(items => '
                                 f'{variable}(StringLabels.Read(items[0]))));')
                    call.append('callback!')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    sw = (f'{{ [handler = vsbBorrow({sw}, VSBViewAction.self).value] in '
                          'handler.forward(vsbRetain($0)) }')
                elif row.get('effect') and i == len(args) - 1:
                    steps.append(f'using var callback = EffectCallback.Retain({variable});')
                    call.append('callback')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    sw = visual_effects.closure(row['effect'][1], sw)
                elif row.get('button_style'):
                    steps.append(f'using var builder = PresentationFactory.RetainFactory({variable}, raw => {{ '
                                 f'using var config = new ButtonStyleConfiguration(raw); return {variable}(config); }});')
                    call.append('builder')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    sw = f'VSBButtonStyle(factory: vsbBorrow({sw}, VSBPresentationFactory.self).value)'
                elif row.get('custom_modifier'):
                    steps.append(f'using var builder = PresentationFactory.RetainFactory({variable}, '
                                 f'raw => ContentFactory.Apply({variable}, raw));')
                    call.append('builder')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    sw = f'VSBContentModifier(factory: vsbBorrow({sw}, VSBPresentationFactory.self).value)'
                elif i == row.get('placeholder'):
                    steps.append(f'using var builder{i} = new ContentFactory({variable});')
                    call.extend([f'builder{i}.Context', '&ContentFactory.Transform'])
                    pinvoke_params.extend([f'nint context{i}', f'delegate* unmanaged<nint, nint, nint> make{i}'])
                    swift_params.extend([f'_ context{i}: Int',
                                         f'_ make{i}: @convention(c) (Int, UnsafeMutableRawPointer) -> UnsafeMutableRawPointer?'])
                    sw = f'{{ vsbTransformView($0, context{i}, make{i}) }}'
                elif i in builders:
                    steps.append(f'using var builder{i} = new ContentFactory({variable});')
                    call.extend([f'builder{i}.Context', '&ContentFactory.Make'])
                    pinvoke_params.extend([f'nint context{i}', f'delegate* unmanaged<nint, nint> make{i}'])
                    swift_params.extend([f'_ context{i}: Int',
                                         f'_ make{i}: @convention(c) (Int) -> UnsafeMutableRawPointer?'])
                    sw = f'{{ vsbBuildView(context{i}, make{i}) }}'
                elif row.get('preference') and typ == row['preference']:
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    if typ == 'ViewPreferences':
                        steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                        call.append(variable + '.Handle')
                        sw = f'vsbBorrow({sw}, VSBPreferences.self).value'
                    elif typ == 'PreferenceBuilder':
                        steps.append(f'using var builder = PresentationFactory.RetainFactory({variable}, raw => {{ '
                                     f'using var values = new ViewPreferences(raw); return {variable}(values); }});')
                        call.append('builder')
                        sw = f'{{ [factory = vsbBorrow({sw}, VSBPresentationFactory.self).value] in factory.buildDynamicValue($0) }}'
                    else:
                        steps.append(f'using var trigger = ViewTrigger.Retain({variable});')
                        call.append('trigger')
                        sw = f'vsbBorrow({sw}, VSBTrigger.self).value.{preferences.CALLBACKS[typ][1]}'
                elif row.get('transform_environment'):
                    steps.extend((f'ArgumentNullException.ThrowIfNull({variable});',
                                  'using var values = EnvironmentValues.Create();',
                                  f'using var setting = {variable}.Key(values);',
                                  f'using var handler = ViewTrigger.Retain({variable}.Apply);'))
                    pinvoke_params.extend((f'SwiftHandle {sw}', 'SwiftHandle handler'))
                    swift_params.extend((f'_ {sw}: UnsafeMutableRawPointer', '_ handler: UnsafeMutableRawPointer'))
                    call.extend(('setting.Handle', 'handler'))
                elif row.get('environment_setting'):
                    steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    call.append(variable + '.Handle')
                elif row.get('view_task') and typ == 'ViewTaskPriority':
                    call.append(f'{variable}.RawValue')
                    pinvoke_params.append(f'byte {sw}')
                    swift_params.append(f'_ {sw}: UInt8')
                    sw = f'TaskPriority(rawValue: {sw})'
                elif row.get('view_task') and typ == 'ViewTaskExecutor':
                    steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    call.append(f'{variable}.Handle')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    sw = f'VSBViewExecutor(vsbBorrow({sw}, DispatchQueue.self).value)'
                elif row.get('view_task') and typ == 'ViewAsyncAction':
                    steps.append(f'using var handler = ViewTask.Retain({variable});')
                    call.append('handler')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    sw = f'{{ [handler = vsbBorrow({sw}, VSBViewTask.self).value] in await handler.run() }}'
                elif (row.get('drag_item') or row.get('resolver')) and i == 0:
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    if typ == 'TextDragItem?':
                        steps.append(f'using var item = {variable} == null ? null : new SwiftHandle({variable}.Export());')
                        call.append('item ?? SwiftHandle.Nil')
                        swift_params.append(f'_ {sw}: UnsafeMutableRawPointer?')
                        sw = f'{sw}.map {{ vsbBorrow($0, VSBTextDragItem.self).value }}'
                    else:
                        steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                        call.append(variable + '.Handle')
                        swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                        sw = f'vsbBorrow({sw}, VSBTrigger.self).value'
                elif row.get('trigger') and typ in triggers.CALLBACKS:
                    method = triggers.CALLBACKS[typ][1]
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    if typ.endswith('?'):
                        steps.append(f'using var trigger{i} = {variable} == null ? null : ViewTrigger.Retain({variable});')
                        call.append(f'trigger{i} ?? SwiftHandle.Nil')
                        swift_params.append(f'_ {sw}: UnsafeMutableRawPointer?')
                        sw = f'{sw}.map {{ vsbBorrow($0, VSBTrigger.self).value.{method} }}'
                    else:
                        steps.append(f'using var trigger{i} = ViewTrigger.Retain({variable});')
                        call.append(f'trigger{i}')
                        swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                        sw = f'vsbBorrow({sw}, VSBTrigger.self).value'
                        if row.get('owned_trigger') != i:
                            sw += '.' + method
                elif typ in row.get('payloads', {}):
                    steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    sw = payload_callback(row['payloads'][typ], i, variable, steps, view_owned=row['view_owned'])
                    if row.get('scroll_geometry'):
                        sw = 'for: ScrollGeometry.self, of: { $0 }, action: ' + sw
                    call.append(f'action{i}!')
                    pinvoke_params.append(f'SwiftHandle a{i}')
                    swift_params.append(f'_ a{i}: UnsafeMutableRawPointer')
                elif row.get('view_action') and typ in VIEW_QUERIES:
                    steps.append(f'using var query{i} = ViewQuery.Retain({variable});')
                    call.append(f'query{i}')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    method = VIEW_QUERIES[typ][1]
                    sw = f'vsbBorrow({sw}, VSBViewQuery.self).value.{method}'
                    if typ.startswith('@Sendable '):
                        sw = f'{{ [query = vsbBorrow(a{i}, VSBViewQuery.self).value] in query.{method}($0) }}'
                elif row.get('view_action') and typ in VIEW_ACTIONS:
                    if not nullable:
                        steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    steps.append(f'using var action{i} = ViewAction.Retain({variable});')
                    call.append(f'action{i} ?? SwiftHandle.Nil')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    swift_params.append(f'_ {sw}: {abi_type(typ)[0]}')
                    if nullable:
                        method = 'changed' if typ == '((Bool) -> Void)?' else 'perform'
                        sw = f'{sw}.map {{ vsbBorrow($0, VSBViewAction.self).value.{method} }}'
                    else:
                        method = {'(Bool) -> Void': 'changed', '(CGPoint) -> Void': 'tapped',
                                  '(ImmersionChangeContext, ImmersionChangeContext) -> Void': 'immersionChanged'}.get(typ, 'perform')
                        if typ in FILE_ACTIONS:
                            method = FILE_ACTIONS[typ][1]
                        if row.get('size_change'):
                            size, action, _ = SIZE_ACTIONS[typ]
                            count = 2 if typ.endswith('Transition') else 1
                            signature = ', '.join([size] * count)
                            sw = (f'for: {size}.self, of: {{ $0.size }}, action: '
                                  f'vsbBorrow({sw}, VSBViewAction.self).value.{action} as ({signature}) -> Void')
                        else:
                            sw = f'vsbBorrow({sw}, VSBViewAction.self).value.{method}'
                elif row.get('scene_modifier') and typ == 'WindowStyle':
                    steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    swift_params.extend([f'_ {sw}: UnsafeMutableRawPointer', f'_ kind{i}: UInt8'])
                    pinvoke_params.extend([f'SwiftHandle {sw}', f'byte kind{i}'])
                    call.extend([f'{variable}.NativeValue', f'{variable}.Kind'])
                    sw = f'vsbWindowStyle({sw}, kind{i})'
                elif (row.get('scene_modifier') or row.get('shared_settings')) and typ == 'UserDefaults':
                    steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    pinvoke_params.append(f'global::Foundation.ObjCHandle {sw}')
                    call.append(variable + '.NativeHandle')
                    sw = f'Unmanaged<Foundation.UserDefaults>.fromOpaque({sw}).takeUnretainedValue()'
                elif (row.get('scene_modifier') or row.get('shared_settings')) and typ == 'Set<String>':
                    steps.append(f'using var conditions{i} = SceneConfiguration.PackStrings({variable});')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    call.append(f'conditions{i}')
                    sw = f'vsbBorrow({sw}, Set<String>.self).value'
                elif row.get('scene_modifier') and typ == 'CGSize':
                    swift_params.extend([f'_ {sw}Width: Double', f'_ {sw}Height: Double'])
                    pinvoke_params.extend([f'double {sw}Width', f'double {sw}Height'])
                    call.extend([f'(double){variable}.Width', f'(double){variable}.Height'])
                    sw = f'CGSize(width: {sw}Width, height: {sw}Height)'
                elif ((row.get('scene_modifier') and typ in ('Size3D', 'UnitLength')) or
                      (row.get('metric_conversion') and typ in METRIC_TYPES)):
                    steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    call.append(variable + '.Handle')
                    namespace = 'Foundation' if typ == 'UnitLength' else 'Spatial'
                    sw = f'vsbBorrow({sw}, {namespace}.{typ}.self).value'
                elif row.get('swiftui_ranges') and typ in RANGES:
                    shape, scalar = RANGES[typ]
                    bounds = {'ClosedRange': ('LowerBound', 'UpperBound'), 'PartialRangeFrom': ('LowerBound',),
                              'PartialRangeThrough': ('UpperBound',)}[shape]
                    for bound in bounds:
                        arg = sw + bound
                        swift_params.append(f'_ {arg}: {scalar}')
                        pinvoke_params.append(f'{SCALARS[scalar]} {arg}')
                        call.append(f'{variable}.{bound}')
                    if owner == 'ProgressiveImmersionStyle':
                        steps.append(f'ImmersionBounds.Validate({variable}, arg1);')
                    elif shape == 'ClosedRange':
                        steps.append(f'if (!({variable}.LowerBound <= {variable}.UpperBound)) throw new ArgumentOutOfRangeException(nameof({variable}));')
                    lo = sw + 'LowerBound' if 'LowerBound' in bounds else ''
                    hi = sw + 'UpperBound' if 'UpperBound' in bounds else ''
                    sw = f'({lo}...{hi})'
                elif row.get('hash_into'):
                    # A single writer per retained Swift.Hasher, even across modules.
                    steps.append('ArgumentNullException.ThrowIfNull(hasher);')
                    steps.append('lock (hasher.Handle)')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    call.append('hasher.Handle')
                    sw = f'&vsbBorrow({sw}, Swift.Hasher.self).value'
                elif row.get('rotor') and typ in ROTOR_TYPES:
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    if typ == 'RotorRanges':
                        steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                        call.append(variable + '.Handle')
                        sw = f'vsbBorrow({sw}, VSBRotorRanges.self).value.ranges'
                    else:
                        steps.append(f'using var items = RotorItems.Pack({variable});')
                        call.append('items')
                        sw = f'vsbBorrow({sw}, VSBRotorItems.self).value.items'
                        if typ == 'RotorEntries':
                            copies.append(f'let items = {sw}')
                            sw = ('{ SwiftUI.ForEach(items) { item in SwiftUI.AccessibilityRotorEntry('
                                  'item.label, id: item.id, prepare: { item.prepare?.perform() }) } }')
                        else:
                            if row['rotor'] == 'AccessibilityRotorById':
                                sw += r', entryID: \.id'
                            sw += r', entryLabel: \.label'
                elif row.get('custom_content') and typ == 'AXCustomContent.Importance':
                    steps.append(f'if ({variable} is not (AccessibilityCustomContentImportance.Default or AccessibilityCustomContentImportance.High)) throw new ArgumentOutOfRangeException(nameof({variable}));')
                    swift_params.append(f'_ {sw}: UInt8')
                    pinvoke_params.append(f'byte {sw}')
                    call.append(f'(byte){variable}')
                    sw = f'{sw} == 0 ? .default : .high'
                elif (row.get('string_list') and typ in ('[String]', '[String]?') or
                      (row.get('mesh_skeleton') or row.get('swiftui_text')) and typ == '[String]'):
                    pack = f'global::SwiftBindings.SwiftUI.StringLabels.Pack({variable})'
                    if nullable:
                        pack = f'{variable} is null ? null : ' + pack
                    steps.append(f'using var list{i} = {pack};')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer' + ('?' if nullable else ''))
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    call.append(f'list{i}' + (' ?? SwiftHandle.Nil' if nullable else ''))
                    sw = (f'{sw}.map {{ vsbBorrow($0, [String].self).value }}' if nullable
                          else f'vsbBorrow({sw}, [String].self).value')
                    if asynchronous:
                        copies.append(f'let input{i} = {sw}')
                        sw = f'input{i}'
                elif row.get('mesh_skeleton') and typ == '[Int?]?':
                    sw = mesh_inputs.parents(i, sw, variable, swift_params, pinvoke_params, call, steps)
                elif row.get('mesh_text') and typ in mesh_inputs.TEXT_ENUMS:
                    swift_params.append(f'_ {sw}: UInt8')
                    pinvoke_params.append(f'byte {sw}')
                    steps.append(f'if (!Enum.IsDefined({variable})) throw new ArgumentOutOfRangeException(nameof({variable}));')
                    call.append(f'(byte){variable}')
                    sw = f'CoreText.{typ}(rawValue: {sw})!'
                elif row.get('swiftui_text') and typ.removesuffix('?') == 'LocalizedStringResource':
                    swift_params.append(f'_ {sw}: {abi_type(typ)[0]}')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    if nullable:
                        call.append(variable + '?.Handle ?? SwiftHandle.Nil')
                        sw = f'{sw}.map {{ vsbBorrow($0, Foundation.LocalizedStringResource.self).value }}'
                    else:
                        steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                        call.append(variable + '.Handle')
                        sw = f'vsbBorrow({sw}, Foundation.LocalizedStringResource.self).value'
                elif row.get('file_modifier') and typ == FILE_TYPE + '?':
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer?')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    call.append(variable + '?.Handle ?? SwiftHandle.Nil')
                    sw = f'{sw}.map {{ vsbBorrow($0, {FILE_TYPE}.self).value }}'
                elif typ == '[CoreGraphics.CGImage]':
                    # Retain each image in the Swift list, then capture typed
                    # references before the temporary list is disposed.
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    call.append(f'list{i}')
                    steps.append(f'using var list{i} = SwiftHandle.Pack({variable}, static image => global::Foundation.SwiftFoundation.BorrowImage(image));')
                    copies.append(f'let images{i} = vsbBorrow({sw}, [AnyObject].self).value.map {{ $0 as! CoreGraphics.CGImage }}')
                    sw = f'images{i}'
                elif row.get('file_modifier') and typ in ('[Foundation.URL]', '[UniformTypeIdentifiers.UTType]'):
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    call.append(f'list{i}')
                    if typ == '[Foundation.URL]':
                        convert = 'global::Foundation.SwiftFoundation.Borrow(item)'
                        sw = f'vsbBorrow({sw}, [AnyObject].self).value.map {{ ($0 as! Foundation.NSURL) as Foundation.URL }}'
                    else:
                        convert = 'item.Handle'
                        sw = f'vsbUnpackArray({sw}, UniformTypeIdentifiers.UTType.self)'
                    steps.append(f'using var list{i} = SwiftHandle.Pack({variable}, static item => {convert});')
                elif element := value_array(typ):
                    steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    if element == 'UUID':
                        swift_params.append(f'_ {sw}: UnsafeRawPointer?')
                        pinvoke_params.append(f'[In] byte[] {sw}')
                        steps.append(f'var buffer{i} = SwiftHandle.Identifiers({variable});')
                        value = f'vsbIdentifiers({sw}, n{i})'
                    elif element in SCALARS:
                        swift_params.append(f'_ {sw}: UnsafePointer<{element}>?')
                        pinvoke_params.append(f'[In] {SCALARS[element]}[] {sw}')
                        value = f'Array(UnsafeBufferPointer(start: {sw}, count: n{i}))'
                    else:
                        if 'import simd' not in self.swift:
                            self.swift.append('import simd')
                        scalar = numerics.scalar(element)
                        count = numerics.TYPES[element][1]
                        st = SCALARS[scalar]
                        swift_params.append(f'_ {sw}: UnsafePointer<{scalar}>?')
                        pinvoke_params.append(f'[In] {st}[] {sw}')
                        steps.append(f'var buffer{i} = MemoryMarshal.Cast<{cs_type(element)}, {st}>({variable}.AsSpan()).ToArray();')
                        read = numerics.read(element, f'({sw}! + index * {count})')
                        value = f'(0..<n{i}).map {{ index in {read} }}'
                    swift_params.append(f'_ n{i}: Int')
                    pinvoke_params.append(f'nint n{i}')
                    call.extend([variable if element in SCALARS else f'buffer{i}', f'{variable}.Length'])
                    if asynchronous:
                        copies.append(f'let input{i} = {value}')
                        sw = f'input{i}'
                    else:
                        sw = value
                elif element := map_value(typ):
                    accessor = '' if element == 'String' else ', static item => item.Handle'
                    create = f'SwiftHandle.PackMap({variable}{accessor})'
                    if nullable:
                        create = f'{variable} == null ? null : ' + create
                    steps.append(f'using var map{i} = {create};')
                    swift_params.append(f'_ {sw}: {abi_type(typ)[0]}')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    call.append(f'map{i}' + (' ?? SwiftHandle.Nil' if nullable else ''))
                    base_type = f'{element}.self' if element in ('String', 'SwiftAny') else f'{module}.{element}.self'
                    unpack = 'vsbUnpackMap'
                    if key := option_key(typ):
                        unpack, base_type = 'vsbUnpackOptions', f'{key}.init(rawValue:)'
                    sw = (f'{sw}.map {{ {unpack}($0, {base_type}) }}' if nullable else
                          f'{unpack}({sw}, {base_type})')
                    if asynchronous:
                        copies.append(f'let map{i} = {sw}')
                        sw = f'map{i}'
                elif array_element(typ):
                    element = array_element(typ)
                    if row.get('toolbar_arity'):
                        steps.append('ArgumentNullException.ThrowIfNull(arg1);')
                        steps.append(f"if (arg1.Length > {row['toolbar_arity']}) throw new ArgumentOutOfRangeException(nameof(arg1));")
                    elements = f'global::System.Linq.Enumerable.ToArray({variable})' if row.get('entity_sequence') else variable
                    create = f'SwiftHandle.Pack({elements}, static item => item.Handle)'
                    if nullable:
                        create = f'{variable} == null ? null : ' + create
                    steps.append(f'using var list{i} = {create};')
                    # Enumerating user code may change the live collection. Check
                    # the insertion index only after the sequence is materialized.
                    if (module == 'RealityKit' and owner in ('RealityViewEntityCollection', 'Entity.ChildCollection')
                            and row['path'][-1] == 'insert(contentsOf:beforeIndex:)'):
                        steps.append('if (arg1 < StartIndex || arg1 > EndIndex) throw new ArgumentOutOfRangeException(nameof(arg1));')
                    swift_params.append(f'_ {sw}: {abi_type(typ)[0]}')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    call.append(f'list{i}' + (' ?? SwiftHandle.Nil' if nullable else ''))
                    native_element = row.get('arrayTypes', {}).get(element, element)
                    base_type = 'SwiftAny.self' if native_element == 'SwiftAny' else f'{module}.{native_element}.self'
                    sw = (f'{sw}.map {{ vsbUnpackArray($0, {base_type}) }}' if nullable else
                          f'vsbUnpackArray({sw}, {base_type})')
                    if i in row.get('view_sets', ()):
                        sw = f'Set({sw})'
                    if row.get('entity_sequence'):
                        # A concrete Array would bind the separate array overload.
                        sw = f'AnySequence({sw})'
                    if asynchronous:
                        copies.append(f'let array{i} = {sw}')
                        sw = f'array{i}'
                elif typ in TRACKING_INPUTS or typ.removesuffix('?') in METAL_PROTOCOLS:
                    registered = typ.removesuffix('?') in METAL_PROTOCOLS
                    optional_metal = typ.endswith('?') if registered else typ.startswith('(any Metal.') and typ.endswith(')?')
                    protocol = ('any ' + typ.removesuffix('?') if registered else
                                typ[1:-2] if optional_metal else typ)
                    framework = protocol.removeprefix('any ').split('.')[0]
                    if 'import ' + framework not in self.swift:
                        self.swift.append('import ' + framework)
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer' + ('?' if optional_metal else ''))
                    pinvoke_params.append(f'global::Foundation.ObjCHandle {sw}')
                    if not optional_metal:
                        steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    if registered:
                        identity = typ.removesuffix('?').split('.')[1]
                        borrow = f'global::Foundation.SwiftFoundation.BorrowProtocol({variable}, "{identity}")'
                    else:
                        borrow = f'global::Foundation.SwiftFoundation.{TRACKING_INPUTS[typ][1]}({variable})'
                    call.append(f'{variable} is null ? global::Foundation.ObjCHandle.Nil : {borrow}' if optional_metal else borrow)
                    if registered or typ == 'GameController.GCDevice' or protocol.startswith('any Metal.'):
                        # The managed adapter validates native conformance first.
                        proto = protocol.removeprefix('any ')
                        raw = '$0' if optional_metal else sw
                        cast = f'(Unmanaged<AnyObject>.fromOpaque({raw}).takeUnretainedValue() as! any {proto})'
                        sw = f'{sw}.map {{ {cast} }}' if optional_metal else cast
                    else:
                        sw = f'Unmanaged<{typ}>.fromOpaque({sw}).takeUnretainedValue()'
                        # Only the RealityKit mesh overload consumes Swift's
                        # value type. UIKit takes the original NSObject peer.
                        if typ == 'Foundation.NSAttributedString' and row.get('mesh_text'):
                            sw = f'Foundation.AttributedString({sw})'
                    if asynchronous:
                        copies.append(f'let object{i} = {sw}')
                        sw = f'object{i}'
                elif typ == ORIENTATION + '?':
                    # Preserve nil explicitly across the C ABI even if Apple
                    # adds a new raw enum value with ordinal zero.
                    swift_params.extend([f'_ {sw}Present: UInt8', f'_ {sw}: UInt32'])
                    pinvoke_params.extend([f'byte {sw}Present', f'uint {sw}'])
                    steps.append(f'if ({variable}.HasValue && !Enum.IsDefined({variable}.Value)) throw new ArgumentOutOfRangeException(nameof({variable}));')
                    call.extend([f'(byte)({variable}.HasValue ? 1 : 0)', f'(uint){variable}.GetValueOrDefault()'])
                    sw = f'({sw}Present == 0 ? nil : ImageIO.CGImagePropertyOrientation(rawValue: {sw}))'
                elif typ == ORIENTATION:
                    swift_params.append(f'_ {sw}: UInt32')
                    pinvoke_params.append(f'uint {sw}')
                    steps.append(f'if (!Enum.IsDefined({variable})) throw new ArgumentOutOfRangeException(nameof({variable}));')
                    call.append(f'(uint){variable}')
                    sw = f'ImageIO.CGImagePropertyOrientation(rawValue: {sw})!'
                elif typ.removesuffix('?') == HASHABLE_MAP:
                    if not nullable:
                        steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    steps.append(f'using var dict{i} = global::SwiftBindings.SwiftAny.HashableMap({variable});')
                    swift_params.append(f'_ {sw}: {abi_type(typ)[0]}')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    call.append(f'dict{i}' + (' ?? SwiftHandle.Nil' if nullable else '!'))
                    raw = '$0' if nullable else sw
                    copied = f'vsbBorrow({raw}, [AnyHashable: Any].self).value'
                    sw = f'{sw}.map {{ {copied} }}' if nullable else copied
                    if asynchronous:
                        copies.append(f'let dictionary{i} = {sw}')
                        sw = f'dictionary{i}'
                elif typ.removesuffix('?') in OBJC_OBJECTS:
                    swift_params.append(f'_ {sw}: {abi_type(typ)[0]}')
                    pinvoke_params.append(f'global::Foundation.ObjCHandle {sw}')
                    if not nullable:
                        steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    target = typ.removesuffix('?')
                    borrow = ('BorrowColorSpace' if target == 'CoreGraphics.CGColorSpace' else
                              'BorrowCoreFoundation' if target in CF_PEERS.values() else 'Borrow')
                    if target in OBJC_ARRAYS:
                        steps.append(f'using var objects{i} = global::Foundation.SwiftFoundation.PackArray({variable});')
                        variable = f'objects{i}'
                    call.append(f'global::Foundation.SwiftFoundation.{borrow}({variable})')
                    native = OBJC_OBJECTS[target][1]
                    raw = '$0' if nullable else sw
                    imported = f'Unmanaged<{native}>.fromOpaque({raw}).takeUnretainedValue()'
                    if target in OBJC_ARRAYS:
                        imported += f' as! {target}'
                    elif target != native:
                        imported += f' as {target}'
                    sw = f'{sw}.map {{ {imported} }}' if nullable else imported
                    if asynchronous:
                        copies.append(f'let object{i} = {sw}')
                        sw = f'object{i}'
                        if (row.get('sdk_projection') and module == 'ARKit' and owner == 'ReferenceObject'
                                and row['kind'] == 'init' and i == 0 and typ == 'Foundation.URL' and throws):
                            sw = f'vsbReferenceURL({sw})'
                elif typ == FILE_TYPE:
                    steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    call.append(variable + '.Handle')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    sw = f'vsbBorrow({sw}, {typ}.self).value'
                    if asynchronous:
                        copies.append(f'let contentType{i} = {sw}')
                        sw = f'contentType{i}'
                elif typ.removesuffix('?') == DURATION:
                    arg = variable + ('.GetValueOrDefault()' if nullable else '')
                    call.extend([arg + '.Seconds', arg + '.Attoseconds'])
                    swift_params.extend([f'_ seconds{i}: Int64', f'_ attos{i}: Int64'])
                    pinvoke_params.extend([f'long seconds{i}', f'long attos{i}'])
                    sw = f'Swift.Duration(secondsComponent: seconds{i}, attosecondsComponent: attos{i})'
                    if nullable:
                        call.append(variable + '.HasValue ? (byte)1 : (byte)0')
                        swift_params.append(f'_ present{i}: UInt8')
                        pinvoke_params.append(f'byte present{i}')
                        sw = f'present{i} == 0 ? nil : {sw}'
                elif typ == 'UUID':
                    steps.append(f'var utf{i} = Encoding.ASCII.GetBytes({variable}.ToString("D"));')
                    swift_params.append(f'_ {sw}: UnsafeRawPointer')
                    pinvoke_params.append(f'[In] byte[] {sw}')
                    call.append(f'utf{i}')
                    sw = f'UUID(uuidString: vsbString({sw}, 36))!'
                    if asynchronous:
                        copies.append(f'let uuid{i} = {sw}')
                        sw = f'uuid{i}'
                elif typ in ('String', 'String?'):
                    source = variable + ' ?? string.Empty' if nullable else variable
                    steps.append(f'var utf{i} = Encoding.UTF8.GetBytes({source});')
                    swift_params.extend([f'_ {sw}: UnsafeRawPointer?', f'_ n{i}: Int'])
                    pinvoke_params.extend([f'[In] byte[] {sw}', f'nint n{i}'])
                    length = f'utf{i}.Length'
                    if nullable:
                        length = f'{variable} == null ? -1 : ' + length
                    call.extend([f'utf{i}', length])
                    sw = f'vsbString({sw}, n{i})'
                    if nullable:
                        sw = f'n{i} < 0 ? nil : ' + sw
                    if asynchronous:
                        # The P/Invoke array is pinned only until the Swift task is scheduled.
                        copies.append(f'let text{i} = {sw}')
                        sw = f'text{i}'
                elif i in row.get('ui_args', {}):
                    protocol = row['ui_args'][i]
                    steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    call.append(f'{variable}.{protocol}Handle')
                    sw = f'p{i}'
                elif typ in numerics.TYPES or typ in numerics.OPTIONAL:
                    if 'import simd' not in self.swift:
                        self.swift.append('import simd')
                    # Never pass the in-memory Swift Optional or .NET Nullable layout.
                    # A non-null pointer is valid even when the payload is absent.
                    payload = typ.removesuffix('?')
                    if typ in numerics.OPTIONAL:
                        swift_params.append(f'_ has{i}: UInt8')
                        pinvoke_params.append(f'byte has{i}')
                        call.append(f'{variable}.HasValue ? (byte)1 : (byte)0')
                        steps.append(f'var lanes{i} = {variable}.GetValueOrDefault();')
                        variable = f'lanes{i}'
                    swift_params.append(f'_ {sw}: UnsafePointer<{numerics.scalar(payload)}>')
                    pinvoke_params.append(f'in {cs_type(payload)} {sw}')
                    call.append('in ' + variable)
                    sw = numerics.read(payload, sw)
                    if typ in numerics.OPTIONAL:
                        sw = f'(has{i} != 0 ? {sw} : nil)'
                    if asynchronous:
                        # The C# lane buffer is pinned only during the initial call.
                        copies.append(f'let lanes{i} = {sw}')
                        sw = f'lanes{i}'
                elif typ == SWIZZLE:
                    parts = []
                    for channel in ('Red', 'Green', 'Blue', 'Alpha'):
                        value = f'{variable}.{channel}'
                        steps.append(f'if (!global::System.Enum.IsDefined({value})) throw new ArgumentOutOfRangeException(nameof({variable}));')
                        token = sw + channel
                        swift_params.append(f'_ {token}: UInt8')
                        pinvoke_params.append(f'byte {token}')
                        call.append(f'(byte){value}')
                        parts.append(f'{channel.lower()}: Metal.MTLTextureSwizzle(rawValue: {token})!')
                    sw = SWIZZLE + '(' + ', '.join(parts) + ')'
                elif typ in METAL_ENUMS:
                    # OptionSet values can be combined. Closed enums require a named SDK value.
                    flags = typ == 'Metal.MTLTextureUsage'
                    if not flags:
                        steps.append(f'if (!global::System.Enum.IsDefined({variable})) throw new ArgumentOutOfRangeException(nameof({variable}));')
                    swift_params.append(f'_ {sw}: UInt64')
                    pinvoke_params.append(f'ulong {sw}')
                    call.append(f'(ulong){variable}')
                    sw = f'{typ}(rawValue: UInt({sw}))' + ('' if flags else '!')
                elif typ in LINE_ENUMS or row.get('keyboard_type'):
                    steps.append(f'if (!global::System.Enum.IsDefined({variable})) throw new ArgumentOutOfRangeException(nameof({variable}));')
                    st, ct = ('Int', 'nint') if row.get('keyboard_type') else ('Int32', 'int')
                    swift_params.append(f'_ {sw}: {st}')
                    pinvoke_params.append(f'{ct} {sw}')
                    call.append(f'({ct}){variable}')
                    sw = f'{typ}(rawValue: {sw})!'
                elif typ in OPTIONAL_SCALARS:
                    st, ct = abi_type(typ[:-1])
                    swift_params.extend([f'_ has{i}: UInt8', f'_ {sw}: {st}'])
                    pinvoke_params.extend([f'byte has{i}', f'{ct} {sw}'])
                    value = f'{variable}.GetValueOrDefault()'
                    if typ == 'Bool?':
                        value += ' ? (byte)1 : (byte)0'
                        sw += ' != 0'
                    call.extend([f'{variable}.HasValue ? (byte)1 : (byte)0', value])
                    sw = f'has{i} == 0 ? nil : ({sw})'
                elif typ in SCALARS or typ == 'Bool':
                    st, ct = abi_type(typ)
                    swift_params.append(f'_ {sw}: {st}')
                    pinvoke_params.append(f'{ct} {sw}')
                    call.append(f'{variable} ? (byte)1 : (byte)0' if typ == 'Bool' else variable)
                    if typ == 'Bool':
                        sw += ' != 0'
                else:
                    swift_params.append(f'_ {sw}: {abi_type(typ)[0]}')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    namespace = 'Spatial' if typ in row.get('spatial_types', ()) else module
                    if row.get('entity_resource'):
                        namespace = 'Foundation'
                    target = typ.removesuffix('?')
                    target = row.get('specializedArguments', {}).get(target, target)
                    swift_type = target if target in EXTERNAL_BOXES else f'{namespace}.{target}'
                    if typ in focus.OBJECTS:
                        swift_type = focus.OBJECTS[typ][1]
                    if typ == row.get('live_binding'):
                        swift_type = value_bindings.LIVE_TYPES[typ][1]
                        if not nullable:
                            steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    if (target in EXTERNAL_BOXES or target in focus.BINDINGS or typ in focus.OBJECTS) and not nullable:
                        steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    if nullable:
                        call.append(variable + '?.Handle ?? SwiftHandle.Nil')
                        sw = f'{sw}.map {{ vsbBorrow($0, {swift_type}.self).value }}'
                    else:
                        call.append(variable + '.Handle')
                        sw = f'vsbBorrow({sw}, {swift_type}.self).value'
                    if asynchronous:
                        copies.append(f'let input{i} = {sw}')
                        sw = f'input{i}'
                if row.get('menu_builder') or ('preview_fields' in row and typ == 'String'):
                    steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                if row.get('meshCreation') == 'CreateFromSequence':
                    # Preserve the Sequence overload, even for array-backed input.
                    sw = f'AnySequence({sw})'
                if row.get('writable_text') and i == 1:
                    sw = f'({sw}).map(VSBTextDocument.init)'
                if row.get('drag_text'):
                    steps.append(f'ArgumentNullException.ThrowIfNull({variable});')
                    copies.append(f'let drag{i} = {sw}')
                    sw = 'drag0' if i == 0 else '{ drag1 }'
                if row.get('locale_language') and i == 0:
                    sw = f'Foundation.Locale.Language(identifier: {sw})'
                if row.get('text_content_type'):
                    sw = f'({sw}).map {{ UIKit.UITextContentType(rawValue: $0) }}'
                if error and typ == 'String?':
                    sw = f'({sw}).map({error_type}.init(message:))'
                if row.get('popover') and i == 1:
                    sw = f'({sw}).map {{ SwiftUI.PopoverAttachmentAnchor.point($0) }} ?? SwiftUI.PopoverAttachmentAnchor.rect(.bounds)'
                if binding_index is not None and i in builders:
                    # Nonescaping builders run exactly during this call. Only a
                    # Swift value can survive into subsequent body evaluations.
                    copies.append(f'let content{i} = vsbBuildView(context{i}, make{i})')
                    sw = f'{{ content{i} }}'
                elif row.get('scene_modifier') or row.get('menu_builder') or (binding_index is not None and i not in bindings and i not in (factory, token_factory) and i not in data_factories):
                    # Copy the Swift values while native arguments are pinned.
                    copies.append(f'let input{i} = {sw}')
                    sw = f'input{i}'
                if setter and row.get('accessibility_traits'):
                    sw = f'UIKit.UIAccessibilityTraits(rawValue: {sw})'
                if row.get('validateBlend'):
                    sw = 'vsbValidateBlend(' + sw + ')'
                if (row.get('set_result') if setter else i in row.get('set_inputs', ())):
                    sw = convert_collection(sw, 'Set', nullable)
                label = '_' if setter or keyed else labels(row)[i]
                expr.append(sw if label == '_' else identifier(label) + ': ' + sw)
            if not can_import:
                self.wrappers[len(self.swift)] = (symbol, entry, row.get('requires'))
                code = constant_value(module, row, callee) if 'constant_type' in row else callee
                if row.get('operator'):
                    op = row['operator']
                    if row['mutating_operand']:
                        # Read the RHS before borrowing the LHS in case both handles alias.
                        code = f'let rhs = {expr[1]}; {expr[0]} {op} rhs'
                    else:
                        code = op + expr[0] if len(expr) == 1 else f'{expr[0]} {op} {expr[1]}'
                elif keyed:
                    code = f'{prefix_swift}[{keyed}: {expr[0]}]' + (' = ' + expr[1] if setter else '')
                elif setter:
                    value = 'Set(' + expr[0] + ')' if row.get('tracking_set') else expr[0]
                    code += ' = ' + value
                elif row.get('accessibility_traits'):
                    code += '.rawValue'
                elif row.get('spatial_factory'):
                    arguments = ', '.join(arg.split(': ', 1)[1] for arg in expr)
                    code = 'VSBSpatialStorage.' + row['spatial_factory'] + '(' + arguments + ')'
                elif row.get('focus_key'):
                    code += r'(\.vsbText, ' + expr[0] + ')'
                elif row.get('environment_object') == 'EnvironmentObject':
                    # Missing @EnvironmentObject values trap on access. Only
                    # mount the object reader below an actual injection.
                    code += '(' + expr[0] + r').environment(\.vsbHasStringObject, true)'
                elif row.get('visible_ids') or row.get('scroll_id_type'):
                    code += '(' + ', '.join(['idType: String.self', *expr]) + ')'
                elif row.get('scroll_text_id'):
                    code += '(type: String.self)'
                elif row.get('menu_builder'):
                    code += row['menu_builder']
                elif row.get('destination_type'):
                    code += '(for: ' + row['destination_type'] + '.self, ' + expr[0] + ')'
                elif 'preview_fields' in row:
                    code = navigation_document_call(row, callee, expr)
                elif not prop:
                    code += '(' + ', '.join(expr) + ')'
                if asynchronous:
                    entry['status'] = 'swift-async'
                    self.async_member(member, symbol, imp, ret, throws, code, copies, swift_params,
                                      pinvoke_params, formals, call, steps, instance, row.get('set_result'))
                    return
                if throws:
                    code = 'try ' + code
                if row.get('set_result') and not setter:
                    code = convert_collection(code, 'Array', ret.endswith('?'))
                if fields and not setter:
                    optional = ret.endswith('?')
                    native_ret, pinvoke_ret = ('UInt8', 'byte') if optional else ('Void', 'void')
                    code, tuple_value = tuple_result.getter(fields, optional, code, swift_params, pinvoke_params, call)
                elif row.get('permissions'):
                    code = f'vsbRequiredPermissions({code})'
                elif row.get('component_type'):
                    code = f'vsbRetain({code} as any RealityKit.Component.Type)'
                elif row.get('optional_provider'):
                    code = f'({code}).map {{ vsbRetain([$0] as [any ARKit.DataProvider]) }}'
                elif row.get('provider_element'):
                    code = (f'let sequence = {code}; return vsbRetain(VSBUpdateStream {{ '
                            'var iterator = sequence.makeAsyncIterator(); '
                            'return VSBIterator { await iterator.next(isolation: nil).map { vsbRetain($0) } } })')
                elif row.get('anchor_type'):
                    code = f'vsbRetain(VSBUpdateStream({code}))'
                elif row.get('tracking_set') and not setter:
                    code = f'vsbPackArray(Array({code}))'
                elif ret == '[String]' and row.get('string_list'):
                    code = f'vsbRetain({code})'
                elif row.get('optional_labels') or (ret == '[String]?' and row.get('string_list')):
                    code = f'({code}).map {{ vsbRetain($0) }}'
                elif element := value_array(ret):
                    if row.get('pixel_formats'):
                        code = '(' + code + ').map { UInt64($0.rawValue) }'
                    code = write_array(element, code)
                elif map_value(ret):
                    pack = 'vsbPackOptions' if option_key(ret) else 'vsbPackMap'
                    code = f'({code}).map {{ {pack}($0) }}' if ret.endswith('?') else f'{pack}({code})'
                elif array_element(ret):
                    code = f'({code}).map {{ vsbPackArray($0) }}' if ret.endswith('?') else f'vsbPackArray({code})'
                elif ret == SWIZZLE:
                    # Pack numeric lanes explicitly instead of assuming a C struct calling convention.
                    code = ('{ v in UInt32(v.red.rawValue) | (UInt32(v.green.rawValue) << 8) | '
                            '(UInt32(v.blue.rawValue) << 16) | (UInt32(v.alpha.rawValue) << 24) }(' + code + ')')
                elif ret in METAL_ENUMS:
                    code = f'UInt64(({code}).rawValue)'
                elif ret == ORIENTATION or ret in LINE_ENUMS:
                    code = f'({code}).rawValue'
                elif ret.removesuffix('?') == DURATION:
                    swift_params.extend(['_ seconds: UnsafeMutablePointer<Int64>', '_ attos: UnsafeMutablePointer<Int64>'])
                    pinvoke_params.extend(['out long seconds', 'out long attos'])
                    call.extend(['out var seconds', 'out var attos'])
                    code = f'vsbDurationParts({code}, seconds, attos)'
                    native_ret, pinvoke_ret = 'UInt8', 'byte'
                elif ret in OPTIONAL_SCALARS:
                    st, ct = abi_type(ret[:-1])
                    swift_params.append(f'_ output: UnsafeMutablePointer<{st}>')
                    pinvoke_params.append(f'out {ct} output')
                    call.append('out var scalar')
                    value = 'value ? 1 : 0' if ret == 'Bool?' else 'value'
                    code = f'guard let value = {code} else {{ return 0 }}; output.pointee = {value}; return 1'
                    native_ret, pinvoke_ret = 'UInt8', 'byte'
                elif ret in numerics.TYPES or ret in numerics.OPTIONAL:
                    payload = ret.removesuffix('?')
                    swift_params.append(f'_ output: UnsafeMutablePointer<{numerics.scalar(payload)}>')
                    pinvoke_params.append(f'out {cs_type(payload)} output')
                    if ret in numerics.OPTIONAL:
                        call.append('out var lanes')
                        code = f'guard let payload = {code} else {{ return 0 }}; ' + numerics.write(payload, 'payload') + '; return 1'
                        native_ret, pinvoke_ret = 'UInt8', 'byte'
                    else:
                        call.append('out var data')
                        code = numerics.write(ret, code)
                        native_ret, pinvoke_ret = 'Void', 'void'
                elif ret.removesuffix('?') in OBJC_OBJECTS:
                    code = retain_object(ret, code)
                elif ret == FILE_TYPE or ret in EXTERNAL_BOXES:
                    code = f'vsbRetain({code} as {ret})'
                elif ret == 'UUID':
                    code = f'vsbCopy(({code}).uuidString)'
                elif ret == 'String':
                    code = f'vsbCopy({code})'
                elif ret == 'String?':
                    code = f'({code}).map {{ vsbCopy($0) }}'
                elif ret == 'Bool':
                    code = f'({code}) ? 1 : 0'
                elif row.get('optional_anchor') and ret == 'Entity?':
                    # VSBStorage must contain Entity, never the HasAnchoring existential.
                    code = f'({code}).map {{ vsbRetain($0 as RealityKit.Entity) }}'
                elif ret.endswith('?'):
                    code = f'({code}).map {{ vsbRetain($0) }}'
                elif row.get('component_pair'):
                    # Open both existential boxes independently so the compiler
                    # selects the pack overload even for unrelated components.
                    code = ('func build<A: RealityKit.Component, B: RealityKit.Component>(_ a: A, _ b: B) -> RealityKit.Entity '
                            '{ RealityKit.Entity(components: a, b) }; '
                            f'return vsbRetain(build({expr[0]}, {expr[1]}))')
                elif row.get('drag_item'):
                    code = drag_item_call(row, callee, expr)
                elif row.get('transfer'):
                    code = text_transfer_call(row, callee, expr)
                elif row.get('preference'):
                    code = preferences.apply(callee, expr, row['preference'])
                elif row.get('environment_setting'):
                    code = environment.apply(callee, row.get('scene_modifier'), row.get('transform_environment'))
                elif row.get('scene_modifier'):
                    config = 'vsbBorrow(me, VSBSceneConfiguration.self).value'
                    code = '; '.join([*copies, f'return vsbRetain({config}.appending {{ scene in {code} }})'])
                elif binding_index is not None and row['parameters'][binding_index].endswith('>?'):
                    # A nil Binding disables customization. Keep the single native call
                    # shared with the observed case for overload verification.
                    typ = row['parameters'][binding_index][8:-2]
                    code = '; '.join([*copies,
                                      f'func apply(_ binding: SwiftUI.Binding<SwiftUI.{typ}>?) -> SwiftUI.AnyView '
                                      f'{{ SwiftUI.AnyView({code}) }}',
                                      'guard let state else { return vsbRetain(apply(nil)) }',
                                      'return vsbRetain(SwiftUI.AnyView(VSBBoundContent(state: state, content: apply)))'])
                elif binding_index is not None:
                    body = 'SwiftUI.AnyView(' + code + ')'
                    for index in reversed(bindings):
                        suffix = '' if index == binding_index else str(index)
                        body = f'SwiftUI.AnyView(VSBBoundContent(state: state{suffix}) {{ binding{suffix} in {body} }})'
                    code = '; '.join([*copies, f'return vsbRetain({body})'])
                elif (row.get('rotor') == 'AccessibilityRotorContent' or row.get('drag_text')
                      or row.get('destination_type') or row.get('menu_builder')):
                    code = '; '.join([*copies, f'return vsbRetain(SwiftUI.AnyView({code}))'])
                elif row.get('color_tint'):
                    # An unconstrained method reference selects the non-generic
                    # method. A direct invocation implicitly picks ShapeStyle.
                    code = f'let tint = {callee}; return vsbRetain(SwiftUI.AnyView(tint({expr[0]})))'
                elif row.get('pixel_buffer'):
                    code = f'vsbRetain({code} as CoreVideo.CVReadOnlyPixelBuffer)'
                elif row.get('custom_mirror'):
                    code = f'vsbRetain({code} as Swift.Mirror)'
                elif row.get('view_owned'):
                    index = len(row['parameters']) - 1
                    capture = f'let handler = vsbBorrow(a{index}, VSBViewAction.self).value; '
                    owned = f'VSBActionLifetime(handler: handler, content: {code})'
                    code = capture + (ui.apply(owned, row['ui_args']) if row.get('ui_args') else
                                      f'return vsbRetain(SwiftUI.AnyView({owned}))')
                elif row.get('ui_args'):
                    code = ui.apply(code, row['ui_args'], base if kind == 'init' else None)
                elif row.get('size_range'):
                    size = row['size_range']
                    steps.extend(('ArgumentNullException.ThrowIfNull(arg0);', 'ArgumentNullException.ThrowIfNull(arg1);',
                                  f'if (global::SwiftBindings.SwiftUI.{size}.LessThan(arg1, arg0)) throw new ArgumentOutOfRangeException(nameof(arg1));'))
                    code = f'vsbRetain(SwiftUI.AnyView({callee}({expr[0]}...{expr[1]})))'
                elif row.get('toolbar_arity'):
                    code = toolbar_call(callee, expr[0], expr[1].partition(': ')[2], row['toolbar_arity'])
                elif row.get('erase_view'):
                    code = f'vsbRetain(SwiftUI.AnyView({code}))'
                elif ret not in SCALARS and ret not in SPECIAL:
                    # A static property can share a base name with a case constructor.
                    # Give overload resolution the exact type expected by vsbBorrow.
                    namespace = 'Spatial' if row.get('spatial_result') else module
                    native_type = row.get('swift_result', ret)
                    code = f'vsbRetain({code} as {namespace}.{native_type})'
                if row.get('coding'):
                    code = coding_body(row['coding'], base)
                self.swift.append(('@MainActor ' if main else '') + f'public func {symbol}({", ".join(swift_params)})'
                                  + (' throws' if throws else '') + f' -> {native_ret} {{ {code} }}')
            if throws:
                steps.append('SwiftError error = default;')
                pinvoke_params.append('ref SwiftError error')
                call.append('ref error')
            unsafe = 'unsafe ' if builders else ''
            self.managed.append(f'''    [DllImport("__Internal", EntryPoint = "{imp}")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern {unsafe}{pinvoke_ret} {symbol}({", ".join(pinvoke_params)});''')
            steps.append(('var data = ' if pinvoke_ret != 'void' else '') + f'{symbol}({", ".join(call)});')
            if throws:
                steps.append(f'SwiftHandle.Check(error, "{member}");')
            if fields and not setter:
                steps.append('return ' + tuple_value + ';')
            elif ret.removesuffix('?') == DURATION:
                if ret.endswith('?'):
                    steps.append('if (data == 0) return null;')
                steps.append('if (data != 1) throw new OverflowException("Swift.Duration exceeds Int64 seconds.");')
                steps.append('return new global::SwiftBindings.SwiftDuration(seconds, attos);')
            elif ret in numerics.OPTIONAL:
                steps.append('return data == 0 ? null : lanes;')
            elif ret in numerics.TYPES:
                steps.append('return data;')
            elif pinvoke_ret != 'void':
                value = 'data'
                if row.get('permissions'):
                    value = 'ARKitSession.ReadRequired(data)'
                elif row.get('optional_provider'):
                    value = 'data == 0 ? null : ARKitSession.ReadProviders(data)[0]'
                elif element := row.get('provider_element'):
                    value = f'new {managed_type}(data, static item => new {managed_name(element)}(item))'
                elif anchor := row.get('anchor_type'):
                    value = f'new AnchorUpdateSequence<{anchor}>(data, static item => new {anchor}(item))'
                elif ret in ('[String]', '[String]?') and row.get('string_list'):
                    value = ('data == 0 ? null : ' if ret.endswith('?') else '') + 'global::SwiftBindings.SwiftUI.StringLabels.Read(data)'
                elif row.get('optional_labels'):
                    value = 'data == 0 ? null : StringLabels.Read(data)'
                elif row.get('pixel_formats'):
                    value = 'SwiftHandle.ReadValues<global::Metal.MTLPixelFormat>(data)'
                elif element := value_array(ret):
                    value = ('SwiftHandle.ReadIdentifiers(data)' if element == 'UUID'
                             else f'SwiftHandle.ReadValues<{cs_type(element)}>(data)')
                elif map_value(ret):
                    value = ('data == 0 ? null : ' if ret.endswith('?') else '') + read_map(ret)
                elif array_element(ret):
                    value = f'SwiftHandle.Unpack(data, static item => new {managed_name(array_element(ret))}(item))'
                    if ret.endswith('?'):
                        value = 'data == 0 ? null : ' + value
                elif ret == SWIZZLE:
                    parts = [f'{key} = (global::Metal.MTLTextureSwizzle)((data >> {shift}) & 255)'
                             for key, shift in zip(('Red', 'Green', 'Blue', 'Alpha'), (0, 8, 16, 24))]
                    value = 'new global::Metal.MTLTextureSwizzleChannels { ' + ', '.join(parts) + ' }'
                elif ret == ORIENTATION or ret in LINE_ENUMS or ret in METAL_ENUMS:
                    value = f'({cs_type(ret)})data'
                elif ret in OPTIONAL_SCALARS:
                    value = 'data == 0 ? null : ' + ('scalar != 0' if ret == 'Bool?' else 'scalar')
                elif ret.removesuffix('?') in OBJC_OBJECTS:
                    value = adopt_object(ret)
                elif ret == FILE_TYPE:
                    value = f'new {managed_type}(data)'
                elif ret == 'UUID':
                    value = 'global::System.Guid.Parse(SwiftHandle.Read(data))'
                elif ret == 'String':
                    value = 'SwiftHandle.Read(data)'
                elif ret == 'String?':
                    value = 'data == 0 ? null : SwiftHandle.Read(data)'
                elif ret == 'Bool':
                    value = 'data != 0'
                elif ret not in SCALARS:
                    qualified = (row.get('live_binding') or row.get('entity_resource') or row.get('pixel_buffer') or row.get('spatial_result') or row.get('component_type') or row.get('custom_mirror')
                                 or ret.removesuffix('?') in EXTERNAL_BOXES)
                    wrapper = managed_type.rstrip('?') if qualified else managed_name(ret.rstrip("?"))
                    value = f'new {wrapper}(data)'
                    if ret.endswith('?'):
                        value = 'data == 0 ? null : ' + value
                for index in builders:
                    steps.append(f'builder{index}.Check(data);')
                steps.append('return ' + value + ';')
            bodies.append('{ ' + ' '.join(steps) + ' }')
        if keyed:
            getter = entry['imports']['get']['method']
            setter_name = 'Set' + pascal(keyed)
            entry['managedSetter'] = entry['managed'].rsplit('.', 1)[0] + '.' + setter_name
            self.managed.append(f'    /*available:{getter}*/{prefix}({formals}) {bodies[0]}')
            self.managed.append(f'    /*available:{symbol}*/public void {setter_name}({formals}, '
                                f'{managed_type} value) {bodies[1]}')
            return
        if prop:
            def accessor(role, body):
                method = entry['imports'][role]['method']
                return f'/*access:{method}*/{role} ' + body
            if only_setter:
                body = '{ ' + accessor('set', bodies[0]) + ' }'
            else:
                body = '{ ' + accessor('get', bodies[0]) + (' ' + accessor('set', bodies[1]) if write else '') + ' }'
        else:
            body = '(' + formals + ') ' + bodies[0]
        self.managed.append(f'    /*available:{symbol}*/' + prefix + body)

    def async_member(self, member, symbol, imp, ret, throws, code, copies, swift_params,
                     pinvoke_params, formals, call, steps, instance, set_result=False):
        # Use a Swift entry point to start the task and a C callback for exactly one completion.
        # Capture Swift values before returning. No borrowed pointer enters the task.
        void = cs_type(ret) == 'void'
        st, ct = abi_type('UInt8' if void else ret)
        pointer = st.startswith('UnsafeMutableRawPointer')
        if pointer:
            st = 'UnsafeMutableRawPointer?'
        swift_params.extend(['_ context: Int', f'_ reply: @escaping @convention(c) (Int, UnsafeMutableRawPointer?, {st}) -> Void'])
        expression = ('try ' if throws else '') + 'await ' + code
        if set_result:
            expression = convert_collection(expression, 'Array', ret.endswith('?'))
        success = expression if void else 'let result = ' + expression
        if ret.removesuffix('?') in OBJC_OBJECTS:
            value = retain_object(ret, 'result')
        elif element := value_array(ret):
            value = write_array(element, 'result')
        elif pointer:
            pack = ('vsbCopy' if ret in ('String', 'String?') else 'vsbRetain' if ret in ('[String]', '[String]?')
                    else 'vsbPackOptions' if option_key(ret) else 'vsbPackMap' if map_value(ret)
                    else 'vsbPackArray' if array_element(ret) else 'vsbRetain')
            value = f'result.map {{ {pack}($0) }}' if ret.endswith('?') else f'{pack}(result)'
        else:
            value = '0' if void else 'result ? 1 : 0' if ret == 'Bool' else 'result'
        success += ('\n            ' if throws else '\n        ') + f'reply(context, nil, {value})'
        if throws:
            default = 'nil' if pointer else '0'
            success = ('do {\n            ' + success + '\n        } catch {\n'
                       '            reply(context, vsbCopy(String(describing: error)), ' + default + ')\n        }')
        prelude = ''.join('    ' + line + '\n' for line in copies)
        self.swift.append(f'''public func {symbol}({", ".join(swift_params)}) {{
{prelude}    Task {{
        {success}
    }}
}}''')

        pinvoke_params.extend(['nint context', f'delegate* unmanaged<nint, nint, {ct}, void> reply'])
        call.extend(['GCHandle.ToIntPtr(handle)', '&' + symbol + 'Done'])
        result = 'true' if void else {'String': 'SwiftHandle.Read(data)', 'Bool': 'data != 0'}.get(ret, 'data')
        if ret.removesuffix('?') in OBJC_OBJECTS:
            result = adopt_object(ret)
        elif ret in ('[String]', '[String]?'):
            result = ('data == 0 ? null : ' if ret.endswith('?') else '') + 'global::SwiftBindings.SwiftUI.StringLabels.Read(data)'
        elif map_value(ret):
            result = ('data == 0 ? null : ' if ret.endswith('?') else '') + read_map(ret)
        elif element := value_array(ret):
            result = ('SwiftHandle.ReadIdentifiers(data)' if element == 'UUID'
                      else f'SwiftHandle.ReadValues<{cs_type(element)}>(data)')
        elif ret == 'String?':
            result = 'data == 0 ? null : SwiftHandle.Read(data)'
        elif ret.removesuffix('?') in MEDIA_VALUES:
            result = f'new {cs_type(ret.rstrip("?"))}(data)'
            if ret.endswith('?'):
                result = 'data == 0 ? null : ' + result
        elif pointer and ret != 'String':
            element = array_element(ret)
            result = (f'SwiftHandle.Unpack(data, static item => new {managed_name(element)}(item))' if element
                      else f'new {managed_name(ret.rstrip("?"))}(data)')
            if ret.endswith('?'):
                result = 'data == 0 ? null : ' + result
        managed = 'bool' if void else cs_type(ret)
        task = 'Task' if void else f'Task<{managed}>'
        source = f'TaskCompletionSource<{managed}>'
        setup = ''.join('        ' + step + '\n' for step in steps)
        self.managed.append(f'''    [DllImport("__Internal", EntryPoint = "{imp}")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern unsafe void {symbol}({", ".join(pinvoke_params)});

    [UnmanagedCallersOnly]
    private static void {symbol}Done(nint context, nint error, {ct} data)
    {{
        var handle = GCHandle.FromIntPtr(context);
        var source = ({source})handle.Target!;
        handle.Free();
        try
        {{
            if (error != 0) source.TrySetException(new InvalidOperationException(SwiftHandle.Read(error)));
            else source.TrySetResult({result});
        }}
        catch (Exception ex) {{ source.TrySetException(ex); }}
    }}

    /*available:{symbol}*/public {'' if instance else 'static '}unsafe {task} {member}({formals})
    {{
{setup}        var source = new {source}(TaskCreationOptions.RunContinuationsAsynchronously);
        var handle = GCHandle.Alloc(source);
        try {{ {symbol}({", ".join(call)}); }}
        catch {{ handle.Free(); throw; }}
        return source.Task;
    }}''')
