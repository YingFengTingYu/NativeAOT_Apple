#import <UIKit/UIKit.h>
#import "VisionAvailability.h"

typedef NS_ENUM(int, VisionTransition) {
    VTLaunch,
    VTTerminate,
    VTConnect,
    VTActive,
    VTResign,
    VTForeground,
    VTBackground,
    VTDisconnect,
    VTOpenURLs,
    VTWillContinue,
    VTContinue,
    VTFailedContinue,
    VTUpdatedActivity,
    VTSaveState,
    VTRestoreState,
    VTWillLaunch,
    VTMemoryWarning,
    VTProtectedAvailable,
    VTProtectedUnavailable,
    VTTimeChange,
    VTDiscardSessions,
    VTGeometry,
    VTOrientations,
    VTControlStyle,
    VTAcceptShare,
    VTShortcut
};

typedef int (*Lifecycle)(int event, void *object, void *context);
static Lifecycle deliver;

@interface VisionAppDelegate : UIResponder <UIApplicationDelegate>
@end

@interface VisionSceneDelegate : UIResponder <UIWindowSceneDelegate>
@property(nonatomic, strong) UIWindow *window;
@end

@implementation VisionAppDelegate
- (BOOL)application:(UIApplication *)app willFinishLaunchingWithOptions:(NSDictionary *)options
{
    return deliver(VTWillLaunch, (__bridge void *)app, NULL) != 0;
}
- (void)applicationDidReceiveMemoryWarning:(UIApplication *)app { deliver(VTMemoryWarning, (__bridge void *)app, NULL); }
- (void)applicationProtectedDataDidBecomeAvailable:(UIApplication *)app { deliver(VTProtectedAvailable, (__bridge void *)app, NULL); }
- (void)applicationProtectedDataWillBecomeUnavailable:(UIApplication *)app { deliver(VTProtectedUnavailable, (__bridge void *)app, NULL); }
- (void)applicationSignificantTimeChange:(UIApplication *)app { deliver(VTTimeChange, (__bridge void *)app, NULL); }
- (void)application:(UIApplication *)app didDiscardSceneSessions:(NSSet<UISceneSession *> *)sessions
{
    NSArray *snapshot = sessions.allObjects;
    deliver(VTDiscardSessions, (__bridge void *)app, (__bridge void *)snapshot);
}
- (BOOL)application:(UIApplication *)app didFinishLaunchingWithOptions:(NSDictionary *)options
{
    return deliver(VTLaunch, (__bridge void *)app, NULL) != 0;
}

- (void)applicationWillTerminate:(UIApplication *)application
{
    deliver(VTTerminate, NULL, NULL);
}
@end

@implementation VisionSceneDelegate
- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session options:(UISceneConnectionOptions *)options
{
    if (![scene isKindOfClass:UIWindowScene.class] || !deliver(VTConnect, (__bridge void *)scene, (__bridge void *)options))
        [UIApplication.sharedApplication requestSceneSessionDestruction:session options:nil errorHandler:nil];
}
- (void)scene:(UIScene *)scene openURLContexts:(NSSet<UIOpenURLContext *> *)contexts
{
    NSArray *snapshot = contexts.allObjects;
    deliver(VTOpenURLs, (__bridge void *)scene, (__bridge void *)snapshot);
}
- (void)scene:(UIScene *)scene willContinueUserActivityWithType:(NSString *)activityType
{
    deliver(VTWillContinue, (__bridge void *)scene, (void *)activityType.UTF8String);
}
- (void)scene:(UIScene *)scene continueUserActivity:(NSUserActivity *)activity
{
    deliver(VTContinue, (__bridge void *)scene, (__bridge void *)activity);
}
- (void)scene:(UIScene *)scene didFailToContinueUserActivityWithType:(NSString *)activityType error:(NSError *)error
{
    NSArray *pair = @[activityType, error];
    deliver(VTFailedContinue, (__bridge void *)scene, (__bridge void *)pair);
}
- (void)scene:(UIScene *)scene didUpdateUserActivity:(NSUserActivity *)activity
{
    deliver(VTUpdatedActivity, (__bridge void *)scene, (__bridge void *)activity);
}
- (NSUserActivity *)stateRestorationActivityForScene:(UIScene *)scene
{
    void *retained = NULL;
    deliver(VTSaveState, (__bridge void *)scene, &retained);
    return CFBridgingRelease(retained);
}
- (void)scene:(UIScene *)scene restoreInteractionStateWithUserActivity:(NSUserActivity *)activity
{
    deliver(VTRestoreState, (__bridge void *)scene, (__bridge void *)activity);
}
- (void)windowScene:(UIWindowScene *)scene didUpdateEffectiveGeometry:(UIWindowSceneGeometry *)previous
{
    deliver(VTGeometry, (__bridge void *)scene, (__bridge void *)previous);
}
- (UIInterfaceOrientationMask)supportedInterfaceOrientationsForWindowScene:(UIWindowScene *)scene
{
    UIInterfaceOrientationMask mask = UIInterfaceOrientationMaskAll;
    deliver(VTOrientations, (__bridge void *)scene, &mask);
    return mask;
}
- (UISceneWindowingControlStyle *)preferredWindowingControlStyleForScene:(UIWindowScene *)scene API_AVAILABLE(visionos(NA_WINDOW_STYLE))
{
    void *retained = NULL;
    deliver(VTControlStyle, (__bridge void *)scene, &retained);
    return retained ? CFBridgingRelease(retained) : UISceneWindowingControlStyle.automaticStyle;
}
- (void)windowScene:(UIWindowScene *)scene userDidAcceptCloudKitShareWithMetadata:(CKShareMetadata *)metadata
{
    deliver(VTAcceptShare, (__bridge void *)scene, (__bridge void *)metadata);
}
- (void)windowScene:(UIWindowScene *)scene performActionForShortcutItem:(UIApplicationShortcutItem *)item
    completionHandler:(void (^)(BOOL))reply
{
    NSArray *pair = @[item, [reply copy]];
    if (!deliver(VTShortcut, (__bridge void *)scene, (__bridge void *)pair)) reply(NO);
}
- (void)sceneDidBecomeActive:(UIScene *)scene { deliver(VTActive, (__bridge void *)scene, NULL); }
- (void)sceneWillResignActive:(UIScene *)scene { deliver(VTResign, (__bridge void *)scene, NULL); }
- (void)sceneWillEnterForeground:(UIScene *)scene { deliver(VTForeground, (__bridge void *)scene, NULL); }
- (void)sceneDidEnterBackground:(UIScene *)scene { deliver(VTBackground, (__bridge void *)scene, NULL); }
- (void)sceneDidDisconnect:(UIScene *)scene
{
    deliver(VTDisconnect, (__bridge void *)scene, NULL);
    self.window = nil;
}
@end

int NAApplicationMain(Lifecycle callback)
{
    deliver = callback;
    @autoreleasepool {
        NSArray<NSString *> *args = NSProcessInfo.processInfo.arguments;
        char **argv = calloc(args.count + 1, sizeof(char *));
        for (NSUInteger i = 0; i < args.count; ++i)
            argv[i] = (char *)args[i].UTF8String;
        int result = UIApplicationMain((int)args.count, argv, nil, NSStringFromClass(VisionAppDelegate.class));
        free(argv);
        return result;
    }
}

const void *NARetain(id object) { return CFBridgingRetain(object); }

const void *NAWindow(UIWindowScene *scene)
{
    UIWindow *window = [[UIWindow alloc] initWithWindowScene:scene];
    if ([scene.delegate isKindOfClass:VisionSceneDelegate.class])
        ((VisionSceneDelegate *)scene.delegate).window = window;
    return CFBridgingRetain(window);
}

const void *NADelegateWindow(UIWindowScene *scene)
{
    return CFBridgingRetain(((VisionSceneDelegate *)scene.delegate).window);
}

void NASetDelegateWindow(UIWindowScene *scene, UIWindow *window)
{
    ((VisionSceneDelegate *)scene.delegate).window = window;
}

void NACompleteShortcut(void (^reply)(BOOL), int handled)
{
    if (NSThread.isMainThread) reply(handled != 0);
    else dispatch_async(dispatch_get_main_queue(), ^{ reply(handled != 0); });
}

int NAIsMainThread(void) { return NSThread.isMainThread; }

void NAEnqueue(void *state, void (*invoke)(void *))
{
    dispatch_async(dispatch_get_main_queue(), ^{ invoke(state); });
}

void NAControlAdd(UIControl *control, UIControlEvents events, int64_t token, void (*invoke)(int64_t))
{
    NSString *name = [NSString stringWithFormat:@"NativeAOT.%lld", token];
    UIAction *action = [UIAction actionWithTitle:@"" image:nil identifier:name handler:^(UIAction *sender) {
        invoke(token);
    }];
    [control addAction:action forControlEvents:events];
}

void NAControlRemove(UIControl *control, UIControlEvents events, int64_t token)
{
    [control removeActionForIdentifier:[NSString stringWithFormat:@"NativeAOT.%lld", token] forControlEvents:events];
}

void NAControlSend(UIControl *control, UIControlEvents events)
{
    [control sendActionsForControlEvents:events];
}

void NARequestGeometryUpdate(UIWindowScene *scene, UIWindowSceneGeometryPreferences *preferences)
{
    [scene requestGeometryUpdateWithPreferences:preferences errorHandler:nil];
}

void NAOpenURL(UIApplication *application, NSURL *url, void *state, void (*reply)(void *, int))
{
    [application openURL:url options:@{} completionHandler:^(BOOL success) { reply(state, success); }];
}
