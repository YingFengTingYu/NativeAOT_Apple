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
