#!/usr/bin/env python3
# Licensed to the .NET Foundation under one or more agreements.
# The .NET Foundation licenses this file to you under the MIT license.

"""检查最终 iOS 探针的架构、版本、动态依赖与已知新系统入口。"""

import argparse
import json
from pathlib import Path
import re
import subprocess
import struct


def output(*command):
    return subprocess.check_output(command, text=True)


def audit_thumb(binary, commands, symbols):
    # Match final ARMv7 code addresses independently of the builder using
    # Apple's nm and segment offsets from otool, including signed IPA slices.
    thumb = {int(line[:8], 16) for line in symbols.splitlines() if ' [Thumb] ' in line}
    segments = {name: (int(vm, 16), int(offset), int(size))
                for name, vm, offset, size in re.findall(
                    r'cmd LC_SEGMENT\s+cmdsize \d+\s+segname (\S+)\s+vmaddr (0x\w+)\s+vmsize \S+\s+fileoff (\d+)\s+filesize (\d+)', commands)}
    entry = segments['__TEXT'][0] + int(re.search(r'cmd LC_MAIN\s+cmdsize \d+\s+entryoff (\d+)', commands)[1])
    base, offset, size = segments['__DATA']
    table = output('xcrun', 'llvm-objdump', '--macho', '--rebase', str(binary))
    image = binary.read_bytes()
    missing, functions, constructors = [], 0, 0
    if entry in thumb:
        missing.append('LC_MAIN')
    for line in table.splitlines():
        if not line.startswith('__DATA ') or not line.rstrip().endswith('pointer'):
            continue
        _, section, address, _ = line.split()
        index = int(address, 16) - base
        if index < 0 or index + 4 > size:
            raise ValueError(f'Rebase outside data segment at {address}')
        target, = struct.unpack_from('<I', image, offset + index)
        if (target & ~1) not in thumb:
            continue
        functions += 1
        constructors += section == '__mod_init_func'
        if not target & 1:
            missing.append(address)
    return {'entry': hex(entry), 'pointer_count': functions, 'initializers': constructors,
            'missing_count': len(missing), 'first_missing': missing[:8],
            'passed': bool(thumb) and functions > 0 and not missing}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arch", choices=["arm64", "arm"], default="arm64")
    parser.add_argument("--binary", required=True, type=Path, help="检查指定程序，而非默认探针")
    parser.add_argument("--report", type=Path, help="JSON 检查结果路径")
    parser.add_argument("--symbols-binary", type=Path, help="去符号前的同 UUID 程序，用于核对运行时全局符号")
    args = parser.parse_args()
    binary = args.binary.expanduser().resolve(strict=True)
    architecture = output("xcrun", "lipo", "-archs", str(binary)).strip()
    commands = output("xcrun", "otool", "-l", str(binary))
    imports = output("xcrun", "nm", "-u", str(binary))
    dependencies = output("xcrun", "otool", "-L", str(binary))
    versions = re.findall(r"cmd LC_VERSION_MIN_IPHONEOS\s+cmdsize \d+\s+version ([\d.]+)\s+sdk ([\d.]+)", commands)
    forbidden = [
        "tlv_bootstrap", "tlv_atexit", "cxa_thread_atexit", "clock_gettime",
        "CCRandomGenerateBytes", "thread_get_register_pointer_values", "aligned_alloc",
        "os_unfair_lock", "getentropy", "chkstk_darwin", "swift",
    ]
    suspect_imports = sorted({line.strip() for line in imports.splitlines()
                              if any(name in line for name in forbidden)})
    suspect_libraries = [line.strip() for line in dependencies.splitlines()[1:]
                         if any(name in line for name in ["CryptoKit.framework", "Network.framework", "libswift"])]
    tls_sections = re.findall(r"sectname (__thread\w+)", commands)
    binds = output("xcrun", "llvm-objdump", "--macho", "--bind", str(binary))
    readonly_binds = [line.strip() for line in binds.splitlines() if line.startswith(("__TEXT ", "__AOT "))]
    report = {
        "binary": str(binary), "architecture": architecture,
        "minimum_and_sdk": versions, "native_tls_sections": tls_sections,
        "suspect_imports": suspect_imports, "suspect_libraries": suspect_libraries,
        "readonly_segment_bindings": readonly_binds,
        "validation_scope": "static",
    }
    expected_architecture = "armv7" if args.arch == "arm" else "arm64"
    report["passed"] = architecture == expected_architecture and versions == [("7.0", "9.3")] and not (
        tls_sections or suspect_imports or suspect_libraries or readonly_binds)
    if args.symbols_binary:
        uuid_pattern = r"UUID: ([A-Fa-f0-9-]+)"
        binary_uuids = re.findall(uuid_pattern, output("xcrun", "dwarfdump", "--uuid", str(binary)))
        symbols_uuids = re.findall(uuid_pattern, output("xcrun", "dwarfdump", "--uuid", str(args.symbols_binary)))
        report["symbols_uuid_matches"] = bool(binary_uuids) and binary_uuids == symbols_uuids
        report["passed"] &= report["symbols_uuid_matches"]
    if args.arch == "arm":
        dwarf_sections = re.findall(r"sectname __aot_eh_frame\s+segname __TEXT\s+addr (0x[0-9a-fA-F]+)\s+size (0x[0-9a-fA-F]+)", commands)
        report["managed_dwarf_sections"] = dwarf_sections
        report["passed"] &= len(dwarf_sections) == 1 and int(dwarf_sections[0][1], 16) > 0
        symbols_binary = args.symbols_binary or binary
        symbols = output("xcrun", "nm", "-m", str(symbols_binary))
        report["thumb"] = audit_thumb(binary, commands, symbols)
        report["passed"] &= report["thumb"]["passed"]
        runtime_globals = [line for line in symbols.splitlines()
                           if line.endswith((" ___security_cookie", " _RhpTrapThreads"))]
        # Either counter may be dead-stripped in an application. Verify each
        # one remaining in the linked image, where final alignment matters.
        counters = [line for line in symbols.splitlines()
                    if line.endswith(("s_DeadThreadsNonAllocBytesE", "RhGetTotalAllocatedBytesE14high_watermark"))]
        report["gc_atomic_counters"] = counters
        report["passed"] &= all(int(line.split()[0], 16) % 8 == 0 for line in counters)
        report["runtime_globals"] = runtime_globals
        report["passed"] &= len(runtime_globals) == 2 and all("weak" not in line for line in runtime_globals)
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["passed"]:
        raise SystemExit(1)
    print("通过静态检查；这不代替真实 iOS 7 设备验证。")


if __name__ == "__main__":
    main()
