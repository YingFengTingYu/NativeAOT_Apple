"""Use one managed surface where separate Swift SDKs export different overloads."""
import json
from symbols import Target, TARGETS


def signatures(rows):
    result = {}
    for row in rows:
        if row['status'] not in ('available', 'introduced-later'):
            continue
        value = tuple(row.get(k) for k in ('name', 'declaration', 'kind', 'status', 'introduced', 'result',
                                           'parameters', 'generic', 'async', 'throws'))
        key = row['id']
        # A Clang selector can expose both async and completion-handler forms.
        result.setdefault(key, set()).add(json.dumps(value, sort_keys=True))
    return result


def matching(left, right):
    a, b = signatures(left), signatures(right)
    return {key for key in a.keys() & b.keys() if a[key] == b[key]}


def differences(left, right):
    # Retain every imported form. Restrict the list to public, eligible signatures.
    a, b = signatures(left), signatures(right)
    notes = {}
    for key in a.keys() | b.keys():
        current, peer = a.get(key, set()), b.get(key, set())
        if current != peer or len(current) > 1:
            issue = ('overloads' if current == peer else 'signature' if current and peer
                     else 'current-only' if current else 'other-only')
            notes[key] = dict(reason=issue, current=sorted(json.loads(s)[1] for s in current),
                              other=sorted(json.loads(s)[1] for s in peer))
    return notes


def paired(target, name, rows, reports=None):
    rid, = [rid for rid in TARGETS if rid != target.rid]
    other = Target(rid, target.minimum)
    if other.sdk_version != target.sdk_version:
        raise ValueError('Target SDK versions differ for ' + name)
    peer = other.inspect(name)
    if reports is not None:
        reports[name] = dict(current=target.rid, other=rid, declarations=differences(rows, peer))
    return matching(rows, peer)


def missing_reason(key, differences):
    # Coverage also indexes cross-module extensions. A member that never
    # entered the primary-module comparison is not a target conflict.
    if differences.get(key, {}).get('reason') in ('current-only', 'signature'):
        return 'different-target-declaration'
    return 'outside-primary-module'


def bridge_target(target, work, rows):
    """Recreate the same SDK header imports for compilation and SIL checks."""
    import re
    from copy import copy
    if any('spatialInit' in r for r in rows):
        import spatial_storage
        target = spatial_storage.bridge_target(target, work, rows)
    macros = [r for r in rows if 'nativeConstant' in r]
    if not macros:
        return target
    folder = work / 'sdk-constants'
    folder.mkdir(exist_ok=True)
    (folder / 'module.modulemap').write_text('module VSBSDKConstants { header "Macros.h" export * }\n')
    header = ['#include <dispatch/dispatch.h>', '#include <stdint.h>']
    if any(r['module'] == 'Foundation' for r in macros):
        header.append('#include <Foundation/Foundation.h>')
    if any(r['module'] == 'Metal' for r in macros):
        header.append('#include <Metal/Metal.h>')
    for row in macros:
        name = row['name']
        if (row['module'] == 'Foundation' and name == 'NSNotFound'
                and row['id'] == 'c:@NSNotFound' and row['nativeConstant'] == 'Int'):
            header.append('_Static_assert(NSNotFound == INTPTR_MAX, "NSNotFound changed");')
            header.append('static inline intptr_t vsb_NSNotFound(void) { return NSNotFound; }')
            continue
        if (row['module'] == 'Metal' and name in ('MTLAttributeStrideStatic', 'MTLBufferLayoutStrideDynamic')
                and row['id'] == 'c:@' + name and row['nativeConstant'] == 'UInt'):
            header.append(f'_Static_assert({name} == UINTPTR_MAX, "{name} changed");')
            header.append(f'static inline uintptr_t vsb_{name}(void) {{ return {name}; }}')
            continue
        if (row['module'] != 'Dispatch' or not re.fullmatch(r'DISPATCH_[A-Z0-9_]+', name)
                or row['id'] != 'c:@macro@' + name):
            raise ValueError('Unexpected Dispatch macro ' + name)
        typ = {'Int32': 'int32_t', 'UInt32': 'uint32_t', 'UInt64': 'uint64_t'}[row['nativeConstant']]
        header.append(f'_Static_assert(({typ})({name}) == ({name}), "{name} loses bits");')
        header.append(f'static inline {typ} vsb_{name}(void) {{ return ({typ})({name}); }}')
    (folder / 'Macros.h').write_text('\n'.join(header) + '\n')
    result = copy(target)
    result.flags = [*target.flags, '-I', folder]
    return result
