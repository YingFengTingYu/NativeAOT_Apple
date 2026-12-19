"""Exercise the UIKit template and SwiftUI interaction samples in an installed C# workload with XCUITest."""
import argparse
import json
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import uuid

from check_guides import README, examples

HERE = Path(__file__).resolve().parent
SIMCTL = ['xcrun', 'simctl']


FIXTURES = {'ToolbarGuide': 'ToolbarTests.swift.in', 'ScrollGuide': 'ScrollTests.swift.in',
            'HelloVision': 'UIKitTests.swift.in', 'ToggleGuide': 'ToggleTests.swift.in'}


def write_test(root, identifier, minimum, sample):
    # Only the test runner uses Xcode. The application under test comes from dotnet build.
    code = (HERE / FIXTURES[sample]).read_text()
    (root / 'GuideTests.swift').write_text(code.replace('@IDENTIFIER@', identifier))
    objects = {}

    def add(kind, **fields):
        key = f'{len(objects) + 1:024X}'
        objects[key] = dict(isa=kind, **fields)
        return key

    def configs(**settings):
        builds = [add('XCBuildConfiguration', name=name, buildSettings=settings) for name in ('Debug', 'Release')]
        return add('XCConfigurationList', buildConfigurations=builds, defaultConfigurationName='Release',
                   defaultConfigurationIsVisible=0)

    source = add('PBXFileReference', lastKnownFileType='sourcecode.swift', path='GuideTests.swift', sourceTree='<group>')
    product = add('PBXFileReference', explicitFileType='wrapper.cfbundle', path='GuideTests.xctest',
                  sourceTree='BUILT_PRODUCTS_DIR')
    products = add('PBXGroup', children=[product], name='Products', sourceTree='<group>')
    group = add('PBXGroup', children=[source, products], sourceTree='<group>')
    sources = add('PBXSourcesBuildPhase', buildActionMask=2147483647, files=[add('PBXBuildFile', fileRef=source)],
                  runOnlyForDeploymentPostprocessing=0)
    build = configs(PRODUCT_BUNDLE_IDENTIFIER=identifier + '.uitests', GENERATE_INFOPLIST_FILE='YES',
                    PRODUCT_NAME='GuideTests', SWIFT_VERSION='5.0')
    target = add('PBXNativeTarget', buildConfigurationList=build, buildPhases=[sources], buildRules=[], dependencies=[],
                 name='GuideTests', productName='GuideTests', productReference=product,
                 productType='com.apple.product-type.bundle.ui-testing')
    platform = configs(SDKROOT='xros', SUPPORTED_PLATFORMS='xrsimulator', TARGETED_DEVICE_FAMILY='7',
                       XROS_DEPLOYMENT_TARGET=minimum, CLANG_ENABLE_MODULES='YES')
    project = add('PBXProject', buildConfigurationList=platform, compatibilityVersion='Xcode 14.0',
                  developmentRegion='en', knownRegions=['en', 'Base'], mainGroup=group, productRefGroup=products,
                  projectDirPath='', projectRoot='', targets=[target])
    folder = root / 'GuideTests.xcodeproj'
    folder.mkdir()
    (folder / 'project.pbxproj').write_text(json.dumps(dict(archiveVersion='1', classes={}, objectVersion='56',
                                                           objects=objects, rootObject=project)))


def check(macios, device, screenshot, name='ToolbarGuide'):
    sys.path.insert(0, str(macios.resolve() / 'visionos'))
    from build import FRAMEWORK, MINIMUM, TARGETS
    from probe import verify_bundle

    rid, = [name for name in TARGETS if 'simulator' in name]
    identifier = 'org.nativeaot.toolbar.p' + uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix='Toolbar test ') as work:
        root = Path(work)
        write_test(root, identifier, MINIMUM, name)
        subprocess.run(['dotnet', 'new', 'visionos', '-n', name], cwd=root, check=True)
        project = root / name
        # UIKit exercises the untouched installed template, including its C# event handler.
        if name != 'HelloVision':
            (project / 'Program.cs').write_text(examples(README.read_text())[name])
        output = root / 'out'
        subprocess.run(['dotnet', 'build', '-c', 'Release', '-r', rid, '-p:ApplicationId=' + identifier,
                        '-p:NuGetAudit=false', '-p:AppBundleDir=' + str(output / (name + '.app'))], cwd=project, check=True)
        app = verify_bundle(project, output, name, FRAMEWORK + '-visionos', rid)
        if plistlib.loads((app / 'Info.plist').read_bytes())['CFBundleIdentifier'] != identifier:
            raise RuntimeError('Expected an isolated application identifier')
        xcode = ['xcodebuild', '-project', 'GuideTests.xcodeproj', '-scheme', 'GuideTests', '-destination',
                 'platform=visionOS Simulator,id=' + device, '-derivedDataPath', 'Derived']
        subprocess.run([*xcode, 'build-for-testing'], cwd=root, check=True, timeout=180)
        subprocess.run([*SIMCTL, 'install', device, app], check=True, timeout=60)
        try:
            test_guide(root, device, identifier, xcode, screenshot, sample=name)
        finally:
            for suffix in ('', '.uitests.xctrunner'):
                subprocess.run([*SIMCTL, 'uninstall', device, identifier + suffix], check=False, timeout=30)


def verify_press(text):
    """SwiftUI may recompute the style several times without a state change."""
    states = []
    for line in text.splitlines():
        if 'Archive pressed=' in line:
            state = line.partition('Archive pressed=')[2].strip()
            if not states or state != states[-1]:
                states.append(state)
    return states == ['False', 'True', 'False'] and text.count('Archive requested') == 1


def verify_scroll(text):
    ranges = [line.partition('Visible IDs ')[2].strip().split(' · ')
              for line in text.splitlines() if 'Visible IDs ' in line]
    if not ranges or ranges[0][0] != '海松':
        return False
    return any('海松' not in ids and ('朱砂' in ids or '金茶' in ids) for ids in ranges[1:])


def verify_interaction(sample, runner, console):
    if sample == 'HelloVision':
        # The stock template only reports the counter via the native button label.
        return 'UIKit C# template counter 0 -> 1 -> 2 PASS' in runner
    if sample == 'ToggleGuide':
        changes = [line.split('Show details=')[-1].strip() for line in console.splitlines() if 'Show details=' in line]
        return 'SwiftUI switch 0 -> 1 -> 0 PASS' in runner and changes == ['True', 'False']
    if sample == 'ScrollGuide':
        return 'Swiped spectrum' in runner and verify_scroll(console)
    return sample == 'ToolbarGuide' and 'Tapped Archive' in runner and verify_press(console)


def test_guide(root, device, identifier, xcode, screenshot, sample):
    console = root / 'app.log'
    with console.open('w') as log, subprocess.Popen(
            [*SIMCTL, 'launch', '--console', device, identifier], stdout=log, stderr=subprocess.STDOUT) as app:
        try:
            result = subprocess.run([*xcode, 'test-without-building'], cwd=root, text=True,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
            text = console.read_text(errors='replace')
            if (result.returncode or app.poll() is not None or 'Exception' in text
                    or not verify_interaction(sample, result.stdout, text)):
                raise RuntimeError(result.stdout + '\n' + text)
            if screenshot:
                subprocess.run([*SIMCTL, 'io', device, 'screenshot', screenshot], check=True, timeout=30)
            if sample == 'HelloVision':
                print('UIKit C# template counter 0 -> 1 -> 2 PASS')
                return
            if sample == 'ToggleGuide':
                print('SwiftUI switch XCUITest taps and C# binding updates PASS')
                return
            if sample == 'ScrollGuide':
                print('SwiftUI scroll XCUITest swipe and visible ID changes PASS')
                return
            print('SwiftUI toolbar XCUITest tap and single C# callback PASS')
            print('SwiftUI button style released, pressed and released PASS')
        finally:
            if app.poll() is None:
                try:
                    subprocess.run([*SIMCTL, 'terminate', device, identifier], check=False, timeout=20)
                    app.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    app.terminate()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('macios', type=Path)
    parser.add_argument('--device', required=True, help='UDID of a booted visionOS simulator')
    parser.add_argument('--screenshot', type=Path)
    sample = parser.add_mutually_exclusive_group()
    sample.add_argument('--scroll', action='store_const', dest='name', const='ScrollGuide',
                        help='Run ScrollGuide and verify visible IDs after a swipe')
    sample.add_argument('--toggle', action='store_const', dest='name', const='ToggleGuide',
                        help='Tap the SwiftUI switch twice and check the native value and C# callbacks')
    sample.add_argument('--uikit', action='store_const', dest='name', const='HelloVision',
                        help='Tap the unmodified UIKit template twice and verify both counter values')
    parser.set_defaults(name='ToolbarGuide')
    args = parser.parse_args()
    check(args.macios, args.device, args.screenshot, args.name)
