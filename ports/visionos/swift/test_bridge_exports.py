"""Check Swift export resolution when the compiler emits extra thunks."""
import unittest
from unittest.mock import patch

from generate import bridge_exports


class BridgeExportTests(unittest.TestCase):
    def test_colliding_thunk_and_overload(self):
        with patch('generate.subprocess.run') as demangle:
            demangle.return_value.stdout = ('signature specialization of Bridge.vsbnew()\n'
                                            'Bridge.vsbnew() -> Swift.Int\n'
                                            'Nested.Bridge.vsbnew() -> Swift.Int\n')
            self.assertEqual(bridge_exports('Bridge', {'A', 'B', 'C'}, {'vsbnew'}), {'vsbnew': 'B'})
            demangle.return_value.stdout = 'Bridge.vsbnew() -> Swift.Int\nBridge.vsbnew(Swift.Bool) -> Swift.Int\n'
            with self.assertRaisesRegex(ValueError, 'Ambiguous'):
                bridge_exports('Bridge', {'A', 'B'}, {'vsbnew'})
            demangle.return_value.stdout = 'thunk for Bridge.vsbnew() -> Swift.Int\n'
            with self.assertRaisesRegex(ValueError, 'Missing'):
                bridge_exports('Bridge', {'A'}, {'vsbnew'})
            with self.assertRaisesRegex(ValueError, 'Incomplete'):
                bridge_exports('Bridge', {'A', 'B'}, {'vsbnew'})
