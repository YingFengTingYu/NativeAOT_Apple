"""Run one installed visionOS test application under simctl's console."""
from pathlib import Path
import re
import subprocess
import time


def run_console(device, identifier, log, markers, *, options=(), timeout=45,
                errors=('Exception',), screenshot=None, screenshot_delay=0):
    # simctl reuses PID-based pipe names. A stale pipe can prevent a new
    # launch. Never retry application failures, timeouts or signing errors.
    for attempt in range(3):
        try:
            return _launch(device, identifier, Path(log), markers, options, timeout,
                           errors, screenshot, screenshot_delay)
        except RuntimeError as exc:
            first = str(exc).partition('\n')[0]
            if attempt == 2 or not re.fullmatch(
                    r'Unable to establish FIFO at .*/launch_console-\d+-\d+: Error 17', first):
                raise
            print('Retrying simctl after a console pipe collision', flush=True)


def _launch(device, identifier, log, markers, options, timeout, errors, screenshot, screenshot_delay):
    simctl = ['xcrun', 'simctl']
    with log.open('w') as stream, subprocess.Popen(
            [*simctl, 'launch', '--console', device, identifier, *options],
            stdout=stream, stderr=subprocess.STDOUT) as proc:
        def output():
            exited = proc.poll() is not None
            text = log.read_text(errors='replace')
            if exited or any(error in text for error in errors):
                raise RuntimeError(text)
            return text

        try:
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                text = output()
                if all(marker in text for marker in markers):
                    if screenshot is not None:
                        time.sleep(screenshot_delay)
                        subprocess.run([*simctl, 'io', device, 'screenshot', screenshot], check=True, timeout=30)
                        text = output()
                    print(text)
                    return
                time.sleep(0.2)
            raise TimeoutError(log.read_text(errors='replace'))
        finally:
            if proc.poll() is None:
                # Stop the application first so simctl can unlink the FIFO.
                try:
                    subprocess.run([*simctl, 'terminate', device, identifier], check=False, timeout=20)
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.terminate()
