import os
import threading
import time
import uuid
from contextlib import asynccontextmanager

import docker
import httpx
from docker.errors import APIError, DockerException, ImageNotFound
from docker.models.containers import Container
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from rich.console import Console

from carl.common.schemas import JobStatus, RunRequest

load_dotenv()
ORCH_URL = os.getenv("CARL_URL", "http://localhost:8000")
HEARTBEAT_WAIT = float(os.getenv("HEARTBEAT_SECONDS", "60.0"))
WORKER_PORT = int(os.environ.get("WORKER_PORT", "8001"))
MAX_ATTEMPTS = 4
WAIT_TO_RETRY = 3

PRINT = "[bold #00ff00]\\[worker][/]"

@asynccontextmanager
async def lifespan(app):
    threading.Thread(target=_register, daemon=True).start()
    yield
    _deregister()


app = FastAPI(lifespan=lifespan)

console = Console()
err_console = Console(stderr=True)

client = docker.from_env()
client.ping()

type_to_docker = {
    "sleep": ("carl-workloads", ["python", "sleep_job.py"]),
    "matrix": ("carl-workloads", ["python", "matrix_job.py"]),
}


def _register() -> None:
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            res = httpx.post(
                f"{ORCH_URL}/workers/register",
                json={"host": "localhost", "port": WORKER_PORT},
                timeout=5.0,
            )
            res.raise_for_status()
            app.state.worker_id = res.json()["worker_id"]
            console.print(
                f"{PRINT} Registrato (tentativo {attempt}). worker_id={app.state.worker_id}"
            )
            threading.Thread(target=_send_heartbeat, daemon=True).start()
            return
        except httpx.HTTPError as exc:
            err_console.print(
                f"{PRINT} [bold red]✗[/] HTTP Exception {exc.request.url} - {exc}"
            )
            console.print(
                f"{PRINT} Registrazione fallita (tentativo {attempt}/{MAX_ATTEMPTS}): {exc}"
            )
            time.sleep(WAIT_TO_RETRY)
    console.print(
        f"{PRINT} ATTENZIONE: registrazione abbandonata. Riavvia il worker quando l'orchestratore è su."
    )


def _deregister() -> None:
    try:
        res = httpx.post(
            f"{ORCH_URL}/workers/{app.state.worker_id}/deregister",
            timeout=10.0,
        )
        res.raise_for_status()
        console.print(f"{PRINT} De-Registrato. worker_id={app.state.worker_id}")
        return
    except httpx.HTTPError as exc:
        err_console.print(
            f"{PRINT} De-Registrazione fallita: [bold red]x[/] HTTP exception  {exc.request.url} - {exc}"
        )


def _send_heartbeat():
    while True:
        try:
            res = httpx.post(
                f"{ORCH_URL}/workers/{app.state.worker_id}/heartbeat",
                timeout=5.0,
            )
            res.raise_for_status()
        except httpx.HTTPError as exc:
            err_console.print(
                f"{PRINT} [bold red]x[/] HTTP exception  {exc.request.url} - {exc}"
            )
        time.sleep(HEARTBEAT_WAIT)


@app.post("/run", status_code=201)
def running_request(req: RunRequest):
    if req.type not in type_to_docker:
        raise HTTPException(400, f"type sconosciuto: {req.type}")
    try:
        image, command = type_to_docker[req.type]

        name = str(uuid.uuid4())

        container = client.containers.run(
            image,
            command,
            detach=True,
            name=f"container-{name[:8]}",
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
    return {"worker_id": app.state.worker_id, "status": "accepted"}


def _watch(container: Container, job_id: str) -> None:
    try:
        result = container.wait()
        exit_code = result["StatusCode"]
        logs = container.logs().decode(errors="replace")
        error_message = None if exit_code == 0 else logs[-2000:]
        status = JobStatus.COMPLETED if exit_code == 0 else JobStatus.FAILED
        container.remove()
        try:
            res = httpx.request(
                "POST",
                f"{ORCH_URL}/jobs/{job_id}",
                json={
                    "status": status,
                    "exit_code": exit_code,
                    "result": result,
                    "error_message": error_message,
                },
                timeout=5.0,
            )
            if res.is_error:
                err_console.print(res.status_code, res.text)
            res.raise_for_status()
            console.print(res)
        except httpx.HTTPError as ex:
            err_console.print(
                f"{PRINT} [bold red]x[/] HTTP Exception: {ex.request.url} - {ex}"
            )
    except DockerException:
        err_console.print(container.logs())
