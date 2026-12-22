import json
import pathlib
import tempfile
import unittest

from analyze_flux import analyze, percentile


class AuditPhaseTests(unittest.TestCase):
    def test_request_started_before_pause_still_counts_as_in_flight(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = pathlib.Path(temporary)
            (directory / 'treatment.json').write_text(json.dumps({'treatment': 'default'}))
            (directory / 'cleanup.json').write_text(json.dumps({'processes_stopped': True}))
            timeline = [
                {'event': 'healthy_started', 'time': 0},
                {'event': 'healthy_ended', 'time': 5},
                {'event': 'fault_started', 'time': 5},
                {'event': 'fault_ended', 'time': 10},
                {'event': 'recovered', 'time': 15, 'convergence_seconds': 5,
                 'workload_convergence_applicable': False},
            ]
            (directory / 'timeline.jsonl').write_text('\n'.join(json.dumps(row) for row in timeline))
            request = {
                'stage': 'ResponseComplete', 'verb': 'patch',
                'user': {'username': 'system:serviceaccount:flux-system:controller'},
                'requestReceivedTimestamp': '1970-01-01T00:00:04Z',
                'stageTimestamp': '1970-01-01T00:00:12Z',
                'responseStatus': {'code': 200},
                'objectRef': {'resource': 'configmaps', 'namespace': 'janus-workload'},
            }
            administrator = dict(request, user={'username': 'janus'})
            watch = dict(request, verb='watch')
            (directory / 'audit.jsonl').write_text('\n'.join(json.dumps(row) for row in [request, administrator, watch]))
            (directory / 'admissions.jsonl').write_text('')
            critical = [
                {'started': 1, 'finished': 1.2, 'duration_seconds': 0.2, 'status': 200},
                {'started': 6, 'finished': 8, 'duration_seconds': 2, 'error': 'TimeoutError'},
                {'started': 11, 'finished': 11.2, 'duration_seconds': 0.2, 'status': 200},
            ]
            (directory / 'critical-client.jsonl').write_text('\n'.join(json.dumps(row) for row in critical))
            result = analyze(directory)
            fault = result['phases']['fault']
            self.assertEqual(fault['requests'], 0)
            self.assertEqual(fault['requests_overlapping_phase'], 1)
            self.assertEqual(fault['overlapping_request_seconds'], 5)
            self.assertEqual(fault['p99_total_latency_of_overlapping_requests_ms'], 8000)
            self.assertEqual(result['phases']['recovery']['overlapping_request_seconds'], 2)
            self.assertIsNone(result['workload_convergence_seconds'])
            self.assertEqual(result['critical_client']['fault']['successful_updates'], 0)
            self.assertEqual(result['critical_client']['fault']['p95_cycle_seconds'], 2)
            self.assertIsNone(result['critical_client']['fault']['p95_successful_cycle_seconds'])
            self.assertEqual(result['critical_client']['recovery']['successful_updates'], 1)
            self.assertAlmostEqual(result['critical_client']['recovery']['p95_successful_cycle_seconds'], 0.2)
            self.assertAlmostEqual(result['critical_client']['first_post_fault_success_seconds'], 1.2)

    def test_nearest_rank_percentiles(self):
        self.assertEqual(percentile(list(range(1, 101)), 0.95), 95)
        self.assertEqual(percentile([7], 0.99), 7)
        self.assertIsNone(percentile([], 0.99))


class PulseAccountingTests(unittest.TestCase):
    def test_cross_boundary_cycle_and_pulses(self):
        from analyze_flux import pulse_summary
        timeline = [
            {'event':'backend_pulse_paused','cycle':0,'time':0,'monotonic':100},
            {'event':'backend_pulse_resumed','cycle':0,'time':.25,'monotonic':100.25},
            {'event':'source_revision_published','time':1},
        ]
        probes = [
            {'started':0,'finished':.3,'status':200,'duration_seconds':.3},
            {'started':9,'finished':11,'status':200,'duration_seconds':2},
            {'started':2,'finished':4,'error':'TimeoutError','duration_seconds':2},
        ]
        result = pulse_summary(timeline, probes, 0, 10)
        self.assertEqual(result['completed_cycles_inside_fault'], 2)
        self.assertEqual(result['success_fraction'], .5)
        self.assertEqual(result['cycles_started_inside_finishing_after_fault'], 1)
        self.assertEqual(result['cycles_overlapping_a_pause'], 1)
        self.assertAlmostEqual(result['pause_fraction'], .025)
        self.assertEqual(result['longest_success_gap_seconds'], 9.7)
        self.assertTrue(result['source_published_inside_fault'])
        timeline.pop(1)
        self.assertEqual(pulse_summary(timeline, probes, 0, 10)['unmatched_pulses'], 1)

class PulseVerifierTests(unittest.TestCase):
    def test_valid_fixture_rejects_missing_metrics_and_outside_publication(self):
        from unittest.mock import patch
        from verify_pulse_evidence import verify
        with tempfile.TemporaryDirectory() as temporary:
            directory = pathlib.Path(temporary)
            data = {
                'treatment.json': {'treatment':'default','fault_mode':'etcd-pulse','scenario_sha256':'fixture'},
                'cleanup.json': {'processes_stopped':True},
                'recovered-configmaps.json': {'items':[{'metadata':{'name':f'app-{a}-cm-{i}'},'data':{'revision':'3'}} for a in range(8) for i in range(4)]},
                'recovered-kustomizations.json': {'items':[{'metadata':{'name':f'app-{a}'},'status':{'lastAppliedRevision':f'main@sha1:{3:040x}'}} for a in range(8)]},
                'critical-authority.json': {'/api/v1/namespaces/janus-critical/configmaps/recovery-probe':200,'/api/v1/namespaces/janus-workload/configmaps':403,'/apis/admissionregistration.k8s.io/v1/validatingwebhookconfigurations':403},
            }
            for name, value in data.items():
                (directory/name).write_text(json.dumps(value))
            timeline = [{'event':'fault_started','time':0},{'event':'fault_ended','time':35},{'event':'recovered','time':36,'workload_convergence_applicable':True}]
            (directory/'timeline.jsonl').write_text('\n'.join(map(json.dumps,timeline)))
            (directory/'critical-client.jsonl').write_text(json.dumps({'started':35.1,'finished':35.2,'status':200}))
            pulse = {'completed_cycles_inside_fault':30,'success_fraction':1,'longest_success_gap_seconds':1,'pulse_count':35,'unmatched_pulses':0,'duplicate_pulse_events':0,'pause_fraction':.25,'max_pause_seconds':.25,'minimum_pause_seconds':.25,'source_published_inside_fault':True}
            resources = {c:{'complete_fault_samples':7,'has_complete_baseline':True,'has_complete_end':True,'scrape_errors':0} for c in ('apiserver','etcd')}
            analysis = {'pulse':pulse,'resource_samples':resources}
            with patch('verify_pulse_evidence.analyze', return_value=analysis):
                self.assertTrue(verify(directory)['passed'])
                resources['etcd']['complete_fault_samples'] = 0
                self.assertFalse(verify(directory)['passed'])
                resources['etcd']['complete_fault_samples'] = 7
                pulse['source_published_inside_fault'] = False
                self.assertFalse(verify(directory)['passed'])

    def test_empty_metrics_do_not_satisfy_coverage(self):
        from analyze_flux import resource_summary
        rows = [{'component':'etcd','phase':'fault','started':i,'finished':i+.1,'values':{}} for i in range(7)]
        self.assertEqual(resource_summary(rows)['etcd']['complete_fault_samples'], 0)

class StrictWindowTests(unittest.TestCase):
    def test_metrics_scrape_crossing_end_is_not_fault_coverage(self):
        from analyze_flux import resource_summary
        metrics = {'process_cpu_seconds_total':1,'process_resident_memory_bytes':2,'etcd_server_proposals_pending':0,'etcd_disk_backend_commit_duration_seconds_sum':.1,'etcd_disk_backend_commit_duration_seconds_count':1}
        rows = [{'component':'etcd','phase':'fault','started':s,'finished':e,'values':metrics} for s,e in [(-1,.1),(0,.1),(9.9,10.1),(10,10.1)]]
        self.assertEqual(resource_summary(rows,(0,10))['etcd']['complete_fault_samples'],1)

    def test_cycle_and_observed_convergence_end_boundaries(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = pathlib.Path(temporary)
            for name, value in [('treatment.json',{'treatment':'default','fault_mode':'etcd-pulse'}),('cleanup.json',{'processes_stopped':True})]:
                (directory/name).write_text(json.dumps(value))
            base = [{'event':'healthy_started','time':0},{'event':'healthy_ended','time':5},{'event':'fault_started','time':5},{'event':'backend_resumed','time':5.25},{'event':'fault_ended','time':10},{'event':'recovered','time':15,'convergence_seconds':5}]
            for name in ('audit.jsonl','admissions.jsonl'):
                (directory/name).write_text('')
            probes = [{'started':9,'finished':10,'duration_seconds':1,'status':200},{'started':9.5,'finished':10.5,'duration_seconds':1,'status':200},{'started':10,'finished':10.2,'duration_seconds':.2,'status':200}]
            (directory/'critical-client.jsonl').write_text('\n'.join(map(json.dumps,probes)))
            for observed, expected in [(9.99,4.99),(10,None),(4,None)]:
                (directory/'timeline.jsonl').write_text('\n'.join(map(json.dumps,base+[{'event':'workload_observed_during_fault','time':observed}])))
                result=analyze(directory)
                self.assertEqual(result['critical_client']['fault']['completed_inside_window'],1)
                self.assertEqual(result['critical_client']['fault']['successful_updates'],2)
                self.assertEqual(result['pulse']['completed_cycles_inside_fault'],1)
                self.assertEqual(result['phases']['fault']['duration_seconds'],5)
                value=result['first_observed_workload_convergence_from_fault_start_seconds']
                if expected is None:
                    self.assertIsNone(value)
                else:
                    self.assertAlmostEqual(value,expected)


if __name__ == '__main__':
    unittest.main()
