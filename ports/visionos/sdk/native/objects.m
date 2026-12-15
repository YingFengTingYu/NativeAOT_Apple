#import <Foundation/Foundation.h>
#import <objc/runtime.h>

int NAIsLiteralFormat(NSAttributedString *format)
{
    NSString *text = [format.string stringByReplacingOccurrencesOfString:@"%%" withString:@""];
    return text && ![text containsString:@"%"];
}

const void *NACast(id value, const char *name)
{
    Class type = NSClassFromString(@(name));
    return type && [value isKindOfClass:type] ? CFBridgingRetain(value) : NULL;
}

const void *NAStringCreate(const void *bytes, NSUInteger length)
{
    return CFBridgingRetain([[NSString alloc] initWithBytes:bytes length:length encoding:NSUTF8StringEncoding]);
}

const void *NAStringBytes(NSString *text)
{
    return CFBridgingRetain([text dataUsingEncoding:NSUTF8StringEncoding]);
}

SEL NASelector(const char *name) { return sel_registerName(name); }
const char *NASelectorName(SEL selector) { return sel_getName(selector); }

void NARelease(const void *object)
{
    if (NSThread.isMainThread)
        CFRelease(object);
    else
        dispatch_async(dispatch_get_main_queue(), ^{ CFRelease(object); });
}

NSUInteger NAArrayCount(NSArray *items) { return items.count; }
const void *NAArrayRetain(NSArray *items, NSUInteger index) { return CFBridgingRetain(items[index]); }
const void *NAArrayStringData(NSArray<NSString *> *items, NSUInteger index)
{
    return CFBridgingRetain([items[index] dataUsingEncoding:NSUTF8StringEncoding]);
}
const void *NAArrayCreate(NSUInteger count)
{
    return CFBridgingRetain([NSMutableArray arrayWithCapacity:count]);
}
void NAArrayAppend(NSMutableArray *items, id value, int text)
{
    [items addObject:text ? [[NSString alloc] initWithData:value encoding:NSUTF8StringEncoding] : value];
}
const void *NAArraySnapshot(NSArray *items, int asSet)
{
    return CFBridgingRetain(asSet ? [NSSet setWithArray:items] : [items copy]);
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
