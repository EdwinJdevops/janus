"""Bounded Flux retry comparison using an independent artifact and admission fixture."""
import base64
import collections
import hashlib
import gzip
import http.server
import io
import json
import os
import pathlib
import signal
import ssl
import subprocess
import tarfile
import threading
import time
import urllib.request
import urllib.error

SCENARIO_SHA256 = hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()

def stop_fixture(critical_stop, critical_thread, resume_backend, resume_timer, servers):
    """Attempt every shutdown action even when an earlier action fails."""
    critical_stop.set()
    errors = []

    def attempt(action):
        try:
            action()
        except Exception as error:
            errors.append(error)

    attempt(resume_backend)
    if critical_thread:
        attempt(lambda: critical_thread.join(timeout=10))
        if critical_thread.is_alive():
            errors.append(RuntimeError('Critical client did not stop'))
    if resume_timer:
        attempt(resume_timer.cancel)
        attempt(resume_timer.join)
    for server in servers:
        attempt(server.shutdown)
        attempt(server.server_close)
    if errors:
        raise errors[0]


def experiment(request, start, port, tmp, output, binaries, assets, treatment,
               api_port, etcd_port, cert, key, controller_token, fault_mode, backend_process, critical_token, pause_seconds):
    count = 8
    state = {'fault': False}
    artifacts = {}
    servers = []
    events = []
    event_lock = threading.Lock()
    admission_events = []
    transport_events = []
    readiness_seen = collections.defaultdict(set)
    resume_timer = None
    backend_paused = False
    resume_lock = threading.Lock()
    backend_resume_wall = None
    backend_resume_clock = None
    critical_stop = threading.Event()
    critical_thread = None
    critical_events = []
    periodic_fault = None
    critical_interval = 0.73 if fault_mode == 'etcd-pulse' else 1.0
    metric_samples = []
    def record(event, at=None, **values):
        row = {'event': event, 'time': time.time() if at is None else at, **values}
        with event_lock:
            events.append(row)
            with (output / 'timeline.jsonl').open('a') as stream:
                stream.write(json.dumps(row) + '\n')
        print(event, values, flush=True)

    def checked(method, path, body=None, expected=(200, 201)):
        code, text = request(method, path, body)
        if code not in expected:
            raise RuntimeError((method, path, code, text))
        return json.loads(text)

    kubeconfig = tmp / 'controller-kubeconfig.json'
    kubeconfig.write_text(json.dumps({
        'apiVersion': 'v1', 'kind': 'Config', 'current-context': 'janus',
        'clusters': [{'name': 'janus', 'cluster': {
            'server': f'https://127.0.0.1:{api_port}',
            'certificate-authority-data': base64.b64encode(cert.read_bytes()).decode()}}],
        'users': [{'name': 'controller', 'user': {'token': controller_token}}],
        'contexts': [{'name': 'janus', 'context': {'cluster': 'janus', 'user': 'controller'}}],
    }))
    kubeconfig.chmod(0o600)
    # CRDs are public inputs. Administrative commands use a separate ephemeral
    # kubeconfig supplied by the parent, never the user's current context.
    admin_config = tmp / 'admin-kubeconfig.json'
    admin_data = json.loads(kubeconfig.read_text())
    admin_data['users'][0]['user']['token'] = (tmp / 'tokens.csv').read_text().split(',')[0]
    admin_config.write_text(json.dumps(admin_data))
    admin_config.chmod(0o600)
    kubectl = [str(binaries / 'kubectl'), '--kubeconfig', str(admin_config), '--request-timeout=20s']
    for crd in sorted(assets.glob('*.yaml')):
        completed = subprocess.run(kubectl + ['apply', '-f', str(crd)], capture_output=True, text=True, timeout=60)
        if completed.returncode:
            raise RuntimeError(('CRD installation', crd.name, completed.stderr))
    subprocess.run(kubectl + ['wait', '--for=condition=Established', 'crd', '--all', '--timeout=60s'], check=True, capture_output=True, timeout=70)
    for namespace in ['flux-system', 'janus-workload', 'janus-critical']:
        checked('POST', '/api/v1/namespaces', {'apiVersion': 'v1', 'kind': 'Namespace', 'metadata': {'name': namespace}})
    critical_path = '/api/v1/namespaces/janus-critical/configmaps/recovery-probe'
    checked('POST', '/api/v1/namespaces/janus-critical/configmaps', {
        'apiVersion': 'v1', 'kind': 'ConfigMap', 'metadata': {'name': 'recovery-probe'}, 'data': {'sequence': '0'}})
    checked('POST', '/apis/rbac.authorization.k8s.io/v1/namespaces/janus-critical/roles', {
        'apiVersion': 'rbac.authorization.k8s.io/v1', 'kind': 'Role', 'metadata': {'name': 'recovery-probe'},
        'rules': [{'apiGroups': [''], 'resources': ['configmaps'], 'resourceNames': ['recovery-probe'], 'verbs': ['get', 'update']}]})
    checked('POST', '/apis/rbac.authorization.k8s.io/v1/namespaces/janus-critical/rolebindings', {
        'apiVersion': 'rbac.authorization.k8s.io/v1', 'kind': 'RoleBinding', 'metadata': {'name': 'recovery-probe'},
        'roleRef': {'apiGroup': 'rbac.authorization.k8s.io', 'kind': 'Role', 'name': 'recovery-probe'},
        'subjects': [{'kind': 'ServiceAccount', 'namespace': 'janus-critical', 'name': 'recovery'}]})

    def critical_client():
        context = ssl.create_default_context(cafile=str(cert))
        sequence = 0
        while not critical_stop.is_set():
            started = time.time()
            clock = time.monotonic()
            event = {'started': started, 'sequence': sequence}
            try:
                headers = {'Authorization': 'Bearer ' + critical_token, 'Content-Type': 'application/json'}
                endpoint = f'https://127.0.0.1:{api_port}' + critical_path
                with urllib.request.urlopen(urllib.request.Request(endpoint, headers=headers), context=context, timeout=2) as response:
                    resource = json.load(response)
                resource['data']['sequence'] = str(sequence)
                update = urllib.request.Request(endpoint, headers=headers, data=json.dumps(resource).encode(), method='PUT')
                with urllib.request.urlopen(update, context=context, timeout=2) as response:
                    event['status'] = response.status
            except urllib.error.HTTPError as error:
                event['status'] = error.code
                error.close()
            except (OSError, urllib.error.URLError) as error:
                event['error'] = type(error).__name__
            event['duration_seconds'] = time.monotonic() - clock
            event['finished'] = time.time()
            critical_events.append(event)
            sequence += 1
            critical_stop.wait(max(0, critical_interval - (time.monotonic() - clock)))

    def verify_critical_authority():
        context = ssl.create_default_context(cafile=str(cert))
        checks = {}
        for path, expected in [
            (critical_path, 200),
            ('/api/v1/namespaces/janus-workload/configmaps', 403),
            ('/apis/admissionregistration.k8s.io/v1/validatingwebhookconfigurations', 403),
        ]:
            probe = urllib.request.Request(f'https://127.0.0.1:{api_port}' + path,
                headers={'Authorization': 'Bearer ' + critical_token})
            try:
                with urllib.request.urlopen(probe, context=context, timeout=5) as response:
                    status = response.status
            except urllib.error.HTTPError as error:
                status = error.code
                error.close()
            checks[path] = status
            if status != expected:
                raise RuntimeError(('Critical-client authority check', path, status, expected))
        (output / 'critical-authority.json').write_text(json.dumps(checks, indent=2))
    checked('POST', '/apis/rbac.authorization.k8s.io/v1/clusterrolebindings', {
        'apiVersion': 'rbac.authorization.k8s.io/v1', 'kind': 'ClusterRoleBinding',
        'metadata': {'name': 'janus-controller'},
        'roleRef': {'apiGroup': 'rbac.authorization.k8s.io', 'kind': 'ClusterRole', 'name': 'cluster-admin'},
        'subjects': [{'kind': 'ServiceAccount', 'name': 'controller', 'namespace': 'flux-system'}],
    })
    if treatment == 'tuned':
        checked('POST', '/apis/flowcontrol.apiserver.k8s.io/v1/prioritylevelconfigurations', {
            'apiVersion': 'flowcontrol.apiserver.k8s.io/v1', 'kind': 'PriorityLevelConfiguration',
            'metadata': {'name': 'janus-controller'}, 'spec': {'type': 'Limited', 'limited': {
                'nominalConcurrencyShares': 5, 'lendablePercent': 0,
                'limitResponse': {'type': 'Queue', 'queuing': {'queues': 16, 'handSize': 4, 'queueLengthLimit': 16}}}}})
        checked('POST', '/apis/flowcontrol.apiserver.k8s.io/v1/flowschemas', {
            'apiVersion': 'flowcontrol.apiserver.k8s.io/v1', 'kind': 'FlowSchema',
            'metadata': {'name': 'janus-controller'}, 'spec': {
                'matchingPrecedence': 500, 'priorityLevelConfiguration': {'name': 'janus-controller'},
                'distinguisherMethod': {'type': 'ByUser'}, 'rules': [{
                    'subjects': [{'kind': 'ServiceAccount', 'serviceAccount': {'name': 'controller', 'namespace': 'flux-system'}}],
                    'resourceRules': [{'verbs': ['*'], 'apiGroups': ['*'], 'resources': ['*'], 'namespaces': ['*'], 'clusterScope': True}],
                    'nonResourceRules': [{'verbs': ['*'], 'nonResourceURLs': ['*']}]}]}})

    class Artifact(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = artifacts.get(self.path)
            if body is None:
                self.send_error(404)
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args):
            pass

    class Admission(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            review = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            allowed = not state['fault']
            admission_events.append({'time': time.time(), 'allowed': allowed,
                'operation': review['request']['operation'],
                'dryRun': review['request'].get('dryRun', False),
                'name': review['request']['name'],
                'user': review['request']['userInfo']['username']})
            response = {'uid': review['request']['uid'], 'allowed': allowed}
            if not allowed:
                response['status'] = {'code': 429, 'message': 'bounded JANUS retry experiment'}
            data = json.dumps({'apiVersion': 'admission.k8s.io/v1', 'kind': 'AdmissionReview', 'response': response}).encode()
            try:
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                transport_events.append({'time': time.time(), 'event': 'client_disconnected',
                    'uid': review['request']['uid']})
        def log_message(self, *args):
            pass

    class FixtureServer(http.server.ThreadingHTTPServer):
        request_queue_size = 128
        daemon_threads = False
        def finish_request(self, connection, address):
            connection.settimeout(10)
            if hasattr(self, 'tls_context'):
                with self.tls_context.wrap_socket(connection, server_side=True) as wrapped:
                    self.RequestHandlerClass(wrapped, address, self)
            else:
                self.RequestHandlerClass(connection, address, self)

    def serve(handler, tls=False):
        server = FixtureServer(('127.0.0.1', 0), handler)
        if tls:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert, key)
            server.tls_context = context
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server.server_port

    def make_artifact(revision):
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode='w') as archive:
            for app in range(count):
                resources = []
                for item in range(4):
                    name = f'cm-{item}.json'
                    resources.append(name)
                    body = json.dumps({'apiVersion': 'v1', 'kind': 'ConfigMap', 'metadata': {
                        'name': f'app-{app}-cm-{item}', 'namespace': 'janus-workload'},
                        'data': {'revision': str(revision)}}).encode()
                    info = tarfile.TarInfo(f'app-{app}/{name}')
                    info.size = len(body)
                    archive.addfile(info, io.BytesIO(body))
                body = json.dumps({'apiVersion': 'kustomize.config.k8s.io/v1beta1', 'kind': 'Kustomization', 'resources': resources}).encode()
                info = tarfile.TarInfo(f'app-{app}/kustomization.yaml')
                info.size = len(body)
                archive.addfile(info, io.BytesIO(body))
        body = gzip.compress(data.getvalue(), mtime=0)
        artifacts[f'/{revision}.tar.gz'] = body
        (output / f'artifact-{revision}.tar.gz').write_bytes(body)
        return hashlib.sha256(body).hexdigest()

    source_path = '/apis/source.toolkit.fluxcd.io/v1/namespaces/flux-system/gitrepositories'
    ks_path = '/apis/kustomize.toolkit.fluxcd.io/v1/namespaces/flux-system/kustomizations'
    def revision(number, artifact_port):
        digest = make_artifact(number)
        source = checked('GET', source_path + '/fixture')
        source['status'] = {'observedGeneration': 1, 'artifact': {
            'path': f'fixture/{number}.tar.gz', 'url': f'http://127.0.0.1:{artifact_port}/{number}.tar.gz',
            'revision': f'main@sha1:{number:040x}', 'digest': 'sha256:' + digest,
            'lastUpdateTime': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())},
            'conditions': [{'type': 'Ready', 'status': 'True', 'reason': 'Succeeded',
                'message': 'Local fixture artifact', 'lastTransitionTime': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}]}
        checked('PUT', source_path + '/fixture/status', source)

    def snapshot(name):
        code, metrics = request('GET', '/metrics')
        if code != 200:
            raise RuntimeError(('metrics', code))
        (output / f'{name}-apiserver.prom').write_text(metrics)
        with urllib.request.urlopen(f'http://127.0.0.1:{etcd_port}/metrics', timeout=5) as response:
            (output / f'{name}-etcd.prom').write_bytes(response.read())
        if controller_process.poll() is None:
            with urllib.request.urlopen(f'http://127.0.0.1:{metrics_port}/metrics', timeout=5) as response:
                (output / f'{name}-controller.prom').write_bytes(response.read())
        (output / f'{name}-kustomizations.json').write_text(json.dumps(checked('GET', ks_path), indent=2))
        (output / f'{name}-configmaps.json').write_text(json.dumps(checked('GET', '/api/v1/namespaces/janus-workload/configmaps'), indent=2))

    def converged(number):
        objects = checked('GET', '/api/v1/namespaces/janus-workload/configmaps')['items']
        if len(objects) != count * 4 or any(item.get('data', {}).get('revision') != str(number) for item in objects):
            return False
        items = checked('GET', ks_path)['items']
        target = f'main@sha1:{number:040x}'
        for item in items:
            status = item.get('status', {})
            if status.get('lastAppliedRevision') == target and any(
                condition['type'] == 'Ready' and condition['status'] == 'True'
                for condition in status.get('conditions', [])):
                readiness_seen[number].add(item['metadata']['name'])
        names = {item['metadata']['name'] for item in items}
        return len(items) == count and names <= readiness_seen[number] and all(
            item.get('status', {}).get('lastAppliedRevision') == target for item in items)

    def wait_convergence(number, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if converged(number):
                return
            time.sleep(1)
        raise RuntimeError(f'revision {number} failed to converge within {timeout}s')

    def resume_backend():
        nonlocal backend_paused, backend_resume_wall, backend_resume_clock
        if periodic_fault is not None:
            periodic_fault.close()
        with resume_lock:
            if backend_paused:
                backend_process.send_signal(signal.SIGCONT)
                backend_resume_wall = time.time()
                backend_resume_clock = time.monotonic()
                backend_paused = False
                record('backend_resumed', at=backend_resume_wall)

    def sample_metrics(phase):
        prefixes = ('process_cpu_seconds_total', 'process_resident_memory_bytes',
                    'apiserver_flowcontrol_current_inqueue_requests',
                    'apiserver_flowcontrol_current_executing_requests',
                    'etcd_server_proposals_pending',
                    'etcd_disk_backend_commit_duration_seconds_sum',
                    'etcd_disk_backend_commit_duration_seconds_count')
        for component in ('apiserver', 'etcd'):
            row = {'phase': phase, 'component': component, 'started': time.time()}
            try:
                if component == 'apiserver':
                    status, body = request('GET', '/metrics')
                    if status != 200:
                        raise RuntimeError('metrics HTTP ' + str(status))
                else:
                    with urllib.request.urlopen(f'http://127.0.0.1:{etcd_port}/metrics', timeout=5) as response:
                        body = response.read().decode()
                row['values'] = {}
                for line in body.splitlines():
                    if line.startswith(prefixes):
                        key, value = line.rsplit(' ', 1)
                        row['values'][key] = float(value)
            except (OSError, urllib.error.URLError, RuntimeError) as error:
                row['error'] = type(error).__name__
            row['finished'] = time.time()
            metric_samples.append(row)

    try:
        artifact_port = serve(Artifact)
        admission_port = serve(Admission, tls=True)
        checked('POST', '/apis/admissionregistration.k8s.io/v1/validatingwebhookconfigurations', {
            'apiVersion': 'admissionregistration.k8s.io/v1', 'kind': 'ValidatingWebhookConfiguration',
            'metadata': {'name': 'janus-workload'}, 'webhooks': [{
                'name': 'retry.janus.local', 'admissionReviewVersions': ['v1'], 'sideEffects': 'None',
                'failurePolicy': 'Fail', 'timeoutSeconds': 2,
                'clientConfig': {'url': f'https://127.0.0.1:{admission_port}/', 'caBundle': base64.b64encode(cert.read_bytes()).decode()},
                'namespaceSelector': {'matchLabels': {'kubernetes.io/metadata.name': 'janus-workload'}},
                'rules': [{'operations': ['CREATE', 'UPDATE'], 'apiGroups': [''], 'apiVersions': ['v1'], 'resources': ['configmaps'], 'scope': 'Namespaced'}]}]})
        checked('POST', source_path, {'apiVersion': 'source.toolkit.fluxcd.io/v1', 'kind': 'GitRepository',
            'metadata': {'name': 'fixture', 'namespace': 'flux-system'}, 'spec': {'interval': '1m', 'url': 'https://example.invalid/fixture'}})
        revision(1, artifact_port)
        for app in range(count):
            spec = {'interval': '10s', 'path': f'./app-{app}', 'prune': False, 'timeout': '15s',
                'sourceRef': {'kind': 'GitRepository', 'name': 'fixture'}}
            if treatment == 'tuned':
                spec['retryInterval'] = '30s'
            checked('POST', ks_path, {'apiVersion': 'kustomize.toolkit.fluxcd.io/v1', 'kind': 'Kustomization',
                'metadata': {'name': f'app-{app}', 'namespace': 'flux-system'}, 'spec': spec})
        controller = assets / 'kustomize-controller'
        with controller.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        crd_hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in assets.glob('*.yaml')}
        (output / 'treatment.json').write_text(json.dumps({'treatment': treatment, 'apps': count,
            'objects': count * 4, 'interval': '10s', 'retryInterval': '30s' if treatment == 'tuned' else '10s (inherits interval)',
            'concurrent': 1 if treatment == 'tuned' else 4,
            'fault_seconds': 35 if fault_mode == 'admission' else pause_seconds,
            'controller_during_fault': treatment != 'fault-only',
            'critical_identity': 'system:serviceaccount:janus-critical:recovery',
            'critical_cycle_spacing_seconds': critical_interval,
            'pulse_pause_seconds': 0.25 if fault_mode == 'etcd-pulse' else None,
            'pulse_period_seconds': 1.0 if fault_mode == 'etcd-pulse' else None,
            'fault_mode': fault_mode, 'controller_sha256': digest,
            'scenario_sha256': SCENARIO_SHA256,
            'runner_sha256': hashlib.sha256(pathlib.Path(__file__).with_name('run.py').read_bytes()).hexdigest(),
            'fault_driver_sha256': hashlib.sha256(pathlib.Path(__file__).with_name('backend_fault.py').read_bytes()).hexdigest() if fault_mode == 'etcd-pulse' else None,
            'crd_sha256': crd_hashes, 'controller_image': 'ghcr.io/fluxcd/kustomize-controller@sha256:37db29b25dae35b881a5e064acedb0cc954442da453a39eaa0eab7a90dbecc4e'}, indent=2))
        (output / 'environment.json').write_text(json.dumps({'kernel': list(os.uname()),
            'loadavg': list(os.getloadavg()),
            'meminfo': pathlib.Path('/proc/meminfo').read_text()}, indent=2))
        metrics_port = port()
        environment = dict(os.environ, KUBECONFIG=str(kubeconfig), RUNTIME_NAMESPACE='flux-system')
        controller_process = start('flux', [str(controller),
            '--metrics-addr=127.0.0.1:' + str(metrics_port), '--health-addr=127.0.0.1:' + str(port()),
            '--concurrent=' + ('1' if treatment == 'tuned' else '4'), '--log-level=info'], env=environment)
        record('controller_started', treatment=treatment)
        wait_convergence(1, 120)
        record('baseline_converged')
        verify_critical_authority()
        critical_thread = threading.Thread(target=critical_client)
        critical_thread.start()
        snapshot('healthy')
        record('healthy_started')
        healthy_deadline = time.monotonic() + 35
        revision(2, artifact_port)
        wait_convergence(2, 35)
        time.sleep(max(0, healthy_deadline - time.monotonic()))
        if not converged(2):
            snapshot('healthy-failed')
            raise RuntimeError('healthy revision did not converge during observation window')
        record('healthy_ended')
        snapshot('healthy-end')
        if treatment == 'fault-only':
            controller_process.terminate()
            controller_process.wait(timeout=15)
            record('controller_stopped_for_control')
        if fault_mode == 'etcd-pulse':
            from backend_fault import PulseFault
            sample_metrics('fault-baseline')
            periodic_fault = PulseFault(backend_process, pause_seconds, record=record)
            periodic_fault.start()
            fault_deadline = periodic_fault.deadline
            record('fault_started', at=periodic_fault.started_wall, mode=fault_mode, backend_pid=backend_process.pid)
            revision(3, artifact_port)
            record('source_revision_published')
            observed_during_fault = False
            while time.monotonic() < fault_deadline:
                sample_metrics('fault')
                if converged(2 if treatment == 'fault-only' else 3) and not observed_during_fault:
                    observed_during_fault = True
                    record('control_state_observed_during_fault' if treatment == 'fault-only'
                           else 'workload_observed_during_fault', revision=2 if treatment == 'fault-only' else 3)
                time.sleep(min(5, max(0, fault_deadline - time.monotonic())))
        elif fault_mode == 'admission':
            state['fault'] = True
            fault_deadline = time.monotonic() + 35
            record('fault_started', mode=fault_mode)
            revision(3, artifact_port)
        else:
            revision(3, artifact_port)
            record('source_revision_published')
            if backend_process.poll() is not None:
                raise RuntimeError('etcd exited before pause injection')
            # Keep the watchdog from resuming before SIGSTOP is delivered if
            # this thread is descheduled during fault setup.
            with resume_lock:
                backend_paused = True
                resume_timer = threading.Timer(pause_seconds, resume_backend)
                resume_timer.start()
                backend_process.send_signal(signal.SIGSTOP)
            fault_deadline = time.monotonic() + pause_seconds
            record('fault_started', mode=fault_mode)
        time.sleep(max(0, fault_deadline - time.monotonic()))
        state['fault'] = False
        resume_backend()
        recovery = backend_resume_clock if fault_mode == 'etcd-pause' else time.monotonic()
        recovery_wall = (backend_resume_wall if fault_mode == 'etcd-pause' else
                         periodic_fault.ended_wall if periodic_fault is not None else time.time())
        record('fault_ended', at=recovery_wall)
        if periodic_fault is not None:
            sample_metrics('fault-end')
        snapshot('recovery-start')
        target_revision = 2 if treatment == 'fault-only' else 3
        wait_convergence(target_revision, 120)
        critical_deadline = recovery_wall + 15
        while not any(event.get('status') == 200 and event['started'] >= recovery_wall
                      and event['finished'] <= critical_deadline for event in critical_events):
            if time.time() >= critical_deadline:
                raise RuntimeError('Recovery-critical client failed to recover')
            time.sleep(0.1)
        record('recovered', convergence_seconds=time.monotonic() - recovery,
               workload_convergence_applicable=treatment != 'fault-only', expected_revision=target_revision)
        time.sleep(max(0, critical_deadline - time.time()))
        record('critical_observation_ended')
        snapshot('recovered')
    finally:
        state['fault'] = False
        stop_fixture(critical_stop, critical_thread, resume_backend, resume_timer, servers)
        (output / 'critical-client.jsonl').write_text(''.join(json.dumps(row) + '\n' for row in critical_events))
        (output / 'admissions.jsonl').write_text(''.join(json.dumps(row) + '\n' for row in admission_events))
        (output / 'transport.jsonl').write_text(''.join(json.dumps(row) + '\n' for row in transport_events))
        if metric_samples:
            (output / 'metrics-samples.jsonl').write_text(''.join(json.dumps(row) + '\n' for row in metric_samples))
        record('fixture_stopped')
