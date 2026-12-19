// Clang owns copy/dispose and the ABI of Objective-C blocks. The managed
// callbacks supplied here are static UnmanagedCallersOnly entry points.
#import <Foundation/Foundation.h>

id LegacyPermissionBlock(void *context, void (*callback)(void *, uint8_t))
{
    return [[^(BOOL yes) { callback(context, yes != NO); } copy] autorelease];
}
id LegacyObjectBlock(void (*callback)(id))
{
    return [[^(id value) { callback(value); } copy] autorelease];
}
id LegacyCompletionBlock(void *context, void (*callback)(void *))
{
    return [[^{ callback(context); } copy] autorelease];
}
void LegacyInvokeObject(void (^block)(id), id arg) { block(arg); }
void LegacyInvokeDisposition(void (^block)(NSInteger), NSInteger value) { block(value); }
void LegacyInvokeChallenge(void (^block)(NSInteger, id), NSInteger value, id credential) { block(value, credential); }
