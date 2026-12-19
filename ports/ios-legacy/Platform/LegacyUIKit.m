// Shared by the managed template and WindEngine's GLKit delegate.
#import "LegacyUIKit.h"

_Static_assert(sizeof(CGRect) == sizeof(void *) * 4, "Unexpected CGFloat ABI");
_Static_assert(offsetof(CGRect, size) == sizeof(void *) * 2, "Unexpected CGRect layout");

CGRect LegacyScreenBounds(void)
{
    return [[UIScreen mainScreen] bounds];
}

void LegacyInstallWindow(id<UIApplicationDelegate> delegate, UIViewController *controller, UIView *view)
{
    [controller setView:view];
    UIWindow *window = [[UIWindow alloc] initWithFrame:LegacyScreenBounds()];
    [delegate setWindow:window];
    [window setRootViewController:controller];
    [window makeKeyAndVisible];
}

int LegacyRunApplication(Class delegateClass)
{
    return UIApplicationMain(0, NULL, nil, NSStringFromClass(delegateClass));
}
