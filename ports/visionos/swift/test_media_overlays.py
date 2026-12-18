import unittest

import move_only
import overlay_getters
from selector_forms import renamed


class MediaOverlays(unittest.TestCase):
    def test_lifetime_is_checked_on_the_correct_nested_owner(self):
        swift = """extension Audio.Left {
  public enum ChannelData : ~Swift.Escapable {
  }
}
extension Audio.Right {
  public enum ChannelData : ~Swift.Copyable {
  }
}
"""
        move_only.check(swift, ["Left.ChannelData"], "Escapable")
        move_only.check(swift, ["Right.ChannelData"])
        with self.assertRaisesRegex(ValueError, "nonescapable"):
            move_only.check(swift, ["Right.ChannelData"], "Escapable")
        row = dict(path=["Left", "ChannelData", "sample"], declaration="var sample: Int")
        self.assertTrue(move_only.references(row, ["Left.ChannelData"]))
        self.assertFalse(move_only.references(row, ["Right.ChannelData"]))

    def test_changes_to_imported_accessors_require_review(self):
        swift = """@available(swift, obsoleted: 4.2)
public var device: Swift.String? { get }
@available(swift, obsoleted: 4.2)
public var mediaType: Swift.String? { get }
public var presentationTimeExpectation: AVSampleBufferVideoRenderer.PresentationTimeExpectation {
  @available(*, unavailable)
  get
  set
}
"""
        overlay_getters.check(swift)
        for old in ["@available(*, unavailable)", "device:", "mediaType:"]:
            with self.assertRaises(ValueError):
                overlay_getters.check(swift.replace(old, ""))

    def test_factory_and_instance_project_the_same_legacy_initializer(self):
        owner = "c:objc(cs)Example"
        selector = owner + "(im)initWithURL:"
        current = dict(id=selector, name="Example.init(url:)", path=["Example", "init(url:)"],
                       kind="init", status="available", parameters=["URL"])
        legacy = dict(current, id=selector + "::SYNTHESIZED::" + owner, name="Example.init(URL:)")
        factory = dict(legacy, id=owner + "(cm)exampleWithURL:::SYNTHESIZED::" + owner)
        ambiguous = dict(current, id=owner + "(im)initWithAsset:", name="Example.init(asset:)")
        self.assertNotIn(factory["id"], renamed([current, ambiguous, factory]))
        self.assertEqual(renamed([current, ambiguous, factory, legacy])[factory["id"]], selector)
