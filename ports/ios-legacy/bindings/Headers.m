#import <UIKit/UIKit.h>
#import <GLKit/GLKit.h>
#import <GameController/GameController.h>
#import <AVFoundation/AVFoundation.h>
#import <CoreMotion/CoreMotion.h>
#import <QuartzCore/QuartzCore.h>
// Weakly queried selectors declared after the 9.3 SDK.
@interface GCController (LegacyOptional)
- (NSString *)productCategory;
@end
@interface GCExtendedGamepad (LegacyOptional)
- (GCControllerButtonInput *)leftThumbstickButton;
- (GCControllerButtonInput *)rightThumbstickButton;
@end
