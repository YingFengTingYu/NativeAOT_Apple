"""Exercise the installed CLI from a clean external project, including unsigned packages."""
from pathlib import Path
import filecmp
import plistlib
import shutil
import subprocess
import sys
import tempfile
import zipfile

PORT = Path(__file__).resolve().parents[1]


def run(*args, failure=None, cwd=None):
    result = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if failure is not None:
        if not result.returncode or failure not in result.stdout:
            raise RuntimeError(f'Expected {failure!r} from {args}\n{result.stdout}')
    elif result.returncode:
        raise RuntimeError(f'Command failed: {args}\n{result.stdout}')
    return result.stdout


def check_package(package, cpus, signed=False, linked=None):
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(package) as archive:
            entries = archive.namelist()
            assert archive.testzip() is None
            manifest, = [s for s in entries if s.endswith('.app/Info.plist') and s.count('/') == 2]
            info = plistlib.loads(archive.read(manifest))
            assert info['MinimumOSVersion'] == '7.0' and info['DTSDKName'] == 'iphoneos9.3'
            name = info['CFBundleExecutable']
            bundle = f'Payload/{name}.app'
            assert all(s.startswith(bundle + '/') and '..' not in Path(s).parts for s in entries)
            assert archive.getinfo(f'{bundle}/{name}').external_attr >> 16 & 0o111
            assert any('/_CodeSignature/' in s for s in entries) == signed
            assert not any(s.endswith(('.dll', '.pdb', '.mobileprovision', '.deps.json', '.runtimeconfig.json', '.runtimeconfig.dev.json')) for s in entries)
        run('ditto', '-x', '-k', package, tmp)
        app = Path(tmp) / bundle
        binary = app / name
        assert set(run('xcrun', 'lipo', '-archs', binary).split()) == set(cpus)
        if signed:
            run('codesign', '--verify', '--strict', app)
        else:
            status = subprocess.run(['codesign', '-d', app], stderr=subprocess.PIPE, text=True)
            assert status.returncode and 'not signed' in status.stderr
        for cpu in cpus:
            thin = Path(tmp) / cpu
            if len(cpus) == 1:
                shutil.copy2(binary, thin)
            else:
                run('xcrun', 'lipo', binary, '-thin', cpu, '-output', thin)
            if linked:
                assert filecmp.cmp(thin, linked[cpu], shallow=False), f'{cpu}: IPA and audited binary differ'
            assert ('LC_CODE_SIGNATURE' in run('xcrun', 'otool', '-l', thin)) == signed
            run(sys.executable, PORT / 'audit.py', '--arch', 'arm' if cpu == 'armv7' else cpu, '--binary', thin)
    print('PASS', package.name, *cpus, 'signed' if signed else 'unsigned', flush=True)


def matrix():
    with tempfile.TemporaryDirectory(prefix='Legacy SDK ') as tmp:
        folder = Path(tmp)
        run('dotnet', 'new', 'ioslegacy', '-n', 'HelloLegacy', cwd=folder)
        project = folder / 'HelloLegacy'
        csproj = project / 'HelloLegacy.csproj'
        original = csproj.read_text()
        (project / 'message.txt').write_text('bundle test')
        csproj.write_text(original.replace('</Project>', '''<ItemGroup>
          <BundleResource Include="message.txt" LogicalName="data/message.txt" />
        </ItemGroup></Project>'''))

        def build(dest, *args, command='publish', failure=None):
            path = folder / dest
            run('dotnet', command, '-o', path, *args, cwd=project, failure=failure)
            if not failure:
                assert (path / 'HelloLegacy.app/data/message.txt').read_text() == 'bundle test'
            return path

        app = build('build', '-p:EnableCodeSigning=false', command='build')
        assert not list(app.glob('*.ipa'))
        assert not list((app / 'HelloLegacy.app').glob('*.json'))
        assert not list(app.glob('**/*.xcarchive'))
        default = build('default')
        check_package(default / 'HelloLegacy.ipa', ['arm64'])
        device = build('unsigned-default', '-r', 'ioslegacy-arm64', '-p:EnableCodeSigning=false')
        check_package(device / 'HelloLegacy.ipa', ['arm64'])
        unsigned = build('unsigned', '-r', 'ioslegacy-arm', '-p:EnableCodeSigning=false', '-p:BuildIpa=true',
                         '-p:IpaPackageName=Renamed', command='build')
        check_package(unsigned / 'Renamed.ipa', ['armv7'])
        universal = build('universal', '-r', 'ioslegacy-universal', '-p:ArchiveOnBuild=true')
        check_package(universal / 'HelloLegacy.ipa', ['armv7', 'arm64'])
        archive, = universal.glob('archives/*.xcarchive')
        assert (archive / 'Products/Applications/HelloLegacy.app/HelloLegacy').is_file()
        assert plistlib.loads((archive / 'Info.plist').read_bytes())['ArchiveVersion'] == 2
        app = build('only', '-p:EnableCodeSigning=false', '-p:BuildIpa=false', '-p:ArchiveOnBuild=true')
        assert not list(app.glob('*.ipa')) and list(app.glob('archives/*.xcarchive'))
        signed = build('signed', '-p:EnableCodeSigning=true', '-p:CodesignKey=-',
                       '-p:IpaPackagePath=' + str(folder / 'adhoc.ipa'))
        assert not list(signed.glob('*.ipa'))
        check_package(folder / 'adhoc.ipa', ['arm64'], signed=True)
        for command in ('publish', 'build'):
            build('sim', '-r', 'ioslegacysimulator-arm64', command=command, failure='Simulator builds')
        build('simlist', '-p:RuntimeIdentifiers=ioslegacy-arm64%3Bioslegacysimulator-x64', failure='Simulator builds')
        build('bad', '-r', 'ioslegacy-x64', failure='Unsupported iOS Legacy RID')
        build('key', '-p:EnableCodeSigning=true', failure='CodesignKey')
        build('os', '-p:SupportedOSPlatformVersion=8.0', failure='deployment target 7.0')
        assert not (folder / 'sim').exists()
        csproj.write_text('\n'.join(line for line in csproj.read_text().splitlines() if '<RuntimeIdentifier ' not in line))
        build('raw', command='build', failure='Simulator builds')
        check_package(build('raw-default') / 'HelloLegacy.ipa', ['arm64'])
        check_package(build('pair', '-p:RuntimeIdentifiers=ioslegacy-arm%3Bioslegacy-arm64') / 'HelloLegacy.ipa',
                      ['armv7', 'arm64'])
        print('PASS build, publish, device defaults, unsupported simulator, signing and archive conditions')


if __name__ == '__main__':
    matrix()
