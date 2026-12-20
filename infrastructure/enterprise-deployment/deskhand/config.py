"""Every setting comes from the environment, so the same image runs in any customer's cluster.
In Kubernetes these values arrive from the Helm chart: plain ones from a ConfigMap, secret ones from a Secret."""
import os
import socket

TEMPORAL_ADDRESS = os.environ.get("TEMPORAL_ADDRESS", "localhost:7233")
TASK_QUEUE = os.environ.get("TASK_QUEUE", "deskhand")
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/deskhand")
CUSTOMER_API_URL = os.environ.get("CUSTOMER_API_URL", "http://localhost:8001")
CUSTOMER_API_TOKEN = os.environ.get("CUSTOMER_API_TOKEN", "")
MODEL_URL = os.environ.get("MODEL_URL", "http://localhost:8002")
WORKER_MAX_ACTIVITIES = int(os.environ.get("WORKER_MAX_ACTIVITIES", "4"))
BROKEN = os.environ.get("BROKEN", "0") == "1"
POD = os.environ.get("POD_NAME") or socket.gethostname()
