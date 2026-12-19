#!/usr/bin/env python3
"""Compile a built .NET application with a locally built Apple NativeAOT SDK."""
import argparse
import os
from pathlib import Path
import re
import subprocess


from config import BIN, MINIMUM, ROOT, TARGETS

LIBRARIES = ['System.Native', 'System.Globalization.Native', 'System.IO.Compression.Native',
             'System.Net.Security.Native', 'System.Security.Cryptography.Native.Apple']
RUNTIME = ['Runtime.WorkstationGC', 'Runtime.VxsortDisabled', 'aotminipal',
           'eventpipe-disabled', 'standalonegc-disabled', 'brotlienc', 'brotlidec', 'brotlicommon', 'zstd']
FRAMEWORKS = ['CoreFoundation', 'CryptoKit', 'Foundation', 'Network', 'Security', 'GSS']
INITIALIZERS = ['CoreLib', 'StackTraceMetadata', 'TypeLoader', 'Reflection.Execution']


def run(*args, **kwargs):
    subprocess.run([str(arg) for arg in args], check=True, **kwargs)


def verify(path, target):
    info = subprocess.check_output(['xcrun', 'vtool', '-show-build', path], text=True)
    if re.findall(r'\bplatform\s+(\w+)', info) != [target.upper()]:
        raise ValueError(f'Incorrect platform for {path}: {info}')


def build(assembly, rid, output, sources, frameworks, libraries, imports, minimum=MINIMUM, exports=(), dsym=None):
    target, arch = rid.split('-')
    sdk, triple = TARGETS[rid]
    triple = triple.replace('xros' + MINIMUM, 'xros' + minimum)
    runtime = BIN / rid
    ilc = BIN / 'ilc/ilc.dll'
    required = [ilc, runtime / 'libbootstrapper.o', runtime / 'System.Private.CoreLib.dll',
                BIN / 'framework/System.Runtime.dll', *(runtime / f'lib{name}.a' for name in RUNTIME + LIBRARIES)]
    if not all(path.is_file() for path in required):
        raise SystemExit(f'Run python3 {ROOT}/ports/apple/build.py {rid} first.')
    output.parent.mkdir(parents=True, exist_ok=True)
    obj = output.with_name(output.name + '.o')
    references = {p.name: p for p in sorted((BIN / 'framework').glob('*.dll'))}
    references.update({p.name: p for p in runtime.glob('*.dll')})
    for p in sorted(assembly.parent.glob('*.dll')):
        if p != assembly and p.name not in references:
            references[p.name] = p

    args = [assembly, '-o:' + str(obj), '--targetos:' + target, '--targetarch:' + arch,
            '--generateunmanagedentrypoints:System.Private.CoreLib,HIDDEN', '-O', '--dehydrate',
            '--scanreflection', '--stacktracedata:frames', '--methodbodyfolding:generic',
            '--runtimeknob:RUNTIME_IDENTIFIER=' + rid,
            '--feature:System.Diagnostics.Debugger.IsSupported=false',
            '--feature:System.Diagnostics.Tracing.EventSource.IsSupported=false',
            '--feature:System.Globalization.Hybrid=true',
            '--feature:System.Runtime.CompilerServices.RuntimeFeature.IsDynamicCodeSupported=false',
            '--feature:System.Text.Json.JsonSerializer.IsReflectionEnabledByDefault=false',
            '--feature:System.Resources.ResourceManager.AllowCustomResourceTypes=false',
            '--feature:System.Runtime.Serialization.EnableUnsafeBinaryFormatterSerialization=false',
            '--feature:System.Runtime.InteropServices.BuiltInComInterop.IsSupported=false',
            '--feature:System.Reflection.Metadata.MetadataUpdater.IsSupported=false',
            '--feature:System.StartupHookProvider.IsSupported=false',
            '--feature:System.ComponentModel.TypeDescriptor.IsComObjectDescriptorSupported=false',
            '--feature:System.Threading.Thread.EnableAutoreleasePool=true',
            '--feature:System.Net.Http.SocketsHttpHandler.Http3Support=false',
            '--feature:System.Net.Quic.IsSupported=false']
    if dsym:
        args.append('-g')
    for name in dict.fromkeys(exports):
        if not re.fullmatch(r'[^,\\/\x00-\x1f]+', name):
            raise ValueError(f'Invalid unmanaged entry point assembly name: {name!r}')
        if name != assembly.stem and name + '.dll' not in references:
            raise ValueError(f'Unknown unmanaged entry point assembly: {name}')
        if name != 'System.Private.CoreLib':
            args.append('--generateunmanagedentrypoints:' + name + ',HIDDEN')
    args += ['-r:' + str(p) for p in references.values()]
    args += ['--initassembly:System.Private.' + name for name in INITIALIZERS]
    args += ['--directpinvoke:' + name for name in LIBRARIES + ['__Internal'] + imports]
    run('dotnet', ilc, *args, env={**os.environ, 'XROS_DEPLOYMENT_TARGET': minimum})
    verify(obj, target)

    sysroot = subprocess.check_output(['xcrun', '--sdk', sdk, '--show-sdk-path'], text=True).strip()
    common = ['-target', triple, '-isysroot', sysroot]
    if dsym:
        common.append('-g')
    objects = [obj, runtime / 'libbootstrapper.o']
    for index, source in enumerate(sources):
        native = obj.with_suffix(f'.{index}.o')
        run('xcrun', 'clang', *common, '-O2', '-fobjc-arc', '-fblocks', '-Werror=unguarded-availability',
            '-c', source, '-o', native)
        objects.append(native)
    flags = [item for name in FRAMEWORKS + frameworks for item in ('-framework', name)]
    run('xcrun', 'clang++', *common, *objects, *libraries,
        *(runtime / f'lib{name}.a' for name in LIBRARIES + RUNTIME),
        '-Wl,-dead_strip', '-Wl,-fatal_warnings', '-L' + sysroot + '/usr/lib/swift',
        '-lswiftCore', '-lswiftFoundation', '-lobjc', '-licucore', '-lz', *flags, '-o', output)
    verify(output, target)
    if dsym:
        # The linker debug map refers to the temporary objects. Resolve it before stripping.
        run('xcrun', 'dsymutil', output, '-o', dsym)
    run('xcrun', 'strip', '-x', output)
    print(f'{rid}: {output}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('assembly', type=Path)
    parser.add_argument('--rid', required=True, choices=TARGETS)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--source', type=Path, action='append', default=[])
    parser.add_argument('--framework', action='append', default=[])
    parser.add_argument('--library', type=Path, action='append', default=[])
    parser.add_argument('--direct-pinvoke', action='append', default=[])
    options = parser.parse_args()
    build(options.assembly.resolve(strict=True), options.rid, options.output.resolve(),
          options.source, options.framework, options.library, options.direct_pinvoke)
