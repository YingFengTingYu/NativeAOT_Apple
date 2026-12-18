"""Project paired framework extensions on SwiftUI.View onto the existing AnyView."""
import hashlib
import re

from paired_swift import matching
from symbols import TARGETS, Target

# Only reuse wrappers whose storage is VSBStorage<T>. An identical short name
# in an unrelated module is not sufficient evidence of the underlying type.
BOXES = {
    'SwiftUI': ('Alignment', 'Axis.Set', 'Edge.Set', 'LocalizedStringKey', 'Namespace.ID',
                'PresentationBackgroundInteraction', 'ScrollInputBehavior', 'ScrollInputKind', 'Visibility'),
    'Foundation': ('LocalizedStringResource', 'URL'),
    'AppIntents': ('EntityIdentifier',),
    'Charts': ('AnnotationPosition', 'Chart3DPose', 'Chart3DRenderingStyle', 'ScaleType'),
    'DataDetection': ('DataDetector.MatchType', 'DataDetector.Options'),
    'GameController': ('GCUIEventTypes',),
    'GroupActivities': ('GroupActivityAssociationKind',),
    'ImagePlayground': ('ImagePlaygroundOptions',),
    'PhotosUI': ('PHPickerCapabilities', 'PHPickerMetadataOptions', 'PHPickerSearchText'),
    'RealityKit': ('Entity', 'RealityViewLayoutOption'),
    'SwiftData': ('ModelContainer', 'ModelContext'),
    'TabletopKit': ('TabletopGame',),
}


def box(module, name):
    for owner in (module, 'SwiftUI', 'Foundation', 'RealityKit' if module == 'TabletopKit' else module):
        if name in BOXES.get(owner, ()):
            return owner + '.' + name
    return None


def candidate(row):
    return (row['kind'] == 'method' and row['id'].startswith('s:7SwiftUI4ViewP')
            and row['name'].startswith('View.') and row['result'] == 'some View'
            and not row['generic'] and not row.get('async') and not row.get('throws')
            and row['status'] in ('available', 'introduced-later')
            and row['declaration'].strip().endswith(' -> some View'))


def project(module, row):
    if not candidate(row):
        return
    method, labels = row['name'][5:-1].split('(')
    labels = labels.split(':')[:-1]
    if len(labels) != len(row['parameters']) or not re.fullmatch(r'[a-zA-Z]\w*', method):
        raise ValueError('Review View modifier signature ' + row['name'])
    public = method[0].upper() + method[1:]
    swift = ['_ me: UnsafeMutableRawPointer']
    native = ['SwiftHandle me']
    passed = ['Handle']
    formal, arguments, prepare = [], [], []
    for i, (label, typ) in enumerate(zip(labels, row['parameters'])):
        arg = 'arg' + str(i)

        def operand(sw, cs, value, suffix=''):
            name = arg + suffix
            swift.append('_ ' + name + ': ' + sw)
            native.append(cs + ' ' + name)
            passed.append(value)
            return name

        if typ == 'Bool':
            managed = 'bool'
            value = operand('UInt8', 'byte', f'{arg} ? (byte)1 : (byte)0') + ' != 0'
        elif typ in ('CGFloat', 'CGFloat?'):
            managed = 'double'
            value = 'CGFloat(' + operand('Double', 'double', arg if typ == 'CGFloat' else arg + '.GetValueOrDefault()') + ')'
            if typ.endswith('?'):
                managed += '?'
                present = operand('UInt8', 'byte', f'{arg}.HasValue ? (byte)1 : (byte)0', 'Present')
                value = f'{present} == 0 ? nil : {value}'
        elif typ == 'CGSize':
            managed = '(double Width, double Height)'
            width = operand('Double', 'double', arg + '.Width', 'Width')
            height = operand('Double', 'double', arg + '.Height', 'Height')
            value = f'CGSize(width: {width}, height: {height})'
        elif typ == 'String?':
            managed = 'string?'
            prepare.append(f'var bytes{i} = {arg} is null ? null : Encoding.UTF8.GetBytes({arg});')
            data = operand('UnsafeRawPointer?', 'byte[]?', f'bytes{i}')
            size = operand('Int', 'nint', f'bytes{i}?.Length ?? -1', 'Count')
            value = f'{size} < 0 ? nil : vsbString({data}, {size})'
            public += 'String'
        elif qualified := box(module, typ.removesuffix('?')):
            owner, _, name = qualified.partition('.')
            managed = 'global::SwiftBindings.' + owner + '.' + name.replace('.', '')
            if typ.endswith('?'):
                managed += '?'
                operand('UnsafeMutableRawPointer?', 'SwiftHandle', arg + '?.Handle ?? SwiftHandle.Nil')
                value = f'{arg}.map {{ vsbBorrow($0, {qualified}.self).value }}'
            else:
                operand('UnsafeMutableRawPointer', 'SwiftHandle', arg + '.Handle')
                value = f'vsbBorrow({arg}, {qualified}.self).value'
        else:
            return
        arguments.append(('' if label == '_' else label + ': ') + value)
        formal.append(managed + ' ' + arg)
    token = 'vsbview' + hashlib.sha256(row['id'].encode()).hexdigest()[:16]
    signature = public + '(' + ', '.join(formal) + ')'
    body = f"""@MainActor public func {token}({', '.join(swift)}) -> UnsafeMutableRawPointer {{
    let view = vsbBorrow(me, SwiftUI.AnyView.self).value
    return vsbRetain(SwiftUI.AnyView(view.{method}({', '.join(arguments)})))
}}"""
    code = f"""    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {token}({', '.join(native)});
    /*available:{token}*/public AnyView {signature} {{
        /*guard:{token}*/ global::UIKit.MainThread.VerifyAccess();
        {' '.join(prepare)}
        return new AnyView({token}({', '.join(passed)}));
    }}"""
    entry = dict(module=module, id=row['id'], name=row['name'], status='swift-wrapper', frameworkModifier=True,
                 managed='SwiftBindings.SwiftUI.AnyView.' + public,
                 imports={'call': dict(method=token, entryPoint='@' + token + '@')})
    return signature, entry, body, code


def append(emitter, target, modules):
    other_rid, = (r for r in TARGETS if r != target.rid)
    peer = Target(other_rid, target.minimum)
    if target.sdk_version != peer.sdk_version:
        raise ValueError('View modifiers require matching SDK versions')
    signatures = set()
    emitter.managed.append('namespace SwiftBindings.SwiftUI { public sealed partial class AnyView {')
    for module in modules:
        rows = [r for r in target.inspect(module, extensions=True) if candidate(r)]
        common = matching(rows, peer.inspect(module, extensions=True))
        for row in sorted(rows, key=lambda r: r['id']):
            if row['id'] not in common:
                emitter.report.append(dict(module=module, name=row['name'], id=row['id'],
                                           status='different-target-declaration'))
                continue
            item = project(module, row)
            if not item:
                continue
            signature, entry, body, code = item
            if signature in signatures:
                raise ValueError('Duplicate View modifier signature ' + signature)
            signatures.add(signature)
            emitter.report.append(entry)
            token = entry['imports']['call']['method']
            minimum = row['introduced'] if row['status'] == 'introduced-later' else None
            emitter.wrappers[len(emitter.swift)] = token, entry, minimum
            emitter.swift.append(body)
            emitter.discovered[module, row['id']] = (len(emitter.managed),)
            emitter.managed.append(code)
    emitter.managed.append('} }')
