# One image for every Deskhand process. What a container does is decided by the command the chart gives it.
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY deskhand ./deskhand

# The version is baked into the image, so a running pod can say exactly what it is.
ARG APP_VERSION=dev
# BROKEN=1 builds a release whose readiness check never passes. It exists only for the failed-rollout demo.
ARG BROKEN=0
ENV APP_VERSION=${APP_VERSION} BROKEN=${BROKEN} PYTHONUNBUFFERED=1

# Do not run as root.
RUN useradd --uid 10001 --no-create-home deskhand
USER 10001

CMD ["uvicorn", "deskhand.api:app", "--host", "0.0.0.0", "--port", "8000"]
