#import <UIKit/UIKit.h>

void Report(const char *message)
{
    @autoreleasepool {
        NSString *line = [NSString stringWithUTF8String:message];
        dispatch_async(dispatch_get_main_queue(), ^{
            UIWindow *window = [UIApplication sharedApplication].keyWindow;
            for (UIView *view in window.rootViewController.view.subviews) {
                if (![view isKindOfClass:[UILabel class]]) continue;
                UILabel *label = (UILabel *)view;
                label.font = [UIFont systemFontOfSize:15];
                label.text = [NSString stringWithFormat:@"%@\n%@", label.text, line];
                NSLog(@"%@", line);
            }
        });
    }
}
