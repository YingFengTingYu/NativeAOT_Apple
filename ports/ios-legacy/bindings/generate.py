"""Create the iOS device projection using macios bgen and both legacy Clang ABIs."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PLATFORM = HERE.parent / 'Platform'
SDK = HERE.parents[2] / 'artifacts/obj/iPhoneOS9.3.sdk'


def surface():
    for line in (HERE / 'selectors.txt').read_text().splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        cls, *members = line.split()
        for name in members:
            yield cls, name


def clang(cpu):
    cmd = ['xcrun', 'clang', '-target', cpu + '-apple-ios7.0', '-isysroot', SDK, '-fblocks',
           '-fsyntax-only', '-Xclang', '-ast-dump', HERE / 'Headers.m']
    result = {}
    owner = current = None
    for line in subprocess.check_output(cmd, text=True).splitlines():
        if line[0:2] in ('|-', '`-'):
            owner = line.split()[-1] if 'ObjC' in line[:15] else None
        if not owner:
            continue
        if 'ObjCInterface ' in line[:19] and 'super' not in line[:16]:
            owner = line.split("'")[1]
        if 'ObjCMethodDecl ' in line[:22]:
            match = re.search(r" ([+-]) (\w[\w:]*) '([^']+)'", line)
            current = None
            if match:
                # Foundation exposes class and instance methods with these selectors.
                kind = {('NSObject', 'description'): '-', ('NSThread', 'isMainThread'): '+'}.get((owner,match[2]))
                if kind and kind != match[1]:
                    continue
                current = [match[1], match[3]]
                result[owner,match[2]] = current
        elif current and 'ParmVarDecl ' in line[:22]:
            current.append(line.split("'")[1])
    return result


def project(t):
    if '*' in t or '^' in t or t.startswith(('id','instancetype','Class','SEL','ObjectType','KeyType','NS_AVAILABLE','SecTrustRef','PermissionBlock')):
        return 'IntPtr'
    if t in ('CMAttitudeReferenceFrame','NSUInteger','UIDocumentPickerMode','AVAudioSessionCategoryOptions',
             'EAGLRenderingAPI','UIUserNotificationType','UIViewAutoresizing'):
        return 'UIntPtr'
    if t in ('NSInteger','UIUserInterfaceIdiom','UIApplicationState','UIInterfaceOrientation','AVSpeechBoundary',
             'AVSpeechSynthesisVoiceQuality','UITextAutocorrectionType','UIReturnKeyType','UIModalPresentationStyle'):
        return 'IntPtr'
    if t.startswith('GLKViewDrawable') or t == 'SSLProtocol':
        return 'int'
    return {'BOOL':'byte','UIAccessibilityTraits':'ulong','unsigned long long':'ulong','long long':'long',
            'NSTimeInterval':'double','CFTimeInterval':'double','double':'double','float':'float','void':'void',
            'CGFloat':'NFloat','CGPoint':'CGPoint','CGRect':'CGRect','NSRange':'NSRange','CMAcceleration':'Acceleration'}[t]


def definitions(cpu):
    ast = clang(cpu)
    result = {}
    for cls, sel in surface():
        static, *types = ast[cls,sel]
        assert sel.count(':') == len(types)-1, (cls,sel,types)
        result[cls,sel] = static == '+', tuple(map(project,types))
    return result


def name(sel):
    return sel[0].upper() + sel[1:].split(':')[0]


def bgen(macios, tmp, definitions):
    sys.path.insert(0, str(macios / 'visionos'))
    from build import BGEN, ENV, PROFILE, compile_cs, find_host_tools, OBJ, REF
    base = OBJ / 'core-visionos.dll'
    attributes = find_host_tools() / 'Xamarin.Apple.BindingAttributes.dll'
    api, out = tmp / 'LegacyApi.dll', tmp / 'generated'
    out.mkdir()
    src = tmp / 'Definitions.cs'
    # TypeCache requires NSNumber and NSValue in the api assembly in core mode.
    lines = ['using System; using Foundation; using ObjCRuntime; using System.Runtime.InteropServices; using CoreGraphics;',
             'namespace Foundation { [BaseType(typeof(NSObject))] interface NSNumber {} [BaseType(typeof(NSObject))] interface NSValue {} }',
             'namespace Legacy { public struct Acceleration { public double X,Y,Z; }']
    for cls in sorted(set(c for c, _ in definitions)):
        lines.append('[BaseType(typeof(Foundation.NSObject))] interface ' + cls + ' {')
        for (owner, sel), (static, (ret,*args)) in definitions.items():
            if owner != cls:
                continue
            params = ', '.join(f'{a} x{i}' for i,a in enumerate(args))
            lines.append((' [Static]' if static else '') + f' [Export("{sel}")] {ret} {name(sel)}({params});')
        lines.append('}')
    src.write_text('\n'.join(lines) + '\n}')
    compile_cs(api,[src],[base,attributes])
    subprocess.run(['dotnet', BGEN, '-core','-nostdlib','-inline-selectors','--ns=ObjCRuntime',
        '--target-framework='+PROFILE,'--baselib='+str(base),'--attributelib='+str(attributes),
        '--compiled-api-definition-assembly='+str(api),'--sourceonly='+str(tmp/'sources.txt'),
        '--tmpdir='+str(out),'--lib='+str(REF),'--lib='+str(OBJ),'--lib='+str(attributes.parent),
        *('-r:'+str(file) for file in sorted(REF.glob('*.dll')))], check=True,
        env={**ENV, 'XROS_BINDING_NAMESPACES':'Foundation;CoreGraphics;UIKit'})
    return out / 'Legacy'

NATIVE = dict(IntPtr='intptr_t', UIntPtr='uintptr_t', byte='uint8_t', int='int32_t', long='int64_t',
              ulong='uint64_t', NFloat='CGFloat', CGRect='CGRect', CGPoint='CGPoint', NSRange='NSRange',
              Acceleration='LegacyAcceleration', double='double', float='float', void='void')


def macios_exports(root):
    # Keep the upstream selector (including custom Bind getters) when present.
    # Clang, not the modern profile, determines the target ABI and availability.
    exports = {}
    for file in sorted((root/'src').glob('*.cs')):
        if file.stem.lower() not in ('foundation','uikit','opengles','glkit','coremotion','gamecontroller',
                                     'avfoundation','avfaudio','avfoundation-audio','coreanimation','quartzcore'):
            continue
        text = file.read_text()
        for match in re.finditer(r'\binterface (\w+)\b[^{]*\{(.*?)\n\t\}', text, re.S):
            owner, body = match.groups()
            table = exports.setdefault(owner.lower(), {})
            for attr in re.finditer(r'\[(?:Export|Bind)\s*\(\s*"([\w:]+)"', body):
                selector = attr[1]
                table[selector] = selector
                if ':' not in selector and re.search(r'\{[^{}]*\bset;',body[attr.end():].split('}',1)[0]):
                    setter = 'set'+name(selector)+':'
                    table[setter] = setter
    return exports


def generate(macios):
    defs = definitions('armv7')
    if defs != definitions('arm64'):
        raise ValueError('Unexpected device ABI difference')
    exports = macios_exports(macios)
    selected = {}
    upstream = 0
    for (owner, selector), signature in defs.items():
        export = exports.get(owner.lower(), {}).get(selector)
        upstream += export is not None
        selected[owner, export or selector] = signature
    print(f'{upstream}/{len(defs)} macios selector matches, remaining selectors from device headers')
    csharp = ['// Generated by bindings/generate.py using macios bgen. Object handles are borrowed unless owned by convention.',
              'using System;', 'using System.Runtime.InteropServices;', 'using UIKit;', 'namespace Legacy;', '']
    messaging = {}
    with tempfile.TemporaryDirectory() as folder:
        src = bgen(macios, Path(folder), selected)
        for cls in sorted({c for c,_ in selected}):
            generated = (src / (cls+'.g.cs')).read_text()
            calls = {}
            for signature, receiver, sel, args in re.findall(
                    r'Messaging\.(\w+_objc_msgSend\w*) \((class_ptr|this\.Handle), Selector.GetHandle \("([^"]+)"\)((?:, x\d+)*)\);',generated):
                if 'Super' not in signature and '_stret' not in signature:
                    calls[sel] = signature, receiver, args
            csharp.append(f'public static class {cls}\n{{')
            for (owner, selector), (static, types) in selected.items():
                if owner != cls:
                    continue
                signature, receiver, parameters = calls[selector]
                assert (receiver == 'class_ptr') == static and parameters.count(',') == selector.count(':'), selector
                assert messaging.setdefault(signature,types) == types
                ret,*args = types
                arguments = [] if static else ['nint self']
                arguments += [f'{a} x{i}' for i,a in enumerate(args)]
                target = f'ObjC.Class("{cls}")' if static else 'self'
                csharp.append(f'    public static {ret} {name(selector)}({", ".join(arguments)}) =>')
                csharp.append(f'        Messaging.{signature}({target}, ObjC.Selector("{selector}"){parameters});')
            csharp.append('}\n')
    csharp.append('internal static class Messaging\n{')
    native = ['// Generated typed Objective-C dispatch. Never unwind an NSException through a managed frame.',
              '#import <Foundation/Foundation.h>', '#import <CoreGraphics/CoreGraphics.h>',
              '#import <objc/message.h>', '#include <string.h>', 'typedef struct { double x,y,z; } LegacyAcceleration;']
    for fn,(ret,*args) in sorted(messaging.items()):
        cs = ', '.join(['nint self','nint cmd']+[f'{a} x{i}' for i,a in enumerate(args)])
        actual = ', '.join(['self','cmd']+[f'x{i}' for i in range(len(args))])
        csout = '' if ret=='void' else f', out {ret} result'
        csharp += [f'    [DllImport("__Internal", EntryPoint="ILegacy_{fn}")]',
                   f'    static extern nint Call_{fn}({cs}{csout});',
                   f'    internal static {ret} {fn}({cs})', '    {',
                   f'        ObjC.ThrowIfError(Call_{fn}({actual}{csout}));']
        if ret!='void':
            csharp.append('        return result;')
        csharp.append('    }')
        types = ['id','SEL']+[NATIVE[a] for a in args]
        formals = ', '.join([f'{a} {x}' for a,x in zip(types,actual.split(', '))])
        result = NATIVE[ret]
        native.append(f'char *ILegacy_{fn}({formals}' + ('' if ret=='void' else f', {result} *result') + ') {')
        native.append('    @try {')
        if ret!='void':
            native.append('        if (!self) { *result = (' + result + '){0}; return NULL; }')
        if ret in ('CGRect','CGPoint','NSRange','Acceleration'):
            native += ['#if defined(__arm__)',
                       f'        ((void (*)({result} *, {", ".join(types)}))objc_msgSend_stret)(result, {actual});',
                       '#else']
        assign = '' if ret=='void' else '*result = '
        native.append(f'        {assign}(({result} (*)({", ".join(types)}))objc_msgSend)({actual});')
        if ret in ('CGRect','CGPoint','NSRange','Acceleration'):
            native.append('#endif')
        native += ['        return NULL;', '    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }','}']
    csharp.append('}')
    (PLATFORM/'Bindings.g.cs').write_text('\n'.join(csharp)+'\n')
    (PLATFORM/'Messaging.g.m').write_text('\n'.join(native)+'\n')
    print(f'bgen projected {len(selected)} methods into {len(messaging)} dispatch signatures')


if __name__ == '__main__':
    generate(Path(sys.argv[1]).resolve())
