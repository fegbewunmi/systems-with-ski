# The recipe for the image. Each instruction makes one layer, and Docker reuses a layer when nothing above it changed.
FROM python:3.12-slim

WORKDIR /app

# Dependencies first: they change rarely, so this slow layer is usually reused.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# The code last: it changes often, and only the layers from here down are rebuilt.
COPY server.py loadgen.py ./

# The version is baked into the image so a running container can say exactly what it is.
ARG APP_VERSION=dev
# BROKEN=1 builds a release that exits at once. It exists only for the failed-rollout demo.
ARG BROKEN=0
ENV APP_VERSION=${APP_VERSION} BROKEN=${BROKEN} PYTHONUNBUFFERED=1 DATA_DIR=/data

# Do not run as root. /data belongs to that user so a volume mounted there is writable.
RUN useradd --uid 10001 --no-create-home burger && mkdir /data && chown 10001 /data
USER 10001

EXPOSE 8000
CMD ["python", "server.py"]
