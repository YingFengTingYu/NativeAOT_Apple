#import "LegacyUIKit.h"
#import <Security/SecRandom.h>

static int (*notifyManaged)(int);
static UILabel *label;

@interface LegacyApplicationDelegate : UIResponder <UIApplicationDelegate>
@property(nonatomic, strong) UIWindow *window;
@end

@implementation LegacyApplicationDelegate
LegacyFinishedLaunching(application, options)
{
    CGRect bounds = LegacyScreenBounds();
    UIViewController *root = [UIViewController new];
    UIView *view = [[UIView alloc] initWithFrame:bounds];
    [view setBackgroundColor:[UIColor blackColor]];
    label = [[UILabel alloc] initWithFrame:CGRectInset(bounds, 18, 18)];
    label.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    [label setNumberOfLines:0];
    [label setTextColor:[UIColor whiteColor]];
    [view addSubview:label];
    LegacyInstallWindow(self, root, view);
    return notifyManaged(0) != 0;
}
LegacyOnActivated(application) { notifyManaged(1); }
LegacyOnResignActivation(application) { notifyManaged(2); }
LegacyDidEnterBackground(application) { notifyManaged(3); }
LegacyWillEnterForeground(application) { notifyManaged(4); }
LegacyWillTerminate(application) { notifyManaged(5); }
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
        return LegacyRunApplication([LegacyApplicationDelegate class]);
    }
}

// CommonCrypto's random API postdates the deployment floor.
int32_t AppleCryptoNative_GetRandomBytes(uint8_t *buffer, uint32_t count, int32_t *error)
{
    if (!buffer || !error) return -1;
    *error = SecRandomCopyBytes(kSecRandomDefault, count, buffer);
    return *error == 0;
}
