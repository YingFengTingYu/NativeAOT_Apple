// Generated typed Objective-C dispatch. Never unwind an NSException through a managed frame.
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <objc/message.h>
#include <string.h>
typedef struct { double x,y,z; } LegacyAcceleration;
char *ILegacy_Acceleration_objc_msgSend(id self, SEL cmd, LegacyAcceleration *result) {
    @try {
        if (!self) { *result = (LegacyAcceleration){0}; return NULL; }
#if defined(__arm__)
        ((void (*)(LegacyAcceleration *, id, SEL))objc_msgSend_stret)(result, self, cmd);
#else
        *result = ((LegacyAcceleration (*)(id, SEL))objc_msgSend)(self, cmd);
#endif
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_CGPoint_objc_msgSend_IntPtr(id self, SEL cmd, intptr_t x0, CGPoint *result) {
    @try {
        if (!self) { *result = (CGPoint){0}; return NULL; }
#if defined(__arm__)
        ((void (*)(CGPoint *, id, SEL, intptr_t))objc_msgSend_stret)(result, self, cmd, x0);
#else
        *result = ((CGPoint (*)(id, SEL, intptr_t))objc_msgSend)(self, cmd, x0);
#endif
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_CGRect_objc_msgSend(id self, SEL cmd, CGRect *result) {
    @try {
        if (!self) { *result = (CGRect){0}; return NULL; }
#if defined(__arm__)
        ((void (*)(CGRect *, id, SEL))objc_msgSend_stret)(result, self, cmd);
#else
        *result = ((CGRect (*)(id, SEL))objc_msgSend)(self, cmd);
#endif
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_CGRect_objc_msgSend_CGRect_IntPtr(id self, SEL cmd, CGRect x0, intptr_t x1, CGRect *result) {
    @try {
        if (!self) { *result = (CGRect){0}; return NULL; }
#if defined(__arm__)
        ((void (*)(CGRect *, id, SEL, CGRect, intptr_t))objc_msgSend_stret)(result, self, cmd, x0, x1);
#else
        *result = ((CGRect (*)(id, SEL, CGRect, intptr_t))objc_msgSend)(self, cmd, x0, x1);
#endif
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_Double_objc_msgSend(id self, SEL cmd, double *result) {
    @try {
        if (!self) { *result = (double){0}; return NULL; }
        *result = ((double (*)(id, SEL))objc_msgSend)(self, cmd);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_Double_objc_msgSend_IntPtr(id self, SEL cmd, intptr_t x0, double *result) {
    @try {
        if (!self) { *result = (double){0}; return NULL; }
        *result = ((double (*)(id, SEL, intptr_t))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_Int64_objc_msgSend(id self, SEL cmd, int64_t *result) {
    @try {
        if (!self) { *result = (int64_t){0}; return NULL; }
        *result = ((int64_t (*)(id, SEL))objc_msgSend)(self, cmd);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_IntPtr_objc_msgSend(id self, SEL cmd, intptr_t *result) {
    @try {
        if (!self) { *result = (intptr_t){0}; return NULL; }
        *result = ((intptr_t (*)(id, SEL))objc_msgSend)(self, cmd);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_IntPtr_objc_msgSend_CGRect(id self, SEL cmd, CGRect x0, intptr_t *result) {
    @try {
        if (!self) { *result = (intptr_t){0}; return NULL; }
        *result = ((intptr_t (*)(id, SEL, CGRect))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_IntPtr_objc_msgSend_CGRect_IntPtr(id self, SEL cmd, CGRect x0, intptr_t x1, intptr_t *result) {
    @try {
        if (!self) { *result = (intptr_t){0}; return NULL; }
        *result = ((intptr_t (*)(id, SEL, CGRect, intptr_t))objc_msgSend)(self, cmd, x0, x1);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_IntPtr_objc_msgSend_Double(id self, SEL cmd, double x0, intptr_t *result) {
    @try {
        if (!self) { *result = (intptr_t){0}; return NULL; }
        *result = ((intptr_t (*)(id, SEL, double))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_IntPtr_objc_msgSend_IntPtr(id self, SEL cmd, intptr_t x0, intptr_t *result) {
    @try {
        if (!self) { *result = (intptr_t){0}; return NULL; }
        *result = ((intptr_t (*)(id, SEL, intptr_t))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_IntPtr_objc_msgSend_IntPtr_IntPtr(id self, SEL cmd, intptr_t x0, intptr_t x1, intptr_t *result) {
    @try {
        if (!self) { *result = (intptr_t){0}; return NULL; }
        *result = ((intptr_t (*)(id, SEL, intptr_t, intptr_t))objc_msgSend)(self, cmd, x0, x1);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_IntPtr_objc_msgSend_IntPtr_IntPtr_IntPtr(id self, SEL cmd, intptr_t x0, intptr_t x1, intptr_t x2, intptr_t *result) {
    @try {
        if (!self) { *result = (intptr_t){0}; return NULL; }
        *result = ((intptr_t (*)(id, SEL, intptr_t, intptr_t, intptr_t))objc_msgSend)(self, cmd, x0, x1, x2);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_IntPtr_objc_msgSend_IntPtr_UIntPtr(id self, SEL cmd, intptr_t x0, uintptr_t x1, intptr_t *result) {
    @try {
        if (!self) { *result = (intptr_t){0}; return NULL; }
        *result = ((intptr_t (*)(id, SEL, intptr_t, uintptr_t))objc_msgSend)(self, cmd, x0, x1);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_IntPtr_objc_msgSend_UIntPtr(id self, SEL cmd, uintptr_t x0, intptr_t *result) {
    @try {
        if (!self) { *result = (intptr_t){0}; return NULL; }
        *result = ((intptr_t (*)(id, SEL, uintptr_t))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_IntPtr_objc_msgSend_UIntPtr_IntPtr(id self, SEL cmd, uintptr_t x0, intptr_t x1, intptr_t *result) {
    @try {
        if (!self) { *result = (intptr_t){0}; return NULL; }
        *result = ((intptr_t (*)(id, SEL, uintptr_t, intptr_t))objc_msgSend)(self, cmd, x0, x1);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_IntPtr_objc_msgSend_byte(id self, SEL cmd, uint8_t x0, intptr_t *result) {
    @try {
        if (!self) { *result = (intptr_t){0}; return NULL; }
        *result = ((intptr_t (*)(id, SEL, uint8_t))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_IntPtr_objc_msgSend_nfloat(id self, SEL cmd, CGFloat x0, intptr_t *result) {
    @try {
        if (!self) { *result = (intptr_t){0}; return NULL; }
        *result = ((intptr_t (*)(id, SEL, CGFloat))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_NSRange_objc_msgSend(id self, SEL cmd, NSRange *result) {
    @try {
        if (!self) { *result = (NSRange){0}; return NULL; }
#if defined(__arm__)
        ((void (*)(NSRange *, id, SEL))objc_msgSend_stret)(result, self, cmd);
#else
        *result = ((NSRange (*)(id, SEL))objc_msgSend)(self, cmd);
#endif
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_UInt64_objc_msgSend(id self, SEL cmd, uint64_t *result) {
    @try {
        if (!self) { *result = (uint64_t){0}; return NULL; }
        *result = ((uint64_t (*)(id, SEL))objc_msgSend)(self, cmd);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_UIntPtr_objc_msgSend(id self, SEL cmd, uintptr_t *result) {
    @try {
        if (!self) { *result = (uintptr_t){0}; return NULL; }
        *result = ((uintptr_t (*)(id, SEL))objc_msgSend)(self, cmd);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_byte_objc_msgSend(id self, SEL cmd, uint8_t *result) {
    @try {
        if (!self) { *result = (uint8_t){0}; return NULL; }
        *result = ((uint8_t (*)(id, SEL))objc_msgSend)(self, cmd);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_byte_objc_msgSend_IntPtr(id self, SEL cmd, intptr_t x0, uint8_t *result) {
    @try {
        if (!self) { *result = (uint8_t){0}; return NULL; }
        *result = ((uint8_t (*)(id, SEL, intptr_t))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_byte_objc_msgSend_IntPtr_IntPtr_IntPtr(id self, SEL cmd, intptr_t x0, intptr_t x1, intptr_t x2, uint8_t *result) {
    @try {
        if (!self) { *result = (uint8_t){0}; return NULL; }
        *result = ((uint8_t (*)(id, SEL, intptr_t, intptr_t, intptr_t))objc_msgSend)(self, cmd, x0, x1, x2);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_byte_objc_msgSend_IntPtr_UIntPtr_IntPtr(id self, SEL cmd, intptr_t x0, uintptr_t x1, intptr_t x2, uint8_t *result) {
    @try {
        if (!self) { *result = (uint8_t){0}; return NULL; }
        *result = ((uint8_t (*)(id, SEL, intptr_t, uintptr_t, intptr_t))objc_msgSend)(self, cmd, x0, x1, x2);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_byte_objc_msgSend_byte_IntPtr(id self, SEL cmd, uint8_t x0, intptr_t x1, uint8_t *result) {
    @try {
        if (!self) { *result = (uint8_t){0}; return NULL; }
        *result = ((uint8_t (*)(id, SEL, uint8_t, intptr_t))objc_msgSend)(self, cmd, x0, x1);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_float_objc_msgSend(id self, SEL cmd, float *result) {
    @try {
        if (!self) { *result = (float){0}; return NULL; }
        *result = ((float (*)(id, SEL))objc_msgSend)(self, cmd);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_nfloat_objc_msgSend(id self, SEL cmd, CGFloat *result) {
    @try {
        if (!self) { *result = (CGFloat){0}; return NULL; }
        *result = ((CGFloat (*)(id, SEL))objc_msgSend)(self, cmd);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend(id self, SEL cmd) {
    @try {
        ((void (*)(id, SEL))objc_msgSend)(self, cmd);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend_CGRect(id self, SEL cmd, CGRect x0) {
    @try {
        ((void (*)(id, SEL, CGRect))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend_Double(id self, SEL cmd, double x0) {
    @try {
        ((void (*)(id, SEL, double))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend_Double_IntPtr(id self, SEL cmd, double x0, intptr_t x1) {
    @try {
        ((void (*)(id, SEL, double, intptr_t))objc_msgSend)(self, cmd, x0, x1);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend_IntPtr(id self, SEL cmd, intptr_t x0) {
    @try {
        ((void (*)(id, SEL, intptr_t))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend_IntPtr_IntPtr(id self, SEL cmd, intptr_t x0, intptr_t x1) {
    @try {
        ((void (*)(id, SEL, intptr_t, intptr_t))objc_msgSend)(self, cmd, x0, x1);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend_IntPtr_IntPtr_Double(id self, SEL cmd, intptr_t x0, intptr_t x1, double x2) {
    @try {
        ((void (*)(id, SEL, intptr_t, intptr_t, double))objc_msgSend)(self, cmd, x0, x1, x2);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend_IntPtr_IntPtr_IntPtr_IntPtr(id self, SEL cmd, intptr_t x0, intptr_t x1, intptr_t x2, intptr_t x3) {
    @try {
        ((void (*)(id, SEL, intptr_t, intptr_t, intptr_t, intptr_t))objc_msgSend)(self, cmd, x0, x1, x2, x3);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend_IntPtr_IntPtr_byte(id self, SEL cmd, intptr_t x0, intptr_t x1, uint8_t x2) {
    @try {
        ((void (*)(id, SEL, intptr_t, intptr_t, uint8_t))objc_msgSend)(self, cmd, x0, x1, x2);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend_IntPtr_byte_IntPtr(id self, SEL cmd, intptr_t x0, uint8_t x1, intptr_t x2) {
    @try {
        ((void (*)(id, SEL, intptr_t, uint8_t, intptr_t))objc_msgSend)(self, cmd, x0, x1, x2);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend_NSRange(id self, SEL cmd, NSRange x0) {
    @try {
        ((void (*)(id, SEL, NSRange))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend_UInt64(id self, SEL cmd, uint64_t x0) {
    @try {
        ((void (*)(id, SEL, uint64_t))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend_UIntPtr(id self, SEL cmd, uintptr_t x0) {
    @try {
        ((void (*)(id, SEL, uintptr_t))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend_byte(id self, SEL cmd, uint8_t x0) {
    @try {
        ((void (*)(id, SEL, uint8_t))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend_byte_IntPtr(id self, SEL cmd, uint8_t x0, intptr_t x1) {
    @try {
        ((void (*)(id, SEL, uint8_t, intptr_t))objc_msgSend)(self, cmd, x0, x1);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend_float(id self, SEL cmd, float x0) {
    @try {
        ((void (*)(id, SEL, float))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend_int(id self, SEL cmd, int32_t x0) {
    @try {
        ((void (*)(id, SEL, int32_t))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
char *ILegacy_void_objc_msgSend_nfloat(id self, SEL cmd, CGFloat x0) {
    @try {
        ((void (*)(id, SEL, CGFloat))objc_msgSend)(self, cmd, x0);
        return NULL;
    } @catch (NSException *e) { return strdup(e.reason.UTF8String ?: "NSException"); }
}
