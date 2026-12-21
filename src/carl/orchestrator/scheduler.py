import threading

from carl.common.schemas import JobStatus, Worker
from carl.orchestrator.job_store import JobStore
from carl.orchestrator.worker_store import WorkerStore


class Scheduler:
    def __init__(
        self, job_store: JobStore, worker_store: WorkerStore, max_jobs: int
    ) -> None:
        self._job_store = job_store
        self._worker_store = worker_store
        self._max_jobs: int = max_jobs
        self._lock = threading.Lock()

    def reserve(self, job_id: str) -> Worker | None:
        with self._lock:
            active_workers = self._worker_store.workers_active()
            _min: int = self._max_jobs
            worker_min: Worker | None = None

            for aw in active_workers:
                _max = self._job_store.count_running_jobs(aw.worker_id)
                if _max < self._max_jobs:
                    _min = min(_min, _max)
                    worker_min = aw
            if worker_min is None:
                return None
            self._job_store.update(
                job_id, status=JobStatus.RUNNING, worker_id=worker_min.worker_id
            )
            return worker_min
