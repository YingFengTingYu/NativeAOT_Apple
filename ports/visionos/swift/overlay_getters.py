"""Check Swift overlay properties whose getter isn't usable despite the SDK graph."""
import re
from move_only import interfaces

GAPS = {
    "s:SC7AVErrorLeV12AVFoundationE6deviceSSSgvp": "obsolete-swift-import",
    "s:SC7AVErrorLeV12AVFoundationE9mediaTypeSSSgvp": "obsolete-swift-import",
    "s:So27AVSampleBufferVideoRendererC12AVFoundationE27presentationTimeExpectationAbCE012PresentationgH0Ovp": "unavailable-getter"
}


def check(interface):
    for prop in ('device', 'mediaType'):
        pattern = (r'@available\(swift,\s*obsoleted:[^\n]+\)\s*public var ' + prop +
                   r': Swift\.String\? \{\s*get\s*\}')
        if not re.search(pattern, interface):
            raise ValueError('Recheck AVError.' + prop + ' legacy string import')
    if not re.search(r'public var presentationTimeExpectation: [^\n]*AVSampleBufferVideoRenderer[^\n]*'
                     r'PresentationTimeExpectation \{\s*@available\(\*, unavailable\)\s*get\s*set\s*\}', interface):
        raise ValueError('Recheck AVSampleBufferVideoRenderer unavailable getter')


def verify(target, module, rows):
    if module != 'AVFoundation' or not GAPS.keys() <= {r['id'] for r in rows}:
        raise ValueError('Review changed AVFoundation symbol IDs')
    for interface in interfaces(target, module):
        check(interface)
    return GAPS
