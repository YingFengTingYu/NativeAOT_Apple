"""Register exact SwiftUI overloads for templates with custom native values and builders."""
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent


def append_modifiers(emitter, rows, stem, methods, managed_method=None, *, support_versions=None):
    template = HERE / 'adapters' / stem
    base, *pieces = re.split(r'^// wrapper:(vsb\w+)\n', template.with_suffix('.swift').read_text(), flags=re.M)
    wrappers = dict(zip(pieces[::2], pieces[1::2]))
    if len(wrappers) != len(pieces[::2]):
        raise ValueError(f'Duplicate wrapper in {stem}')
    base_index = len(emitter.swift)
    emitter.swift.append(base)
    managed = template.with_suffix('.cs.in').read_text()
    managed_index = len(emitter.managed)
    emitter.managed.append(managed)
    for name, (signature, token, method, *extra) in methods.items():
        matches = [r for r in rows if r['kind'] == 'method' and r['name'] == name and
                   r['status'] in ('available', 'introduced-later') and r['declaration'].strip() == signature]
        if len(matches) != 1:
            raise ValueError('Expected one SwiftUI modifier with signature ' + signature)
        row, = matches
        owner = 'SceneConfiguration' if name.startswith('Scene.') else 'AnyView'
        body = wrappers.pop(token, "")
        if body.count('public func ' + token + '(') != 1:
            raise ValueError('Invalid SwiftUI modifier wrapper ' + token)
        minimum = row['introduced'] if row['status'] == 'introduced-later' else None
        # A shared binding can predate the modifier that originally used it.
        # Keep the call guarded separately at the modifier's own version.
        separate = token in (support_versions or {})
        floor = support_versions[token] if separate else minimum
        base = base.replace('@available(visionOS @' + token + '@, *)',
                            f'@available(visionOS {floor}, *)' if floor else '')
        entry = dict(module='SwiftUI', id=row['id'], name=name, status='swift-wrapper',
                     managed=f'SwiftBindings.SwiftUI.{owner}.{method}',
                     imports={'call': dict(method=token, entryPoint='@' + token + '@')})
        emitter.report.append(entry)
        emitter.wrappers[len(emitter.swift)] = token, entry, minimum
        emitter.swift.append(body)
        source = managed
        if managed_method:
            source = managed_method(owner, method, token, *extra)
            emitter.managed.append(source)
        for marker in ('@' + token + '@', '/*guard:' + token + '*/',
                       '/*available:' + token + '*/public ' + owner + ' ' + method + '('):
            if source.count(marker) != 1:
                raise ValueError(f'Expected one {marker} in {stem}')
        if separate:
            attribute = (f'[global::System.Runtime.Versioning.SupportedOSPlatform("visionos{floor.removesuffix(".0")}") ]'
                         if floor else '')
            guard = f'global::VisionOS.Platform.Require({floor.replace(".", ", ")});' if floor else ''
            managed = managed.replace(f'/*also-available:{token}*/', attribute)
            managed = managed.replace(f'/*also-guard:{token}*/', guard)
        else:
            for marker in ('guard', 'available'):
                managed = managed.replace(f'/*also-{marker}:{token}*/', f'/*{marker}:{token}*/')
    if '@available(visionOS @' in base or '/*also-' in managed:
        raise ValueError(f'Unresolved availability marker in {stem}')
    emitter.swift[base_index] = base
    emitter.managed[managed_index] = managed
    if wrappers:
        raise ValueError(f'Unmapped {stem} modifiers ' + ', '.join(wrappers))
