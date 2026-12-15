#import <UIKit/UIKit.h>

static int shortcutCount;
int TestShortcutResult(void) { return shortcutCount; }

// Exercise the installed delegates with local inputs. No Handoff or user data is used.
int TestActivityCallbacks(void)
{
    UIApplication *app = UIApplication.sharedApplication;
    UIScene *scene = app.connectedScenes.anyObject;
    id<UISceneDelegate> delegate = scene.delegate;
    NSUserActivity *activity = [delegate stateRestorationActivityForScene:scene];
    if (![activity.title isEqualToString:@"恢复 ✓"]) return 0;
    [delegate scene:scene willContinueUserActivityWithType:activity.activityType];
    [delegate scene:scene continueUserActivity:activity];
    [delegate scene:scene didUpdateUserActivity:activity];
    [delegate scene:scene restoreInteractionStateWithUserActivity:activity];
    NSUserActivity *empty = nil;
    [delegate scene:scene restoreInteractionStateWithUserActivity:empty];
    NSError *error = [NSError errorWithDomain:@"org.nativeaot.probe" code:42 userInfo:nil];
    [delegate scene:scene didFailToContinueUserActivityWithType:activity.activityType error:error];
    [app.delegate applicationDidReceiveMemoryWarning:app];
    [app.delegate applicationSignificantTimeChange:app];
    [app.delegate applicationProtectedDataWillBecomeUnavailable:app];
    [app.delegate applicationProtectedDataDidBecomeAvailable:app];
    [app.delegate application:app didDiscardSceneSessions:[NSSet setWithObject:scene.session]];
    id<UIApplicationDelegate> appHost = app.delegate;
    [appHost applicationDidFinishLaunching:app];
    [appHost applicationShouldRequestHealthAuthorization:app];
    if (![appHost application:app willFinishLaunchingWithOptions:@{@"probe": @"开始"}] ||
        ![appHost application:app didFinishLaunchingWithOptions:@{@"probe": @"结束"}] ||
        [appHost application:app shouldAllowExtensionPointIdentifier:@"blocked"] ||
        ![appHost application:app shouldAllowExtensionPointIdentifier:@"allowed"] ||
        [appHost applicationShouldAutomaticallyLocalizeKeyCommands:app]) return 0;
    NSKeyedArchiver *encoder = [[NSKeyedArchiver alloc] initRequiringSecureCoding:YES];
    if (![appHost application:app shouldSaveSecureApplicationState:encoder]) return 0;
    [appHost application:app willEncodeRestorableStateWithCoder:encoder];
    [encoder finishEncoding];
    NSError *decodeError = nil;
    NSKeyedUnarchiver *decoder = [[NSKeyedUnarchiver alloc] initForReadingFromData:encoder.encodedData error:&decodeError];
    if (!decoder || decodeError || ![appHost application:app shouldRestoreSecureApplicationState:decoder]) return 0;
    [appHost application:app didDecodeRestorableStateWithCoder:decoder];
    UIViewController *restored = [appHost application:app viewControllerWithRestorationIdentifierPath:@[@"root", @"页面"]
                                             coder:decoder];
    [decoder finishDecoding];
    if (![restored.title isEqualToString:@"controller"]) return 0;
    UIWindowScene *windowScene = (UIWindowScene *)scene;
    id<UIWindowSceneDelegate> host = (id<UIWindowSceneDelegate>)delegate;
    if (host.window.windowScene != scene) return 0;
    if (@available(visionOS VISIONOS_TEST_SDK, *)) {
        [host windowScene:windowScene didUpdateEffectiveGeometry:windowScene.effectiveGeometry];
        if ([host supportedInterfaceOrientationsForWindowScene:windowScene] != UIInterfaceOrientationMaskLandscape ||
            [host preferredWindowingControlStyleForScene:windowScene] == nil) return 0;
    }
    UIApplicationShortcutItem *shortcut = [[UIApplicationShortcutItem alloc] initWithType:@"probe" localizedTitle:@"快捷操作"];
    [host windowScene:windowScene performActionForShortcutItem:shortcut completionHandler:^(BOOL success) {
        shortcutCount += success && NSThread.isMainThread ? 1 : 100;
    }];
    return 1;
}
