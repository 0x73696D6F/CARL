from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class DispatchStatus(str, Enum):
    DISPATCHED = "dispatched"
    NO_CAPACITY = "no_capacity"
    JOB_FAILED = "job_failed"


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class CreateJobRequest(BaseModel):
    type: str = Field(..., examples=["calc_matrix"])
    params: dict[str, Any] = Field(default_factory=dict, examples=[{"digits": 1000}])


class CreateJobResponse(BaseModel):
    job_id: str
    status: JobStatus


class UpdateJobRequest(BaseModel):
    status: JobStatus
    exit_code: int
    result: Any | None = None
    error_message: str | None = None


class Job(BaseModel):
    job_id: str
    type: str
    params: dict[str, Any]
    status: JobStatus
    worker_id: str | None = None
    result: Any | None = None
    exit_code: int | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class WorkerStatus(str, Enum):
    ACTIVE = "active"
    DEAD = "dead"


class CreateWorker(BaseModel):
    host: str = Field(..., examples=["localhost"])
    port: int = Field(..., examples=[8001])


class CreateWorkerResponse(BaseModel):
    worker_id: str
    status: WorkerStatus


class Worker(BaseModel):
    worker_id: str
    status: WorkerStatus
    host: str
    port: int
    created_at: datetime
    last_heartbeat: datetime


class RunRequest(BaseModel):
    job_id: str
    type: str
    params: dict[str, Any] = Field(default_factory=dict)


class JobResponse(BaseModel):
    status: JobStatus
    exit_code: int | None = None
    result: Any | None = None
    error_message: str | None = None
