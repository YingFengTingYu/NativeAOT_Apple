import unittest

from coverage import select_declaration


class ImportedForms(unittest.TestCase):
    def test_property_and_completion_handler_have_one_selector(self):
        old = dict(id="c:make:", name="Session.make(completion:)")
        new = dict(id="c:make:", name="Session.result")
        for preferred in [old, new]:
            for order in ([old, new], [new, old]):
                rows = {}
                for row in order:
                    select_declaration(rows, row, "Example", {"Example:c:make:": preferred["name"]})
                self.assertEqual(rows, {"c:make:": preferred})
