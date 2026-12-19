// Link against the production minipal query with a controlled Darwin sysctl.
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include <minipal/cpufeatures.h>

static int modern, alternate, lse;
int legacy_test_sysctlbyname(const char* name, void* value, size_t* length, void* input, size_t size)
{
    int answer = -1;
    if (!strcmp(name, "hw.optional.AdvSIMD")) answer = modern;
    if (!strcmp(name, "hw.optional.arm.AdvSIMD")) answer = alternate;
    if (!strcmp(name, "hw.optional.arm.FEAT_LSE")) answer = lse;
    if (answer < 0) return -1;
    assert(*length >= sizeof(int));
    memcpy(value, &answer, sizeof(int));
    *length = sizeof(int);
    return 0;
}

int main(void)
{
    modern = alternate = lse = -1;
    assert(minipal_getcpufeatures() == 0);
    alternate = 0;
    assert(minipal_getcpufeatures() & IntrinsicConstants_Invalid);
    alternate = 1;
    assert(minipal_getcpufeatures() == 0);
    modern = 0;
    assert(minipal_getcpufeatures() & IntrinsicConstants_Invalid);
    modern = lse = 1;
    assert(minipal_getcpufeatures() == ARM64IntrinsicConstants_Atomics);
    puts("PASS missing, negative and present iOS CPU queries and optional LSE");
}
