"""Summarize attributed requests and convergence from retained Flux experiments."""
import argparse
import collections
import datetime
import json
import math
import pathlib
import statistics


def percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[math.ceil(len(ordered) * fraction) - 1]


def pulse_summary(timeline, probes, begin, end):
    paused = {row['cycle']: row for row in timeline if row['event'] == 'backend_pulse_paused'}
    resumed = {row['cycle']: row for row in timeline if row['event'] == 'backend_pulse_resumed'}
    duplicates = sum(len([r for r in timeline if r['event'] == event]) - len(table) for event, table in [('backend_pulse_paused', paused), ('backend_pulse_resumed', resumed)])
    slips = [r['monotonic'] - paused[0]['monotonic'] - r['cycle'] for r in paused.values()] if 0 in paused and all('monotonic' in r for r in paused.values()) else None
    pairs = [(row, resumed[cycle]) for cycle, row in paused.items() if cycle in resumed]
    durations = [b.get('monotonic', b['time']) - a.get('monotonic', a['time']) for a, b in pairs]
    completed = [p for p in probes if begin <= p['started'] < end and p['finished'] <= end]
    successful = [p for p in completed if p.get('status') == 200]
    completions = sorted([begin, end] + [p['finished'] for p in successful])
    publication = [r['time'] for r in timeline if r['event'] == 'source_revision_published']
    return {
        'completed_cycles_inside_fault': len(completed),
        'successful_cycles_inside_fault': len(successful),
        'failed_cycles_inside_fault': len(completed) - len(successful),
        'cycles_started_inside_finishing_after_fault': sum(begin <= p['started'] < end < p['finished'] for p in probes),
        'success_fraction': len(successful) / len(completed) if completed else None,
        'p95_successful_cycle_seconds': percentile([p['duration_seconds'] for p in successful], .95),
        'p95_all_completed_cycle_seconds': percentile([p['duration_seconds'] for p in completed], .95),
        'longest_success_gap_seconds': max(b-a for a,b in zip(completions, completions[1:])),
        'cycles_overlapping_a_pause': sum(any(max(p['started'], a['time']) < min(p['finished'], b['time']) for a,b in pairs) for p in completed),
        'pulse_count': len(pairs), 'duplicate_pulse_events': duplicates, 'unmatched_pulses': len(set(paused) ^ set(resumed)),
        'pause_seconds': sum(durations), 'pause_fraction': sum(durations)/(end-begin),
        'max_pause_seconds': max(durations, default=0),
        'minimum_pause_seconds': min(durations, default=0),
        'max_schedule_slip_seconds': max(slips) if slips else None,
        'source_published_inside_fault': len(publication) == 1 and begin <= publication[0] < end,
        'fault_duration_seconds': end-begin,
    }


def resource_summary(samples, fault_window=None):
    result = {}
    for component in sorted({row['component'] for row in samples}):
        rows = sorted([r for r in samples if r['component'] == component], key=lambda r:r['started'])
        good = [r for r in rows if 'values' in r and 'error' not in r]
        required = ('process_cpu_seconds_total', 'process_resident_memory_bytes') + (('apiserver_flowcontrol_current_inqueue_requests', 'apiserver_flowcontrol_current_executing_requests') if component == 'apiserver' else ('etcd_server_proposals_pending', 'etcd_disk_backend_commit_duration_seconds_sum', 'etcd_disk_backend_commit_duration_seconds_count'))
        complete = [r for r in good if all(any(k.startswith(prefix) for k in r['values']) for prefix in required)]
        fault_complete = [r for r in complete if r['phase'] == 'fault' and
                          (fault_window is None or fault_window[0] <= r['started'] <= r['finished'] <= fault_window[1])]
        cpu = [r for r in good if 'process_cpu_seconds_total' in r['values']]
        values = [(k,v) for r in good for k,v in r['values'].items()]
        result[component] = {
            'samples': len(rows), 'complete_fault_samples': len(fault_complete), 'has_complete_baseline': any(r['phase'] == 'fault-baseline' for r in complete), 'has_complete_end': any(r['phase'] == 'fault-end' for r in complete), 'scrape_errors': sum('error' in r for r in rows),
            'max_pending_proposals': max((v for k,v in values if k=='etcd_server_proposals_pending'), default=None),
            'backend_commit_seconds_delta': good[-1]['values'].get('etcd_disk_backend_commit_duration_seconds_sum', 0)-good[0]['values'].get('etcd_disk_backend_commit_duration_seconds_sum', 0) if len(good)>1 and component=='etcd' else None,
            'backend_commit_count_delta': good[-1]['values'].get('etcd_disk_backend_commit_duration_seconds_count', 0)-good[0]['values'].get('etcd_disk_backend_commit_duration_seconds_count', 0) if len(good)>1 and component=='etcd' else None,
            'cpu_seconds_delta': cpu[-1]['values']['process_cpu_seconds_total'] - cpu[0]['values']['process_cpu_seconds_total'] if len(cpu)>1 else None,
            'cpu_sample_interval_seconds': cpu[-1]['finished']-cpu[0]['started'] if len(cpu)>1 else None,
            'max_resident_memory_bytes': max((v for k,v in values if k=='process_resident_memory_bytes'), default=None),
            'max_sampled_inqueue_requests': max((v for k,v in values if k.startswith('apiserver_flowcontrol_current_inqueue_requests')), default=None),
            'max_sampled_executing_requests': max((v for k,v in values if k.startswith('apiserver_flowcontrol_current_executing_requests')), default=None),
        }
    return result


def analyze(directory):
    def read(name):
        return json.loads((directory / name).read_text())
    timeline = [json.loads(line) for line in (directory / 'timeline.jsonl').read_text().splitlines()]
    events = {row['event']: row for row in timeline}
    resumes = [row['time'] for row in timeline if row['event'] == 'backend_resumed']
    fault_end = events['fault_ended']['time'] if read('treatment.json').get('fault_mode') == 'etcd-pulse' else min(resumes) if resumes else events['fault_ended']['time']
    phases = {
        'healthy': (events['healthy_started']['time'], events['healthy_ended']['time']),
        'fault': (events['fault_started']['time'], fault_end),
        'recovery': (fault_end, events['recovered']['time']),
    }
    result = {'run': directory.name, 'treatment': read('treatment.json'),
              'cleanup': read('cleanup.json'), 'phases': {},
              'recovery_seconds': events['recovered']['time'] - fault_end,
              'reported_observer_recovery_seconds': events['recovered']['convergence_seconds']}
    result['workload_convergence_applicable'] = events['recovered'].get('workload_convergence_applicable', True)
    result['workload_convergence_seconds'] = result['recovery_seconds'] if result['workload_convergence_applicable'] else None
    critical_file = directory / 'critical-client.jsonl'
    if result['treatment'].get('fault_mode') == 'etcd-pulse' and not critical_file.exists():
        raise ValueError('Pulse evidence requires critical-client.jsonl')
    if critical_file.exists():
        probes = [json.loads(line) for line in critical_file.read_text().splitlines()]
        critical_phases = dict(phases, recovery=(fault_end, fault_end + 15))
        result['critical_client'] = {}
        for phase, (begin, end) in critical_phases.items():
            samples = [probe for probe in probes if begin <= probe['started'] < end]
            successful = [probe for probe in samples if probe.get('status') == 200]
            completed = [probe for probe in samples if probe['finished'] <= end]
            completed_successful = [probe for probe in completed if probe.get('status') == 200]
            result['critical_client'][phase] = {
                'attempts': len(samples), 'successful_updates': len(successful),
                'status_codes': dict(collections.Counter(str(probe.get('status', probe.get('error'))) for probe in samples)),
                'p95_cycle_seconds': percentile([probe['duration_seconds'] for probe in samples], 0.95),
                'p95_successful_cycle_seconds': percentile([probe['duration_seconds'] for probe in successful], 0.95),
                'completed_inside_window': len(completed),
                'successful_inside_window': len(completed_successful),
                'p95_successful_completed_inside_window_seconds': percentile([probe['duration_seconds'] for probe in completed_successful], 0.95),
            }
        recovered = [probe['finished'] - fault_end for probe in probes
                     if probe.get('status') == 200 and probe['started'] >= fault_end and probe['finished'] <= fault_end + 15]
        result['critical_client']['first_post_fault_success_seconds'] = min(recovered) if recovered else None
    if resumes:
        result['backend_pause_seconds'] = min(resumes) - events['fault_started']['time']
        result['backend_resume_events'] = len(resumes)
    audit = []
    for line in (directory / 'audit.jsonl').read_text().splitlines():
        row = json.loads(line)
        if row['stage'] != 'ResponseComplete' or row['verb'] == 'watch':
            continue
        if row['user']['username'] != 'system:serviceaccount:flux-system:controller':
            continue
        audit.append(row)
    admissions = [json.loads(line) for line in (directory / 'admissions.jsonl').read_text().splitlines()]
    for phase, (begin, end) in phases.items():
        codes = collections.Counter()
        verbs = collections.Counter()
        latencies = []
        overlapping_latencies = []
        overlapping_codes = collections.Counter()
        overlapping_request_seconds = 0
        workload_writes = 0
        for row in audit:
            started = datetime.datetime.fromisoformat(row['requestReceivedTimestamp'].replace('Z', '+00:00')).timestamp()
            finished = datetime.datetime.fromisoformat(row['stageTimestamp'].replace('Z', '+00:00')).timestamp()
            overlap = max(0, min(end, finished) - max(begin, started))
            if overlap:
                overlapping_latencies.append((finished - started) * 1000)
                overlapping_codes[str(row['responseStatus']['code'])] += 1
                overlapping_request_seconds += overlap
            if not begin <= started < end:
                continue
            latencies.append((finished - started) * 1000)
            codes[str(row['responseStatus']['code'])] += 1
            verbs[row['verb']] += 1
            reference = row.get('objectRef', {})
            if reference.get('resource') == 'configmaps' and reference.get('namespace') == 'janus-workload' and row['verb'] in ('create', 'patch', 'update', 'delete'):
                workload_writes += 1
        admitted = [row for row in admissions if begin <= row['time'] < end]
        result['phases'][phase] = {
            'duration_seconds': end - begin, 'requests': sum(codes.values()),
            'requests_per_second': sum(codes.values()) / (end - begin),
            'requests_overlapping_phase': len(overlapping_latencies),
            'overlapping_status_codes': dict(overlapping_codes),
            'overlapping_request_seconds': overlapping_request_seconds,
            'p99_total_latency_of_overlapping_requests_ms': percentile(overlapping_latencies, 0.99),
            'status_codes': dict(codes), 'verbs': dict(verbs),
            'workload_write_requests_including_dry_run': workload_writes,
            'median_request_latency_ms': statistics.median(latencies) if latencies else None,
            'p95_request_latency_ms': percentile(latencies, 0.95),
            'p99_request_latency_ms': percentile(latencies, 0.99),
            'admission_requests_received': len(admitted),
            'admission_decisions_deny': sum(not row['allowed'] for row in admitted),
        }
    if not result['cleanup']['processes_stopped']:
        raise RuntimeError((directory, 'cleanup incomplete'))
    if result['treatment'].get('fault_mode') == 'etcd-pulse':
        result['pulse'] = pulse_summary(timeline, probes, events['fault_started']['time'], fault_end)
        observed = events.get('workload_observed_during_fault')
        result['first_observed_workload_convergence_from_fault_start_seconds'] = observed['time'] - events['fault_started']['time'] if observed and events['fault_started']['time'] <= observed['time'] < fault_end else None
        samples_path = directory / 'metrics-samples.jsonl'
        result['resource_samples'] = resource_summary([json.loads(line) for line in samples_path.read_text().splitlines()], (events['fault_started']['time'], fault_end)) if samples_path.exists() else {}
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('runs', type=pathlib.Path, nargs='+')
    parser.add_argument('--output', type=pathlib.Path, required=True)
    args = parser.parse_args()
    results = [analyze(directory) for directory in args.runs]
    args.output.write_text(json.dumps(results, indent=2))
    for result in results:
        fault = result['phases']['fault']
        print(result['run'], 'fault requests', fault['requests'], '429', fault['status_codes'].get('429', 0),
              'recovery seconds', round(result['recovery_seconds'], 2))


if __name__ == '__main__':
    main()
