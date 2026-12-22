"""Verify retained causal fixtures without emitting request bodies or credentials."""
import argparse
import json
import pathlib
from analyze_flux import analyze


def verify(directory):
    def read(name):
        return json.loads((directory / name).read_text())

    def lines(name):
        return [json.loads(line) for line in (directory / name).read_text().splitlines()]

    treatment = read('treatment.json')
    timeline = lines('timeline.jsonl')
    events = {row['event']: row for row in timeline}
    resumes = [row for row in timeline if row['event'] == 'backend_resumed']
    analysis = analyze(directory)
    pulse = analysis['pulse']
    begin = events['fault_started']['time']
    end = events['fault_ended']['time']
    revision = 2 if treatment['treatment'] == 'fault-only' else 3
    target = f'main@sha1:{revision:040x}'
    objects = read('recovered-configmaps.json')['items']
    kustomizations = read('recovered-kustomizations.json')['items']
    authority = read('critical-authority.json')
    expected_authority = {
        '/api/v1/namespaces/janus-critical/configmaps/recovery-probe': 200,
        '/api/v1/namespaces/janus-workload/configmaps': 403,
        '/apis/admissionregistration.k8s.io/v1/validatingwebhookconfigurations': 403,
    }
    probes = lines('critical-client.jsonl')
    post = [row['finished'] - end for row in probes
            if row.get('status') == 200 and row['started'] >= end
            and row['finished'] <= end + 15]
    ready = sum(any(c['type'] == 'Ready' and c['status'] == 'True'
                    for c in item.get('status', {}).get('conditions', []))
                for item in kustomizations)
    checks = {
        'cleanup_processes_stopped': read('cleanup.json')['processes_stopped'] is True,
        'authority_matches': authority == expected_authority,
        'configmaps_expected_names_and_revision': (
            {item['metadata']['name'] for item in objects}
            == {f'app-{app}-cm-{index}' for app in range(8) for index in range(4)}
            and len(objects) == 32
            and all(item.get('data', {}).get('revision') == str(revision) for item in objects)),
        'kustomizations_expected_names_and_applied_revision': (
            {item['metadata']['name'] for item in kustomizations}
            == {f'app-{app}' for app in range(8)} and len(kustomizations) == 8
            and all(item.get('status', {}).get('lastAppliedRevision') == target
                    for item in kustomizations)),
        'convergence_applicability_matches': (
            events['recovered']['workload_convergence_applicable'] == (revision == 3)),
        'pause_duration_within_one_second': abs(end - begin - 35) < 1,
        'critical_post_resume_success_within_15_seconds': bool(post),
    }
    checks.update({
        'resource_coverage': all(analysis['resource_samples'].get(component, {}).get('complete_fault_samples', 0) >= 5 and analysis['resource_samples'][component]['has_complete_baseline'] and analysis['resource_samples'][component]['has_complete_end'] and analysis['resource_samples'][component]['scrape_errors'] == 0 for component in ('apiserver', 'etcd')),
        'pulse_profile': treatment.get('fault_mode') == 'etcd-pulse',
        'completed_critical_cycles': pulse['completed_cycles_inside_fault'] >= 20,
        'critical_success_fraction': (pulse['success_fraction'] or 0) >= .8,
        'critical_success_gap': pulse['longest_success_gap_seconds'] <= 5,
        'paired_pulses': pulse['pulse_count'] > 0 and pulse['unmatched_pulses'] == 0 and pulse['duplicate_pulse_events'] == 0,
        'pause_fraction': .2 <= pulse['pause_fraction'] <= .35,
        'maximum_pause': 0 < pulse['max_pause_seconds'] <= 1 and pulse['minimum_pause_seconds'] > 0,
        'source_publication': pulse['source_published_inside_fault'],
    })
    result = {
        'run': directory.name, 'treatment': treatment['treatment'],
        'scenario_sha256': treatment['scenario_sha256'], 'checks': checks,
        'producer_hashes': {name: treatment.get(name) for name in
                            ('scenario_sha256', 'runner_sha256', 'fault_driver_sha256')},
        'passed': all(checks.values()), 'pulse': pulse, 'resources': analysis['resource_samples'], 'backend_resume_count': len(resumes),
        'backend_pause_seconds': end - begin,
        'expected_revision': revision, 'configmaps': len(objects),
        'kustomizations': len(kustomizations), 'snapshot_ready_true': ready,
        'snapshot_ready_limit': 'Snapshot readiness may change during periodic reconciliation; this is distinct from readiness previously observed by the fixture.',
        'critical_success_cycles_entirely_inside_fault': sum(
            row.get('status') == 200 and begin <= row['started']
            and row['finished'] <= end for row in probes),
        'critical_first_post_resume_success_seconds': min(post) if post else None,
        'workload_convergence_seconds': events['recovered']['time'] - end if revision == 3 else None,
    }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs', type=pathlib.Path, nargs='+')
    parser.add_argument('--output', type=pathlib.Path, required=True)
    args = parser.parse_args()
    results = [verify(directory) for directory in args.runs]
    report = {
        'passed': all(row['passed'] for row in results), 'runs': results,
        'limits': [
            'Retained file assertions do not independently prove past process liveness or reproduce the experiment.',
            'Applied revision and snapshot readiness are separate checks; the fixture records readiness seen across polls.',
            'Three local repetitions and one hosted repetition do not establish production performance or intervention benefit.',
        ],
    }
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(f"Verified {len(results)} retained runs; passed={report['passed']}")
    if not report['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
