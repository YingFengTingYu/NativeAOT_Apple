#!/usr/bin/env python3
# Licensed to the .NET Foundation under one or more agreements.
# The .NET Foundation licenses this file to you under the MIT license.

"""Exercise the linked ARMv7 delegate slots up to the first instruction of RhCommonStub."""

import argparse
from pathlib import Path
import re
import struct
import subprocess

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                               UC_ARM_REG_R12, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC,
                               UC_ARM_REG_CPSR)


def check(binary):
    def output(*args):
        return subprocess.check_output(["xcrun", *args, binary], text=True)

    if output("lipo", "-archs").strip() != "armv7":
        raise ValueError("Provide a single unstripped armv7 slice")
    symbols = {name: int(value, 16) for value, name in re.findall(
        r"^([0-9a-f]+) . (_ThunkPool|_RhCommonStub)$", output("nm"), re.M)}
    text, offset = re.search(
        r"cmd LC_SEGMENT\s+cmdsize \d+\s+segname __TEXT\s+vmaddr (0x\w+)\s+vmsize \S+\s+fileoff (\d+)",
        output("otool", "-l")).groups()
    template = symbols["_ThunkPool"] - int(text, 16) + int(offset)
    common = symbols["_RhCommonStub"]
    block = 0x4000
    base = 0x12000000
    # Model the two remapped code blocks, two data blocks and a separate stack.
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(base, 5 * block)
    with binary.open("rb") as image:
        image.seek(template)
        cpu.mem_write(base, image.read(2 * block))

    registers = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                 UC_ARM_REG_LR, UC_ARM_REG_SP]
    # Same soft-float argument placement as LegacyIOS_InvokeOddDouble(1, 2.5, 7).
    arguments = [1, 0, 0x40040000, 7, 0x100001, base + 5 * block]
    for index in range(2):
        code = base + index * block
        data = code + 2 * block
        cpu.mem_write(data + block - 4, struct.pack("<I", common | 1))
        for slot in range(block // 32):
            for register, value in zip(registers, arguments):
                cpu.reg_write(register, value)
            cpu.reg_write(UC_ARM_REG_R12, code + slot * 32 + 1)
            cpu.emu_start(code + slot * 32 + 1, common, count=16)
            actual = [cpu.reg_read(r) for r in registers + [UC_ARM_REG_PC, UC_ARM_REG_R12]]
            expected = arguments + [common, data + slot * 8]
            if actual != expected or not (cpu.reg_read(UC_ARM_REG_CPSR) & 0x20):
                raise ValueError(f"Block {index}, slot {slot}: got {list(map(hex, actual))}, "
                                 f"expected {list(map(hex, expected))} in Thumb mode")
    print("PASS 1024 ARMv7 delegate slots, caller registers and context pointers")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    check(parser.parse_args().binary)
