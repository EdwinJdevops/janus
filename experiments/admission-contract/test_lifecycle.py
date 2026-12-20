import pathlib
import subprocess
import sys
import threading
import unittest
from unittest.mock import Mock

from flux_baseline import stop_fixture


class LifecycleTests(unittest.TestCase):
    def test_fault_only_requires_flux_assets_before_creating_output(self):
        command = [sys.executable, str(pathlib.Path(__file__).with_name('run.py')),
                   '--assets', 'unused', '--output', 'unused',
                   '--treatment', 'fault-only', '--fault-mode', 'etcd-pause']
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('fault-only requires --flux-assets', result.stderr)

    def test_resume_failure_still_stops_client_timer_and_all_servers(self):
        stop = threading.Event()
        client = Mock()
        client.is_alive.return_value = False
        timer = Mock()
        first, second = Mock(), Mock()
        first.shutdown.side_effect = OSError('server shutdown failed')

        def resume():
            self.assertTrue(stop.is_set())
            raise BrokenPipeError('stdout closed')

        with self.assertRaises(BrokenPipeError):
            stop_fixture(stop, client, resume, timer, [first, second])
        client.join.assert_called_once_with(timeout=10)
        timer.cancel.assert_called_once_with()
        timer.join.assert_called_once_with()
        for server in (first, second):
            server.shutdown.assert_called_once_with()
            server.server_close.assert_called_once_with()

    def test_live_client_does_not_skip_server_cleanup(self):
        client, server = Mock(), Mock()
        client.is_alive.return_value = True
        with self.assertRaisesRegex(RuntimeError, 'Critical client did not stop'):
            stop_fixture(threading.Event(), client, Mock(), None, [server])
        server.server_close.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()