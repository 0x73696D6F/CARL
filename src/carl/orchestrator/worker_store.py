import os
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

from carl.common.schemas import Worker, WorkerStatus

load_dotenv()
HEARTBEAT_WAIT = float(os.getenv("HEARTBEAT_SECONDS", "60.0"))
TIME_FOR_DIE = HEARTBEAT_WAIT + 5.0


class WorkerStore:
    def __init__(self) -> None:
        self._workers: dict[str, Worker] = {}
        self._lock = threading.Lock()

    def add(self, worker: Worker) -> None:
        with self._lock:
            self._workers[worker.worker_id] = worker

    def get(self, worker_id: str) -> Worker | None:
        with self._lock:
            found = self._workers.get(worker_id)
            if found:
                return found.model_copy()
            return None

    def workers_list(self) -> list[Worker]:
        with self._lock:
            res: list[Worker] = []
            for w in self._workers.values():
                res.append(w.model_copy())
            return res

    def update(self, worker_id: str, **fields) -> Worker | None:
        with self._lock:
            found = self._workers.get(worker_id)
            if found:
                if not fields.keys() <= Worker.model_fields.keys():
                    raise ValueError("campo non valido")
                updated = found.model_copy(update={**fields})
                self._workers[worker_id] = updated
                return updated.model_copy()
            return None

    def workers_active(self) -> list[Worker]:
        with self._lock:
            res: list[Worker] = []
            for w in self._workers.values():
                if w.status == WorkerStatus.ACTIVE:
                    res.append(w.model_copy())
            return res

    def is_active(self, worker_id: str | None) -> bool:
        if worker_id is None:
            return False
        worker = self._workers.get(worker_id)
        if worker:
            return worker.status == WorkerStatus.ACTIVE
        return False

    def still_alive(self):
        with self._lock:
            for w in self._workers.values():
                second = datetime.now(ZoneInfo("Europe/Rome")) - w.last_heartbeat
                if second.total_seconds() > TIME_FOR_DIE:
                    self._workers[w.worker_id] = w.model_copy(
                        update={"status": WorkerStatus.DEAD}
                    )

    def touch(self, worker_id: str) -> Worker | None:
        with self._lock:
            found = self._workers.get(worker_id)
            if found:
                touched = found.model_copy(
                    update={
                        "last_heartbeat": datetime.now(ZoneInfo("Europe/Rome")),
                        "status": WorkerStatus.ACTIVE,
                    }
                )
                self._workers[worker_id] = touched
                return touched.model_copy()
        return None
