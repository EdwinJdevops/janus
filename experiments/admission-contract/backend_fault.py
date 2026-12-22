"""Bounded intermittent suspension of an explicitly owned subprocess."""
import math
import queue
import signal
import threading
import time


class PulseFault:
    def __init__(self, process, duration, paused=0.25, period=1.0, record=lambda *a, **k: None):
        if not all(math.isfinite(v) for v in (duration, paused, period)) or not (0 < duration <= 60 and 0 < paused < period <= 5):
            raise ValueError('Require duration in (0,60] and 0 < paused < period <= 5')
        self.process, self.duration, self.paused, self.period, self.record = process, duration, paused, period, record
        self.lock = threading.Lock()
        self.stopped = threading.Event()
        self.ready = threading.Event()
        self.errors = []
        self.started_wall = self.ended_wall = self.deadline = None
        self.worker = self.timer = None
        self.suspended = False
        self.cycle = None
        self.observations = queue.Queue(maxsize=512)
        self.recorder = None
        self.recorder_closed = False

    def _emit(self, observation):
        if observation is not None:
            try:
                self.observations.put_nowait(observation)
            except queue.Full:
                self.errors.append(RuntimeError('Fault observation queue full'))
                self.stop()

    def _record(self):
        while True:
            observation = self.observations.get()
            if observation is None:
                return
            try:
                event, wall, clock, cycle = observation
                self.record(event, at=wall, cycle=cycle, monotonic=clock)
            except Exception as error:
                self.errors.append(error)
                self.stop()

    def start(self):
        if self.worker is not None or self.stopped.is_set():
            raise RuntimeError('Fault is single-use')
        if self.process.poll() is not None:
            raise RuntimeError('Backend is not live')
        self.recorder = threading.Thread(target=self._record, daemon=True)
        self.recorder.start()
        self.worker = threading.Thread(target=self._run, daemon=True)
        self.worker.start()
        if not self.ready.wait(5):
            self.close()
            raise RuntimeError('First backend suspension timed out')
        if self.errors:
            self.close()
        return self

    def _run(self):
        cycle = 0
        try:
            while not self.stopped.is_set():
                with self.lock:
                    if self.stopped.is_set() or (self.deadline is not None and time.monotonic() >= self.deadline):
                        break
                    if self.process.poll() is not None:
                        raise RuntimeError('Backend exited during fault')
                    self.process.send_signal(signal.SIGSTOP)
                    wall, clock = time.time(), time.monotonic()
                    self.suspended = True
                    self.cycle = cycle
                    observation = ('backend_pulse_paused', wall, clock, cycle)
                    if self.started_wall is None:
                        self.started_wall = wall
                        self.deadline = clock + self.duration
                        self.timer = threading.Timer(self.duration, self.stop)
                        self.timer.daemon = True
                        self.timer.start()
                        self.ready.set()
                self._emit(observation)
                self.stopped.wait(max(0, min(clock + self.paused, self.deadline) - time.monotonic()))
                with self.lock:
                    observation = self._resume()
                self._emit(observation)
                if time.monotonic() >= self.deadline:
                    break
                self.stopped.wait(max(0, clock + self.period - time.monotonic()))
                cycle += 1
        except Exception as error:
            self.errors.append(error)
        finally:
            self.ready.set()
            self.stop()

    def _resume(self):
        if self.suspended:
            try:
                if self.process.poll() is None:
                    self.process.send_signal(signal.SIGCONT)
                    return ('backend_pulse_resumed', time.time(), time.monotonic(), self.cycle)
            finally:
                self.suspended = False

    def stop(self):
        self.stopped.set()
        try:
            with self.lock:
                observation = self._resume()
                if self.ended_wall is None:
                    self.ended_wall = time.time()
            self._emit(observation)
        except Exception as error:
            self.errors.append(error)

    def close(self):
        self.stop()
        for thread in (self.worker, self.timer):
            if thread is not None and thread is not threading.current_thread():
                if thread is self.timer:
                    thread.cancel()
                thread.join(5)
                if thread.is_alive():
                    self.errors.append(RuntimeError('Fault thread did not stop'))
        if self.recorder is not None and not self.recorder_closed:
            self.recorder_closed = True
            try:
                self.observations.put(None, timeout=1)
            except queue.Full:
                self.errors.append(RuntimeError('Fault recorder queue did not drain'))
        if self.recorder is not None and self.recorder is not threading.current_thread():
            self.recorder.join(5)
            if self.recorder.is_alive():
                self.errors.append(RuntimeError('Fault recorder did not stop'))
        if self.errors:
            raise self.errors[0]
