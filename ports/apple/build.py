#!/usr/bin/env python3
"""Build the NativeAOT compiler, CoreLib and Apple target libraries."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import subprocess
import xml.etree.ElementTree as ET

from config import BIN, FRAMEWORK, HERE, MINIMUM, ROOT, TARGETS, VERSION, require_dotnet, toolchain, up_to_date
from publish import LIBRARIES, RUNTIME, run, verify

OBJ = ROOT / 'artifacts/obj'
SOURCE = 'https://api.nuget.org/v3/index.json'


def managed_build(project, settings, *args):
    run('dotnet', 'build', project, '-c', 'Release', '--source', SOURCE,
        '-p:DirectoryBuildPropsPath=' + str(HERE / (settings + '.props')),
        '-p:DirectoryBuildTargetsPath=' + str(HERE / (settings + '.targets')),
        '-p:PathMap=' + str(ROOT) + '=/_/NativeAOT_Apple',
        '-p:ImportDirectoryPackagesProps=false', *args)


def prepare_framework():
    run('dotnet', 'restore', HERE / 'Dependencies.csproj', '--source', SOURCE)
    assets = json.loads((OBJ / 'apple/Dependencies/project.assets.json').read_text())
    packages = Path(assets['project']['restore']['packagesPath'])
    jit = packages / 'runtime.osx-arm64.microsoft.dotnet.ilcompiler' / VERSION / 'tools'
    managed_build('src/coreclr/tools/aot/ILCompiler/ILCompiler.csproj', 'Compiler',
                  '-p:CoreCLRArtifactsPath=' + str(jit), '-p:IsTrimmable=false')
    pack = packages / 'microsoft.netcore.app.runtime.nativeaot.ios-arm64' / VERSION
    framework = BIN / 'framework'
    framework.mkdir(parents=True, exist_ok=True)
    expected = set()
    for folder in ['lib/' + FRAMEWORK, 'native']:
        for dll in (pack / 'runtimes/ios-arm64' / folder).glob('*.dll'):
            if dll.name != 'System.Private.CoreLib.dll':
                shutil.copy2(dll, framework)
                expected.add(dll.name)
    if 'System.Runtime.dll' not in expected:
        sys.exit(f'Missing managed framework for {FRAMEWORK} in {pack}')
    for dll in framework.glob('*.dll'):
        if dll.name not in expected:
            dll.unlink()
    # The full product build normally generates the resource accessors and product version via Arcade.
    generated = OBJ / 'apple/System.Private.CoreLib/Resources.g.cs'
    generated.parent.mkdir(parents=True, exist_ok=True)
    resources = ET.parse(ROOT / 'src/libraries/System.Private.CoreLib/src/Resources/Strings.resx')
    source = '''namespace System
{
    public static partial class Environment { public static Version Version => new Version("RUNTIME_VERSION"); }
    internal static partial class SR
    {
        private static Resources.ResourceManager s_resourceManager;
        internal static Resources.ResourceManager ResourceManager => s_resourceManager ??= new("System.Private.CoreLib.Strings", typeof(SR).Assembly);
'''
    for item in resources.findall('data'):
        key = item.attrib['name']
        source += f'        internal static string {key} => GetResourceString("{key}");\n'
    source += '''    }
}
namespace System.Runtime.InteropServices
{
    public static partial class RuntimeInformation { public static string FrameworkDescription => ".NET RUNTIME_VERSION"; }
}
'''
    source = source.replace("RUNTIME_VERSION", VERSION)
    if not generated.exists() or generated.read_text() != source:
        generated.write_text(source)


def build(rid):
    sdk, _ = TARGETS[rid]
    dest = BIN / rid
    obj = OBJ / sdk
    dest.mkdir(parents=True, exist_ok=True)
    sysroot = subprocess.check_output(['xcrun', '--sdk', sdk, '--show-sdk-path'], text=True).strip()
    stamp = dest / 'toolchain.json'
    fresh = ['--fresh'] if stamp.exists() and not up_to_date(rid) else []
    stamp.unlink(missing_ok=True)
    run('cmake', *fresh, '-S', 'src/coreclr', '-B', obj, '-G', 'Ninja', '-C', 'eng/native/tryrun_ios_tvos.cmake',
        '-DCMAKE_PROJECT_INCLUDE=' + str(HERE / 'SourcePaths.cmake'),
        '-DCMAKE_SYSTEM_NAME=visionOS', '-DCMAKE_OSX_SYSROOT=' + sysroot,
        '-DCMAKE_OSX_DEPLOYMENT_TARGET=' + MINIMUM, '-DCMAKE_OSX_ARCHITECTURES=arm64',
        '-DCMAKE_BUILD_TYPE=Release', '-DCLR_CMAKE_USE_SYSTEM_ZLIB=ON', '-DCLR_CMAKE_TARGET_ARCH=arm64',
        '-DCMAKE_INSTALL_PREFIX=' + str(dest), env={**os.environ, '__CMakeBinDir': str(dest)})
    run('cmake', '--build', obj, '--target', 'bootstrapper',
        *('libzstd_static' if lib == 'zstd' else lib for lib in RUNTIME),
        *(lib + '-Static' for lib in LIBRARIES))
    for lib in RUNTIME + LIBRARIES:
        [archive] = obj.rglob(f'lib{lib}.a')
        shutil.copy2(archive, dest)
    bootstrapper = obj / 'nativeaot/Bootstrap/base/CMakeFiles/bootstrapper.dir/__/main.cpp.o'
    verify(bootstrapper, rid.split('-')[0])
    shutil.copy2(bootstrapper, dest / 'libbootstrapper.o')
    managed_build('src/coreclr/nativeaot/System.Private.CoreLib/src/System.Private.CoreLib.csproj',
                  'CoreLib', '-p:IntermediatesDir=' + str(obj))
    shutil.copy2(BIN / 'CoreLib/System.Private.CoreLib.dll', dest)
    stamp.write_text(json.dumps(toolchain(rid), indent=2) + '\n')
    print(f'NativeAOT SDK: {dest}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rid', choices=[*TARGETS, 'all'], default='all', nargs='?')
    args = parser.parse_args()
    os.chdir(ROOT)
    require_dotnet()
    OBJ.mkdir(parents=True, exist_ok=True)
    run('bash', 'eng/native/version/copy_version_files.sh')
    prepare_framework()
    for rid in TARGETS if args.rid == 'all' else [args.rid]:
        build(rid)
