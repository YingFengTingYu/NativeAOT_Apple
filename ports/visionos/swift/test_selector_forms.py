import unittest

from selector_forms import renamed


class ImportedAliases(unittest.TestCase):
    def test_keep_current_spelling_and_unrelated_synthesized_apis(self):
        owner = "c:objc(cs)Example"
        selector = owner + "(im)initWithURL:"
        current = dict(id=selector, name="Example.init(url:)", path=["Example", "init(url:)"],
                       kind="init", status="available", parameters=["URL"])
        legacy = dict(current, id=selector + "::SYNTHESIZED::" + owner, name="Example.init(URL:)")
        factory = dict(legacy, id=owner + "(cm)exampleWithURL:::SYNTHESIZED::" + owner)
        inherited = dict(legacy, id=selector + "::SYNTHESIZED::c:objc(cs)Other")
        self.assertEqual(renamed([legacy, inherited, factory, current]),
                         {legacy["id"]: selector, factory["id"]: selector})
        self.assertFalse(renamed([legacy, dict(current, status="unavailable")]))
        self.assertFalse(renamed([current, dict(legacy, name=current["name"])]))
        self.assertFalse(renamed([current, dict(factory, parameters=["String"])]))
        another = dict(current, id=owner + "(im)initWithLocation:", name="Example.init(location:)")
        self.assertFalse(renamed([current, factory, another]))
