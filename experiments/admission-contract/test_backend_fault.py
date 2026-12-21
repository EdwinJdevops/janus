import signal
import subprocess
import sys
import time
import unittest
from unittest.mock import Mock

from backend_fault import PulseFault


class PulseTests(unittest.TestCase):
    def test_invalid_bounds_and_dead_child(self):
        for duration, paused, period in [(0, .1, 1), (61, .1, 1), (1, 1, 1), (float('nan'), .1, 1)]:
            with self.assertRaises(ValueError):
                PulseFault(Mock(), duration, paused, period)
        child = Mock()
        child.poll.return_value = 1
        with self.assertRaises(RuntimeError):
            PulseFault(child, 1).start()

    def test_recorder_failure_resumes_child(self):
        child = Mock()
        child.poll.return_value = None
        def broken(*args, **kwargs):
            raise OSError('record failed')
        fault = PulseFault(child, 1, record=broken)
        try:
            fault.start()
        except OSError:
            pass
        with self.assertRaises(OSError):
            fault.close()
        self.assertIn(unittest.mock.call(signal.SIGCONT), child.send_signal.call_args_list)
        self.assertTrue(fault.stopped.is_set())

    def test_slow_recorder_does_not_extend_signal_pause(self):
        child = Mock()
        child.poll.return_value = None
        observations = []
        def record(event, **values):
            observations.append((event, values))
            if event == 'backend_pulse_paused':
                time.sleep(.4)
        fault = PulseFault(child, .3, paused=.04, period=.15, record=record).start()
        time.sleep(.35)
        fault.close()
        pauses = [v for e, v in observations if e == 'backend_pulse_paused']
        resumes = [v for e, v in observations if e == 'backend_pulse_resumed']
        self.assertGreaterEqual(len(pauses), 1)
        self.assertEqual({v['cycle'] for v in pauses}, {v['cycle'] for v in resumes})
        for pause in pauses:
            resume = next(v for v in resumes if v['cycle'] == pause['cycle'])
            self.assertLess(resume['monotonic'] - pause['monotonic'], .3)
            self.assertLess(pause['monotonic'], fault.deadline)

    @unittest.skipUnless(sys.platform == 'linux', 'POSIX child suspension')
    def test_real_child_watchdog_and_early_close(self):
        for early in (False, True):
            with subprocess.Popen(['sleep', '10']) as child:
                try:
                    observations = []
                    fault = PulseFault(child, .3, paused=.06, period=.1,
                        record=lambda event, **values: observations.append((event, values))).start()
                    if not early:
                        self.assertTrue(fault.stopped.wait(2))
                    fault.close()
                    child.terminate()
                    child.wait(timeout=2)
                    self.assertIsNotNone(fault.ended_wall)
                    self.assertLess(fault.ended_wall - fault.started_wall, 2)
                    pauses = {v['cycle'] for e, v in observations if e == 'backend_pulse_paused'}
                    resumes = {v['cycle'] for e, v in observations if e == 'backend_pulse_resumed'}
                    self.assertEqual(pauses, resumes)
                finally:
                    child.send_signal(signal.SIGCONT)
                    if child.poll() is None:
                        child.kill()
                        child.wait()
