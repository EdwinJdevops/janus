"""Terminate only the owned fixture while its backend is paused or runnable."""
import argparse
import json
import os
import pathlib
import signal
import subprocess
import sys
import threading
import time


def terminate_owned(process):
    """A process handle, never a discovered PID, is the watchdog target."""
    if process.poll() is None:
        try:
            process.send_signal(signal.SIGTERM)
        except ProcessLookupError:
            pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', required=True)
    parser.add_argument('--flux-assets', required=True)
    parser.add_argument('--output', required=True, type=pathlib.Path)
    parser.add_argument('--phase', choices=['paused', 'running'], required=True)
    args = parser.parse_args()
    process = subprocess.Popen([sys.executable, str(pathlib.Path(__file__).with_name('run.py')),
        '--assets', args.assets, '--flux-assets', args.flux_assets, '--fault-mode', 'etcd-pulse',
        '--pause-seconds', '35', '--output', str(args.output)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    interrupted = False
    watchdog = threading.Timer(180, terminate_owned, args=(process,))
    watchdog.daemon = True
    watchdog.start()
    try:
        target = 'backend_pulse_paused' if args.phase == 'paused' else 'backend_pulse_resumed'
        for line in process.stdout:
            if not line.startswith(target):
                continue
            rows = [json.loads(row) for row in (args.output / 'timeline.jsonl').read_text().splitlines()]
            starts = [row for row in rows if row['event'] == 'fault_started']
            if not starts:
                continue
            backend_pid = starts[0]['backend_pid']
            state = next(row.split()[1] for row in pathlib.Path(f'/proc/{backend_pid}/status').read_text().splitlines()
                         if row.startswith('State:'))
            if (args.phase == 'paused' and state not in ('T', 't')) or (args.phase == 'running' and state not in ('R', 'S')):
                continue
            sent = time.time()
            process.send_signal(signal.SIGTERM)
            interrupted = True
            break
        _, errors = process.communicate(timeout=45)
    finally:
        watchdog.cancel()
        watchdog.join(timeout=5)
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGCONT)
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
    if not interrupted:
        raise RuntimeError('Interruption target not observed: ' + errors[-1000:])
    cleanup = json.loads((args.output / 'cleanup.json').read_text())
    timeline = [json.loads(row) for row in (args.output / 'timeline.jsonl').read_text().splitlines()]
    paused = {row['cycle'] for row in timeline if row['event'] == 'backend_pulse_paused'}
    resumed = {row['cycle'] for row in timeline if row['event'] == 'backend_pulse_resumed'}
    if process.returncode == 0 or not cleanup['processes_stopped'] or not paused or paused != resumed:
        raise RuntimeError('Interruption cleanup or pulse pairing failed')
    (args.output / 'interruption-check.json').write_text(json.dumps({
        'requested_phase': args.phase, 'backend_state_before_signal': state,
        'signal_sent': sent, 'paired_pulses': len(paused),
        'processes_stopped': True, 'runner_exit_code': process.returncode,
        'limit': 'Backend state was observed just before signaling the runner; scheduling can change it immediately afterward.'
    }, indent=2) + '\n')
    print('Pulse interruption check passed:', args.phase)


if __name__ == '__main__':
    main()
