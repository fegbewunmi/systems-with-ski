"""The product's API. It accepts a request, records it, and hands the work to Temporal.
It does not do the work itself, so it can answer in milliseconds and any replica can serve any call."""
import asyncio
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel
from temporalio.client import Client, WorkflowExecutionStatus

from . import VERSION, config, db
from .log import log
from .shared import RequestInput

state: dict = {"temporal": None}


async def connect_temporal() -> None:
    while state["temporal"] is None:
        try:
            state["temporal"] = await Client.connect(config.TEMPORAL_ADDRESS)
        except Exception as error:
            log("temporal_not_ready", error=str(error)[:120])
            await asyncio.sleep(2)


async def init_db() -> None:
    while True:
        try:
            await asyncio.to_thread(db.init)
            return
        except Exception as error:
            log("database_not_ready", error=str(error)[:120])
            await asyncio.sleep(2)


@asynccontextmanager
async def lifespan(app: FastAPI):
    tasks = [asyncio.create_task(connect_temporal()), asyncio.create_task(init_db())]
    log("api_started")
    yield
    for task in tasks:
        task.cancel()


app = FastAPI(title="Deskhand", version=VERSION, lifespan=lifespan)


class NewRequest(BaseModel):
    text: str
    use_idempotency_key: bool = True
    crash_after_ticket: bool = False
    pause_seconds: int = 0


class BusyBatch(BaseModel):
    count: int = 12
    seconds: int = 5


def temporal() -> Client:
    if state["temporal"] is None:
        raise HTTPException(503, "not connected to Temporal yet")
    return state["temporal"]


@app.get("/healthz")
def healthz():
    """Liveness: is this process alive? Kubernetes restarts the container if this fails."""
    return {"ok": True}


@app.get("/readyz")
async def readyz(response: Response):
    """Readiness: should this pod receive traffic? Kubernetes keeps it out of the Service until this passes."""
    checks = {"temporal": state["temporal"] is not None, "database": await asyncio.to_thread(db.ping), "self": not config.BROKEN}
    if not all(checks.values()):
        response.status_code = 503
    return checks


@app.get("/version")
def version():
    return {"version": VERSION, "pod": config.POD}


@app.post("/requests", status_code=202)
async def create(body: NewRequest):
    request_id = f"req-{uuid.uuid4().hex[:10]}"
    await asyncio.to_thread(db.create_request, request_id, body.text)
    await temporal().start_workflow("HandleRequest", RequestInput(request_id=request_id, **body.model_dump()),
                                    id=request_id, task_queue=config.TASK_QUEUE)
    log("request_accepted", request_id=request_id)
    return {"id": request_id}


@app.get("/requests/{request_id}")
async def read(request_id: str):
    row = await asyncio.to_thread(db.get_request, request_id)
    if row is None:
        raise HTTPException(404, "no such request")
    description = await temporal().get_workflow_handle(request_id).describe()
    return {**row, "workflow_status": description.status.name if description.status else None, "served_by": config.POD}


@app.post("/busy", status_code=202)
async def busy(body: BusyBatch):
    batch = f"busy-{uuid.uuid4().hex[:8]}"
    for index in range(body.count):
        await temporal().start_workflow("BusyWork", body.seconds, id=f"{batch}-{index}", task_queue=config.TASK_QUEUE)
    return {"batch": batch, "count": body.count}


@app.get("/busy/{batch}")
async def busy_status(batch: str, count: int):
    done, workers = 0, []
    for index in range(count):
        handle = temporal().get_workflow_handle(f"{batch}-{index}")
        description = await handle.describe()
        if description.status == WorkflowExecutionStatus.COMPLETED:
            done += 1
            workers.append((await handle.result())["worker"])
    return {"done": done, "count": count, "workers": workers}
