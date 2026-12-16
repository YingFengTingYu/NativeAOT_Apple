"""Project system text content hints without assuming their NSString values."""
from symbols import identifier, version


def append_content_types(emitter, rows):
    properties = {}
    for row in rows:
        if (row['path'][0] != 'UITextContentType' or row['kind'] != 'type.property'
                or row['status'] not in ('available', 'introduced-later')):
            continue
        field = identifier(row['path'][-1])
        name = field[0].upper() + field[1:]
        if name in properties or row['declaration'].strip() != f'static let {field}: UITextContentType':
            raise ValueError('Unexpected UIKit text content type ' + field)
        properties[name] = (field, row['introduced'] if row['status'] == 'introduced-later' else None)
    if not properties:
        raise ValueError('Missing UIKit text content types')
    emitter.swift.append('import UIKit')
    emitter.managed.append('namespace SwiftBindings.SwiftUI { public static class TextContentType {')
    for name, (field, minimum) in sorted(properties.items()):
        token = 'vsbtextinput' + name
        attribute = availability = guard = ''
        if minimum:
            major, minor, patch = version(minimum)
            label = f'{major}.{minor}' + (f'.{patch}' if patch else '')
            availability = f'@available(visionOS {label}, *)\n'
            attribute = f'[global::System.Runtime.Versioning.SupportedOSPlatform("visionos{label}")]\n'
            guard = f'global::VisionOS.Platform.Require({major}, {minor}, {patch}); '
        emitter.swift.append(f'''{availability}public func {token}() -> UnsafeMutableRawPointer {{
    vsbCopy(UIKit.UITextContentType.`{field}`.rawValue)
}}''')
        emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {token}();
    {attribute}public static string {name} {{ get {{ {guard}return SwiftHandle.Read({token}()); }} }}''')
    emitter.managed.append('} }')
