import httpx
import typer

ORCH_URL = "http://localhost:8000"

def _parse_param(param: list[str]):
    if param is None:
        return {"digits": 500}
    params = {}
    for p in param:
        if "=" not in p:
            typer.echo("Paramentro ignorato o assente")
            continue
        key, value = p.split("=", 1)
        for cast in (int, float):
            try:
                value = cast(value)
                break
            except ValueError:
                pass
        params[key] = value
    return params

app = typer.Typer()

@app.command("list")
def list_jobs():
    with httpx.Client(base_url=ORCH_URL, timeout=5.0) as client:
        r = client.get("/jobs")
        r.raise_for_status()  # solleva HTTPStatusError se 4xx/5xx
        data = r.json()
        typer.echo(data)

@app.command("submit")
def submit(job_type: str = typer.Argument(..., help="Tipo di job ex: calc_matrix"), params: list[str] = typer.Option(None, "--param", "-p", help="key=value ripetibile")):
    with httpx.Client(base_url=ORCH_URL, timeout=5.0) as client:
        r = client.post("/jobs", json={"type": job_type, "params": _parse_param(params)})
        r.raise_for_status()  # solleva HTTPStatusError se 4xx/5xx
        data = r.json()
        typer.echo(data)

@app.callback()
def main() -> None:
    """CARL - orchestratore didattico."""
