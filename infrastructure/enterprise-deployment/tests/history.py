"""Builds a Temporal event history by hand, so the workflow code can be replayed without a server."""
import base64
import json


def payload(value) -> dict:
    return {"metadata": {"encoding": base64.b64encode(b"json/plain").decode()}, "data": base64.b64encode(json.dumps(value).encode()).decode()}


class History:
    def __init__(self, workflow_type: str, workflow_id: str, arg):
        self.events: list[dict] = []
        self.activity = 0
        self._add("WORKFLOW_EXECUTION_STARTED", "workflowExecutionStartedEventAttributes", {
            "workflowType": {"name": workflow_type}, "taskQueue": {"name": "deskhand", "kind": "TASK_QUEUE_KIND_NORMAL"},
            "input": {"payloads": [payload(arg)]}, "workflowTaskTimeout": "10s", "originalExecutionRunId": "run-1",
            "firstExecutionRunId": "run-1", "attempt": 1, "workflowId": workflow_id})
        self._task_scheduled()

    def _add(self, kind: str, key: str, attributes: dict) -> int:
        event_id = len(self.events) + 1
        self.events.append({"eventId": str(event_id), "eventTime": f"2026-01-01T00:00:{event_id:02d}Z", "eventType": f"EVENT_TYPE_{kind}", "taskId": str(1000 + event_id), key: attributes})
        return event_id

    def _task_scheduled(self) -> None:
        self._add("WORKFLOW_TASK_SCHEDULED", "workflowTaskScheduledEventAttributes", {"taskQueue": {"name": "deskhand", "kind": "TASK_QUEUE_KIND_NORMAL"}, "startToCloseTimeout": "10s", "attempt": 1})

    def _task_done(self) -> int:
        scheduled = len(self.events)
        started = self._add("WORKFLOW_TASK_STARTED", "workflowTaskStartedEventAttributes", {"scheduledEventId": str(scheduled), "identity": "test"})
        return self._add("WORKFLOW_TASK_COMPLETED", "workflowTaskCompletedEventAttributes", {"scheduledEventId": str(scheduled), "startedEventId": str(started), "identity": "test"})

    def activity_completed(self, name: str, arg, result) -> "History":
        """The workflow asked for an activity, and its completion was recorded."""
        task = self._task_done()
        self.activity += 1
        scheduled = self._add("ACTIVITY_TASK_SCHEDULED", "activityTaskScheduledEventAttributes", {
            "activityId": str(self.activity), "activityType": {"name": name}, "taskQueue": {"name": "deskhand", "kind": "TASK_QUEUE_KIND_NORMAL"},
            "input": {"payloads": [payload(arg)]}, "startToCloseTimeout": "15s", "workflowTaskCompletedEventId": str(task)})
        started = self._add("ACTIVITY_TASK_STARTED", "activityTaskStartedEventAttributes", {"scheduledEventId": str(scheduled), "attempt": 1})
        self._add("ACTIVITY_TASK_COMPLETED", "activityTaskCompletedEventAttributes", {"result": {"payloads": [payload(result)]}, "scheduledEventId": str(scheduled), "startedEventId": str(started)})
        self._task_scheduled()
        return self

    def completed(self, result) -> "History":
        task = self._task_done()
        self._add("WORKFLOW_EXECUTION_COMPLETED", "workflowExecutionCompletedEventAttributes", {"result": {"payloads": [payload(result)]}, "workflowTaskCompletedEventId": str(task)})
        return self

    def json(self) -> dict:
        return {"events": self.events}
