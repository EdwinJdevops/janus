"""Run the preregistered balanced intermittent-backend matrix with fresh evidence."""
import argparse
import json
import os
import pathlib
import random
import signal
import subprocess
import sys
import time


def schedule(seed):
    generator = random.Random(seed)
    treatments = ['fault-only', 'default', 'tuned']
    generator.shuffle(treatments)
    rotations = [treatments[offset:] + treatments[:offset] for offset in range(3)]
    generator.shuffle(rotations)
    return [{'repeat': repeat, 'position': position, 'treatment': treatment}
            for repeat, order in enumerate(rotations, 1)
            for position, treatment in enumerate(order, 1)]


def main():
    def interrupted(signum, frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, interrupted)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', type=pathlib.Path, required=True)
    parser.add_argument('--flux-assets', type=pathlib.Path, required=True)
    parser.add_argument('--output', type=pathlib.Path, required=True)
    parser.add_argument('--seed', type=int, default=20261221)
    parser.add_argument('--block', type=int, choices=[1, 2, 3], help='Run one balanced repetition on a separate host')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    plan = {'seed': args.seed, 'fault_mode': 'etcd-pulse', 'fault_seconds': 35,
            'schedule': schedule(args.seed), 'selected_block': args.block}
    (args.output / 'schedule.json').write_text(json.dumps(plan, indent=2) + '\n')
    outcomes = []
    for case in plan['schedule']:
        if args.block is not None and case['repeat'] != args.block:
            continue
        name = f"{case['repeat']}-{case['position']}-{case['treatment']}"
        row = dict(case, run=name, started=time.time())
        command = [sys.executable, str(pathlib.Path(__file__).with_name('run.py')),
                   '--assets', str(args.assets), '--flux-assets', str(args.flux_assets),
                   '--fault-mode', 'etcd-pulse', '--pause-seconds', '35',
                   '--treatment', case['treatment'], '--output', str(args.output / name)]
        try:
            with (args.output / (name + '.driver.log')).open('w') as stream:
                process = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
                try:
                    try:
                        row['exit_code'] = process.wait(timeout=360)
                    except subprocess.TimeoutExpired:
                        row['timed_out'] = True
                finally:
                    if process.poll() is None:
                        os.killpg(process.pid, signal.SIGCONT)
                        os.killpg(process.pid, signal.SIGTERM)
                        try:
                            process.wait(timeout=45)
                        except subprocess.TimeoutExpired:
                            os.killpg(process.pid, signal.SIGKILL)
                            process.wait()
                    row['exit_code'] = process.returncode if not row.get('timed_out') else 124
        finally:
            row['finished'] = time.time()
            outcomes.append(row)
            (args.output / 'outcomes.json').write_text(json.dumps(outcomes, indent=2) + '\n')
        print(name, 'exit', row['exit_code'], flush=True)
    if any(row['exit_code'] != 0 for row in outcomes):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
