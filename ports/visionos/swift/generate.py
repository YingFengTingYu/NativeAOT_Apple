#!/usr/bin/env python3
"""Build an app Swift module or a selected set of SDK frameworks and emit the matching C# imports."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import tempfile

import storekit_pricing
from emit import Emitter, HERE, discover_types
from symbols import identifier, Target, MINIMUM, TARGETS

SWIFT_OPTIMIZATIONS = ('-O', '-whole-module-optimization')


def exported(obj):
    # Local coding proxies produce public metadata symbols containing the
    # parent wrapper name. Only external text symbols can be called.
    names = subprocess.check_output(['xcrun', 'nm', '-gU', obj], text=True)
    return set(re.findall(r'^[\da-fA-F]+\s+T\s+_(\$s\S+)$', names, re.M))


def bridge_exports(module, symbols, methods):
    """Ignore nested closure thunks and specializations mentioning a bridge function."""
    candidates = sorted(symbols)
    if not methods:
        return {}
    text = subprocess.run(['xcrun', 'swift-demangle', '--compact'], check=True,
                          input='\n'.join(candidates) + '\n', capture_output=True, text=True).stdout.splitlines()
    if len(text) != len(candidates):
        raise ValueError('Incomplete Swift symbol demangling for ' + module)
    prefix = module + '.'
    result = {}
    for symbol, declaration in zip(candidates, text):
        owner, separator, _ = declaration.partition('(')
        if not separator or not owner.startswith(prefix):
            continue
        method = owner[len(prefix):]
        if method not in methods:
            continue
        if method in result:
            raise ValueError(f'Ambiguous Swift export for {method}')
        result[method] = symbol
    if missing := methods - result.keys():
        raise ValueError(f'Missing Swift exports for {sorted(missing)[:8]}')
    return result


def compile_swift(target, module, sources, work, emit_module=False):
    obj = work / (module + '.o')
    subprocess.run(['xcrun', 'swiftc', '-module-name', identifier(module), *target.flags, '-parse-as-library',
                    *SWIFT_OPTIMIZATIONS, '-I', work, '-emit-object', '-o', obj,
                    *(['-emit-module', '-emit-module-path', work / (module + '.swiftmodule')] if emit_module else []),
                    *sources], check=True)
    return obj


def decorate_managed(emitter, guards):
    # swiftc can raise the required version beyond what the graph declared.
    # Use the resolved version of this exact overload for the public API too.
    attributes, accessors = {}, {}
    # Generic helpers need the same OS guards as ordinary bindings. They do
    # not correspond to additional SDK symbol IDs in the coverage report.
    for row in [*emitter.report, *emitter.specializations]:
        links = row.get('imports', {}).values()
        target = accessors if any('requires' in link for link in links) else attributes
        for link in links:
            if minimum := link.get('requires', row.get('requires')):
                platform = 'visionos' + minimum.removesuffix('.0')
                target[link['method']] = f'[global::System.Runtime.Versioning.SupportedOSPlatform("{platform}")]\n    '
            if row.get('module') == 'StoreKit' and row.get('id') in storekit_pricing.GETTERS:
                method = link['method']
                target[method] = ('[global::System.Runtime.Versioning.ObsoletedOSPlatform("visionos27.3", '
                                  '"Use PricingModel instead.")]\n    ' + target.get(method, ''))
            if row.get('physicalDevice'):
                method = link['method']
                target[method] = ('[global::ObjCRuntime.UnsupportedSimulator("visionos")]\n    ' +
                                  target.get(method, ''))
                guards[method] = 'global::VisionOS.PhysicalDevice.Require(); ' + guards.get(method, '')
    managed = '\n'.join(emitter.managed) + '\n'
    managed = re.sub(r'/\*access:(vsb\w+)\*/', lambda m: accessors.get(m[1], ''), managed)
    managed = re.sub(r'/\*available:(vsb\w+)\*/', lambda m: attributes.get(m[1], ''), managed)
    return re.sub(r'/\*guard:(vsb\w+)\*/ ?', lambda m: guards.get(m[1], ''), managed)


def generate(target, output, module, sources, frameworks, bridge):
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as temp:
        work = Path(temp)
        objects = []
        if sources:
            if module in frameworks or module == bridge:
                raise ValueError('The application Swift module must have a unique name.')
            objects.append(compile_swift(target, module, sources, work, True))
        emitter = Emitter(bridge, exported(objects[0]) if sources else set())
        if sources:
            emitter.module(module, target.inspect(module, work))
        spatial_modules = {}
        if frameworks.get('SwiftUI', {}).get('spatialInput'):
            import spatial_input
            if (not frameworks.get('CompositorServices', {}).get('layerDrawables') or 'Spatial' not in frameworks
                    or 'RealityKit' not in frameworks):
                raise ValueError('Spatial input requires Spatial, RealityKit and compositor drawables')
            spatial_modules = dict.fromkeys(spatial_input.SOURCE)
        foundation = None
        # Collect Spatial value types before frameworks which reference them.
        for name, spec in sorted(frameworks.items(), key=lambda item: item[0] != 'Spatial'):
            if companion := spec.get('valueOverlay'):
                emitter.swift.append('import ' + identifier(companion))
                rows = target.inspect(name, value_overlay=companion)
            elif spec.get('layerDrawables'):
                # CompositorLayer lives in the SwiftUI cross-import overlay.
                rows = target.inspect(name, extensions=True)
            else:
                rows = target.inspect(spec.get('module', name))
            if name == 'StoreKit':
                rows = [storekit_pricing.for_emission(row, target.minimum) for row in rows]
            if parents := spec.get('foundationValueParents'):
                if not spec.get('typeDiscovery'):
                    raise ValueError('Nested Foundation values require type discovery')
                import foundation_keys
                if foundation is None:
                    foundation = target.inspect('Foundation')
                expanded = target.inspect(spec.get('module', name), extensions=True)
                rows = foundation_keys.collect(rows, expanded, foundation, parents)
            for extra in spec.get('index', []):
                rows.extend(target.inspect(extra, extensions=True))
            if spec.get('storageModules'):
                from move_only import verify_reexports
                verify_reexports(target, name, spec)
            if spec.get('checkOverlayProperties'):
                import overlay_getters
                omitted = overlay_getters.verify(target, name, rows)
                rows = [r for r in rows if r['id'] not in omitted]
            if spec.get('nonescapableTypes'):
                from move_only import verify_storage
                verify_storage(target, name, spec, 'nonescapableTypes', 'Escapable')
            if spec.get('actorCalls'):
                from emit import actor_calls
                rows = actor_calls(rows)
            if spec.get('writeOnly'):
                import write_only
                prop = write_only.verify(target, name, rows)
                rows = [dict(r, write_only=True) if r['id'] == prop else r for r in rows]
            if spec.get('canonicalSelectors'):
                from selector_forms import renamed, unavailable_imports
                aliases = renamed(rows) | unavailable_imports(name, rows)
                if name == 'Foundation':
                    from selector_forms import obsolete_factories
                    aliases = aliases.keys() | obsolete_factories(rows)
                rows = [r for r in rows if r['id'] not in aliases]
            if name == 'ARKit' and any(r.get('result', '').removesuffix('?') == 'CVReadOnlyPixelBuffer'
                                       and r['status'] in ('available', 'introduced-later') for r in rows):
                pixel, = [r for r in target.inspect('CoreVideo') if r['name'] == 'CVReadOnlyPixelBuffer'
                          and r['kind'] == 'class' and r['status'] in ('available', 'introduced-later')]
                emitter.pixel_minimum = pixel['introduced']
            common = None
            if spec.get('pairedDeclarations'):
                from paired_swift import paired
                common = paired(target, name, rows)
            if name == 'ARKit':
                # Macro imports can be simulator-only (AR_OBJECT_USE_OBJC).
                # Compare only globals so device-only class members keep
                # their separately guarded projection.
                from paired_swift import paired
                globals_ = paired(target, name, [r for r in rows if r['kind'] == 'var'])
                rows = [r for r in rows if r['kind'] != 'var' or r['id'] in globals_]
            if spec.get('componentSets'):
                from reality_components import common_surface
                components, common = common_surface(target, rows, spec)
                spec = dict(spec, commonComponents=components)
                emitter.swift.extend('import ' + identifier(overlay) for overlay in spec.get('crossImports', []))
            import extension_members
            helpers = extension_members.extensions(emitter, target, rows, spec.get('extensionMembers', {}))
            if spec.get('deviceOnlyTypes'):
                import physical
                rows, common = physical.select(target, spec, rows, common)
            common_rows = rows if common is None else [r for r in rows if r['id'] in common]
            if spec.get('noncopyableTypes'):
                from move_only import verify_storage
                import value_overlay
                storage = value_overlay.module_name(name, companion) if companion else name
                verify_storage(target, storage, spec, 'noncopyableTypes', 'Copyable')
            types = discover_types(common_rows, spec)
            reserved = set(spec.get('adapters', {}))
            if parents:
                types = [t for t in types if t not in parents]
                if name == 'UIKit':
                    import uikit_values
                    reserved.update(uikit_values.LEGACY)
            if spec.get('traitObservations'):
                if name != 'UIKit':
                    raise ValueError('Trait observations require the UIKit overlay')
                import trait_changes
                reserved.update(trait_changes.NAMES)
            if spec.get('sceneHosting'):
                import application_entry
                reserved.add(application_entry.NAME)
            if spec.get('viewPropertyWrappers'):
                if name != 'UIKit':
                    raise ValueError('View property wrappers require the UIKit overlay')
                import view_wrappers
                reserved.update(view_wrappers.MEMBERS)
            if spec.get('imageRenderer'):
                if name != 'SwiftUI' or not spec.get('adapters'):
                    raise ValueError('ImageRenderer requires the SwiftUI adapters')
                import image_renderer
                reserved.update(image_renderer.MEMBERS)
            if name in spatial_modules:
                spatial_modules[name] = rows
                reserved.update(decl[0] for decl in spatial_input.SOURCE[name])
            if spec.get('layerDrawables'):
                from compositor_layers import MEMBERS as layer_members
                reserved.update(layer_members)
                import layer_metal
                reserved.update(layer_metal.MEMBERS)
                metal_properties = layer_metal.select(target, rows)
            protocols = spec.get('protocols')
            if name == 'Symbols':
                import symbol_effects
                protocols = symbol_effects.factories(rows, types)
            if spec.get('symbolEffects'):
                import symbol_effects
                if 'Symbols' not in frameworks:
                    raise ValueError('SwiftUI symbol effects require the Symbols framework')
                reserved.update(symbol_effects.SELECTORS)
            if spec.get('documentModifiers'):
                import document_modifiers
                if name != 'SwiftUI' or not spec.get('scenes') or 'AnyView' not in (types or ()):
                    raise ValueError('Document modifiers require the SwiftUI scene and view adapters')
                reserved.update(document_modifiers.METHODS)
            if spec.get('motionModifiers'):
                import motion_modifiers
                if name != 'SwiftUI' or not {'AnyView', 'Color', 'Namespace.ID'}.issubset(types or ()):
                    raise ValueError('Motion modifiers require SwiftUI views, colors and namespaces')
                reserved.update(motion_modifiers.METHODS)
            if spec.get('subviewModifiers'):
                import subview_modifiers
                if name != 'SwiftUI' or not spec.get('textInput') or 'AnyView' not in (types or ()):
                    raise ValueError('Subview modifiers require SwiftUI views and text bindings')
                reserved.update(subview_modifiers.METHODS)
            if spec.get('manipulationModifiers'):
                import manipulation_modifiers
                if (name != 'SwiftUI' or 'CoordinateSpaceProtocol' not in spec.get('viewProtocols', ()) or
                        'AffineTransform3D' not in emitter.spatial or not manipulation_modifiers.TYPES.issubset(types or ())):
                    raise ValueError('Manipulation modifiers require SwiftUI input types, coordinate spaces and Spatial')
                reserved.update(manipulation_modifiers.METHODS)
            if spec.get('sceneTaskModifiers'):
                import scene_task_modifiers
                if name != 'SwiftUI' or not spec.get('scenes') or 'AnyView' not in (types or ()):
                    raise ValueError('Scene tasks and accessibility charts require SwiftUI scene and view adapters')
                reserved.update(scene_task_modifiers.METHODS)
            if spec.get('textRendering'):
                import text_rendering
                if name != 'SwiftUI' or 'AnyView' not in (types or ()):
                    raise ValueError('Text rendering requires SwiftUI.AnyView')
                reserved.update((text_rendering.FORMAT, text_rendering.RENDER))
            if spec.get('environmentKeys'):
                import environment_keys
                if name != 'SwiftUI' or not spec.get('scenes') or 'EnvironmentValues' not in (types or ()):
                    raise ValueError('Environment keys require SwiftUI environment values and scene adapters')
                reserved.update((environment_keys.SUBSCRIPT, environment_keys.PROPERTY))
            if spec.get('itemProviders'):
                import item_providers
                reserved.update(name for name, *_ in item_providers.DECLARATIONS.values())
            if spec.get('reorderableRows'):
                import reorder
                reserved.update(name for name, *_ in reorder.signatures())
            if spec.get('meshBuffers'):
                from reality_buffers import RESERVED, append_buffers
                reserved.update(RESERVED)
            if name == 'RealityKit' and types is not None and 'MeshResource' in types:
                from mesh_inputs import paragraph_enums
                sdk = Path(target.flags[target.flags.index('-sdk') + 1])
                header = sdk / 'System/Library/Frameworks/CoreText.framework/Headers/CTParagraphStyle.h'
                emitter.swift.extend(['import CoreText', 'import UIKit', 'import Foundation'])
                emitter.managed.append(paragraph_enums(header.read_text()))
            if spec.get('entityQueries'):
                from reality_queries import QUERIES, append_queries
                reserved.update(QUERIES)
            if spec.get('animationClocks'):
                import reality_clocks
                if name != 'RealityKit' or not {'Entity', 'Scene', 'Transform', 'AnimationHandoffType',
                                               'AnimationResource', 'AnimationPlaybackController'}.issubset(types or ()):
                    raise ValueError('Animation clocks require RealityKit scenes and animation types')
                reserved.update(reality_clocks.MEMBERS)
            if spec.get('sceneServices'):
                import reality_services
                if name != 'RealityKit' or not {'Entity', 'Scene', 'Entity.WriteOptions'}.issubset(types or ()):
                    raise ValueError('Scene services require RealityKit entity and scene types')
                reserved.update(reality_services.MEMBERS)
            if spec.get('entityMotion'):
                import reality_motion
                if name != 'RealityKit' or not reality_motion.TYPES.issubset(types or ()):
                    raise ValueError('Character motion requires collision, entity, parameter and transform types')
                reserved.update(reality_motion.MEMBERS)
            if spec.get('componentRepresentation'):
                import reality_representation
                if name != 'RealityKit' or 'Entity.ComponentSet' not in (types or ()):
                    raise ValueError('Component serialization needs the RealityKit component set')
                reserved.update(reality_representation.MEMBERS)
            if spec.get('audioSources'):
                import reality_audio
                if name != 'RealityKit' or not reality_audio.TYPES.issubset(types or ()):
                    raise ValueError('Audio sources require the RealityKit entity and audio types')
                reserved.update(reality_audio.MEMBERS)
            if spec.get('sceneAnchorCollections'):
                import reality_anchors
                required = {'Scene.AnchorCollection', 'AnchorEntity', 'Entity'}
                if (name != 'RealityKit' or not required.issubset(types or ()) or
                        'RealityView.init(make:update:)' not in spec.get('adapters', {})):
                    raise ValueError('Scene anchor collection requires RealityKit scene and anchor types')
                reserved.update(reality_anchors.NAMES)
            if spec.get('entityCustomActions'):
                import reality_actions
                if name != 'RealityKit' or 'Entity' not in (types or ()) or 'SwiftUI' not in frameworks:
                    raise ValueError('Custom actions require RealityKit entities and localized string resources')
                reserved.update(reality_actions.MEMBERS)
            if name == 'ARKit' and frameworks.get('RealityKit', {}).get('trackedAnchors'):
                import reality_tracked
                reality_tracked.anchor_contract(emitter, rows, types)
            if name == 'ARKit' and spec.get('anchorProtocols'):
                if not frameworks.get('RealityKit', {}).get('trackedAnchors'):
                    raise ValueError('ARKit requires native anchor storage')
                reserved.update(reality_tracked.CONTRACTS)
                reserved.add('Anchor.timestamp')
            if name == 'ARKit' and spec.get('anchorUpdateEvents'):
                import reality_tracked
                rows, types = reality_tracked.project_events(rows, types)
            if spec.get('trackedAnchors'):
                import reality_tracked
                if name != 'RealityKit' or 'ARKit' not in frameworks or 'AnchorEntity' not in (types or ()):
                    raise ValueError('Tracked anchors need RealityKit and ARKit')
                reality_tracked.append(emitter, rows, target)
                rows = [row for row in rows if row['id'] != reality_tracked.ID]
            if common is not None:
                rows = [r for r in rows if r['id'] in common]
            if spec.get('accessibilityAttachments'):
                import attachment_view
                if name != 'SwiftUI':
                    raise ValueError('Expected SwiftUI for ModifiedContent')
                rows, types = attachment_view.project(rows, types, helpers)
            if spec.get('animationValues'):
                import reality_animation
                if name != 'RealityKit':
                    raise ValueError('Unsupported animation specialization')
                if spec.get('animationSequences'):
                    rows = list(reality_animation.sequences(rows))
                rows, types = reality_animation.project(rows, types, spec['animationValues'], helpers)
                if spec.get('skeletalOperations'):
                    rows, types = reality_animation.skeletal(rows, types)
                if spec.get('animationAction'):
                    rows, types = reality_animation.actions(rows, types, spec['animationAction'])
                if spec.get('blendTrees'):
                    rows, types = reality_animation.blends(emitter, rows, types)
            if spec.get('ikCollections'):
                import reality_ik
                if name != 'RealityKit':
                    raise ValueError('IK collections require RealityKit')
                reserved.update(reality_ik.RESERVED)
                rows = reality_ik.lower(rows)
            first = len(emitter.swift)
            emitter.module(name, rows, types, protocols, adapters=reserved,
                           modifiers=spec.get('modifiers'), prefer_methods=spec.get('preferMethodNames', []),
                           view_protocols=spec.get('viewProtocols', ()), factory_protocols=spec.get('factoryProtocols', ()))
            if name == 'System':
                import system_module
                system_module.qualify(emitter, first)
            if spec.get('strokeRecognizer'):
                from stroke_recognizer import append
                append(emitter, name, rows)
            if spec.get('rawStringKeys'):
                if name != 'Foundation':
                    raise ValueError('Raw string keys require Foundation')
                import foundation_keys
                foundation_keys.append(emitter, rows)
            extension_members.separate(emitter, name, helpers)
            if spec.get('simdConversions'):
                import spatial_simd
                spatial_simd.append(emitter, target.inspect(name, extensions=True))
            if name == 'ARKit' and spec.get('anchorProtocols'):
                reality_tracked.anchor_protocols(emitter, rows)
            if name == 'Symbols':
                symbol_effects.append_protocols(emitter, rows, types, target)
            if spec.get('symbolEffects'):
                symbol_effects.append_modifiers(emitter, rows)
            if parents and name == 'CoreText':
                # CoreText extends these types but does not re-export
                # Foundation. Qualify just those receiver paths in Swift.
                for i in range(first, len(emitter.swift)):
                    for parent in parents:
                        emitter.swift[i] = emitter.swift[i].replace('CoreText.' + parent + '.',
                                                                    'Foundation.' + parent + '.')
            if parents and name == 'UIKit':
                uikit_values.raw_values(emitter, rows, parents)
                uikit_values.legacy_hashes(emitter, rows)
            if spec.get('sceneHosting'):
                if name != 'UIKit':
                    raise ValueError('Scene hosting requires UIKit')
                import scene_hosting
                scene_hosting.append(emitter, rows)
                import application_entry
                application_entry.append(emitter, rows)
            if spec.get('traitObservations'):
                trait_changes.append(emitter, rows)
            if spec.get('viewPropertyWrappers'):
                view_wrappers.append(emitter, rows)
            if spec.get('adapters'):
                from adapters import append
                append(emitter, name, rows, spec['adapters'], types, spec.get('scenes'))
            if spec.get('imageRenderer'):
                image_renderer.append(emitter, rows)
            if spec.get('modelViews'):
                if name != 'RealityKit' or 'SwiftUI' not in frameworks:
                    raise ValueError('Model3D requires RealityKit and SwiftUI')
                import model_views
                model_views.append(emitter, rows)
            if spec.get('contentBuilders'):
                if name != 'SwiftUI' or not spec.get('scenes'):
                    raise ValueError('Content builders require the SwiftUI callback adapters')
                import content_builders
                if spec.get('selectionFields'):
                    if not spec.get('textInput') or not spec.get('subviewModifiers'):
                        raise ValueError('Selection fields require StringBinding and SearchSelectionBinding')
                    import selection_fields
                    selection_fields.selections(emitter, rows)
                content_builders.append(emitter, rows, spec['contentBuilders'], selection=spec.get('selectionFields'))
            if spec.get('resultBuilders'):
                if name != 'SwiftUI' or 'Tab' not in spec.get('contentBuilders', ()):
                    raise ValueError('SwiftUI result builders require tab storage')
                import result_builders
                result_builders.append(emitter, rows)
                import app_storage
                app_storage.append(emitter, rows)
            if spec.get('numericTextFields'):
                if name != 'SwiftUI' or not spec.get('textInput'):
                    raise ValueError('Numeric fields require SwiftUI text input')
                import numeric_fields
                numeric_fields.append(emitter, rows)
            if spec.get('steppers'):
                if name != 'SwiftUI' or not spec.get('numericTextFields'):
                    raise ValueError('SwiftUI steppers require number bindings')
                import steppers
                steppers.append(emitter, rows)
            if spec.get('documentModifiers'):
                document_modifiers.append(emitter, rows)
            if spec.get('motionModifiers'):
                motion_modifiers.append(emitter, rows)
            if spec.get('subviewModifiers'):
                subview_modifiers.append(emitter, rows)
            if spec.get('manipulationModifiers'):
                manipulation_modifiers.append(emitter, rows)
            if spec.get('sceneTaskModifiers'):
                scene_task_modifiers.append(emitter, rows)
            if spec.get('textRendering'):
                text_rendering.append(emitter, rows)
            if spec.get('environmentKeys'):
                environment_keys.append(emitter, rows)
            if spec.get('reorderableRows'):
                reorder.append(emitter, rows)
            if spec.get('itemProviders'):
                item_providers.append(emitter, rows)
            if spec.get('events'):
                from reality_events import append_events
                events = spec['events']
                if spec.get('componentSets'):
                    from reality_components import event_components
                    components = set(types) & spec['commonComponents']
                    events = dict(events, components=event_components(events['components'], components))
                append_events(emitter, name, rows, events, types)
                if spec.get('componentSets'):
                    from reality_components import append_components
                    append_components(emitter, rows, components)
            if spec.get('lineHeight'):
                from line_height import append_line_height
                append_line_height(emitter, target)
            if spec.get('textInput'):
                from text_input import append_content_types
                append_content_types(emitter, target.inspect('UIKit'))
            if spec.get('meshBuffers'):
                append_buffers(emitter, rows, set(types), spec.get('meshElements', ()))
            if spec.get('ikCollections'):
                reality_ik.append(emitter, rows)
            if spec.get('entityCollections'):
                from reality_collections import append_collections
                append_collections(emitter, rows)
            if spec.get('entityQueries'):
                append_queries(emitter, rows, types)
            if spec.get('animationClocks'):
                reality_clocks.append(emitter, rows)
            if spec.get('sceneServices'):
                reality_services.append(emitter, rows)
            if spec.get('entityMotion'):
                reality_motion.append(emitter, rows)
            if spec.get('componentRepresentation'):
                reality_representation.append(emitter, rows)
            if spec.get('audioSources'):
                reality_audio.append(emitter, rows)
            if spec.get('entityCustomActions'):
                reality_actions.append(emitter, rows)
            if spec.get('layerDrawables'):
                from compositor_layers import append_drawables
                if name != 'CompositorServices' or not frameworks.get('SwiftUI', {}).get('scenes'):
                    raise ValueError('Layer drawables require SwiftUI scenes and CompositorServices')
                if 'DeviceAnchor' not in frameworks.get('ARKit', {}).get('types', ()):
                    raise ValueError('Layer drawables require ARKit.DeviceAnchor')
                append_drawables(emitter, rows, types)
                layer_metal.append(emitter, metal_properties)
            if spec.get('sceneAnchorCollections'):
                reality_anchors.append(emitter, rows)
            if spec.get('coordinateSpaces'):
                from reality_coordinates import append_coordinates
                if ('CoordinateSpaceProtocol' not in frameworks.get('SwiftUI', {}).get('viewProtocols', ())
                        or not spec.get('events') or 'Spatial' not in frameworks):
                    raise ValueError('RealityKit coordinates require SwiftUI spaces, content handles and Spatial')
                append_coordinates(emitter, rows, types)
            if spec.get('viewAttachments'):
                from reality_views import append_views
                append_views(emitter, rows)
        if spatial_modules:
            spatial_input.append(emitter, spatial_modules)
        if 'SwiftUI' in frameworks:
            import environment
            emitter.swift.append(environment.SUPPORT)
            if modules := frameworks['SwiftUI'].get('frameworkModifiers'):
                import framework_modifiers
                if not set(modules).issubset(frameworks):
                    raise ValueError('View modifiers must reference indexed frameworks')
                framework_modifiers.append(emitter, target, modules)
        # App projects ship only the Swift source generator. Paired SDK
        # imports are needed solely when building the platform assembly.
        if frameworks:
            from emit import check_sdk_scalars
            emitter.swift.extend(check_sdk_scalars(emitter.verified_scalars))
            from paired_swift import bridge_target
            target = bridge_target(target, work, emitter.report)
        if frameworks.get('RealityKit', {}).get('deviceOnlyTypes'):
            import physical
            physical.guard(emitter, target, frameworks['RealityKit'])
        if 'System' in frameworks:
            target = system_module.bridge_target(target)
        glue = work / 'Bindings.swift'
        glue.write_text('\n'.join(emitter.swift) + '\n')
        guards = {}
        if frameworks:
            from availability import guard_platform
            guards = guard_platform(target, bridge, glue, emitter)
            if 'SwiftUI' in frameworks:
                with glue.open('a') as stream:
                    stream.write(environment.captures(emitter))
        objects.append(compile_swift(target, bridge, [glue], work))
        # Discover real linker symbols instead of implementing Swift's mangling rules.
        managed = decorate_managed(emitter, guards)
        symbols = exported(objects[-1])
        names = bridge_exports(bridge, symbols, set(re.findall(r'@(vsb\w+)@', managed)))
        managed = re.sub(r'@(vsb\w+)@', lambda m: names[m[1]], managed)
        (work / 'SwiftBindings.g.cs').write_text(managed)
        linked = symbols | emitter.exports
        for row in [*emitter.report, *emitter.specializations]:
            for link in row.get('imports', {}).values():
                if link['entryPoint'].startswith('@'):
                    link['entryPoint'] = names[link['method']]
                if link['entryPoint'] not in linked:
                    raise ValueError(f'Missing Swift entry point for {row["id"]}: {link}')
        report = dict(target=target.triple, sdk=target.sdk_version, symbols=emitter.report)
        if emitter.specializations:
            report['specializations'] = emitter.specializations
        (work / 'swift-bound.json').write_text(json.dumps(report, indent=2) + '\n')
        subprocess.run(['xcrun', 'libtool', '-static', '-o', work / 'libSwiftBindings.a', *objects], check=True)
        for path in (glue, work / 'SwiftBindings.g.cs', work / 'swift-bound.json', work / 'libSwiftBindings.a'):
            path.replace(output / path.name)
        print(target.rid, dict(Counter(row['status'] for row in emitter.report)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rid', required=True, choices=TARGETS)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--minimum', default=MINIMUM)
    parser.add_argument('--module', default='AppSwift')
    parser.add_argument('--source', type=Path, action='append', default=[])
    parser.add_argument('--frameworks', type=Path)
    parser.add_argument('--bridge', default='AppSwiftBridge')
    args = parser.parse_args()
    spec = json.loads(args.frameworks.read_text()) if args.frameworks else {}
    if not (args.source or spec):
        parser.error('Specify Swift sources or a framework selection.')
    generate(Target(args.rid, args.minimum), args.output, args.module, args.source, spec, identifier(args.bridge))
