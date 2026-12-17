"""Read enum constants with each target's Clang, without executing a cross-compiled binary."""
from collections import defaultdict
import re
import subprocess
from surface import TARGETS

UNDERLYING = {'NSInteger': 'long', 'NSUInteger': 'ulong', 'uint64_t': 'ulong', 'unsigned int': 'uint', 'uint32_t': 'uint'}


def evaluate(imports, identifiers, rid, *, minimums=None):
    sdk, triple = TARGETS[rid]
    sysroot = subprocess.check_output(['xcrun', '--sdk', sdk, '--show-sdk-path'], text=True).strip()
    # An enum can be newer than the deployment target. Annotate only its
    # probe so Clang still rejects a stale minimum or an unguarded reference.
    decls = []
    for name in identifiers:
        version = (minimums or {}).get(name)
        if version is not None and not re.fullmatch(r'[0-9]+\.[0-9]+(?:\.[0-9]+)?', version):
            raise ValueError(f'Invalid visionOS enum availability for {name}: {version}')
        guard = f' API_AVAILABLE(visionos({version}))' if version is not None else ''
        decls.append(f'const unsigned long long NAEnum_{name}{guard} = (unsigned long long){name};')
    probe = '\n'.join([*imports, *decls]) + '\n'
    ir = subprocess.run(['xcrun', 'clang', '-target', triple, '-isysroot', sysroot, '-x', 'objective-c',
                         '-fobjc-arc', '-fblocks', '-Werror=unguarded-availability', '-Werror=deprecated-declarations',
                         '-S', '-emit-llvm', '-o', '-', '-'], input=probe, stdout=subprocess.PIPE, text=True, check=True)
    result = {k: int(v) for k, v in re.findall(r'^@NAEnum_(\w+) = .*?constant i64 (-?\d+)', ir.stdout, re.M)}
    if set(result) != set(identifiers):
        raise ValueError(f'Missing Clang enum values: {set(identifiers) - result.keys()}')
    return result


def emit(inventories, classes, known, imports, managed, *, swift_enums=()):
    # Swift-only adapters may reference UIKit enums absent from the selected
    # Objective-C signatures. Still derive the raw values on both targets.
    used = set(swift_enums)
    for rows in inventories.values():
        for row in rows:
            if row['status'] == 'available' and row['name'].partition('.')[0] in classes:
                used.update(re.findall(r'\w+', row['declaration']))
    enums, members, strings = {}, defaultdict(set), set()
    for module, rows in inventories.items():
        for row in rows:
            if row['status'] != 'available':
                continue
            name, _, field = row['name'].partition('.')
            if name not in used or name in known:
                continue
            if row['kind'] == 'typealias' and re.fullmatch(r'typedef NSString \* \w+;', row['declaration']):
                strings.add(name)
            elif row['kind'] == 'enum':
                base = row['declaration'].partition(':')[2].strip(' ;')
                if base in UNDERLYING:
                    enums[name] = (module, UNDERLYING[base])
            elif row['kind'] == 'enum.case' and re.fullmatch(r'[A-Za-z]\w*', field):
                members[name].add(field)
    identifiers = sorted({field for name in enums for field in members[name]})
    values = None
    for rid in TARGETS:
        actual = evaluate(imports, identifiers, rid)
        if values is not None and values != actual:
            raise ValueError('Device and simulator enum constants differ')
        values = actual
    for name, (module, base) in sorted(enums.items()):
        if not members[name]:
            continue
        attributes = '[global::System.Flags] ' if name == 'MTLTextureUsage' else ''
        managed.append(f'namespace {module} {{ {attributes}public enum {name} : {base} {{')
        for field in sorted(members[name]):
            suffix = field.removeprefix('k' + name if name == 'CGImagePropertyOrientation' else name)
            member = suffix if suffix and suffix[0].isupper() and suffix != name and suffix not in members[name] else field
            if name == 'UIKeyboardType':
                member = {'URL': 'Url', 'ASCIICapableNumberPad': 'AsciiCapableNumberPad'}.get(member, member)
            if name == 'MTLTextureType':
                member = 'k' + suffix
            if name == 'MTLPixelFormat':
                member = {'BC6H_RGBUfloat': 'BC6H_RGBUFloat', 'BC1_RGBA': 'BC1RGBA',
                          'BC2_RGBA': 'BC2RGBA', 'BC3_RGBA': 'BC3RGBA'}.get(member, member)
            if name == 'MTLVertexFormat':
                member = {'UChar4Normalized_BGRA': 'UChar4NormalizedBgra',
                          'FloatRGB9E5': 'FloatRgb9E5'}.get(member, member)
            number = values[field]
            if base == 'ulong':
                number %= 1 << 64
            elif base == 'uint':
                number %= 1 << 32
            managed.append(f'    {member} = {number},')
        managed.append('} }')
        known[name] = name
    missing = set(swift_enums) - known.keys()
    if missing:
        raise ValueError(f'Missing required Swift adapter enums: {sorted(missing)}')
    for name in strings:
        known[name] = 'string'
    print(f'Read {len(identifiers)} constants from both Apple SDKs and resolved {len(strings)} string aliases')
