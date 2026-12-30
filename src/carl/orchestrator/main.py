import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException
from rich.console import Console

from carl.common.schemas import (
    CreateJobRequest,
    CreateJobResponse,
    CreateWorker,
    CreateWorkerResponse,
    DispatchStatus,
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

scheduler = Scheduler(job_store, worker_store, 2)


console = Console()
err_console = Console(stderr=True)
app = FastAPI()

PRINT = "[bold #fff900] \\[Orchestrator] [/]"


@app.get("/jobs", response_model=list[Job], status_code=200)
def get_jobs():
    return job_store.jobs_list()


@app.get("/jobs/{job_id}", response_model=Job, status_code=200)
def get_job(job_id: str):
    search = job_store.get(job_id)
    if search is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return search


@app.post("/jobs/{job_id}", status_code=204)
def modify_job(job_id: str, req: UpdateJobRequest, background_tasks: BackgroundTasks):
    res = job_store.update(
        job_id,
        status=req.status,
        exit_code=req.exit_code,
        result=req.result,
        error_message=req.error_message,
    )
    if res is None:
        raise HTTPException(status_code=404, detail="job not found")
    background_tasks.add_task(_run_pending_jobs)


def _run_pending_jobs():
    pending_jobs = job_store.pending_jobs()
    for j in pending_jobs:
        if not _dispatch(j):
            break


@app.post("/jobs", response_model=CreateJobResponse, status_code=201)
def post_jobs(req: CreateJobRequest, background_tasks: BackgroundTasks):
    job_id = str(uuid.uuid4())
    now = datetime.now(ZoneInfo("Europe/Rome"))
    new_job = Job(
        job_id=job_id,
        type=req.type,
        params=req.params,
        status=JobStatus.PENDING,
        created_at=now,
        updated_at=now,
    )
    job_store.add(new_job)
    background_tasks.add_task(_dispatch, new_job)
    return CreateJobResponse(job_id=new_job.job_id, status=new_job.status)


def _dispatch(job: Job) -> DispatchStatus:
    worker_store.still_alive()
    worker = scheduler.reserve(job.job_id)
    if worker is None:
        return DispatchStatus.NO_CAPACITY
    try:
        res = httpx.request(
            "POST",
            f"http://{worker.host}:{worker.port}/run",
            json={
                "job_id": job.job_id,
                "type": job.type,
                "params": job.params,
            },
            timeout=5.0,
        )
        res.raise_for_status()
        console.print(f"{PRINT} Assegnato al worker: {res.json()['worker_id']}")
        return DispatchStatus.DISPATCHED
    except httpx.ConnectError:
        err_console.print(
            f"{PRINT} [bold red]✗[/] Server non raggiungibile http://{worker.host}:{worker.port}"
        )
        scheduler.release(job.job_id)
    except httpx.HTTPStatusError as ex:
        if ex.response.status_code == 404:
            err_console.print("{PRINT} [bold red]✗[/] Worker non trovato")
        else:
            err_console.print(
                f"{PRINT} [bold red]✗[/] Errore {ex.response.status_code}: {ex.response.text}"
            )
        job_store.update(
            job.job_id, status=JobStatus.FAILED, error_message=ex.response.text
        )
    return DispatchStatus.JOB_FAILED


@app.post("/workers/register", response_model=CreateWorkerResponse, status_code=201)
def register_worker(req: CreateWorker, background_tasks: BackgroundTasks):
    worker_id = str(uuid.uuid4())
    now = datetime.now(ZoneInfo("Europe/Rome"))
    new_worker = Worker(
        worker_id=worker_id,
        status=WorkerStatus.ACTIVE,
        host=req.host,
        port=req.port,
        created_at=now,
        last_heartbeat=now,
    )
    worker_store.add(new_worker)
    background_tasks.add_task(_run_pending_jobs)
    return {"worker_id": worker_id, "status": WorkerStatus.ACTIVE}


@app.get("/workers", response_model=list[Worker], status_code=200)
def get_workers():
    return worker_store.workers_list()


@app.post("/workers/{worker_id}/deregister", status_code=200)
def deregister(worker_id: str):
    worker_store.update(worker_id, status=WorkerStatus.DEAD)
    scheduler.release_worker_jobs(worker_id)


@app.post("/workers/{worker_id}/heartbeat", status_code=200)
def update_heartbeat(worker_id: str):
    worker = worker_store.touch(worker_id)
    if worker is None:
        raise HTTPException(status_code=404, detail="Worker not found")
    console.print(
        f"{PRINT} worker-{worker.worker_id} -- last_heartbeat:{worker.last_heartbeat}"
    )
