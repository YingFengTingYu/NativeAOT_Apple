"""Tests for cross-import SwiftUI overlays, independent of a local SDK."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import framework_modifiers as fm
from modifier_audit import targets


def view(name, *args):
    return dict(name='View.' + name, kind='method', parameters=list(args), result='some View',
                id='s:7SwiftUI4ViewP4TestE3fooF', status='introduced-later', introduced='2.0.0',
                generic=False, declaration='func ' + name + ' -> some View')


class FrameworkModifierTests(unittest.TestCase):
    def test_conditional_signatures_stay_pending(self):
        left = view('cameraAnchor(isActive:)', 'Bool')
        right = dict(left, introduced='26.0.0')
        t = SimpleNamespace(rid=next(iter(fm.TARGETS)), minimum='1.0', sdk_version='27.2',
                            inspect=lambda module, extensions: [left])
        e = SimpleNamespace(report=[], managed=[], swift=[], wrappers={}, discovered={})
        with patch.object(fm, 'Target') as target:
            target.return_value.sdk_version = t.sdk_version
            target.return_value.inspect.return_value = [right]
            fm.append(e, t, ['AVKit'])
        self.assertEqual(e.report[0]['status'], 'different-target-declaration')
        self.assertFalse(e.wrappers)
        self.assertNotIn('managed', e.report[0])

    def test_optional_arguments_use_distinct_presence(self):
        row = view('chartLegend(position:alignment:spacing:)', 'AnnotationPosition', 'Alignment?', 'CGFloat?')
        sig, entry, body, code = fm.project('Charts', row)
        self.assertIn('SwiftBindings.Charts.AnnotationPosition', sig)
        self.assertEqual(entry['managed'], 'SwiftBindings.SwiftUI.AnyView.ChartLegend')
        self.assertIn('arg1?.Handle ?? SwiftHandle.Nil', code)
        self.assertIn('arg2.HasValue', code)
        self.assertIn('spacing: arg2Present == 0 ? nil : CGFloat(arg2)', body)
        self.assertIn('MainThread.VerifyAccess()', code)
        self.assertIsNone(fm.project('WidgetKit', row))

    def test_optional_string_distinguishes_empty_and_nil(self):
        sig, _, body, code = fm.project('PhotosUI', view('photosPickerSearchText(_:)', 'String?'))
        self.assertIn('SearchTextString(string?', sig)
        self.assertIn('?.Length ?? -1', code)
        self.assertIn('arg0Count < 0 ? nil', body)

    def test_unproven_shapes_have_no_projection(self):
        row = view('chartLegend(_:)', 'Visibility')
        for change in (dict(generic=True), dict(status='unavailable'), dict(result='some Scene'),
                       dict(parameters=['() -> Void']), dict(parameters=['Thing...']),
                       dict(id='s:7SwiftUI4TextV4TestE3fooF')):
            self.assertIsNone(fm.project('Charts', dict(row, **change)))

    def test_abi_substitutions_are_scoped_to_the_exact_modifier(self):
        key = 's:prefix04CoreK07CGFloatVSgtF'
        actual = '$sprefix12CoreGraphics7CGFloatVSgtF'
        self.assertIn(actual, targets(key, 'View.chartXAxisLabel(_:position:alignment:spacing:)'))
        self.assertNotIn(actual, targets(key, 'View.chartLegend(_:)'))
        self.assertIn('$sprefix07RealityE06EntityCSbtF',
                      targets('s:prefix17RealityFoundation6EntityCSbtF', 'View.tabletopGame(_:parent:automaticUpdate:)'))
