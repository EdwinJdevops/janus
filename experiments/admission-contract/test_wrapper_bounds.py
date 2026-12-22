import signal
import unittest
from unittest.mock import Mock

from check_pulse_interruption import terminate_owned


class WatchdogTests(unittest.TestCase):
    def test_live_owned_process_is_terminated(self):
        process = Mock()
        process.poll.return_value = None
        terminate_owned(process)
        process.send_signal.assert_called_once_with(signal.SIGTERM)

    def test_exited_process_is_not_signaled(self):
        process = Mock()
        process.poll.return_value = 1
        terminate_owned(process)
        process.send_signal.assert_not_called()

    def test_exit_between_poll_and_signal_is_tolerated(self):
        process = Mock()
        process.poll.return_value = None
        process.send_signal.side_effect = ProcessLookupError()
        terminate_owned(process)
