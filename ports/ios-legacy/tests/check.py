"""Exercise the installed CLI from a clean external project, including unsigned packages."""
from pathlib import Path
import filecmp
import json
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

        def symbols(app, dsym):
            def uuids(path):
                return {line.split()[1] for line in run('xcrun', 'dwarfdump', '--uuid', path).splitlines()}
            expected = uuids(app / 'HelloLegacy')
            assert expected and uuids(dsym / 'Contents/Resources/DWARF/HelloLegacy') == expected

        universal = ['armv7', 'arm64']

        def build(dest, *args, command='publish', failure=None, rid='universal'):
            output = project / 'bin/Release/net11.0-ioslegacy' / ('ioslegacy-' + rid)
            path = folder / dest if dest else output / 'publish'
            options = ['-o', path] if dest else []
            # Keep diagnostics such as ad hoc signing warnings out of the JSON.
            report = folder / f'{dest}.json'
            query = []
            if command == 'publish' and dest and not failure:
                query = ['-getTargetResult:Publish', '-getResultOutputFile:' + str(report)]
            run('dotnet', command, *options, *args, *query, cwd=project, failure=failure)
            if not failure:
                if command == 'publish':
                    assert not list(path.glob('*.app')) and not list(path.rglob('*.xcarchive'))
                else:
                    output = path
                app = output / 'HelloLegacy.app'
                if query:
                    published = json.loads(report.read_text(encoding='utf-8-sig'))['TargetResults']['Publish']
                    assert published['Result'] == 'Success'
                    items = published['Items']
                    paths = {item['PackageFormat']: Path(item['Identity']) for item in items}
                    expected = {'app'}
                    if '-p:BuildIpa=false' not in args:
                        expected.add('ipa')
                    if '-p:ArchiveOnBuild=true' in args:
                        expected.add('xcarchive')
                    assert len(items) == len(expected) and set(paths) == expected
                    assert all(p.is_absolute() and p.exists() for p in paths.values()), paths
                    assert paths['app'].samefile(app), (paths['app'], app)
                assert (app / 'data/message.txt').read_text() == 'bundle test'
                cpus = universal if rid == 'universal' else ['armv7' if rid == 'arm' else 'arm64']
                assert run('xcrun', 'lipo', '-archs', app / 'HelloLegacy').split() == cpus
                if '-p:NoDSymUtil=true' not in args:
                    symbols(app, output / 'HelloLegacy.app.dSYM')
                    if command == 'publish' and '-p:CopyDSYMToPublishDirectory=false' not in args:
                        symbols(app, path / 'HelloLegacy.app.dSYM')
            return path

        app = build('build', '-p:EnableCodeSigning=false', command='build', rid='arm64')
        assert not list(app.glob('*.ipa'))
        assert not list((app / 'HelloLegacy.app').glob('*.json'))
        assert not list(app.glob('**/*.xcarchive'))
        default = build(None)
        assert {f.name for f in default.iterdir()} == {'HelloLegacy.ipa', 'HelloLegacy.app.dSYM'}
        check_package(default / 'HelloLegacy.ipa', universal)
        # UUID matching alone does not prove dsymutil kept the C# compilation unit.
        for cpu in universal:
            binary = default.parent / 'HelloLegacy.app/HelloLegacy'
            table = run('xcrun', 'nm', '-arch', cpu, binary)
            address, = [line.split()[0] for line in table.splitlines()
                        if line.endswith(' _HelloLegacy_Program___Main__')]
            lookup = run('xcrun', 'dwarfdump', '--arch', cpu, '--lookup', '0x' + address,
                         default / 'HelloLegacy.app.dSYM')
            assert 'Line info:' in lookup and 'Program.cs' in lookup, lookup
            print('PASS', cpu, 'managed entry point resolves to Program.cs', flush=True)
        device = build('unsigned-default', '-r', 'ioslegacy-arm64', '-p:EnableCodeSigning=false', rid='arm64')
        check_package(device / 'HelloLegacy.ipa', ['arm64'])
        unsigned = build('unsigned', '-r', 'ioslegacy-arm', '-p:EnableCodeSigning=false', '-p:BuildIpa=true',
                         '-p:IpaPackageName=Renamed', command='build', rid='arm')
        check_package(unsigned / 'Renamed.ipa', ['armv7'])
        archive = folder / 'custom archive.xcarchive'
        out = build('universal', '-r', 'ioslegacy-universal', '-p:ArchiveOnBuild=true',
                    '-p:ArchiveDir=' + str(archive))
        check_package(out / 'HelloLegacy.ipa', universal)
        symbols(archive / 'Products/Applications/HelloLegacy.app', archive / 'dSYMs/HelloLegacy.app.dSYM')
        info = plistlib.loads((archive / 'Info.plist').read_bytes())
        assert info['ArchiveVersion'] == 2 and info['ApplicationProperties']['Architectures'] == universal
        only = build('only', '-p:EnableCodeSigning=false', '-p:BuildIpa=false', '-p:ArchiveOnBuild=true',
                     '-p:ArchiveBasePath=' + str(folder / 'Archives'))
        assert {f.name for f in only.iterdir()} == {'HelloLegacy.app.dSYM'}
        archive, = (folder / 'Archives').glob('*/*.xcarchive')
        assert (archive / 'Products/Applications/HelloLegacy.app/HelloLegacy').is_file()
        signed = build('signed', '-p:EnableCodeSigning=true', '-p:CodesignKey=-',
                       '-p:IpaPackageDir=' + str(folder / 'ignored'), '-p:IpaPackageName=Ignored',
                       '-p:IpaPackagePath=' + str(folder / 'adhoc.ipa'))
        assert not list(signed.glob('*.ipa')) and not (folder / 'ignored').exists()
        check_package(folder / 'adhoc.ipa', universal, signed=True)
        redirected = build('redirected', '-r', 'ioslegacy-arm', '-p:CopyDSYMToPublishDirectory=false',
                           '-p:IpaPackageDir=' + str(folder / 'separate'), '-p:IpaPackageName=Legacy', rid='arm')
        assert not list(redirected.glob('*'))
        check_package(folder / 'separate/Legacy.ipa', ['armv7'])
        minimal = build('minimal', '-p:NoDSymUtil=true', '-p:EnableCodeSigning=false')
        assert [f.name for f in minimal.iterdir()] == ['HelloLegacy.ipa']
        check_package(minimal / 'HelloLegacy.ipa', universal)
        report = run('dotnet', 'msbuild', '-restore', '-target:GetApplicationArtifacts',
                     '-getItem:ApplicationArtifact', '-p:BuildIpa=true', '-p:ArchiveOnBuild=true',
                     '-p:ArchiveDir=' + str(folder / 'reported.xcarchive'), cwd=project)
        artifacts = json.loads(report)['Items']['ApplicationArtifact']
        assert sorted(item['PackageFormat'] for item in artifacts) == ['app', 'ipa', 'xcarchive']
        for item in artifacts:
            path = Path(item['Identity'])
            assert path.is_absolute() and path.exists()
            assert path.is_dir() == (item['IsDirectory'] == 'true')
            assert item['ApplicationId'] == 'org.example.HelloLegacy' and item['ApplicationTitle'] == 'HelloLegacy'
        for command in ('publish', 'build'):
            build('sim', '-r', 'ioslegacysimulator-arm64', command=command, failure='Simulator builds')
        build('simlist', '-p:RuntimeIdentifiers=ioslegacy-arm64%3Bioslegacysimulator-x64', failure='Simulator builds')
        build('bad', '-r', 'ioslegacy-x64', failure='Unsupported iOS Legacy RID')
        build('key', '-p:EnableCodeSigning=true', failure='CodesignKey')
        build('os', '-p:SupportedOSPlatformVersion=8.0', failure='deployment target 7.0')
        assert not (folder / 'sim').exists()
        csproj.write_text('\n'.join(line for line in csproj.read_text().splitlines() if '<RuntimeIdentifier ' not in line))
        build('raw', command='build', failure='Simulator builds')
        check_package(build('raw-default') / 'HelloLegacy.ipa', universal)
        check_package(build('pair', '-p:RuntimeIdentifiers=ioslegacy-arm%3Bioslegacy-arm64') / 'HelloLegacy.ipa',
                      ['armv7', 'arm64'])
        print('PASS build, publish, device defaults, unsupported simulator, signing and archive conditions')


if __name__ == '__main__':
    matrix()
