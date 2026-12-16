#!/usr/bin/env python3
"""Generate typed, non-reflective C# and Objective-C bindings from the selected SDK."""
from collections import defaultdict
import json
import re

from surface import extract, HERE, OUTPUT
import enums
from lifecycle import DELEGATES

TYPES = json.loads((HERE / 'types.json').read_text())
MODULES = TYPES['frameworks']
CLASSES = {name for classes in MODULES.values() for name in classes}
OBJECTS = CLASSES | {'ObjCClass', 'NSObject'}
VALUES = {'id': 'NSObject', 'SEL': 'ObjCSelector', 'Class': 'ObjCClass', 'void': 'void', 'BOOL': 'bool', 'NSInteger': 'nint', 'NSUInteger': 'nuint', 'int': 'int',
          'CGFloat': 'double', 'float': 'float', 'double': 'double', 'NSTimeInterval': 'double',
          'CFTimeInterval': 'double', 'UIWindowLevel': 'double', 'UILayoutPriority': 'float'}
for name in ('CGPoint CGSize CGRect UIEdgeInsets NSTextAlignment UILayoutConstraintAxis UIStackViewDistribution '
             'UIStackViewAlignment UISceneActivationState UIUserInterfaceStyle UIViewContentMode '
             'UIControlState UIControlEvents UIViewAutoresizing UIWindowSceneResizingRestrictions').split():
    VALUES[name] = name


def pascal(name):
    return name[:1].upper() + name[1:]


def binding_type(objc):
    if objc in ('NSArray<id> *', 'NSSet<id> *', 'NSArray *', 'NSSet *'):
        return 'NSObject[]'
    collection = re.fullmatch(r'NS(Array|Set)<(?:__kindof )?(\w+) \*> \*', objc)
    if collection:
        element = collection[2]
        if element == 'NSString':
            return 'string[]'
        if element in CLASSES:
            return element + '[]'
        return None
    if re.fullmatch(r'NSDictionary<(?:NSString \*|id|\w+Key),\s*id> \*', objc):
        return 'NSDictionary'
    if objc in VALUES:
        return VALUES[objc]
    if objc == 'NSString *':
        return 'string'
    if objc.endswith(' *') and objc[:-2] in CLASSES:
        return objc[:-2]
    return None


def guards(row):
    if row['status'] != 'introduced-later':
        return '', ''
    version = row['introduced']
    if not re.fullmatch(r'\d+\.\d+\.\d+', version) or version == '0.0.0':
        raise ValueError(f'Missing version for {row["name"]}')
    check = f'global::VisionOS.Platform.Require({version.replace(".", ", ")}); '
    return version, check


def protect(body, version, result):
    if not version:
        return body
    fallback = 'return;' if result == 'void' else f'return ({result}){{0}};'
    return f'if (@available(visionOS {version}, *)) {{ {body} }} {fallback}'


def bridge(owner, suffix, static, expression, result, parameters, native, managed, initializer=False, row=None):
    symbol = f'NA_{owner}_{suffix}'
    args, call, declaration, prepare, casts = [], [], [], [], []
    version, check = guards(row)

    def argument(objc, name, is_object):
        # A version guard in the body cannot protect a newer type in the C function signature.
        if version and is_object:
            args.append('id raw_' + name)
            casts.append(f'{objc} {name} = raw_{name}; ')
        else:
            args.append(objc + ' ' + name)

    if not static:
        argument(owner + ' *', 'obj', True)
        declaration.append('ObjCHandle obj')
        call.append('NativeHandle')
    for index, (objc, name) in enumerate(parameters):
        typ, arg = binding_type(objc), 'p' + str(index)
        argument('int' if typ == 'bool' else 'const char *' if typ == 'string' else objc, arg,
                 typ in OBJECTS or typ.endswith('[]'))
        signature = ('int' if typ == 'bool' else 'nint' if typ == 'ObjCSelector' else 'ObjCHandle' if typ in OBJECTS or typ.endswith('[]') else
                     '[MarshalAs(UnmanagedType.LPUTF8Str)] string?' if typ == 'string' else typ)
        declaration.append(signature + ' ' + arg)
        if typ.endswith('[]'):
            if initializer:
                raise ValueError('Collection initializers require a separate factory')
            is_set = 'true' if objc.startswith('NSSet') else 'false'
            local = 'collection' + str(index)
            prepare.append(f'using var {local} = WriteArray({name}, {is_set}); ')
            call.append(local + ' ?? ObjCHandle.Nil')
        elif typ == 'ObjCSelector':
            call.append(f'{name}?.Address ?? 0')
        elif initializer and typ in OBJECTS and name[1:] not in TYPES['nullableInitializerArguments'].get(row['name'], []):
            call.append(f'({name} ?? throw new ArgumentNullException(nameof({name}))).NativeHandle')
        else:
            call.append(f'HandleOf({name})' if typ in OBJECTS else f'{name} ? 1 : 0' if typ == 'bool' else name)
        replacement = f'({arg} ? @({arg}) : nil)' if typ == 'string' else arg
        expression = expression.replace('{' + str(index) + '}', replacement)
    invoke = f"{symbol}({', '.join(call)})"
    typ = binding_type(result)
    cresult, csresult = result, typ
    value = 'return ' + expression + ';'
    body = 'return ' + invoke + ';'
    if typ.endswith('[]'):
        cresult, csresult = 'const void *', 'nint'
        snapshot = f'[{expression} copy]' if result.startswith('NSArray') else f'[{expression} allObjects]'
        value = f'return CFBridgingRetain({snapshot});'
        element = typ[:-2]
        factory = 'ReadArrayString' if element == 'string' else f'static (a, i) => new {element}(NAArrayRetain(a, i))'
        body = f'return ReadArray<{element}>({invoke}, {factory});'
    elif typ == 'ObjCSelector':
        csresult = 'nint'
        body = f'var address = {invoke}; return address == 0 ? null : new ObjCSelector(address);'
    elif typ in OBJECTS:
        cresult, csresult = 'const void *', 'nint'
        value = f'return CFBridgingRetain({expression});'
        body = f'var address = {invoke}; return address == 0 ? null : new {typ}(address);'
    elif typ == 'string':
        cresult, csresult = 'char *', 'nint'
        value = f'const char *s = [{expression} UTF8String]; return s ? strdup(s) : NULL;'
        body = f'return ReadString({invoke});'
    elif typ == 'bool':
        cresult, csresult = 'int', 'int'
        body = f'return {invoke} != 0;'
    elif typ == 'void':
        value, body = expression + ';', invoke + ';'
    value = protect(''.join(casts) + value, version, cresult)
    body = check + ''.join(prepare) + body
    native.append(f"{cresult} {symbol}({', '.join(args) or 'void'}) {{ {value} }}")
    managed.append(f'    [DllImport("__Internal")] private static extern {csresult} {symbol}({", ".join(declaration)});')
    return invoke if initializer else body


def public_type(objc):
    typ = binding_type(objc)
    return typ + ('?' if typ in ('string', 'ObjCSelector') or typ in OBJECTS or typ.endswith('[]') else '')


def property_binding(row, native, managed, inherited):
    owner, name = row['name'].split('.')
    match = re.fullmatch(r'@property(?:\s*\(([^)]*)\))?\s+(.+?)\s+' + name + ';', row['declaration'])
    if not match:
        return False
    attrs, objc = match.groups()
    attrs = attrs or ''
    static = row['kind'] == 'type.property'
    # The property is visible in the symbol graph, but its getter is unavailable on XROS.
    if row['name'] == 'UIScrollView.scrollIndicatorInsets':
        return False
    if row['name'] == 'NSDate.timeIntervalSinceReferenceDate' and static:
        return False
    target = (owner if static else 'obj') + '.' + name
    # Weak Objective-C object properties are retained while making the managed snapshot.
    if 'weak' in attrs and binding_type(objc) not in OBJECTS:
        return False
    if binding_type(objc) in (None, 'void'):
        return False
    getter = bridge(owner, 'get_' + name, static, target, objc, [], native, managed, row=row)
    setter = ''
    if 'readonly' not in attrs:
        code = bridge(owner, 'set_' + name, static, target + ' = {0}', 'void', [(objc, 'value')], native, managed, row=row)
        setter = f' set {{ {code} }}'
    managed.append(f'    public {"new " if inherited else ""}{"static " if static else ""}{public_type(objc)} {pascal(name)} {{ get {{ {getter} }}{setter} }}')
    return True


def method_binding(row, native, managed, instance_selectors, inherited):
    owner, selector = row['name'].split('.')
    method = row['declaration']
    initializer = selector in TYPES['initializers'].get(owner, [])
    # Lifecycle and ARC method families need their own ownership model. Skip variadic,
    # block, pointer and other signatures until an explicit marshaller exists.
    if selector == 'init' and owner in TYPES['constructors'] and row['status'] == 'available':
        return method.startswith('- (instancetype)')
    if row['name'] == 'NSPredicate.predicateWithFormat:' and '...' in method:
        # Use Foundation's argument-array form rather than reading absent C varargs.
        managed.append('    public static NSPredicate? PredicateWithFormat(string? predicateFormat) => '
                       'PredicateWithFormatArgumentArray(predicateFormat, []);')
        managed.append('    public static NSPredicate? PredicateWithFormat(string? predicateFormat, params NSObject[] arguments) => '
                       'PredicateWithFormatArgumentArray(predicateFormat, arguments);')
        return True
    literal_format = row['name'].startswith('NSAttributedString.localizedAttributedStringWithFormat:') and '...' in method
    if not initializer and (re.match(r'^(init|alloc|new|copy|mutableCopy)(?:$|[^a-z])', selector)
            or selector in ('dealloc', 'retain', 'release', 'autorelease', 'retainCount')
            or ('...' in method and not literal_format) or not re.fullmatch(r'\w+(?::(?:\w+:)*)?', selector)):
        return False
    match = re.match(r'[+-] \(([^)]+)\)', method)
    if not match:
        return False
    result = match[1]
    if initializer and (not method.startswith('-') or result != 'instancetype' or not selector.startswith('initWith')):
        raise ValueError('Expected designated initializer: ' + method)
    if result == 'instancetype':
        result = owner + ' *'
    params = re.findall(r'(\w+):\(([^)]+)\) (\w+)', method)
    if (len(params) != selector.count(':') or not binding_type(result)
            or any(binding_type(ty) in (None, 'void') for _, ty, _ in params)):
        return False
    args, used = [], {'address'}
    for key, ty, name in params:
        candidate = name
        while candidate in used:
            candidate += str(len(args))
        used.add(candidate)
        args.append((ty, '@' + candidate))
    parts = [key + ':{' + str(i) + '}' for i, (key, _, _) in enumerate(params)]
    if initializer:
        expression = f'[[{owner} alloc] ' + ' '.join(parts) + ']'
        body = bridge(owner, 'ctor_' + selector.replace(':', '_'), True, expression, result, args,
                      native, managed, initializer=True, row=row)
        nullable = TYPES.get('nullableInitializerArguments', {}).get(row['name'], [])
        signature = ', '.join((public_type(ty) if n[1:] in nullable else binding_type(ty)) + ' ' + n for ty, n in args)
        _, check = guards(row)
        if check:
            factory = 'Create_' + selector.replace(':', '_')
            managed.append(f'    private static nint {factory}({signature}) {{ {check}return {body}; }}')
            body = f'{factory}({", ".join(n for _, n in args)})'
        managed.append(f'    public {owner}({signature}) : this({body}) {{ }}')
        return True
    static = method.startswith('+')
    expression = '[' + (owner if static else 'obj') + ' ' + (' '.join(parts) or selector) + ']'
    prefix = 'class_' if static else 'call_'
    body = bridge(owner, prefix + selector.replace(':', '_'), static, expression, result, args, native, managed, row=row)
    if literal_format:
        # Preserve the original no-substitution overloads without counting full variadic coverage.
        body = 'RequireLiteralFormat(@format); ' + body
    signature = ', '.join(public_type(ty) + ' ' + n for ty, n in args)
    # Keep the original convenience names. New bindings use every label to distinguish
    # e.g. convertPoint:fromView: and convertPoint:toView: despite identical .NET types.
    if selector in TYPES['methods'].get(owner, []):
        name = pascal(selector.split(':')[0])
    else:
        name = ''.join(pascal(label) for label in selector.split(':'))
    if static and row['name'] in instance_selectors:
        name = 'Class' + name
    managed.append(f'    public {"new " if inherited else ""}{"static " if static else ""}{public_type(result)} {name}({signature}) {{ {body} }}')
    return not literal_format


def generate():
    native = [f'#import <{module}/{module}.h>' for module in MODULES]
    managed = ['// Generated from public Apple SDK headers.', '#nullable enable', 'using System.Runtime.InteropServices;',
               'using CoreGraphics;', *(f'using {module};' for module in MODULES)]
    report = {}
    inventories = {module: extract(module, OUTPUT)['symbols'] for module in MODULES}
    enums.emit(inventories, CLASSES.union(DELEGATES), VALUES, native, managed, swift_enums=TYPES['swiftEnums'])
    parents = {}
    for module, rows in inventories.items():
        for row in rows:
            if row['kind'] != 'class' or row['status'] not in ('available', 'introduced-later') or row['name'] not in MODULES[module]:
                continue
            base = re.search(r':\s*(\w+)', row['declaration'])
            if not base or base[1] not in CLASSES | {'NSObject'}:
                raise ValueError(f"Missing public base class for {row['declaration']}")
            parents[row['name']] = base[1]
    if CLASSES != parents.keys():
        raise ValueError(f'Unavailable public classes: {CLASSES - parents.keys()}')
    for module, rows in inventories.items():
        by_owner = defaultdict(list)
        for row in rows:
            if row['status'] in ('available', 'introduced-later'):
                if row['name'].count('.') == 1:
                    by_owner[row['name'].split('.')[0]].append(row)
        managed.append('namespace ' + module + ' {')
        instance_selectors = {row['name'] for row in rows if row['kind'] == 'method' and row['status'] in ('available', 'introduced-later')}
        property_names = {row['name'] for row in rows if row['kind'] == 'property' and row['status'] in ('available', 'introduced-later')}
        for owner in MODULES[module]:
            parent = parents[owner]
            managed.append(f'public partial class {owner} : {parent} {{')
            managed.append(f'    internal {owner}(nint retained) : base(retained) {{ }}')
            if owner in TYPES['constructors']:
                declared = [r for r in rows if r['name'] == owner + '.init']
                if declared and not any(r['status'] == 'available' for r in declared):
                    raise ValueError('Unavailable default constructor: ' + owner)
                native.append(f'const void *NA_new_{owner}(void) {{ return CFBridgingRetain([[{owner} alloc] init]); }}')
                managed.append(f'    [DllImport("__Internal")] private static extern nint NA_new_{owner}();')
                managed.append(f'    public {owner}() : this(NA_new_{owner}()) {{ }}')
            for row in by_owner[owner]:
                if row['kind'] in ('property', 'type.property'):
                    base = parent
                    member = row['name'].split('.')[1]
                    while base in CLASSES and base + '.' + member not in property_names:
                        base = parents[base]
                    included = property_binding(row, native, managed, base in CLASSES)
                elif row['kind'] in ('method', 'type.method'):
                    member = row['name'].split('.')[1]
                    base = parent
                    while base in CLASSES and base + '.' + member not in instance_selectors:
                        base = parents[base]
                    included = method_binding(row, native, managed, instance_selectors, base in CLASSES)
                else:
                    continue
                if included:
                    report[row['id']] = row['name']
            managed.append('}')
        managed.append('}')
    # Use exact registered managed types. No runtime constructor lookup or reflection metadata.
    managed.extend(['namespace Foundation { public partial class NSObject {',
                    '    public T? As<T>() where T : NSObject {'])
    for name in sorted(CLASSES | {'NSObject', 'NSString'}):
        managed.append(f'        if (typeof(T) == typeof({name})) {{')
        managed.append(f'            var retained = NACast(NativeHandle, "{name}");')
        managed.append(f'            return retained == 0 ? null : (T)(NSObject)new {name}(retained);')
        managed.append('        }')
    managed.extend(['        throw new NotSupportedException("No Objective-C binding for " + typeof(T).Name);',
                    '    }', '} }'])
    for section in ('methods', 'initializers'):
        for owner, selectors in TYPES[section].items():
            for selector in selectors:
                if owner + '.' + selector not in report.values():
                    raise ValueError(f'Missing required selector {owner}.{selector}')
    (OUTPUT / 'Bindings.g.cs').write_text('\n'.join(managed) + '\n')
    native.append((HERE / 'Metal.m.in').read_text())
    native.append((HERE / 'TrackingInputs.m.in').read_text())
    (OUTPUT / 'bindings.m').write_text('\n'.join(native) + '\n')
    (OUTPUT / 'bound.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    print(f'Generated {len(CLASSES)} classes, {len(report)} properties and methods')


if __name__ == '__main__':
    generate()
