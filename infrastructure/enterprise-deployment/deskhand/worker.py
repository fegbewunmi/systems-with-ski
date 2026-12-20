"""The worker process. It holds no state of its own: it polls Temporal for tasks and runs them.
That is why Kubernetes can kill, restart or multiply it freely."""
import asyncio
import signal
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor

from temporalio.client import Client
from temporalio.worker import Worker

from . import activities, config, workflows
from .log import log


async def connect() -> Client:
    while True:
        try:
            return await Client.connect(config.TEMPORAL_ADDRESS)
        except Exception as error:  # Temporal may still be starting
            log("temporal_not_ready", error=str(error)[:120])
            await asyncio.sleep(2)


async def main() -> None:
    client = await connect()
    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    with ThreadPoolExecutor(max_workers=config.WORKER_MAX_ACTIVITIES + 2) as pool:
        worker = Worker(client, task_queue=config.TASK_QUEUE, workflows=workflows.ALL, activities=activities.ALL,
                        activity_executor=pool, max_concurrent_activities=config.WORKER_MAX_ACTIVITIES,
                        graceful_shutdown_timeout=timedelta(seconds=20))
        log("worker_started", task_queue=config.TASK_QUEUE, max_activities=config.WORKER_MAX_ACTIVITIES)
        async with worker:
            await stop.wait()  # Kubernetes sends SIGTERM before it removes the pod
        log("worker_stopped")


if __name__ == "__main__":
    asyncio.run(main())
