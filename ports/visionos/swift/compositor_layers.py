"""Give render-thread callbacks scoped access to the current Compositor Services drawable."""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent / 'adapters'
DRAW = 'LayerRenderer.Drawable.'
VIEW = DRAW + 'View.'
MAP = VIEW + 'TextureMap.'
TIMING = 'LayerRenderer.Frame.Timing.'
DEPENDENCIES = {'LayerRenderer.Clock.Instant', 'AxisDirectionConvention',
                'LayerRenderer.Drawable.State', 'LayerRenderer.Drawable.Target',
                'LayerRenderer.State', 'LayerRenderer.Configuration',
                'LayerRenderer.RenderQuality', DRAW + 'TrackingArea.Identifier',
                DRAW + 'TrackingArea.RenderValue', DRAW + 'TrackingArea.HoverEffect'}
# owner in the symbol graph, C# owner, native property, Swift result, wrapper
GETTERS = [
    (DRAW, 'LayerDrawable', 'views', '[LayerRenderer.Drawable.View]', 'vsblayerviews'),
    (VIEW, 'LayerView', 'transform', 'simd_float4x4', 'vsbviewtransform'),
    (VIEW, 'LayerView', 'textureMap', 'LayerRenderer.Drawable.View.TextureMap', 'vsbviewmap'),
    (MAP, 'LayerTextureMap', 'sliceIndex', 'Int', 'vsbmapslice'),
    (MAP, 'LayerTextureMap', 'textureIndex', 'Int', 'vsbmapindex'),
    (MAP, 'LayerTextureMap', 'viewport', 'MTLViewport', 'vsbmapviewport'),
    (DRAW, 'LayerDrawable', 'frameTiming', 'LayerRenderer.Frame.Timing', 'vsblayertiming'),
    (DRAW, 'LayerDrawable', 'state', 'LayerRenderer.Drawable.State', 'vsbdrawstate'),
    (DRAW, 'LayerDrawable', 'target', 'LayerRenderer.Drawable.Target', 'vsbdrawtarget'),
    (DRAW, 'LayerDrawable', 'presentationFrameIndex', 'CompositorFrameIndex', 'vsbdrawindex'),
    (DRAW, 'LayerDrawable', 'isContentCaptureProtected', 'Bool', 'vsbdrawprotected'),
]
TIMES = ('optimalInputTime', 'presentationTime', 'renderingDeadline', 'trackableAnchorTime')
RESOURCES = ('colorTextures', 'depthTextures', 'rasterizationRateMaps', 'flippedRasterizationRateMaps', 'trackingAreasTextures')
GETTERS.extend((TIMING, 'LayerFrameTiming', field, 'LayerRenderer.Clock.Instant', 'vsbtime' + field.lower())
               for field in TIMES)
GETTERS.extend((DRAW, 'LayerDrawable', field, '[any MTLTexture]' if field.endswith('Textures')
                else '[any MTLRasterizationRateMap]', 'vsblist' + field.lower()) for field in RESOURCES)
MEMBERS = {scope + field: ('var ' + field + ': ' + result + ' { get }',
                           owner + '.' + field[0].upper() + field[1:], {'get': token})
           for scope, owner, field, result, token in GETTERS}
MEMBERS[DRAW + 'depthRange'] = ('var depthRange: simd_float2 { get nonmutating set }', 'LayerDrawable.DepthRange',
                                {'get': 'vsbdrawdepth', 'set': 'vsbsetdrawdepth'})
MEMBERS[DRAW + 'deviceAnchor'] = ('var deviceAnchor: DeviceAnchor? { get nonmutating set }', 'LayerDrawable.DeviceAnchor',
                                  {'get': 'vsbdrawanchor', 'set': 'vsbsetdrawanchor'})
MEMBERS[DRAW + 'computeProjection(convention:viewIndex:)'] = (
    'func computeProjection(convention: AxisDirectionConvention = .rightUpBack, viewIndex: Int) -> matrix_float4x4',
    'LayerDrawable.ComputeProjection', {'call': 'vsbdrawprojection'})


FRAME = 'LayerRenderer.Frame.'
MEMBERS[FRAME + 'frameIndex'] = (
    'var frameIndex: LayerFrameIndex { get }', 'LayerFrameUpdate.FrameIndex', {'get': 'vsbupdateindex'})
MEMBERS[FRAME + 'drawableTargetViewCount(target:)'] = (
    'func drawableTargetViewCount(target drawable_target: LayerRenderer.Drawable.Target) -> Int',
    'LayerFrameUpdate.DrawableTargetViewCount', {'call': 'vsbupdateviews'})
for mode in ('monocular', 'binocular'):
    method = mode + 'FrustumMatrixForDrawableTarget'
    index = 'viewIndex:' if mode == 'monocular' else ''
    extra = 'viewIndex: Int, ' if index else ''
    MEMBERS[FRAME + method + f'(drawableTarget:convention:{index}increaseTangents:depthRange:)'] = (
        f'func {method}(drawableTarget: LayerRenderer.Drawable.Target, convention: AxisDirectionConvention = .rightUpBack, '
        f'{extra}increaseTangents: SIMD4<Float>, depthRange: SIMD2<Float>) -> matrix_float4x4',
        'LayerFrameUpdate.' + method[0].upper() + method[1:], {'call': 'vsbupdate' + mode})


AREA = DRAW + 'TrackingArea.'
MEMBERS[DRAW + 'addTrackingArea(identifier:)'] = (
    f'func addTrackingArea(identifier: {AREA}Identifier) -> {DRAW}TrackingArea',
    'LayerDrawable.AddTrackingArea', {'call': 'vsbaddarea'})
MEMBERS[AREA + 'identifier'] = (f'var identifier: {AREA}Identifier {{ get }}',
                                'LayerTrackingArea.Identifier', {'get': 'vsbareaid'})
MEMBERS[AREA + 'renderValue'] = (f'var renderValue: {AREA}RenderValue {{ get }}',
                                 'LayerTrackingArea.RenderValue', {'get': 'vsbareavalue'})
MEMBERS[AREA + 'addHoverEffect(_:)'] = (
    f'func addHoverEffect(_ effect: {AREA}HoverEffect)', 'LayerTrackingArea.AddHoverEffect', {'call': 'vsbareahover'})


RENDERER = 'LayerRenderer.'
TOPOLOGY = 'TextureTopology.'
for owner, field, ty, managed, token in [
        (RENDERER, 'configuration', 'LayerRenderer.Configuration', 'LayerRenderer.ConfigurationSnapshot', 'vsbrenderconfig'),
        (RENDERER, 'properties', 'LayerRenderer.Properties', 'LayerRenderer.Properties', 'vsbrenderproperties'),
        (RENDERER, 'state', 'LayerRenderer.State', 'LayerRenderer.StateValue', 'vsbrenderstate'),
        (RENDERER, 'device', 'any MTLDevice', 'LayerRenderer.Device', 'vsbrenderdevice'),
        (RENDERER + 'Properties.', 'textureTopologies', '[TextureTopology]',
         'LayerRendererProperties.TextureTopologies', 'vsbrendertopologies'),
        (TOPOLOGY, 'arrayLength', 'UInt64', 'TextureTopology.ArrayLength', 'vsbtopologylength'),
        (TOPOLOGY, 'textureType', 'MTLTextureType', 'TextureTopology.TextureType', 'vsbtopologytype')]:
    MEMBERS[owner + field] = (f'var {field}: {ty} {{ get }}', managed, {'get': token})
PROPERTIES = RENDERER + 'Properties.'
MEMBERS[PROPERTIES + 'init(configuration:)'] = (
    'init(configuration: LayerRenderer.Configuration) throws', 'LayerRendererProperties.CreateConfiguration',
    {'call': 'vsbmakeproperties'})
MEMBERS[PROPERTIES + 'viewCount'] = (
    'var viewCount: Int { get }', 'LayerRendererProperties.ViewCount', {'get': 'vsbpropertyviews'})
MEMBERS[PROPERTIES + 'trackingAreasMaxValue'] = (
    'var trackingAreasMaxValue: LayerRenderer.Drawable.TrackingArea.RenderValue { get }',
    'LayerRendererProperties.TrackingAreasMaxValue', {'get': 'vsbpropertytracking'})
MEMBERS[RENDERER + 'waitUntilRunning()'] = (
    'func waitUntilRunning()', 'LayerRenderer.WaitUntilRunning', {'call': 'vsbrenderwait'})
MEMBERS[RENDERER + 'minimumFrameRepeatCount'] = (
    'var minimumFrameRepeatCount: Int32 { get set }', 'LayerRenderer.MinimumFrameRepeatCount',
    {'get': 'vsbrenderrepeat', 'set': 'vsbsetrenderrepeat'})
MEMBERS[RENDERER + 'renderQuality'] = (
    'var renderQuality: LayerRenderer.RenderQuality { get set }', 'LayerRenderer.RenderQuality',
    {'get': 'vsbrenderquality', 'set': 'vsbsetrenderquality'})


MEMBERS['CompositorLayer.init(configuration:renderer:)'] = (
    'nonisolated init(configuration: any CompositorLayerConfiguration = .default, renderer: @escaping @MainActor (LayerRenderer) -> Void)',
    'CompositorLayer.Create', {'call': 'vsbconfiguredlayer'})
MEMBERS['CompositorLayerConfiguration.default'] = (
    'nonisolated static var `default`: DefaultCompositorLayerConfiguration { get }',
    'DefaultCompositorLayerConfiguration.Default', {'get': 'vsbdefaultlayerconfig'})
PROVIDER = 'CompositorLayerConfiguration.makeConfiguration(capabilities:configuration:)'
WITNESS = '#CompositorLayerConfiguration.makeConfiguration'
PROVIDER_ID = 's:27_CompositorServices_SwiftUI0A18LayerConfigurationP04makeF012capabilities13configurationySo27CP_OBJECT_cp_layer_rendererC0aB0E12CapabilitiesV_AhIE0F0VztF'
MEMBERS[PROVIDER] = (
    '@MainActor @preconcurrency func makeConfiguration(capabilities: LayerRenderer.Capabilities, configuration: inout LayerRenderer.Configuration)',
    'CompositorLayer.MakeConfiguration', {'call': 'vsblayermake'})
MEMBERS['DefaultCompositorLayerConfiguration.makeConfiguration(capabilities:configuration:)'] = (
    '@MainActor @preconcurrency func makeConfiguration(capabilities: LayerRenderer.Capabilities, configuration: inout LayerRenderer.Configuration)',
    'DefaultCompositorLayerConfiguration.MakeConfiguration', {'call': 'vsbdefaultlayermake'})


FRAME = RENDERER + 'Frame.'
MEMBERS[RENDERER + 'queryNextFrame()'] = (
    'func queryNextFrame() -> LayerRenderer.Frame?', 'LayerRenderer.QueryNextFrame', {'call': 'vsbqueryframe'})
MEMBERS[FRAME + 'predictTiming()'] = (
    'func predictTiming() -> LayerRenderer.Frame.Timing?', 'LayerSubmission.TryPredictTiming', {'call': 'vsbpredictframe'})
MEMBERS[FRAME + 'queryDrawables()'] = (
    'func queryDrawables() -> [LayerRenderer.Drawable]', 'LayerSubmission.QueryDrawables', {'call': 'vsbquerydrawables'})
for phase in ('startUpdate', 'endUpdate', 'startSubmission', 'endSubmission'):
    MEMBERS[FRAME + phase + '()'] = ('func ' + phase + '()', 'LayerSubmission.' + phase[0].upper() + phase[1:],
                                    {'call': 'vsb' + phase.lower()})
MEMBERS[DRAW + 'encodePresent(commandBuffer:)'] = (
    'func encodePresent(commandBuffer command_buffer: any MTLCommandBuffer)',
    'LayerSubmission.EncodePresent', {'call': 'vsbencodepresent'})


CONTEXT = DRAW + 'RenderContext.'
ADD_CONTEXT = DRAW + 'addRenderContext(commandBuffer:)'
MEMBERS[ADD_CONTEXT] = (
    'func addRenderContext(commandBuffer cmd_buffer: any MTLCommandBuffer) -> LayerRenderer.Drawable.RenderContext',
    'LayerDrawable.AddRenderContext', {'call': 'vsbaddcontext'})
MEMBERS[CONTEXT + 'drawMaskOnStencilAttachment(commandEncoder:value:)'] = (
    'func drawMaskOnStencilAttachment(commandEncoder command_encoder: any MTLRenderCommandEncoder, value: UInt8)',
    'LayerRenderContext.DrawMaskOnStencilAttachment', {'call': 'vsbcontextmask'})
MEMBERS[CONTEXT + 'endEncoding(commandEncoder:)'] = (
    'func endEncoding(commandEncoder command_encoder: any MTLRenderCommandEncoder)',
    'LayerRenderContext.EndEncoding', {'call': 'vsbendcontext'})


def append_drawables(emitter, rows, types):
    if not DEPENDENCIES.issubset(types):
        raise ValueError('Missing compositor view or timing types')
    raw_values(emitter, rows, types)
    templates = ['LayerSubmission', 'LayerContext', 'ConfiguredLayer', 'LayerViews', 'LayerRenderer', 'LayerTracking', 'LayerFrameUpdate']
    swift = '\n'.join((HERE / (t + '.swift')).read_text() for t in templates)
    managed = '\n'.join((HERE / (t + '.cs.in')).read_text() for t in templates)
    floor, = [r['introduced'] for r in rows if r['name'] == ADD_CONTEXT and
              r['declaration'].strip() == MEMBERS[ADD_CONTEXT][0] and r['status'] == 'introduced-later']
    swift = swift.replace('@contextFloor@', floor)
    for field, result, constructor in (
            ('configuration', 'LayerRendererConfiguration', 'new'),
            ('properties', 'LayerRendererProperties', 'new'),
            ('state', 'LayerRendererStateValue', 'new'),
            ('device', 'global::Metal.IMTLDevice', 'global::Foundation.SwiftFoundation.AdoptMetalDevice')):
        _, member, imports = MEMBERS[RENDERER + field]
        token = imports['get']
        managed = managed.replace('/*snapshots*/', f"""
        [DllImport("__Internal", EntryPoint = "@{token}@")]
        [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
        private static extern nint {token}(SwiftHandle layer);
        /*available:{token}*/public {result} {member.split('.')[1]}
        {{
            get {{ /*guard:{token}*/ return {constructor}({token}(handle)); }}
        }}
        /*snapshots*/""")
    managed = managed.replace('/*snapshots*/', '')
    for name in TIMES:
        token = 'vsbtime' + name.lower()
        swift += f"""
// wrapper:{token}
public func {token}(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {{
    vsbRetain(VSBLayerTiming.readTimer(raw).timing!.{name})
}}
"""
        managed = managed.replace('/*times*/', f"""
        [DllImport("__Internal", EntryPoint = "@{token}@")]
        [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
        private static extern nint {token}(nint raw);
        /*available:{token}*/public LayerRendererClockInstant {name[0].upper()+name[1:]}
        {{
            get {{ /*guard:{token}*/ return new({token}(Handle)); }}
        }}
        /*times*/""")
    for index, name in enumerate(RESOURCES):
        token = 'vsblist' + name.lower()
        guard = ('guard owner.flippedMapsEnabled else { return 0 }\n    '
                 if name == 'flippedRasterizationRateMaps' else '')
        swift += f"""
// wrapper:{token}
public func {token}(_ raw: UnsafeMutableRawPointer) -> Int {{
    let owner = VSBLayerDrawable.read(raw)
    {guard}let items = owner.drawable.{name}.map {{ $0 as AnyObject }}
    owner.resources[{index}] = items
    return items.count
}}
"""
        managed = managed.replace('/*resources*/', f"""
        [DllImport("__Internal", EntryPoint = "@{token}@")]
        [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
        private static extern nint {token}(nint raw);
        /*available:{token}*/public LayerResources {name[0].upper()+name[1:]}
        {{
            get {{ /*guard:{token}*/ return new(Handle, {index}, {token}(Handle)); }}
        }}
        /*resources*/""")
    prefix, *chunks = re.split(r'^// wrapper:(vsb\w+)\n', swift, flags=re.M)
    bodies = dict(zip(chunks[::2], chunks[1::2]))
    if len(bodies) * 2 != len(chunks):
        raise ValueError('Duplicate compositor wrapper')
    emitter.swift.append(prefix)
    emitter.managed.append(managed.replace('/*times*/', '').replace('/*resources*/', ''))
    for name, (signature, member, links) in MEMBERS.items():
        options = [r for r in rows if r['name'] == name and r['status'] in ('available', 'introduced-later')
                   and r['declaration'].strip() == signature]
        if len(options) != 1:
            raise ValueError('Expected one public compositor declaration for ' + signature)
        row, = options
        entry = dict(module='CompositorServices', id=row['id'], name=name, status='swift-wrapper',
                     managed='SwiftBindings.CompositorServices.' + member,
                     imports={role: dict(method=t, entryPoint='@' + t + '@') for role, t in links.items()})
        emitter.report.append(entry)
        for token in links.values():
            body = bodies.pop(token, '')
            if (body.count('public func ' + token + '(') != 1 or managed.count('@' + token + '@') != 1
                    or managed.count('/*guard:' + token + '*/') != 1):
                raise ValueError('Incomplete compositor wrapper ' + token)
            floor = row['introduced'] if row['status'] == 'introduced-later' else None
            emitter.wrappers[len(emitter.swift)] = token, entry, floor
            emitter.swift.append(body.rstrip())
    if bodies:
        raise ValueError('Unused compositor entry points')


def raw_values(emitter, rows, types):
    """Clang imports raw-value constructors without a separate symbol for the reverse conversion."""
    from emit import managed_name
    scalars = {'UInt8': 'byte', 'UInt16': 'ushort', 'UInt32': 'uint', 'UInt64': 'ulong', 'Float': 'float'}
    live = [r for r in rows if r['status'] in ('available', 'introduced-later')]
    names = {r['name'] for r in live}
    for row in live:
        owner, separator, _ = row['name'].partition('.init(rawValue:)')
        if not separator or owner not in types or owner + '.rawValue' in names:
            continue
        scalar, = row['parameters']
        alias = managed_name(owner)
        token = 'vsbraw' + alias.lower()
        member = 'SwiftBindings.CompositorServices.' + alias + '.RawValue'
        entry = dict(module='CompositorServices', id='raw-value:' + row['id'], name=owner + '.rawValue',
                     status='swift-wrapper', managed=member,
                     imports={'get': dict(method=token, entryPoint='@' + token + '@')})
        # This helper must be checked in the binary, but must not increase symbol coverage.
        emitter.specializations.append(entry)
        floor = row['introduced'] if row['status'] == 'introduced-later' else None
        emitter.wrappers[len(emitter.swift)] = token, entry, floor
        emitter.swift.append(f'''public func {token}(_ raw: UnsafeMutableRawPointer) -> {scalar} {{
    vsbBorrow(raw, CompositorServices.{owner}.self).value.rawValue
}}''')
        emitter.managed.append(f'''namespace SwiftBindings.CompositorServices {{
    public sealed partial class {alias} {{
        [DllImport("__Internal", EntryPoint = "@{token}@")]
        [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
        private static extern {scalars[scalar]} {token}(SwiftHandle value);
        /*available:{token}*/public {scalars[scalar]} RawValue {{
            get {{ /*guard:{token}*/ return {token}(Handle); }}
        }}
    }}
}}''')


def native_target(key, role):
    if key == PROVIDER_ID and role == 'call':
        return WITNESS
    if key.startswith('c:@F@'):
        name = key[5:]
        if role == 'call' and key in layer_metal.CALLS:
            return name
        if role == 'get':
            return name
        if role == 'call' and name in ('cp_layer_renderer_wait_until_running', 'cp_drawable_add_tracking_area',
                                       'cp_frame_get_drawable_target_view_count', 'cp_drawable_add_render_context',
                                       'cp_drawable_render_context_draw_mask_on_stencil_attachment',
                                       'cp_drawable_render_context_end_encoding', 'cp_frame_start_update',
                                       'cp_frame_end_update', 'cp_frame_start_submission',
                                       'cp_frame_end_submission', 'cp_drawable_encode_present'):
            return name
        if role == 'set' and name in ('cp_drawable_get_depth_range', 'cp_layer_renderer_get_render_quality',
                                       'cp_layer_renderer_get_minimum_frame_repeat_count'):
            return name.replace('_get_', '_set_')
    elif key.startswith('s:'):
        symbol = '$s' + key[2:]
        if role == 'get' and symbol.endswith('vpZ'):
            return symbol[:-2] + 'gZ'
        if role == 'get' and symbol.endswith('vp'):
            return symbol[:-1] + 'g'
        if role == 'set' and symbol.endswith('vp'):
            return symbol[:-1] + 's'
        if role == 'call' and symbol.endswith('cfc'):
            return symbol[:-1] + 'C'
        if role == 'call' and symbol.endswith('F'):
            return symbol
    raise ValueError('Unsupported compositor projection ' + key + ' ' + role)


import layer_metal
CONTRACTS = {**MEMBERS, **layer_metal.MEMBERS}


def contract(ident, name):
    if ident in layer_metal.CALLS:
        return layer_metal.contract(ident, name)
    return CONTRACTS.get(name)


def calls_provider(body):
    witnesses = re.findall(r'(%\d+) = witness_method [^\n]+, ' + re.escape(WITNESS) +
                           r' : [^\n]+\(LayerRenderer\.Capabilities, inout LayerRenderer\.Configuration\) -> \(\)', body)
    return len(witnesses) == 1 and len(re.findall(r'\bapply ' + witnesses[0] + '<', body)) == 1


def audit(sil, functions, linked, rows):
    # Some Clang imports carry an additional selector after their linker name.
    clang = {m[2]: m[1] for m in re.finditer(
        r'^sil [^\n]*?\[asmname "(cp_\w+)"\](?: \[clang [\w.]+\])? @(\$s\S+) : ', sil, re.M)}
    verified = {}
    for row in rows:
        if row['module'] != 'CompositorServices' or not contract(row['id'], row['name']) or row['status'] != 'swift-wrapper':
            continue
        key = 'CompositorServices:' + row['id']
        calls = {}
        for role, link in row['imports'].items():
            target = native_target(row['id'], role)
            entry = link['entryPoint']
            references = re.findall(r' = function_ref @(\S+) : ', functions.get(entry, ''))
            if row['name'] == PROVIDER:
                dispatch = target == WITNESS and calls_provider(functions.get(entry, ''))
            else:
                dispatch = [clang.get(ref, ref) for ref in references].count(target) == 1
            if entry not in linked or not dispatch:
                raise ValueError('Unexpected compositor dispatch for ' + key + ' ' + role)
            calls[role] = dict(entryPoint=entry, target=target)
        verify(key, row, calls)
        verified[key] = dict(compositorCalls=calls)
    return verified


def verify(key, row, calls):
    signature, member, roles = contract(key.partition(':')[2], row['name'])
    imports = row.get('imports', {})
    if (row['name'] == PROVIDER) != (key == 'CompositorServices:' + PROVIDER_ID):
        raise ValueError('Invalid configuration witness: ' + key)
    if (not key.startswith('CompositorServices:') or row['managed'] != 'SwiftBindings.CompositorServices.' + member
            or row['status'] != 'swift-wrapper' or calls.keys() != roles.keys() or imports.keys() != roles.keys()):
        raise ValueError('Incomplete compositor evidence for ' + key)
    for role, token in roles.items():
        expected = native_target(key.partition(':')[2], role)
        entry = imports[role].get('entryPoint')
        if (not entry or imports[role].get('method') != token or
                calls[role] != dict(entryPoint=entry, target=expected)):
            raise ValueError('Incorrect compositor target for ' + key)
