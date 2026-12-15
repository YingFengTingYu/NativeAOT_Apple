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

const void *NADataCopy(const void *bytes, NSUInteger length)
{
    return CFBridgingRetain([NSData dataWithBytes:bytes length:length]);
}

int NADataRead(NSData *data, void *bytes, NSUInteger length)
{
    if (data.length != length) return 0;
    if (length) [data getBytes:bytes length:length];
    return 1;
}

const void *NADictionaryGet(NSDictionary *dictionary, const char *key, uint8_t kind)
{
    id value = dictionary[@(key)];
    switch (kind) {
        case 0: return [value isKindOfClass:NSData.class] ? CFBridgingRetain(value) : NULL;
        case 1: return [value isKindOfClass:NSNumber.class] ? CFBridgingRetain(value) : NULL;
        case 2: return [value isKindOfClass:NSDictionary.class] ? CFBridgingRetain(value) : NULL;
        case 3: return [value isKindOfClass:NSURL.class] ? CFBridgingRetain(value) : NULL;
        case 4: return [value isKindOfClass:NSString.class] ?
            CFBridgingRetain([value dataUsingEncoding:NSUTF8StringEncoding]) : NULL;
        default: return NULL;
    }
}

void NADictionarySet(NSMutableDictionary *dictionary, const char *key, id value, int text)
{
    dictionary[@(key)] = text && value ? [[NSString alloc] initWithData:value encoding:NSUTF8StringEncoding] : value;
}
