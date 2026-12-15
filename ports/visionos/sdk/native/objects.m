#import <Foundation/Foundation.h>

void NARelease(const void *object)
{
    if (NSThread.isMainThread)
        CFRelease(object);
    else
        dispatch_async(dispatch_get_main_queue(), ^{ CFRelease(object); });
}
