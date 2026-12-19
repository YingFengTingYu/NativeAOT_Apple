"""Build the .NET 11 Legacy device runtimes with current Xcode and Apple's 9.3 headers."""
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'apple'))
from build import BIN, OBJ, ROOT, prepare_framework, require_dotnet, run

OUT = BIN.parent / 'legacy'
JIT = 'clrjit_universal_arm_arm64'
# Keep build-machine paths out of DWARF, __FILE__ and managed CodeView records.
MAP = f'-ffile-prefix-map={ROOT}=/_/runtime'


def configure(arch, args):
    obj = OBJ / ('legacy-' + arch)
    dest = OUT / arch
    dest.mkdir(parents=True, exist_ok=True)
    run('cmake', '-S', 'src/coreclr', '-B', obj, '-G', 'Ninja', *args,
        '-DCMAKE_BUILD_TYPE=Release', f'-DCMAKE_C_FLAGS={MAP}', f'-DCMAKE_ASM_FLAGS={MAP}', '-DCLR_CMAKE_USE_SYSTEM_ZLIB=ON',
        '-DCMAKE_INSTALL_PREFIX=' + str(dest), env={**os.environ, '__CMakeBinDir': str(dest)})
    return obj


def device(arch, sdk):
    cpu = 'armv7' if arch == 'arm' else arch
    headers = subprocess.check_output(['xcrun', '--sdk', 'iphoneos', '--show-sdk-path'], text=True).strip()
    obj = configure(arch, ['-C', 'eng/native/tryrun_ios_tvos.cmake', '-DCMAKE_SYSTEM_NAME=iOS',
        '-DCMAKE_OSX_SYSROOT=' + str(sdk), '-DCMAKE_OSX_DEPLOYMENT_TARGET=7.0',
        '-DCMAKE_OSX_ARCHITECTURES=' + cpu, '-DCLR_CMAKE_TARGET_ARCH=' + arch,
        f'-DCMAKE_CXX_FLAGS={MAP} -isystem' + headers + '/usr/include/c++/v1',
        '-DCLR_CMAKE_NATIVEAOT_USE_PTHREAD_TLS=ON'])
    runtime = ['Runtime.WorkstationGC', 'eventpipe-disabled', 'standalonegc-disabled', 'aotminipal']
    if arch == 'arm64':
        runtime.append('Runtime.VxsortDisabled')
    run('ninja', '-C', obj, 'bootstrapper', *runtime, 'System.Native-Static',
        'System.IO.Compression.Native-Static')
    for lib in runtime + ["brotlienc", "brotlidec", "brotlicommon", "zstd"] + ['System.Native', 'System.IO.Compression.Native']:
        [archive] = obj.rglob('lib' + lib + '.a')
        shutil.copy2(archive, OUT / arch)
    shutil.copy2(obj / 'nativeaot/Bootstrap/base/CMakeFiles/bootstrapper.dir/__/main.cpp.o',
                 OUT / arch / 'libbootstrapper.o')
    run('xcrun', 'clang', '-target', cpu + '-apple-ios7.0', '-isysroot', sdk, '-O2', MAP,
        '-I', ROOT / 'src/native', '-I', ROOT / 'src/native/libs/Common', '-include', 'stdlib.h', '-include', 'string.h',
        '-c', HERE / 'pal_digest.c', '-o', OUT / arch / 'digest.o')
    (obj / 'System.Private.CoreLib').mkdir(exist_ok=True)
    shutil.copy2(OBJ / 'apple/System.Private.CoreLib/Resources.g.cs', obj / 'System.Private.CoreLib')
    for name in ['CoreLib', 'TypeLoader', 'Reflection.Execution', 'StackTraceMetadata']:
        project = 'System.Private.' + name
        src = ROOT / 'src/coreclr/nativeaot' / project / 'src'
        if name == 'CoreLib':
            targets = HERE.parent / 'apple/CoreLib.targets'
        else:
            targets = HERE / 'Companion.targets'
            strings = src / 'Resources/Strings.resx'
            if strings.exists():
                members = ''.join('        internal static string {0} => GetResourceString("{0}");\n'.format(item.attrib['name'])
                                  for item in ET.parse(strings).findall('data'))
                (obj / project).mkdir(exist_ok=True)
                (obj / project / 'Resources.g.cs').write_text(
                    'namespace System;\ninternal static partial class SR\n{\n'
                    '    private static Resources.ResourceManager s_resourceManager;\n'
                    '    internal static Resources.ResourceManager ResourceManager => s_resourceManager ??= '
                    'new("' + project + '.Strings", typeof(SR).Assembly);\n' + members + '}\n')
        run('dotnet', 'build', src / (project + '.csproj'), '-c', 'Release',
            '--source', 'https://api.nuget.org/v3/index.json',
            '-p:DirectoryBuildPropsPath=' + str(HERE / 'CoreLib.props'),
            '-p:DirectoryBuildTargetsPath=' + str(targets),
            '-p:ImportDirectoryPackagesProps=false', '-p:LegacyArch=' + arch,
            '-p:IntermediatesDir=' + str(obj))


def build(source):
    os.chdir(ROOT)
    require_dotnet()
    OBJ.mkdir(parents=True, exist_ok=True)
    sdk = OBJ / 'iPhoneOS9.3.sdk'
    with (source / 'SDKSettings.plist').open('rb') as f:
        metadata = plistlib.load(f)
    if metadata['CanonicalName'] != 'iphoneos9.3':
        sys.exit('Expected the iPhoneOS9.3.sdk device SDK from Xcode 7.3.1.')
    if not sdk.exists():
        shutil.copytree(source, sdk, symlinks=True)
    (sdk / 'SDKSettings.json').write_text(json.dumps(metadata))
    run('bash', 'eng/native/version/copy_version_files.sh')
    os.environ['PathMap'] = f'{ROOT}=/_/runtime'
    prepare_framework()
    host = configure('osx', ['-DCLR_CROSS_COMPONENTS_BUILD=ON', f'-DCMAKE_CXX_FLAGS={MAP}', '-DCMAKE_OSX_ARCHITECTURES=arm64',
                             '-DCLR_CMAKE_TARGET_ARCH=arm64'])
    run('ninja', '-C', host, JIT)
    shutil.copytree(BIN / 'ilc', OUT / 'ilc', dirs_exist_ok=True)
    shutil.copy2(host / 'jit' / ('lib' + JIT + '.dylib'), OUT / 'ilc')
    shutil.copytree(BIN / 'framework', OUT / 'framework', dirs_exist_ok=True)
    for arch in ['arm', 'arm64']:
        device(arch, sdk)


if __name__ == '__main__':
    build(Path(sys.argv[1]).expanduser().resolve(strict=True))
