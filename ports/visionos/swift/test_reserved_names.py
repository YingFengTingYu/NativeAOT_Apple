import unittest

from emit import cs_type, managed_name


class ReservedNames(unittest.TestCase):
    def test_boxed_core_text_is_distinct_from_mesh_byte_arguments(self):
        for name in ("CTTextAlignment", "CTLineBreakMode"):
            self.assertEqual(cs_type(name), name)
            self.assertEqual(cs_type(name, mesh_text=True), "global::CoreText." + name)

    def test_handle_type_keeps_internal_pointer_property_available(self):
        self.assertEqual(managed_name("Handle"), "HandleValue")
        self.assertEqual(managed_name("Handle?"), "HandleValue?")
        self.assertEqual(managed_name("Handle.Kind"), "HandleKind")
