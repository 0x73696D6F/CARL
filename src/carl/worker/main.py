import os
import threading
import uuid

import docker
import httpx
from docker.errors import APIError, ImageNotFound
from fastapi import FastAPI, HTTPException
from rich.console import Console

from carl.common.schemas import JobStatus, RunRequest

app = FastAPI()

console = Console()

ORCH_URL = os.getenv("CARL_URL", "http://localhost:8000")

client = docker.from_env()
client.ping()

worker_id = uuid.uuid1()


type_to_docker = {
    "sleep": ("carl-workloads", ["python", "sleep_job.py"]),
    "matrix": ("carl-workloads", ["python", "matrix_job.py"]),
}


@app.post("/run")
def running_request(req: RunRequest):
    if req.type not in type_to_docker:
        raise HTTPException(400, f"type sconosciuto: {req.type}")
    try:
        image, command = type_to_docker[req.type]

        container = client.containers.run(
            image,
            command,
            detach=True,
            name=f"job-{req.job_id}",
            labels={"job_id": req.job_id},
            environment={k.upper(): str(v) for k, v in req.params.items()},
        )

    except ImageNotFound:
        raise HTTPException(
            500, "immagine carl-workloads non trovata, esegui docker build"
        )
    except APIError as e:
        raise HTTPException(500, f"errore Docker: {e.explanation}")

    threading.Thread(target=_watch, args=(container, req.job_id), daemon=True).start()
    return {"worker_id": worker_id, "status": "accepted"}


def _watch(container, job_id: str) -> None:
    result = container.wait()
    exit_code = result["StatusCode"]
    container.remove()
    try:
        res = httpx.request(
            "PUT",
            f"{ORCH_URL}/jobs",
            json={
                "job_id": job_id,
                "status": JobStatus.COMPLETED,
                "exit_code": str(exit_code),
            },
        )
        if res.is_error:
            console.print(res.status_code, res.text)
        res.raise_for_status()
        console.print(res)
    except httpx.HTTPError as ex:
        console.print(ex)
