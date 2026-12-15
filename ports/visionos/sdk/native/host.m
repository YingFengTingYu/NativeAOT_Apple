#import <UIKit/UIKit.h>

typedef int (*Lifecycle)(int event, void *object, void *context);
static Lifecycle deliver;

@interface VisionAppDelegate : UIResponder <UIApplicationDelegate>
@end

@interface VisionSceneDelegate : UIResponder <UIWindowSceneDelegate>
@property(nonatomic, strong) UIWindow *window;
@end

@implementation VisionAppDelegate
- (BOOL)application:(UIApplication *)app didFinishLaunchingWithOptions:(NSDictionary *)options
{
    return deliver(0, (__bridge void *)app, NULL) != 0;
}

- (void)applicationWillTerminate:(UIApplication *)application
{
    deliver(1, NULL, NULL);
}
@end

@implementation VisionSceneDelegate
- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session options:(UISceneConnectionOptions *)options
{
    if (![scene isKindOfClass:UIWindowScene.class] || !deliver(2, (__bridge void *)scene, (__bridge void *)options))
        [UIApplication.sharedApplication requestSceneSessionDestruction:session options:nil errorHandler:nil];
}
- (void)scene:(UIScene *)scene openURLContexts:(NSSet<UIOpenURLContext *> *)contexts
{
    NSArray *snapshot = contexts.allObjects;
    deliver(8, (__bridge void *)scene, (__bridge void *)snapshot);
}
- (void)sceneDidBecomeActive:(UIScene *)scene { deliver(3, (__bridge void *)scene, NULL); }
- (void)sceneWillResignActive:(UIScene *)scene { deliver(4, (__bridge void *)scene, NULL); }
- (void)sceneWillEnterForeground:(UIScene *)scene { deliver(5, (__bridge void *)scene, NULL); }
- (void)sceneDidEnterBackground:(UIScene *)scene { deliver(6, (__bridge void *)scene, NULL); }
- (void)sceneDidDisconnect:(UIScene *)scene
{
    deliver(7, (__bridge void *)scene, NULL);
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
