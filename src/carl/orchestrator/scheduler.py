import threading

from carl.common.schemas import Job, JobStatus, Worker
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
            job = self._job_store.get(job_id)

            if job is None:
                return None

            if job.status != JobStatus.PENDING:
                return None

            self._worker_store.still_alive()
            active_workers = self._worker_store.workers_active()
            _min: int = self._max_jobs
            worker_min: Worker | None = None

            for aw in active_workers:
                _max = self._job_store.count_running_jobs(aw.worker_id)
                if _max < self._max_jobs and _max < _min:
                    _min = _max
                    worker_min = aw

            if worker_min is None:
                return None

            self._job_store.update(
                job_id, status=JobStatus.RUNNING, worker_id=worker_min.worker_id
            )
            return worker_min

    def release(self, job_id: str) -> Job | None:
        with self._lock:
            res = self._job_store.update(
                job_id,
                status=JobStatus.PENDING,
                worker_id=None
            )
            if res is None:
                return None
        return res

    def release_worker_jobs(self, worker_id: str):
        with self._lock:
            running_job = self._job_store.get_running_jobs(worker_id)
            for j in running_job:
                self._job_store.update(
                    j.job_id,
                    status=JobStatus.PENDING,
                    worker_id=None
                )
