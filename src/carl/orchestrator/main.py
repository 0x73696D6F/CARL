import uuid
from datetime import UTC, datetime

from fastapi import FastAPI, HTTPException

from carl.common.job_store import JobStore
from carl.common.schemas import CreateJobRequest, CreateJobResponse, Job, JobStatus

store = JobStore()

app = FastAPI()


@app.get("/jobs", response_model = list[Job])
def get_jobs():
    return store.jobs_list()

@app.get("/jobs/{job_id}", response_model = Job)
def get_job(job_id: str):
    search = store.get(job_id)
    if search is None:
        raise HTTPException(status_code = 404, detail = "Job not found")
    return search

@app.post("/jobs", response_model=CreateJobResponse, status_code = 201)
def post_jobs(req: CreateJobRequest):
    job_id = str(uuid.uuid4())
    now = datetime.now(UTC)
    new_job = Job(
        job_id = job_id,
        type = req.type,
        params = req.params,
        status = JobStatus.PENDING,
        created_at = now,
        updated_at = now,
    )
    store.add(new_job)
    return CreateJobResponse(job_id = new_job.job_id, status = new_job.status)
