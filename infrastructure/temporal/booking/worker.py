"""A worker: the program that actually runs workflow code and activities. Start as many as you like.

    TASK_QUEUE=bookings python -m booking.worker
"""
import asyncio
import importlib
import os
from concurrent.futures import ThreadPoolExecutor

from temporalio.client import Client
from temporalio.worker import Worker

from . import activities


async def main():
    client = await Client.connect(os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"))      # the worker calls Temporal, never the reverse
    module = importlib.import_module("booking.workflows_reordered" if os.environ.get("VARIANT") == "reordered" else "booking.workflows")
    with ThreadPoolExecutor(max_workers=8) as pool:
        worker = Worker(client, task_queue=os.environ.get("TASK_QUEUE", "bookings"), workflows=[module.BookingWorkflow],
                        activities=activities.ALL, activity_executor=pool)
        print(f"worker started: pid {os.getpid()}, queue {os.environ.get('TASK_QUEUE', 'bookings')}, code {module.__name__}", flush=True)
        await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
