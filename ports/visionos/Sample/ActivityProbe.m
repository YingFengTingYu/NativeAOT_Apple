#import <UIKit/UIKit.h>
#import <Intents/Intents.h>

static int completions;
static void Completed(int bit, BOOL valid)
{
    if (!NSThread.isMainThread || !valid || (completions & bit)) completions |= 1024;
    completions |= bit;
}

int TestBackgroundResult(void) { return completions; }

static BOOL TestBackground(UIApplication *app, NSError *error)
{
    id<UIApplicationDelegate> host = app.delegate;
    NSArray *modes = [NSBundle.mainBundle objectForInfoDictionaryKey:@"UIBackgroundModes"];
    if ([host respondsToSelector:@selector(application:didReceiveRemoteNotification:fetchCompletionHandler:)] !=
        [modes containsObject:@"remote-notification"]) return NO;
    const unsigned char token[] = { 0x00, 0xff, 0x17 };
    [host application:app didRegisterForRemoteNotificationsWithDeviceToken:[NSData dataWithBytes:token length:sizeof(token)]];
    [host application:app didFailToRegisterForRemoteNotificationsWithError:error];
    [host application:app didReceiveRemoteNotification:@{@"payload": @"新数据"}
        fetchCompletionHandler:^(UIBackgroundFetchResult result) {
            Completed(1, result == UIBackgroundFetchResultNewData);
        }];
    [host application:app handleEventsForBackgroundURLSession:@"org.nativeaot.session"
        completionHandler:^{ Completed(2, YES); }];
    [host application:app handleWatchKitExtensionRequest:@{@"message": @"测试"} reply:^(NSDictionary *response) {
        Completed(4, [response[@"reply"] isEqualToString:@"收到"]);
    }];
    [host application:app handleWatchKitExtensionRequest:nil reply:^(NSDictionary *response) {
        Completed(8, response == nil);
    }];
    INIntent *intent = [[INStartWorkoutIntent alloc] initWithWorkoutName:nil goalValue:nil
        workoutGoalUnitType:INWorkoutGoalUnitTypeUnknown workoutLocationType:INWorkoutLocationTypeUnknown isOpenEnded:nil];
    intent.suggestedInvocationPhrase = @"本地探针";
    return [host application:app handlerForIntent:intent] == intent;
}

int NativeShortcutCount(void)
{
    UIApplication *app = UIApplication.sharedApplication;
    app.shortcutItems = @[[[UIApplicationShortcutItem alloc] initWithType:@"probe" localizedTitle:@"快捷操作"]];
    NSArray *items = app.shortcutItems;
    return items ? (int)items.count : -1;
}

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
    if (!TestBackground(app, error)) return 0;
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
