#!/usr/bin/env python3
# Licensed to the .NET Foundation under one or more agreements.
# The .NET Foundation licenses this file to you under the MIT license.

"""Check the linked Thumb interface dispatch leaf on cache hit and miss."""

import argparse
from pathlib import Path
import re
import struct
import subprocess

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_LR,
                               UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_CPSR)


def check(binary, require_far):
    def output(*args):
        return subprocess.check_output(['xcrun', *args, binary], text=True)

    if output('lipo', '-archs').strip() != 'armv7':
        raise ValueError('Provide a single unstripped armv7 slice')
    symbols = {name: int(value, 16) for value, name in re.findall(
        r'^([0-9a-f]+) . (_RhpDispatchResolve|_RhpResolveInterfaceMethod)$', output('nm'), re.M)}
    start = symbols['_RhpDispatchResolve']
    target = symbols['_RhpResolveInterfaceMethod']
    if require_far and abs(target - start) < (1 << 24) + 64:
        raise ValueError('Use a reference app with an out-of-range resolver')

    # Use the actual linked code and dyld pointer slots from the unsigned image.
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    segments = re.findall(
        r'cmd LC_SEGMENT\s+cmdsize \d+\s+segname (__TEXT|__DATA|__AOT)\s+vmaddr (0x\w+)\s+vmsize (0x\w+)\s+fileoff (\d+)\s+filesize (\d+)',
        output('otool', '-l'))
    with binary.open('rb') as image:
        for name, address, size, offset, length in segments:
            base = int(address, 16)
            cpu.mem_map(base, int(size, 16))
            if name != '__AOT':
                image.seek(int(offset))
                cpu.mem_write(base, image.read(int(length)))

    obj, cell, stack, caller = 0x20000000, 0x20000010, 0x20001000, 0x20000201
    method_table, cached = 0x12340000, 0x10001
    cpu.mem_map(obj, 0x1000)
    cpu.mem_write(obj, struct.pack('<I', method_table))
    registers = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_LR]
    for hit in [True, False]:
        cpu.mem_write(cell, struct.pack('<II', method_table if hit else 0, cached))
        for reg, value in zip(registers, [obj, cell, stack, caller]):
            cpu.reg_write(reg, value)
        stop = caller & ~1 if hit else target
        cpu.emu_start(start | 1, stop, count=20)
        actual = [cpu.reg_read(reg) for reg in registers + [UC_ARM_REG_PC]]
        if actual != [cached if hit else obj, cell, stack, caller, stop] or not cpu.reg_read(UC_ARM_REG_CPSR) & 0x20:
            raise ValueError(f'Invalid dispatch, cache hit={hit}, registers={list(map(hex, actual))}')
    print(f'PASS Thumb dispatch cache hit and miss, resolver distance {target - start} bytes')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('--require-far', action='store_true')
    args = parser.parse_args()
    check(args.binary, args.require_far)
