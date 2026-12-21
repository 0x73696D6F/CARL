import uuid
from datetime import UTC, datetime

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException
from rich.console import Console

from carl.common.schemas import (
    CreateJobRequest,
    CreateJobResponse,
    CreateWorker,
    CreateWorkerResponse,
    Job,
    JobStatus,
    UpdateJobRequest,
    Worker,
    WorkerStatus,
)
from carl.orchestrator.job_store import JobStore
from carl.orchestrator.scheduler import Scheduler
from carl.orchestrator.worker_store import WorkerStore

job_store = JobStore()
worker_store = WorkerStore()

scheduler = Scheduler(job_store, worker_store, 5)


console = Console()
err_console = Console(stderr=True)
app = FastAPI()


@app.get("/jobs", response_model=list[Job])
def get_jobs():
    return job_store.jobs_list()


@app.post("/workers/register", response_model=CreateWorkerResponse)
def register_worker(req: CreateWorker):
    id = uuid.uuid4()
    now = datetime.now(UTC)
    new_worker = Worker(
        worker_id=str(id),
        status=WorkerStatus.ACTIVE,
        host=req.host,
        port=req.port,
        created_at=now,
        last_heartbeat=now,
    )
    worker_store.add(new_worker)
    return {"worker_id": str(id), "status": WorkerStatus.ACTIVE}


@app.get("/jobs/{job_id}", response_model=Job)
def get_job(job_id: str):
    search = job_store.get(job_id)
    if search is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return search


@app.post("/jobs/{job_id}", response_model=str)
def modify_job(req: UpdateJobRequest):
    job_store.update(
        req.job_id,
        status=req.status,
        exit_code=req.exit_code,
        updated_at=datetime.now(UTC),
    )
    return "Job modificato e finito"


@app.post("/jobs", response_model=CreateJobResponse, status_code=201)
def post_jobs(req: CreateJobRequest, backgorund_tasks: BackgroundTasks):
    job_id = str(uuid.uuid4())
    now = datetime.now(UTC)
    console.print(req.params)
    new_job = Job(
        job_id=job_id,
        type=req.type,
        params=req.params,
        status=JobStatus.PENDING,
        created_at=now,
        updated_at=now,
    )
    job_store.add(new_job)
    backgorund_tasks.add_task(_dispatch, job_id)
    return CreateJobResponse(job_id=new_job.job_id, status=new_job.status)


def _dispatch(job_id: str):
    new_job = job_store.get(job_id)
    worker = scheduler.reserve(job_id)
    if worker is None:
        return
    console.print(f"http://{worker.host}:{worker.port}/run")

    if new_job:
        try:
            res = httpx.request(
                "POST",
                f"{worker.host}:{worker.port}/run",
                json={
                    "job_id": new_job.job_id,
                    "type": new_job.type,
                    "params": new_job.params,
                },
            )
            res.raise_for_status()
            res_dict = res.json()
            console.print(res_dict)
            job_store.update(
                new_job.job_id,
                status=JobStatus.RUNNING,
                worker_id=res_dict["worker_id"],
            )
        except httpx.ConnectError as ex:
            err_console.print(ex)
            job_store.update(new_job.job_id, status=JobStatus.FAILED)
        except httpx.HTTPError as ex:
            err_console.print(ex)
            job_store.update(new_job.job_id, status=JobStatus.FAILED)
