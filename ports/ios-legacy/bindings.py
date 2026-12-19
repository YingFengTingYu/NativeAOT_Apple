"""Adapt the bgen selector surface to device-compiled ObjC calls. No arm64 messaging stubs are copied."""
from pathlib import Path
import re
import sys

HERE = Path(__file__).parent
# Only the window and lifecycle adapter. Clang owns struct returns and Objective-C dispatch.
EXPORTS = {
    'UIView': {'Frame': 'initWithFrame:', 'Bounds': 'bounds', 'Background': 'setBackgroundColor:', 'Add': 'addSubview:'},
    'UIApplicationDelegate': {'SetWindow': 'setWindow:'},
    'UIViewController': {'View': 'setView:'},
    'UIWindow': {'Root': 'setRootViewController:', 'Visible': 'makeKeyAndVisible'},
    'UILabel': {'Text': 'setText:', 'Lines': 'setNumberOfLines:', 'Color': 'setTextColor:'},
    'UIColor': {'White': 'whiteColor', 'Black': 'blackColor'},
}


def generate(macios):
    selectors_by_token = {}
    generated = macios / 'visionos/obj/generated/UIKit'
    for owner, members in EXPORTS.items():
        body = (generated / (owner + '.g.cs')).read_text()
        selectors = re.findall(r'^\s*\[Export \("([^"]+)"', body, re.M)
        for token, selector in members.items():
            if selector not in selectors:
                raise ValueError(f'bgen export missing: {owner}.{selector}')
            selectors_by_token[token] = selector
    delegate = (generated / 'UIApplicationDelegate.g.cs').read_text()
    launch = re.search(r'\[Export \("([^"]+):([^"]+):"\)\]\s*\[BindingImpl [^\n]+\s*public virtual bool FinishedLaunching \(UIApplication application, NSDictionary\? launchOptions\)', delegate)
    if not launch:
        raise ValueError('bgen FinishedLaunching signature changed')
    selectors_by_token['FinishedLaunching'] = launch[1] + ':(UIApplication *)sender ' + launch[2] + ':(NSDictionary *)args'
    # Scene-based platforms filter these out. Read the iOS protocol definitions directly.
    ios = (macios / 'src/uikit.cs').read_text()
    screen = ios.split('interface UIScreen :', 1)[1].split('\n\t}', 1)[0]
    main = re.search(r'\[Export \("([a-zA-Z]+)"\)\]\s*\[Static\]\s*UIScreen MainScreen', screen)
    if not main or '[Export ("bounds")]' not in screen:
        raise ValueError('Missing UIScreen selectors')
    selectors_by_token['MainScreen'] = main[1]
    methods, signatures = [], []
    for index, name in enumerate(['OnActivated', 'OnResignActivation', 'DidEnterBackground',
                                  'WillEnterForeground', 'WillTerminate'], 1):
        match = re.search(r'\[Export \("(\w+:)"\)\]\s*void ' + name + r' \(UIApplication application\);', ios)
        if not match:
            raise ValueError(f'UIKit lifecycle signature missing: {name}')
        signatures.append(f'#define Legacy{name}(sender) - (void){match[1]}(UIApplication *)sender')
        methods.append('Legacy' + name + '(application) { notifyManaged(' + str(index) + '); }')
    selectors_by_token['LifecycleSignatures'] = '\n'.join(signatures)
    selectors_by_token['Lifecycle'] = '\n'.join(methods)
    for name in ['Host.m', 'LegacyUIKit.h', 'LegacyUIKit.m']:
        path = HERE / 'Platform' / name
        template = path.with_suffix(path.suffix + '.in').read_text()
        path.write_text(re.sub(r'@(\w+)@', lambda item: selectors_by_token[item[1]], template))


if __name__ == '__main__':
    generate(Path(sys.argv[1]))
