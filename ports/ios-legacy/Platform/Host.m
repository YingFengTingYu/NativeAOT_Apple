#import <UIKit/UIKit.h>
#import <Security/SecRandom.h>

_Static_assert(sizeof(CGRect) == sizeof(void *) * 4, "Unexpected CGFloat ABI");
_Static_assert(offsetof(CGRect, size) == sizeof(void *) * 2, "Unexpected CGRect layout");

static int (*notifyManaged)(int);
static UILabel *label;

@interface LegacyApplicationDelegate : UIResponder <UIApplicationDelegate>
@property(nonatomic, strong) UIWindow *window;
@end

@implementation LegacyApplicationDelegate
- (BOOL)application:(UIApplication *)application didFinishLaunchingWithOptions:(NSDictionary *)options
{
    CGRect bounds = [[UIScreen mainScreen] bounds];
    self.window = [[UIWindow alloc] initWithFrame:bounds];
    UIViewController *root = [UIViewController new];
    UIView *view = [[UIView alloc] initWithFrame:bounds];
    [view setBackgroundColor:[UIColor blackColor]];
    label = [[UILabel alloc] initWithFrame:CGRectInset(bounds, 18, 18)];
    label.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    [label setNumberOfLines:0];
    [label setTextColor:[UIColor whiteColor]];
    [view addSubview:label];
    [root setView:view];
    [self.window setRootViewController:root];
    [self.window makeKeyAndVisible];
    return notifyManaged(0) != 0;
}
- (void)applicationDidBecomeActive:(UIApplication *)application { notifyManaged(1); }
- (void)applicationWillResignActive:(UIApplication *)application { notifyManaged(2); }
- (void)applicationDidEnterBackground:(UIApplication *)application { notifyManaged(3); }
- (void)applicationWillEnterForeground:(UIApplication *)application { notifyManaged(4); }
- (void)applicationWillTerminate:(UIApplication *)application { notifyManaged(5); }
@end

CGRect LegacyBounds(void)
{
    return [label.superview bounds];
}

void LegacyText(const char *text)
{
    [label setText:[NSString stringWithUTF8String:text]];
}

int LegacyMain(int (*callback)(int))
{
    @autoreleasepool {
        notifyManaged = callback;
        return UIApplicationMain(0, NULL, nil, NSStringFromClass([LegacyApplicationDelegate class]));
    }
}

// CommonCrypto's random API postdates the deployment floor.
int32_t AppleCryptoNative_GetRandomBytes(uint8_t *buffer, uint32_t count, int32_t *error)
{
    if (!buffer || !error) return -1;
    *error = SecRandomCopyBytes(kSecRandomDefault, count, buffer);
    return *error == 0;
}
