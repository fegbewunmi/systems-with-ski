"""Types that both the workflow and the activities use. Plain dataclasses, nothing else,
so this module is safe to import inside Temporal's workflow sandbox."""
from dataclasses import dataclass, field


@dataclass
class RequestInput:
    request_id: str
    text: str
    use_idempotency_key: bool = True   # send an Idempotency-Key when creating the ticket
    crash_after_ticket: bool = False   # demo: kill the worker right after the ticket is created (first attempt only)
    pause_seconds: int = 0             # demo: a durable wait before the ticket step, standing in for a human approval


@dataclass
class ModelInput:
    text: str
    history: list = field(default_factory=list)


@dataclass
class TicketInput:
    request_id: str
    employee_email: str
    summary: str
    priority: str
    idempotency_key: str | None = None
    crash_after_ticket: bool = False


@dataclass
class SaveInput:
    request_id: str
    status: str
    result: dict
