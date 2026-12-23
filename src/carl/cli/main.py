import os
from typing import Annotated, Any

import httpx
import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()
err_console = Console(stderr=True)

load_dotenv()

ORCH_URL = os.getenv("CARL_URL", "http://localhost:8000")

STATUS_COLORS = {
    "pending": "yellow",
    "running": "cyan",
    "completed": "green",
    "failed": "red",
    "active": "green",
    "dead": "red",
}

def _status(s: str) -> str:
    return f"[{STATUS_COLORS.get(s, 'white')}]{s}[/]"

def _request(method: str, path: str, data: dict[str, Any] | None = None):
    try:
        with httpx.Client(timeout=5.0) as client:
            request = httpx.Request(method, f"{ORCH_URL}{path}", json=data)
            response = client.send(request)
            response.raise_for_status()
            return response.json()
    except httpx.ConnectError:
        err_console.print(f"[bold red]✗[/] Server non raggiungibile ({ORCH_URL})")
        raise typer.Exit(1)
    except httpx.TimeoutException:
        err_console.print("[bold red]✗[/] Timeout")
        raise typer.Exit(1)
    except httpx.HTTPStatusError as ex:
        if ex.response.status_code == 404:
            err_console.print("[bold red]✗[/] Job non trovato")
        else:
            err_console.print(
                f"[bold red]✗[/] Errore {ex.response.status_code}: {ex.response.text}"
            )
        raise typer.Exit(1)


def _parse_param(param: list[str] | None):
    params = {}
    if param is None:
        return params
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
def list_jobs(as_json: Annotated[bool, typer.Option("--json", help="stampa json grezzo")] = False):
    response = _request("GET", "/jobs")
    if as_json:
        console.print_json(data=response)
        return

    table = Table(title="Jobs")
    table.add_column("ID", style="dim", no_wrap=True)
    table.add_column("Type")
    table.add_column("Status")
    table.add_column("Worker")
    table.add_column("Created")
    for j in response:
        table.add_row(
            j["job_id"],            # per id abbreviato [:8]
            j["type"],
            _status(j["status"]),
            j["worker_id"] or "-",
            j["created_at"][:19].replace("T", " "),
            j["updated_at"][:19].replace("T", " "),
        )
    console.print(table)


@app.command("submit")
def create_job(
    job_type: Annotated[str, typer.Argument(help="Tipo di job ex: calc_matrix")],
    params: Annotated[
        list[str] | None,
        typer.Option("--param", "-p", help="key=value anche piu' volte"),
    ] = None,
):
    response = _request(
        "POST", "/jobs", {"type": job_type, "params": _parse_param(params)}
    )
    console.print(f"[green]✓[/] Job creato: [bold]{response['job_id']}[/] ({_status(response['status'])})")


@app.command("status")
def get_job_status(
    job_id: Annotated[str, typer.Argument(help="Id di un job esistente")],
    as_json: Annotated[bool, typer.Option("--json", help="stampa json grezzo")] = False,
):
    response = _request("GET", f"/jobs/{job_id}")

    if as_json:
        console.print_json(data=response)
        return

    lines = [
        f"[bold]Type:[/]    {response['type']}",
        f"[bold]Status:[/]  {_status(response['status'])}",
        f"[bold]Params:[/]  {response['params']}",
        f"[bold]Worker:[/]  {response['worker_id'] or '-'}",
    ]
    if response["exit_code"] is not None:
        lines.append(f"[bold]Exit:[/]    {response['exit_code']}")
    if response["error_message"]:
        lines.append(f"[bold red]Errore:[/]  {response['error_message']}")
    console.print(Panel("\n".join(lines), title=response["job_id"]))

@app.command("workers")
def get_workers(as_json: Annotated[bool, typer.Option("--json", help="stampa json grezzo")] = False):
    response = _request("GET", "/workers")
    if as_json:
        console.print_json(data=response)
        return

    table = Table(title="Worker")
    table.add_column("ID", style="dim", no_wrap=True)
    table.add_column("Status")
    table.add_column("host:port")
    table.add_column("Created")
    table.add_column("Heartbeat")
    for j in response:
        table.add_row(
            j["worker_id"],            # per id abbreviato [:8]
            _status(j["status"]),
            f"{j["host"]}:{j["port"]}",
            j["created_at"][:19].replace("T", " "),
            j["last_heartbeat"][:19].replace("T", " "),
        )
    console.print(table)

@app.callback()
def main() -> None:
    """CARL - orchestratore didattico."""
