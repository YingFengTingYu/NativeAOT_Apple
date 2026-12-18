import unittest
from types import SimpleNamespace

from emit import managed_module
from system_module import bridge_target, qualify


class ModuleNames(unittest.TestCase):
    def test_only_system_symbols_are_requalified(self):
        e = SimpleNamespace(swift=['System.other', 'import System',
                                   'System.FilePath.self, RealityKit.System.self, FileSystem.Node'])
        qualify(e, 1)
        self.assertEqual(e.swift, ['System.other', 'import VSBSystem',
                                   'VSBSystem.FilePath.self, RealityKit.System.self, FileSystem.Node'])
        self.assertEqual(managed_module('System'), 'AppleSystem')
        self.assertEqual(managed_module('SystemConfiguration'), 'SystemConfiguration')

    def test_graph_extraction_keeps_sdk_module_names(self):
        original = SimpleNamespace(flags=['-sdk', 'sdk/path'])
        bridge = bridge_target(original)
        self.assertEqual(original.flags, ['-sdk', 'sdk/path'])
        self.assertEqual(bridge.flags, original.flags + ['-module-alias', 'VSBSystem=System'])
