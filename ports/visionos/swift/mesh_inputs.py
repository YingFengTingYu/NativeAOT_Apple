"""RealityKit text mesh and skeleton inputs not represented by a plain Swift box."""

import re

TEXT = 'MeshResource.init(extruding:textOptions:extrusionOptions:)'
SKELETON = 'MeshResource.Skeleton.init(id:jointNames:inverseBindPoseMatrices:restPoseTransforms:parentIndices:)'
GENERATE = 'MeshResource.generateText(_:extrusionDepth:font:containerFrame:alignment:lineBreakMode:)'
TARGETS = {TEXT, SKELETON, GENERATE}
TEXT_ENUMS = {'CTTextAlignment', 'CTLineBreakMode'}


def lower(row):
    name = row['name']
    if name not in TARGETS:
        return row
    params = row['parameters']
    if name == TEXT and params == ['AttributedString', 'MeshResource.GenerateTextOptions',
                                   'MeshResource.ShapeExtrusionOptions']:
        return dict(row, mesh_text=True, parameters=['Foundation.NSAttributedString', *params[1:]])
    if name == GENERATE and params == ['String', 'Float', 'MeshResource.Font', 'CGRect',
                                      'CTTextAlignment', 'CTLineBreakMode']:
        return dict(row, mesh_text=True, parameters=[*params[:2], 'UIKit.UIFont', *params[3:]])
    if name == SKELETON and params == ['String', '[String]', '[simd_float4x4]', '[Transform]?', '[Int?]?']:
        return dict(row, mesh_skeleton=True)
    raise ValueError('Review changed RealityKit mesh parameters for ' + name)


def parents(index, swift, variable, swift_params, pinvoke, call, steps):
    # The outer nil, an empty array and an array of nil roots are all different.
    # Keep the optional tag separate so every signed Int remains representable.
    swift_params.extend([f'_ {swift}: UnsafePointer<Int>?', f'_ has{index}: UnsafePointer<UInt8>?', f'_ n{index}: Int'])
    pinvoke.extend([f'[In] nint[] {swift}', f'[In] byte[] has{index}', f'nint n{index}'])
    steps.extend([f'var parentValues = new nint[{variable}?.Length ?? 0];',
                  'var hasParent = new byte[parentValues.Length];',
                  f'for (int k = 0; k < parentValues.Length; k++) if ({variable}![k] is nint value) '
                  '{ parentValues[k] = value; hasParent[k] = 1; }'])
    call.extend(['parentValues', 'hasParent', f'{variable}?.Length ?? -1'])
    return (f'n{index} < 0 ? nil : (0..<n{index}).map {{ k -> Int? in '
            f'has{index}![k] == 0 ? nil : {swift}![k] }}')


def paragraph_enums(header):
    # Raw values must agree with CoreText on the target, even when building
    # from a different macOS SDK. Reject an unknown case until availability
    # and managed naming have been reviewed.
    lines = ['namespace CoreText {']
    for name, prefix, expected in (
        ('CTTextAlignment', 'kCTTextAlignment', 'Left Right Center Justified Natural'),
        ('CTLineBreakMode', 'kCTLineBreakBy', 'WordWrapping CharWrapping Clipping TruncatingHead TruncatingTail TruncatingMiddle')
    ):
        enum = re.search(r'CF_ENUM\(uint8_t,\s*' + name + r'\)\s*\{(.*?)\}', header, re.S)
        values = re.findall(r'\b' + prefix + r'(\w+)\s*=\s*(\d+)\b', enum[1] if enum else '')
        if ([item for item, _ in values] != expected.split() or
                any(int(raw) != index for index, (_, raw) in enumerate(values))):
            raise ValueError('Unexpected CoreText SDK declaration for ' + name)
        lines.append('    public enum ' + name + ' : byte { ' + ', '.join(expected.split()) + ' }')
    return '\n'.join([*lines, '}'])
