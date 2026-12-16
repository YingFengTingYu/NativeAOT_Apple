"""Only retry simctl launch-console collisions, never failing tests."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import simulator_console


class ConsoleTests(unittest.TestCase):
    def run_probe(self):
        with tempfile.TemporaryDirectory() as directory:
            simulator_console.run_console('device', 'app', Path(directory) / 'app.log', ['probe PASS'])

    @patch('simulator_console._launch')
    def test_only_pid_fifo_collisions_are_retried(self, launch):
        collision = RuntimeError('Unable to establish FIFO at /tmp/launch_console-111-1: Error 17\nFile exists')
        launch.side_effect = [collision, None]
        self.run_probe()
        self.assertEqual(launch.call_count, 2)
        launch.reset_mock()
        launch.side_effect = collision
        with self.assertRaisesRegex(RuntimeError, 'Error 17'):
            self.run_probe()
        self.assertEqual(launch.call_count, 3)

    @patch('simulator_console._launch')
    def test_failures_are_not_swallowed(self, launch):
        for error in (RuntimeError('System.Exception: failed'),
                      RuntimeError('Unable to establish FIFO at /tmp/launch_console-1-1: Error 13'),
                      RuntimeError('Unable to establish FIFO at /tmp/anything: Error 17'),
                      TimeoutError('probe timed out')):
            launch.reset_mock()
            launch.side_effect = error
            with self.assertRaises(type(error)):
                self.run_probe()
            self.assertEqual(launch.call_count, 1)

    @patch('simulator_console.subprocess.run')
    @patch('simulator_console.subprocess.Popen')
    def test_normal_exit_stops_the_application_before_closing_the_console(self, popen, run):
        proc = popen.return_value.__enter__.return_value
        proc.poll.return_value = None
        def begin(command, stdout, stderr):
            stdout.write('probe PASS')
            stdout.flush()
            return popen.return_value
        popen.side_effect = begin
        self.run_probe()
        run.assert_called_once_with(['xcrun', 'simctl', 'terminate', 'device', 'app'], check=False, timeout=20)
        proc.wait.assert_called_once()
        proc.terminate.assert_not_called()
        proc.wait.side_effect = subprocess.TimeoutExpired('simctl', 3)
        self.run_probe()
        proc.terminate.assert_called_once()


if __name__ == '__main__':
    unittest.main()
