// Let Clang call the same IMP shapes as GLKit, UITextView and the audio
// permission callback. These declarations do not load UIKit on macOS.
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>

@protocol ProbeDelegate
- (void)glkView:(id)view drawInRect:(CGRect)rect;
- (BOOL)textView:(id)view shouldChangeTextInRange:(NSRange)range replacementText:(id)text;
@end

@interface LegacyProbeTouch : NSObject
- (CGPoint)locationInView:(id)view;
@end
@implementation LegacyProbeTouch
- (CGPoint)locationInView:(id)view { return CGPointMake(-1.5, 3.25); }
@end

int ProbeCallbacks(id<ProbeDelegate> receiver, void (^permission)(BOOL), void (^completion)(void))
{
    [receiver glkView:receiver drawInRect:CGRectMake(1.25, -4, 17.5, 32)];
    if (![receiver textView:receiver shouldChangeTextInRange:NSMakeRange(78, 11) replacementText:@"漢"]) return 0;
    permission(YES);
    completion();
    return 1;
}
