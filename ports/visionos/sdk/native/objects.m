#import <Foundation/Foundation.h>

void NARelease(const void *object)
{
    if (NSThread.isMainThread)
        CFRelease(object);
    else
        dispatch_async(dispatch_get_main_queue(), ^{ CFRelease(object); });
}

NSUInteger NAArrayCount(NSArray *items) { return items.count; }
const void *NAArrayRetain(NSArray *items, NSUInteger index) { return CFBridgingRetain(items[index]); }
char *NAArrayCopyString(NSArray<NSString *> *items, NSUInteger index)
{
    const char *value = items[index].UTF8String;
    return value ? strdup(value) : NULL;
}

int NAIsAtLeast(int major, int minor, int patch)
{
    NSOperatingSystemVersion target = { major, minor, patch };
    return [NSProcessInfo.processInfo isOperatingSystemAtLeastVersion:target];
}

const void *NAClassNamed(const char *name) { return CFBridgingRetain(NSClassFromString(@(name))); }
char *NAClassName(Class type) { return strdup(NSStringFromClass(type).UTF8String); }
