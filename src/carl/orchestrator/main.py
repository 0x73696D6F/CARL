import uuid
from datetime import UTC, datetime

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException
from rich.console import Console

from carl.common.job_store import JobStore
from carl.common.schemas import (
    CreateJobRequest,
    CreateJobResponse,
    Job,
    JobStatus,
    UpdateJobRequest,
)

store = JobStore()

console = Console()
err_console = Console(stderr=True)
app = FastAPI()


@app.get("/jobs", response_model=list[Job])
def get_jobs():
    return store.jobs_list()


@app.get("/jobs/{job_id}", response_model=Job)
def get_job(job_id: str):
    search = store.get(job_id)
    if search is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return search


@app.put("/jobs", response_model=str)
def put_job(req: UpdateJobRequest):
    store.update(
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
    new_job = Job(
        job_id=job_id,
        type=req.type,
        params=req.params,
        status=JobStatus.PENDING,
        created_at=now,
        updated_at=now,
    )
    store.add(new_job)
    backgorund_tasks.add_task(_dispatch, job_id)
    return CreateJobResponse(job_id=new_job.job_id, status=new_job.status)


def _dispatch(job_id: str):
    new_job = store.get(job_id)
    if new_job:
        try:
            res = httpx.request(
                "POST",
                "http://localhost:8001/run",
                json={
                    "job_id": new_job.job_id,
                    "type": new_job.type,
                    "params": new_job.params,
                },
            )
            res.raise_for_status()
            res_dict = res.json()
            console.print(res_dict)
            store.update(
                new_job.job_id,
                status=JobStatus.RUNNING,
                worker_id=res_dict["worker_id"],
            )
        except httpx.ConnectError as ex:
            err_console.print(ex)
            store.update(new_job.job_id, status=JobStatus.FAILED)
        except httpx.HTTPError as ex:
            err_console.print(ex)
            store.update(new_job.job_id, status=JobStatus.FAILED)
