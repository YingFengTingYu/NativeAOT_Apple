// Generated from macios UIKit selectors by bindings.py.
#pragma once
#import <UIKit/UIKit.h>

CGRect LegacyScreenBounds(void);
void LegacyInstallWindow(id<UIApplicationDelegate> delegate, UIViewController *controller, UIView *view);
int LegacyRunApplication(Class delegateClass);

#define LegacyFinishedLaunching(sender, args) - (BOOL)application:(UIApplication *)sender didFinishLaunchingWithOptions:(NSDictionary *)args
#define LegacyOnActivated(sender) - (void)applicationDidBecomeActive:(UIApplication *)sender
#define LegacyOnResignActivation(sender) - (void)applicationWillResignActive:(UIApplication *)sender
#define LegacyDidEnterBackground(sender) - (void)applicationDidEnterBackground:(UIApplication *)sender
#define LegacyWillEnterForeground(sender) - (void)applicationWillEnterForeground:(UIApplication *)sender
#define LegacyWillTerminate(sender) - (void)applicationWillTerminate:(UIApplication *)sender
