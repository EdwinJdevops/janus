"""Verify retained causal fixtures without emitting request bodies or credentials."""
import argparse
import json
import pathlib


def verify(directory):
    def read(name):
        return json.loads((directory / name).read_text())

    def lines(name):
        return [json.loads(line) for line in (directory / name).read_text().splitlines()]

    treatment = read('treatment.json')
    timeline = lines('timeline.jsonl')
    events = {row['event']: row for row in timeline}
    resumes = [row for row in timeline if row['event'] == 'backend_resumed']
    if len(resumes) != 1:
        raise ValueError(f'{directory.name}: expected exactly one backend resume')
    begin = events['fault_started']['time']
    end = resumes[0]['time']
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
    result = {
        'run': directory.name, 'treatment': treatment['treatment'],
        'scenario_sha256': treatment['scenario_sha256'], 'checks': checks,
        'passed': all(checks.values()), 'backend_resume_count': len(resumes),
        'backend_pause_seconds': end - begin,
        'expected_revision': revision, 'configmaps': len(objects),
        'kustomizations': len(kustomizations), 'snapshot_ready_true': ready,
        'snapshot_ready_limit': 'Snapshot readiness may change during periodic reconciliation; this is distinct from readiness previously observed by the fixture.',
        'critical_success_cycles_entirely_inside_pause': sum(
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
