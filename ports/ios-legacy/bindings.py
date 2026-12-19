"""Adapt the bgen selector surface to device-compiled ObjC calls. No arm64 messaging stubs are copied."""
from pathlib import Path
import re
import sys

HERE = Path(__file__).parent
# Only the window and lifecycle adapter. Clang owns struct returns and Objective-C dispatch.
EXPORTS = {
    'UIView': {'Frame': 'initWithFrame:', 'Bounds': 'bounds', 'Background': 'setBackgroundColor:', 'Add': 'addSubview:'},
    'UIViewController': {'View': 'setView:'},
    'UIWindow': {'Root': 'setRootViewController:', 'Visible': 'makeKeyAndVisible'},
    'UILabel': {'Text': 'setText:', 'Lines': 'setNumberOfLines:', 'Color': 'setTextColor:'},
    'UIColor': {'White': 'whiteColor', 'Black': 'blackColor'},
}


def generate(macios):
    source = (HERE / 'Platform/Host.m.in').read_text()
    generated = macios / 'visionos/obj/generated/UIKit'
    for owner, members in EXPORTS.items():
        body = (generated / (owner + '.g.cs')).read_text()
        selectors = re.findall(r'^\s*\[Export \("([^"]+)"', body, re.M)
        for token, selector in members.items():
            if selector not in selectors:
                raise ValueError(f'bgen export missing: {owner}.{selector}')
            source = source.replace('@' + token + '@', selector)
    delegate = (generated / 'UIApplicationDelegate.g.cs').read_text()
    launch = re.search(r'\[Export \("([^"]+):([^"]+):"\)\]\s*\[BindingImpl [^\n]+\s*public virtual bool FinishedLaunching \(UIApplication application, NSDictionary\? launchOptions\)', delegate)
    if not launch:
        raise ValueError('bgen FinishedLaunching signature changed')
    source = source.replace('@FinishedLaunching@', launch[1] + ':(UIApplication *)application ' + launch[2] + ':(NSDictionary *)options')
    # Scene-based platforms filter these out. Read the iOS protocol definitions directly.
    ios = (macios / 'src/uikit.cs').read_text()
    methods = []
    for index, name in enumerate(['OnActivated', 'OnResignActivation', 'DidEnterBackground',
                                  'WillEnterForeground', 'WillTerminate'], 1):
        match = re.search(r'\[Export \("(\w+:)"\)\]\s*void ' + name + r' \(UIApplication application\);', ios)
        if not match:
            raise ValueError(f'UIKit lifecycle signature missing: {name}')
        methods.append('- (void)' + match[1] + '(UIApplication *)application { notifyManaged(' + str(index) + '); }')
    return source.replace('@Lifecycle@', '\n'.join(methods))


if __name__ == '__main__':
    (HERE / 'Platform/Host.m').write_text(generate(Path(sys.argv[1])))
