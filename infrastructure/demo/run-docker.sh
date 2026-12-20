#!/usr/bin/env bash
# The Docker lesson's experiments. About 6 minutes the first time (it downloads the Python and PostgreSQL images).
#   bash demo/run-docker.sh                 run everything that has not already passed
#   ONLY=d03 bash demo/run-docker.sh        run one experiment      FORCE=1 ...   repeat ones that passed
# Everything it creates is labelled sws.project=systems-with-ski and published on 127.0.0.1 only.
source "$(dirname "$0")/common.sh"
plan d01-build d02-run d03-data d04-bind-mount d05-network d06-compose d07-cache d08-versions-registry d09-kernel d10-secrets d11-multistage d12-restart-policy
begin_module docker
need docker python3 curl zip; guard_docker
NET=sws-net; VOL=sws-visits; COMPOSE="docker compose -p sws-compose -f docker/compose.yaml"
body() { curl -sS --max-time 5 "$1"; }
field() { python3 -c "import json,sys; print(json.load(sys.stdin)$1)"; }
visits() { body "$1" | field "['visits']"; }
wait_http() { local i; for i in $(seq 1 60); do curl -sf --max-time 2 "$1" >/dev/null 2>&1 && return 0; sleep 0.5; done; echo "no answer from $1 after 30s"; return 1; }
start_web() { fresh sws-web; run docker run -d --name sws-web --label "$LABEL" -p 127.0.0.1:18081:8000 ${1+"$@"} "$IMAGE:$V1"; wait_http http://127.0.0.1:18081/readyz; }

d01_build() {
  say "Build the image from the Dockerfile"
  cat app/Dockerfile
  claim image "$IMAGE:$V1"
  t=$(now); run build "$IMAGE:$V1" --no-cache --build-arg APP_VERSION=$V1 app; echo "a build from nothing took $(since "$t")s"
  say "The image: its size, and what it is made of"
  run docker image ls "$IMAGE"
  run docker image history "$IMAGE:$V1"
  note "Rows with a size are filesystem layers. Rows showing 0B (ENV, USER, CMD, EXPOSE) only changed the image's settings."
  run docker image inspect "$IMAGE:$V1" --format 'architecture: {{.Architecture}}   user: {{.Config.User}}   command: {{.Config.Cmd}}'
  expect "the image runs as a non-root user" "$(docker image inspect "$IMAGE:$V1" --format '{{.Config.User}}')" 10001
}

d02_run() {
  say "An image is a package. A container is one running copy of it."
  start_web
  run docker ps --filter name=sws-web --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}'
  say "Port mapping: this Mac's port 18081 (on 127.0.0.1 only) reaches the container's port 8000"
  body http://127.0.0.1:18081/; echo
  say "Inside the container: its own files, its own process list, and not root"
  run docker exec sws-web id
  run docker exec sws-web python -c "import os; print('processes it can see:', [p for p in os.listdir('/proc') if p.isdigit()])"
  say "Two containers from the same image are separate"
  fresh sws-web-b
  run docker run -d --name sws-web-b --label "$LABEL" -p 127.0.0.1:18083:8000 "$IMAGE:$V1"; wait_http http://127.0.0.1:18083/readyz
  a=$(body http://127.0.0.1:18081/ | field "['host']"); b=$(body http://127.0.0.1:18083/ | field "['host']"); echo "host names: $a and $b"
  check "the two containers have different host names" test "$a" != "$b"
  expect "the container does not run as root" "$(body http://127.0.0.1:18081/ | field "['runs_as_uid']")" 10001
  fresh sws-web-b
}

d03_data() {
  say "Stopping and starting a container keeps what it wrote"
  start_web
  visits http://127.0.0.1:18081/ >/dev/null; visits http://127.0.0.1:18081/ >/dev/null
  run docker stop sws-web; run docker start sws-web; wait_http http://127.0.0.1:18081/readyz
  n=$(visits http://127.0.0.1:18081/); echo "visit count after stop and start: $n"
  expect "the count carried on after a stop and start" "$n" 3
  say "REMOVING the container loses it"
  run docker rm -f sws-web
  start_web
  n=$(visits http://127.0.0.1:18081/); echo "visit count in a new container from the same image: $n"
  expect "a new container starts counting from 1" "$n" 1
  say "The same thing with a volume mounted at /data"
  fresh sws-web; drop volume "$VOL"
  run docker volume create --label "$LABEL" "$VOL"
  start_web -v "$VOL:/data"
  visits http://127.0.0.1:18081/ >/dev/null; visits http://127.0.0.1:18081/ >/dev/null; visits http://127.0.0.1:18081/ >/dev/null
  run docker rm -f sws-web
  start_web -v "$VOL:/data"
  n=$(visits http://127.0.0.1:18081/); echo "visit count in a new container with the same volume: $n"
  expect "the count survived removing the container" "$n" 4
  fresh sws-web; drop volume "$VOL"
}

d04_bind_mount() {
  say "A bind mount shows a folder from the Mac inside the container"
  mkdir -p "$OUT/specials"; echo "Monday: chilli burger" > "$OUT/specials/menu.txt"
  start_web -v "$OUT/specials:/specials:ro" -e MENU_FILE=/specials/menu.txt
  body http://127.0.0.1:18081/; echo
  echo "Tuesday: halloumi burger" >> "$OUT/specials/menu.txt"
  echo "after editing the file on the Mac, with no restart:"; body http://127.0.0.1:18081/; echo
  expect "the running container saw the edit" "$(body http://127.0.0.1:18081/ | field "['specials'].__len__()")" 2
  say "It was mounted read-only, so the container cannot change the Mac's file"
  check "a write from inside the container is refused" bash -c '! docker exec sws-web sh -c "echo changed > /specials/menu.txt" 2>/dev/null'
  fresh sws-web
}

d05_network() {
  say "On a network you create, containers find each other by name"
  fresh sws-web; drop network "$NET"
  run docker network create --label "$LABEL" "$NET"
  run docker run -d --name sws-web --label "$LABEL" --network "$NET" "$IMAGE:$V1"
  sleep 2
  on=$(docker run --rm --label "$LABEL" --network "$NET" "$IMAGE:$V1" python loadgen.py http://sws-web:8000/ 3); echo "$on"
  expect "a container on the same network reached it by name" "$(echo "$on" | field "['ok']")" 3
  say "A container that is not on that network cannot"
  off=$(docker run --rm --label "$LABEL" "$IMAGE:$V1" python loadgen.py http://sws-web:8000/ 2); echo "$off"
  expect "a container off the network could not" "$(echo "$off" | field "['ok']")" 0
  note "This name lookup is a feature of networks you create. On Docker's default bridge network, containers do not find each other by name."
  say "Nothing was published to the Mac this time, so the Mac cannot reach it either"
  check "no answer on the Mac's port without -p" bash -c '! curl -sf --max-time 2 http://127.0.0.1:18081/ >/dev/null'
  fresh sws-web; drop network "$NET"
}

d06_compose() {
  say "Two containers that belong together: the app and PostgreSQL, described in one file"
  cat docker/compose.yaml
  compose_owned sws-compose
  $COMPOSE down -v >/dev/null 2>&1 || true
  t=$(now); run $COMPOSE up -d --wait; echo "compose up took $(since "$t")s"
  run $COMPOSE ps
  visits http://127.0.0.1:18082/ >/dev/null; visits http://127.0.0.1:18082/ >/dev/null
  body http://127.0.0.1:18082/; echo
  say "Take everything down and bring it back: the database's volume was kept"
  run $COMPOSE down; run $COMPOSE up -d --wait
  n=$(visits http://127.0.0.1:18082/); echo "visit count: $n"; expect "the count survived down and up" "$n" 4
  say "Take it down WITH its volumes: the data is gone"
  compose_owned sws-compose; run $COMPOSE down -v; run $COMPOSE up -d --wait
  n=$(visits http://127.0.0.1:18082/); echo "visit count: $n"; expect "the count started again after the volume was removed" "$n" 1
  compose_owned sws-compose; run $COMPOSE down -v
}

d07_cache() {
  say "Layer caching: Docker rebuilds from the first changed instruction down"
  ctx="$OUT/build-context"; mkdir -p "$ctx"; cp app/Dockerfile app/server.py app/loadgen.py app/requirements.txt "$ctx/"
  claim image sws-cache-demo
  docker build --label "$LABEL" -t sws-cache-demo "$ctx" >/dev/null 2>&1
  t=$(now); docker build --progress=plain --label "$LABEL" -t sws-cache-demo "$ctx" > "$OUT/build-a.log" 2>&1; echo "build A, nothing changed:                $(since "$t")s   steps reused: $(grep -c CACHED "$OUT/build-a.log")"
  echo "# a comment added to the code" >> "$ctx/server.py"
  t=$(now); docker build --progress=plain --label "$LABEL" -t sws-cache-demo "$ctx" > "$OUT/build-b.log" 2>&1; echo "build B, one line of code changed:       $(since "$t")s   steps reused: $(grep -c CACHED "$OUT/build-b.log")"
  echo "# a comment added to the dependency list" >> "$ctx/requirements.txt"
  t=$(now); docker build --progress=plain --label "$LABEL" -t sws-cache-demo "$ctx" > "$OUT/build-c.log" 2>&1; echo "build C, the dependency list changed:    $(since "$t")s   steps reused: $(grep -c CACHED "$OUT/build-c.log")"
  say "Build B, step by step"; grep -E "^#[0-9]+ (\[|CACHED)" "$OUT/build-b.log" | sed 's/^/  /' || true
  say "Build C, step by step"; grep -E "^#[0-9]+ (\[|CACHED)" "$OUT/build-c.log" | sed 's/^/  /' || true
  check "in build B the dependency install was reused" bash -c "grep -B1 CACHED '$OUT/build-b.log' | grep -q 'pip install'"
  check "in build C the dependency install ran again" bash -c "! grep -B1 CACHED '$OUT/build-c.log' | grep -q 'pip install'"
  docker rmi -f sws-cache-demo >/dev/null 2>&1 || true
}

d08_versions_registry() {
  say "A second version is a second tag"
  build_images
  run docker image ls "$IMAGE"
  say "A registry stores images so other machines can pull them. This one runs on this Mac, reachable from this Mac only."
  fresh sws-registry
  run docker run -d --name sws-registry --label "$LABEL" -p 127.0.0.1:5001:5000 registry:2
  wait_http http://127.0.0.1:5001/v2/
  run tag_owned "$IMAGE:$V1" "localhost:5001/$IMAGE:$V1"
  run docker push "localhost:5001/$IMAGE:$V1"
  run docker rmi "localhost:5001/$IMAGE:$V1"
  t=$(now); run docker pull "localhost:5001/$IMAGE:$V1"; echo "pull took $(since "$t")s"
  tags=$(curl -sS "http://127.0.0.1:5001/v2/$IMAGE/tags/list"); echo "tags in the registry: $tags"
  check "the registry lists the pushed tag" bash -c "echo '$tags' | grep -q '$V1'"
  say "A tag is a label that can be moved. A digest names the exact content."
  docker image inspect "localhost:5001/$IMAGE:$V1" --format 'digest: {{index .RepoDigests 0}}'
  note "'latest' is an ordinary tag like any other. It points at whatever it was last attached to, which need not be the newest build."
  docker rmi "localhost:5001/$IMAGE:$V1" >/dev/null 2>&1 || true; fresh sws-registry
}

d09_kernel() {
  say "A container is not a small virtual machine: containers share one Linux kernel"
  a=$(docker run --rm --label "$LABEL" "$IMAGE:$V1" uname -r); b=$(docker run --rm --label "$LABEL" postgres:16-alpine uname -r)
  echo "kernel seen from the Python image:      $a"
  echo "kernel seen from the PostgreSQL image:  $b"
  echo "this Mac's own kernel:                  $(uname -sr)"
  expect "two different images report the same kernel" "$a" "$b"
  note "On a Mac, Docker Desktop runs one small Linux virtual machine. Containers share THAT machine's kernel, not macOS's."
  say "How long a container takes to start, run one line and exit"
  t=$(now); docker run --rm --label "$LABEL" "$IMAGE:$V1" python -c "print('started')"; echo "$(since "$t")s"
}

d10_secrets() {
  say "A secret written into an image stays in its history"
  cat app/Dockerfile.leaky
  claim image sws-leaky; docker build -q --label "$LABEL" -t sws-leaky -f app/Dockerfile.leaky app >/dev/null || { echo "the leaky image did not build"; return 1; }
  run docker image history --no-trunc --format '{{.CreatedBy}}' sws-leaky
  check "the key can be read from the leaky image's history" bash -c "docker image history --no-trunc --format '{{.CreatedBy}}' sws-leaky | grep -q 'PAYMENT_KEY=demo-only'"
  note "(That value is made up, and it is redacted in the results file.)"
  say "At BUILD time: mount the secret for the one step that needs it"
  cat app/Dockerfile.buildsecret
  claim image sws-buildsecret
  docker rmi -f sws-buildsecret >/dev/null 2>&1 || true          # ours (claimed above): make sure a leftover cannot stand in for this build
  if ! DEMO_KEY="demo-only-not-a-real-key" docker build --progress=plain --label "$LABEL" --secret id=demo_key,env=DEMO_KEY -t sws-buildsecret -f app/Dockerfile.buildsecret app > "$OUT/build-secret.log" 2>&1; then
    tail -20 "$OUT/build-secret.log"; echo "The build with a secret mount FAILED, so its history cannot be checked. Nothing is claimed about it."; return 1
  fi
  docker image inspect sws-buildsecret >/dev/null 2>&1 || { echo "The build reported success but the image sws-buildsecret does not exist. Nothing is claimed about it."; return 1; }
  check "the build step was able to read the secret" grep -q "could read the secret" "$OUT/build-secret.log"
  docker image history --no-trunc --format '{{.CreatedBy}}' sws-buildsecret > "$OUT/build-secret-history.txt"
  check "the image has a history to inspect" test -s "$OUT/build-secret-history.txt"
  check "nothing in that image's history contains the key" bash -c "! grep -q 'demo-only' '$OUT/build-secret-history.txt'"
  note "The mount keeps the secret out of the layers by default. A build command can still leak it, by copying it to a file or printing it."
  say "At RUN time: hand it to the container when it starts"
  fresh sws-web
  PAYMENT_KEY="demo-only-not-a-real-key" docker run -d --name sws-web --label "$LABEL" -p 127.0.0.1:18081:8000 -e PAYMENT_KEY "$IMAGE:$V1" >/dev/null; wait_http http://127.0.0.1:18081/readyz
  echo "the app reports only whether a key is set:"; body http://127.0.0.1:18081/; echo
  expect "the app has the key at run time" "$(body http://127.0.0.1:18081/ | field "['payment_key_set']")" True
  check "and the app image's history has no key in it" bash -c "! docker image history --no-trunc --format '{{.CreatedBy}}' '$IMAGE:$V1' | grep -q 'demo-only'"
  note "An environment variable is visible to anyone who can inspect the container. It keeps the key out of the image; it is not a vault."
  fresh sws-web; docker rmi -f sws-leaky sws-buildsecret >/dev/null 2>&1 || true
}

d11_multistage() {
  say "One stage on the full Python image, against two stages that keep only what is needed to run"
  cat app/Dockerfile.multistage
  claim image sws-single-full; claim image sws-multistage
  run docker build -q --label "$LABEL" -t sws-single-full -f app/Dockerfile.single-full app
  run docker build -q --label "$LABEL" -t sws-multistage -f app/Dockerfile.multistage app
  size() { docker image inspect "$1" --format '{{.Size}}' | python3 -c "import sys; print(f'{int(sys.stdin.read())/1e6:.0f} MB')"; }
  echo "single stage, full base image:        $(size sws-single-full)"
  echo "multi-stage, slim runtime image:      $(size sws-multistage)"
  echo "the lesson's own image (slim, 1 stage): $(size "$IMAGE:$V1")"
  note "These three numbers are reported as measured. For this app the slim single-stage image may be just as small, because nothing has to be compiled."
  fresh sws-multi
  docker run -d --name sws-multi --label "$LABEL" -p 127.0.0.1:18083:8000 sws-multistage >/dev/null; wait_http http://127.0.0.1:18083/readyz
  check "the multi-stage image runs and answers" curl -sf --max-time 3 http://127.0.0.1:18083/
  fresh sws-multi; docker rmi -f sws-single-full sws-multistage >/dev/null 2>&1 || true
}

d12_restart_policy() {
  say "On one machine, Docker can restart a container that dies"
  fresh sws-web
  run docker run -d --name sws-web --label "$LABEL" --restart=always -p 127.0.0.1:18081:8000 "$IMAGE:$V1"; wait_http http://127.0.0.1:18081/readyz
  echo "restart count before: $(docker inspect -f '{{.RestartCount}}' sws-web)"
  note "Make the app's main process exit, from inside the container (the way a crash would end it):"
  run docker exec sws-web python -c "import os, signal; os.kill(1, signal.SIGTERM)" || true
  sleep 4; wait_http http://127.0.0.1:18081/readyz
  n=$(docker inspect -f '{{.RestartCount}}' sws-web); echo "restart count after the process exited: $n"
  check "Docker restarted the container" test "$n" -ge 1
  note "That is one machine looking after its own containers. If the machine itself goes, nothing brings them back. That is the gap Kubernetes fills."
  fresh sws-web
}

step d01-build d01_build
# later experiments need the images even when d01 is skipped; if they cannot be had (a name is taken, a build fails), stop here
if ! build_images > "$OUT/build-images.log" 2>&1; then cat "$OUT/build-images.log"; status_set images ERROR "the lesson's images could not be built or are not this project's; see build-images.log"
  stop_after images d02-run d03-data d04-bind-mount d05-network d06-compose d07-cache d08-versions-registry d09-kernel d10-secrets d11-multistage d12-restart-policy; fi
step d02-run d02_run
step d03-data d03_data
step d04-bind-mount d04_bind_mount
step d05-network d05_network
step d06-compose d06_compose
step d07-cache d07_cache
step d08-versions-registry d08_versions_registry
step d09-kernel d09_kernel
step d10-secrets d10_secrets
step d11-multistage d11_multistage
step d12-restart-policy d12_restart_policy
on_exit() {
  for c in sws-web sws-web-b sws-registry sws-multi; do [ "$(label_of container "$c" 2>/dev/null)" = "$LABEL_VALUE" ] && docker rm -f "$c" >/dev/null 2>&1; done
  { docker version --format 'docker client {{.Client.Version}} server {{.Server.Version}}'; docker compose version
    for i in python:3.12-slim python:3.12 postgres:16-alpine registry:2; do docker image inspect "$i" --format "$i  {{index .RepoDigests 0}}" 2>/dev/null; done; } >> "$OUT/environment.txt" 2>&1
  return 0
}
