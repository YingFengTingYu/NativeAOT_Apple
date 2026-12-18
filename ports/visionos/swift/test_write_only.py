import unittest

from emit import cs_type, managed_name, DISTINCT_NESTED
import write_only


class WriteOnlyTests(unittest.TestCase):
    def test_disambiguate_nested_types_and_accessibility_parameters(self):
        for name in DISTINCT_NESTED:
            self.assertNotEqual(managed_name(name), managed_name(name.replace(".", "")))
            self.assertEqual(managed_name(name + "?"), managed_name(name) + "?")
        typ = "AXCustomContent.Importance"
        self.assertEqual(cs_type(typ), "AXCustomContentImportance")
        self.assertEqual(cs_type(typ, custom_content=True), "AccessibilityCustomContentImportance")

    def test_require_platform_getter_and_writable_declaration(self):
        header = """@property(nonatomic) UIEdgeInsets scrollIndicatorInsets;
- (UIEdgeInsets)scrollIndicatorInsets API_UNAVAILABLE(visionos);"""
        write_only.check_scroll(header)
        for invalid in (header.replace("visionos", "ios"), header.replace("@property", "missing"),
                        header.replace("nonatomic", "nonatomic, readonly")):
            with self.assertRaises(ValueError):
                write_only.check_scroll(invalid)

    def test_do_not_accept_an_absent_or_misrouted_setter(self):
        module = "UIKit"
        key, name, typ = write_only.PROPERTIES[module]
        spec = {module: dict(writeOnly=True)}
        row = dict(module=module, id=key, name=name, writeOnly=True, status="swift-wrapper",
                   imports=dict(set=dict(method="setValue")))
        source = ("public func setValue() { vsbBorrow(me, UIKit.UIScrollView.self).value."
                  "`scrollIndicatorInsets` = vsbBorrow(a0, UIKit.UIEdgeInsets.self).value }")
        write_only.audit([row], spec, source)
        for bad in (source.replace("scrollIndicatorInsets", "contentInset"), "", source + "\n" + source):
            with self.assertRaises(ValueError):
                write_only.audit([row], spec, bad)
        for bad in ([], [dict(row, writeOnly=False)], [dict(row, imports=dict(get={}))]):
            with self.assertRaises(ValueError):
                write_only.audit(bad, spec, source)
