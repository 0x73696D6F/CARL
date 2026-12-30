import threading
from datetime import datetime
from zoneinfo import ZoneInfo

from carl.common.schemas import Job, JobStatus


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def add(self, job: Job) -> None:
        with self._lock:
            self._jobs[job.job_id] = job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            found = self._jobs.get(job_id)
            if found:
                return found.model_copy()
            return None

    def jobs_list(self) -> list[Job]:
        with self._lock:
            res: list[Job] = []
            for j in self._jobs.values():
                res.append(j.model_copy())
            return res

    def update(self, job_id: str, **fields) -> Job | None:
        with self._lock:
            found = self._jobs.get(job_id)
            if found:
                if not fields.keys() <= Job.model_fields.keys():
                    raise ValueError("campo non valido")
                updated = found.model_copy(
                    update={**fields, "updated_at": datetime.now(ZoneInfo("Europe/Rome"))}
                )
                self._jobs[job_id] = updated
                return updated.model_copy()
        return None

    def count_running_jobs(self, worker_id: str) -> int:
        count = 0
        with self._lock:
            for j in self._jobs.values():
                if j.worker_id == worker_id and j.status == JobStatus.RUNNING:
                    count += 1
            return count

    def get_running_jobs(self, worker_id: str) -> list[Job]:
        with self._lock:
            jobs: list[Job] = []
            for j in self._jobs.values():
                if j.worker_id == worker_id and j.status == JobStatus.RUNNING:
                    jobs.append(j.model_copy())
            return jobs

    def pending_jobs(self) -> list[Job]:
        with self._lock:
            pending_jobs: list[Job] = []
            for j in self._jobs.values():
                if j.status == JobStatus.PENDING:
                    pending_jobs.append(j.model_copy())
            return pending_jobs
