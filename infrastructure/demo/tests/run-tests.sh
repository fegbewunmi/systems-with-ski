#!/usr/bin/env bash
# Tests of the safety rules and the results framework. They use pretend versions of docker, kind, kubectl, helm, lsof
# and temporal (demo/tests/fakes), so they touch no real Docker, cluster or server. Safe to run anywhere:
#   bash demo/tests/run-tests.sh
set -uo pipefail
SRC="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="$(mktemp -d)"; trap 'python3 -c "import shutil,sys; shutil.rmtree(sys.argv[1], ignore_errors=True)" "$WORK"' EXIT
FAKES="$SRC/demo/tests/fakes"
pass=0; fail=0
ok()  { pass=$((pass + 1)); echo "  ok    $1"; }
bad() { fail=$((fail + 1)); echo "  FAIL  $1"; }
is()  { if [ "$2" = "$3" ]; then ok "$1"; else bad "$1 (got '$2', expected '$3')"; fi; }
yes() { local what="$1"; shift; if "$@" >/dev/null 2>&1; then ok "$what"; else bad "$what"; fi; }
no()  { local what="$1"; shift; if "$@" >/dev/null 2>&1; then bad "$what"; else ok "$what"; fi; }
called() { grep -qE "$1" "$FAKE_LOG"; }

# A fresh copy of the project and a fresh pretend machine for every test.
fresh_world() {
  P="$WORK/$1"; mkdir -p "$P"
  ( cd "$SRC" && tar cf - --exclude=./results --exclude=./state --exclude='.venv' --exclude='__pycache__' . ) | ( cd "$P" && tar xf - )
  export FAKE_STATE="$P/fake-state.json" FAKE_LOG="$P/fake-calls.log"; : > "$FAKE_LOG"
  cat > "$FAKE_STATE" <<'JSON'
{"docker_running": true, "docker_context_host": "unix:///var/run/docker.sock", "kind_version": "0.27.0",
 "kube_server": "https://127.0.0.1:6443", "ports_in_use": [], "clusters": [],
 "containers": {}, "images": {}, "volumes": {}, "networks": {}}
JSON
}
world() { python3 -c "
import json, sys
s = json.load(open(sys.argv[1])); exec(sys.argv[2]); json.dump(s, open(sys.argv[1], 'w'))" "$FAKE_STATE" "$1"; }
has() { python3 -c "
import json, sys
s = json.load(open(sys.argv[1])); sys.exit(0 if sys.argv[3] in s[sys.argv[2]] else 1)" "$FAKE_STATE" "$1" "$2"; }
# Run a snippet with common.sh loaded, inside a module called "probe", with the fakes first on PATH.
lib() { ( cd "$P" && PATH="$FAKES:$PATH" bash -c "source demo/common.sh; plan a b c; begin_module probe; $1" ) > "$P/out.txt" 2>&1; }
script() { local s="$1"; shift; ( cd "$P" && env PATH="$FAKES:$PATH" "$@" bash "demo/$s" ) > "$P/out.txt" 2>&1; }
status() { awk -F '\t' -v id="$2" '$1==id{print $2}' "$P/results/$1/status.tsv" 2>/dev/null | tail -1; }
count() { python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['counts'][sys.argv[2]])" "$P/results/$1/summary.json" "$2"; }
zipped() { unzip -l "$P/results/$1-results.zip" 2>/dev/null | grep -q "$2"; }

echo "1. Docker must be the local daemon"
fresh_world remote-host
script run-docker.sh DOCKER_HOST=tcp://build-server:2375; rc=$?
is   "a remote DOCKER_HOST stops the lesson with a non-zero exit" "$rc" 1
is   "it is recorded as a setup ERROR" "$(status docker setup)" ERROR
no   "no container, image, volume or network command was issued" called '^docker (run|build|rm|rmi|volume|network)'
yes  "the results were still packaged" zipped docker summary.json
is   "every planned experiment is recorded as SKIPPED" "$(count docker SKIPPED)" 12
fresh_world remote-context; world "s['docker_context_host']='ssh://ops@prod-host'"
script run-docker.sh; is "a remote Docker context stops the lesson" "$?" 1
no   "and nothing was created or removed" called '^docker (run|build|rm|rmi|volume|network)'
fresh_world remote-cleanup; world "s['docker_context_host']='tcp://10.0.0.5:2376'; s['containers']['sws-web']={'labels':{'sws.project':'systems-with-ski'},'id':'c1'}"
script cleanup.sh; is "cleanup refuses a remote Docker context" "$?" 1
yes  "and removed nothing there" has containers sws-web

echo "2. Names that are already taken by something else are refused, not removed"
fresh_world collide; world "s['containers']['sws-web']={'labels':{},'id':'c1'}; s['volumes']['sws-visits']={'labels':{},'id':'v1'}; s['networks']['sws-net']={'labels':{'sws.project':'someone-else'},'id':'n1'}; s['images']['sws-burger:1.0.0']={'labels':{},'id':'i1'}"
lib 'fresh sws-web; echo "fresh=$?"; drop volume sws-visits; echo "dropv=$?"; drop network sws-net; echo "dropn=$?"; build sws-burger:1.0.0 app; echo "build=$?"'
yes  "fresh refuses a container without our label" grep -q "fresh=1" "$P/out.txt"
yes  "drop refuses a volume without our label" grep -q "dropv=1" "$P/out.txt"
yes  "drop refuses a network labelled by another project" grep -q "dropn=1" "$P/out.txt"
yes  "build refuses to replace an image without our label" grep -q "build=1" "$P/out.txt"
no   "no remove or build command was issued" called '^docker (rm|rmi|build|volume rm|network rm)'
yes  "the foreign container is still there" has containers sws-web
fresh_world own; world "s['containers']['sws-web']={'labels':{'sws.project':'systems-with-ski'},'id':'c1'}"
lib 'fresh sws-web; echo "fresh=$?"'
yes  "fresh does remove a container that carries our label" grep -q "fresh=0" "$P/out.txt"
no   "and it is gone" has containers sws-web
fresh_world collide-step; world "s['containers']['sws-web']={'labels':{},'id':'c1'}; s['images']['sws-burger:1.0.0']={'labels':{'sws.project':'systems-with-ski'},'id':'i1'}; s['images']['sws-burger:2.0.0']=s['images']['sws-burger:1.0.0']; s['images']['sws-burger:3.0.0-broken']=s['images']['sws-burger:1.0.0']"
script run-docker.sh ONLY=d02
is   "an experiment that meets a foreign container ends as ERROR" "$(status docker d02-run)" ERROR
yes  "and leaves that container alone" has containers sws-web

echo "3. kind clusters: only ones this project recorded creating"
fresh_world foreign-cluster; world "s['clusters']=['sws-k8s','deskhand']; s['containers']['sws-k8s-control-plane']={'labels':{},'id':'k1'}; s['containers']['deskhand-control-plane']={'labels':{},'id':'k2'}"
lib 'create_cluster sws-k8s kubernetes/kind-config.yaml; echo "create=$?"; delete_cluster sws-k8s; echo "delete=$?"; guard_context kind-sws-k8s sws-k8s; echo "guard=$?"'
yes  "create_cluster refuses a same-named cluster it did not make" grep -q "create=1" "$P/out.txt"
yes  "delete_cluster refuses it too" grep -q "delete=1" "$P/out.txt"
yes  "guard_context refuses it" grep -q "guard=1" "$P/out.txt"
no   "kind create/delete was never called" called '^kind (create|delete)'
script run-kubernetes.sh; is "the Kubernetes lesson stops, non-zero" "$?" 1
no   "without calling kubectl apply, delete or scale" called '^kubectl .*(apply|delete|scale|set image|patch|rollout)'
no   "and without deleting the cluster" called '^kind delete'
is   "k00 is recorded as ERROR" "$(status kubernetes k00-cluster)" ERROR
is   "the other ten are SKIPPED" "$(count kubernetes SKIPPED)" 10
script run-enterprise.sh
no   "the enterprise lesson does not delete a foreign 'deskhand' cluster" called '^kind delete'
is   "its install step is ERROR" "$(status enterprise e01-install)" ERROR
is   "and the eight steps after it are SKIPPED" "$(count enterprise SKIPPED)" 8
script cleanup.sh
no   "cleanup does not delete clusters it did not make" called '^kind delete'
yes  "both foreign clusters still exist" bash -c "grep -q sws-k8s '$FAKE_STATE' && grep -q deskhand '$FAKE_STATE'"
fresh_world owned-cluster
lib 'create_cluster sws-k8s kubernetes/kind-config.yaml && guard_context kind-sws-k8s sws-k8s; echo "guard=$?"'
yes  "a cluster this project created passes the guard" grep -q "guard=0" "$P/out.txt"
yes  "it was created with the project's own kubeconfig" called "^kind create cluster .*--kubeconfig $P/state/kubeconfig"
world "s['kube_server']='https://k8s.prod.example.com:6443'"
lib 'guard_context kind-sws-k8s sws-k8s; echo "guard=$?"'
yes  "the guard refuses a context whose server is not on this Mac" grep -q "guard=1" "$P/out.txt"
world "s['containers']['sws-k8s-control-plane']['id']='recreated-by-someone-else'"
lib 'delete_cluster sws-k8s; echo "delete=$?"'
yes  "a cluster recreated under the same name is no longer treated as ours" grep -q "delete=1" "$P/out.txt"

echo "4. cleanup removes only what is labelled or recorded"
fresh_world cleanup
world "
own={'sws.project':'systems-with-ski'}
s['containers'].update({'sws-web':{'labels':own,'id':'c1'}, 'sws-notes':{'labels':{},'id':'c2'}, 'my-postgres':{'labels':{},'id':'c3'}})
s['volumes'].update({'sws-visits':{'labels':own,'id':'v1'}, 'sws-archive':{'labels':{},'id':'v2'}})
s['networks'].update({'sws-net':{'labels':own,'id':'n1'}, 'sws-office':{'labels':{},'id':'n2'}})
s['images'].update({'sws-burger:1.0.0':{'labels':own,'id':'i1'}, 'sws-something:1':{'labels':{},'id':'i2'}, 'postgres:16-alpine':{'labels':{},'id':'i3'}})"
lib 'create_cluster sws-k8s kubernetes/kind-config.yaml'
mkdir -p "$P/results/docker"; echo x > "$P/results/docker/.done-d01-build"; echo keep > "$P/results/docker/d01-build.txt"
script cleanup.sh; is "cleanup exits 0" "$?" 0
no   "our container is gone" has containers sws-web
yes  "a container that only shares the sws- prefix is kept" has containers sws-notes
yes  "an unrelated container is kept" has containers my-postgres
no   "our volume is gone" has volumes sws-visits
yes  "a same-prefix volume without the label is kept" has volumes sws-archive
no   "our network is gone" has networks sws-net
yes  "a same-prefix network without the label is kept" has networks sws-office
no   "our image is gone" has images sws-burger:1.0.0
yes  "a same-prefix image without the label is kept" has images sws-something:1
yes  "base images are kept" has images postgres:16-alpine
no   "our recorded cluster is gone" grep -q '"sws-k8s"' "$FAKE_STATE"
no   "no prune command was issued" called 'prune'
no   "the 'already passed' markers were cleared" test -f "$P/results/docker/.done-d01-build"
yes  "the evidence itself was kept" test -f "$P/results/docker/d01-build.txt"

echo "5. Every experiment ends as PASS, FAIL, ERROR or SKIPPED"
fresh_world statuses
lib 'good() { check "one is one" test 1 = 1; }; wrong() { expect "the count" 2 1; echo "carried on after the failed assertion"; }; broken() { false; echo "never printed"; }
     step a good; step b wrong; step c broken'; rc=$?
is   "an experiment whose assertions hold is PASS" "$(status probe a)" PASS
is   "one whose assertion does not hold is FAIL" "$(status probe b)" FAIL
yes  "a failed assertion does not stop the experiment early" grep -q "carried on after the failed assertion" "$P/results/probe/b.txt"
is   "one that cannot run is ERROR" "$(status probe c)" ERROR
is   "the run exits non-zero when anything is FAIL or ERROR" "$rc" 1
is   "summary.json counts them" "$(count probe PASS)/$(count probe FAIL)/$(count probe ERROR)" 1/1/1
lib 'good() { true; }; step a good'
is   "a passed experiment is skipped on the same code" "$(grep -c 'skip a: already passed' "$P/out.txt")" 1
is   "experiments not attempted are SKIPPED, not left blank" "$(status probe b)$(status probe c)" FAILERROR
fresh_world skipped
lib 'good() { true; }; step a good'; is "all planned ran or were marked: exit 0 when nothing failed" "$?" 0
is   "a planned experiment that never ran is SKIPPED" "$(status probe b)" SKIPPED
echo "# a change to the code" >> "$P/app/server.py"
lib 'good() { echo "ran again"; }; step a good'
yes  "after the code changes, a passed experiment runs again" grep -q "ran again" "$P/out.txt"

echo "6. Results are packaged even when a lesson stops early"
fresh_world missing-tool
lib 'need docker a-tool-that-is-not-installed; echo "should not get here"'; rc=$?
is   "a missing tool stops the lesson with exit 1" "$rc" 1
is   "recorded as a setup ERROR" "$(status probe setup)" ERROR
no   "nothing after it ran" grep -q "should not get here" "$P/out.txt"
yes  "the zip was still written" zipped probe status.tsv
fresh_world server-fails
if ( cd "$P/temporal" && python3 -m venv .venv >/dev/null 2>&1 && .venv/bin/pip install -q -r requirements.txt >/dev/null 2>&1 ); then
  script run-temporal.sh; rc=$?
  is   "a Temporal server that dies at start stops the lesson, non-zero" "$rc" 1
  is   "recorded as a setup ERROR" "$(status temporal setup)" ERROR
  is   "all ten experiments are SKIPPED" "$(count temporal SKIPPED)" 10
  yes  "the zip was still written" zipped temporal summary.json
  no   "no database file is in the zip" zipped temporal '\.db'
  world "s['ports_in_use']=[7233]"
  : > "$FAKE_LOG"
  script run-temporal.sh; yes "a server already on port 7233 is refused, not used" grep -q "already listening on port 7233" "$P/out.txt"
  no   "and no server was started" called '^temporal server'
else echo "  (skipped: could not build the Python environment here)"; fi
fresh_world failed-assert
lib 'wrong() { expect "deposits" 2 1; }; step a wrong'; rc=$?
is   "a failed assertion gives a non-zero exit" "$rc" 1
yes  "and a zip" zipped probe a.txt
yes  "a file that is not text evidence is left out of the zip" bash -c "cd '$P' && PATH='$FAKES':\$PATH bash -c 'source demo/common.sh; begin_module probe2; echo data > \$OUT/dev.db; echo fine > \$OUT/note.txt' >/dev/null 2>&1; unzip -l results/probe2-results.zip | grep -q note.txt && ! unzip -l results/probe2-results.zip | grep -q dev.db"

echo "7. Made-up credentials are redacted, in plain and base64 form"
fresh_world redact
b64a=$(printf 'demo-only-not-a-real-key' | base64); b64b=$(printf 'postgresql://postgres:demo-password-not-a-real-secret@deskhand-postgres:5432/deskhand' | base64 | tr -d '\n'); harmless=$(printf 'nothing secret in this sentence at all' | base64)
lib "leak() { echo 'PAYMENT_KEY=demo-only-not-a-real-key'; echo 'data: $b64a'; echo 'DATABASE_URL: $b64b'; echo 'other: $harmless'; echo 'sha256:ab03d4a30532dab7c630599232e4c85b860e8bc874e0d3cb839855d7c373ac00'; }; step a leak"
f="$P/results/probe/a.txt"
no   "the plain value is gone" grep -q "demo-only-not-a-real-key" "$f"
no   "its base64 form is gone" grep -qF "$b64a" "$f"
no   "a base64 string that contains it inside a longer value is gone" grep -qF "$b64b" "$f"
yes  "unrelated base64 text is left as it was" grep -qF "$harmless" "$f"
yes  "an image digest is left as it was" grep -q "ab03d4a30532dab7c630599232e4c85b860e8bc874e0d3cb839855d7c373ac00" "$f"
no   "nothing in the zip contains the value" bash -c "unzip -p '$P/results/probe-results.zip' | grep -q 'not-a-real'"

echo "8. The check before running"
fresh_world preflight-ok
script preflight.sh; is "everything present and free: exit 0" "$?" 0
yes  "and it says READY" grep -q "^READY" "$P/out.txt"
no   "it does not list kubectl contexts" called '^kubectl config (get-contexts|current-context)'
world "s['docker_running']=False"; script preflight.sh; is "Docker not running: exit 1" "$?" 1
yes  "and it says NOT READY" grep -q "^NOT READY" "$P/out.txt"
world "s['docker_running']=True; s['kind_version']='0.20.0'"; script preflight.sh; is "kind older than 0.24: exit 1" "$?" 1
world "s['kind_version']='0.27.0'; s['ports_in_use']=[18080]"; script preflight.sh; is "a port in use by something else: exit 1" "$?" 1
world "s['ports_in_use']=[]; s['clusters']=['deskhand']; s['containers']['deskhand-control-plane']={'labels':{},'id':'x'}"; script preflight.sh; is "a foreign cluster with our name: exit 1" "$?" 1
fresh_world preflight-missing; mkdir "$P/bin"; for t in docker kubectl helm lsof temporal; do ln -s "$FAKES/fake.py" "$P/bin/$t"; done
( cd "$P" && PATH="$P/bin:/usr/bin:/bin:$(dirname "$(command -v python3)")" bash demo/preflight.sh ) > "$P/out.txt" 2>&1; is "a missing tool (kind): exit 1" "$?" 1
is   "recorded as ERROR" "$(status preflight tools)" ERROR

echo "9. The enterprise steps depend on each other"
fresh_world chain
mkdir -p "$P/results/enterprise"; code=$(cd "$P" && bash -c 'source demo/common.sh; code_version enterprise')
for id in e00-check e01-install e02-request e03-kill-worker; do echo "$code" > "$P/results/enterprise/.done-$id"; printf '%s\tPASS\t2026-01-01T00:00:00Z\t\n' "$id" >> "$P/results/enterprise/status.tsv"; done
rm "$P/results/enterprise/.done-e01-install"                      # e01 has to run again...
world "s['clusters']=['deskhand']; s['containers']['deskhand-control-plane']={'labels':{},'id':'x'}"   # ...and it will fail (foreign cluster)
script run-enterprise.sh
is   "a step whose earlier step had to run again does not keep its old PASS" "$(status enterprise e02-request)" SKIPPED
no   "and its marker is gone" test -f "$P/results/enterprise/.done-e02-request"
script run-enterprise.sh ONLY=e05; yes "ONLY= is refused for this lesson" grep -q "ONLY= is not supported" "$P/out.txt"

echo "9a. A fix to one lesson does not discard another lesson's results"
fresh_world per-lesson
cv() { ( cd "$P" && bash -c "source demo/common.sh; code_version $1" ); }
d1=$(cv docker); t1=$(cv temporal); k1=$(cv kubernetes)
echo "# a fix" >> "$P/temporal/booking/experiments.py"
is   "a change to a Temporal file leaves the Docker fingerprint alone" "$(cv docker)" "$d1"
is   "and the Kubernetes one" "$(cv kubernetes)" "$k1"
no   "and changes the Temporal one" test "$(cv temporal)" = "$t1"
echo "# a fix" >> "$P/app/server.py"
no   "a change to the shared app changes Docker's" test "$(cv docker)" = "$d1"
no   "and Kubernetes's, which deploys the same app" test "$(cv kubernetes)" = "$k1"

echo "10. Compose: volumes and networks are checked, not just containers"
fresh_world compose-volume; world "
own={'sws.project':'systems-with-ski'}
for t in ('sws-burger:1.0.0','sws-burger:2.0.0','sws-burger:3.0.0-broken'): s['images'][t]={'labels':own,'id':'i'}
s['volumes']['sws-compose_pgdata']={'labels':{'com.docker.compose.project':'sws-compose'},'id':'v1'}"
script run-docker.sh ONLY=d06
is   "a compose volume this project did not create stops the experiment (ERROR)" "$(status docker d06-compose)" ERROR
no   "docker compose was never run, so 'down -v' could not delete it" called '^docker compose .*(up|down)'
yes  "the volume is still there" has volumes sws-compose_pgdata
fresh_world compose-network; world "s['networks']['sws-compose_default']={'labels':{'com.docker.compose.project':'sws-compose','sws.project':'another-project'},'id':'n1'}"
lib 'compose_owned sws-compose; echo "owned=$?"'
yes  "a compose network labelled by another project is refused" grep -q "owned=1" "$P/out.txt"
fresh_world compose-ours; world "
own={'sws.project':'systems-with-ski','com.docker.compose.project':'sws-compose'}
s['volumes']['sws-compose_pgdata']={'labels':own,'id':'v1'}; s['networks']['sws-compose_default']={'labels':own,'id':'n1'}; s['containers']['sws-compose-db-1']={'labels':own,'id':'c1'}"
lib 'compose_owned sws-compose; echo "owned=$?"'
yes  "a compose project whose parts all carry our label is accepted" grep -q "owned=0" "$P/out.txt"

echo "11. Existing images are checked before they are used or overwritten"
fresh_world image-foreign; world "s['images']['sws-burger:1.0.0']={'labels':{'sws.project':'systems-with-ski'},'id':'i1'}; s['images']['sws-burger:2.0.0']={'labels':{},'id':'i2'}"
script run-docker.sh FORCE=0; rc=$?
is   "an existing image without our label stops the Docker lesson" "$(status docker images)" ERROR
is   "every experiment that needs the images is SKIPPED" "$(count docker SKIPPED)" 11
no   "no container was started from it" called '^docker run'
yes  "the foreign image was not replaced" has images sws-burger:2.0.0
no   "and was not rebuilt" called '^docker build .*-t sws-burger:2.0.0'
lib 'build_images; echo "images=$?"'
yes  "build_images itself reports the refusal" grep -q "images=1" "$P/out.txt"
fresh_world registry-tag; world "s['images']['sws-burger:1.0.0']={'labels':{'sws.project':'systems-with-ski'},'id':'i1'}; s['images']['localhost:5001/sws-burger:1.0.0']={'labels':{},'id':'i9'}"
lib 'tag_owned sws-burger:1.0.0 localhost:5001/sws-burger:1.0.0; echo "tag=$?"'
yes  "a registry tag that already names someone else's image is refused" grep -q "tag=1" "$P/out.txt"
no   "docker tag was never called" called '^docker tag'
world "s['images']['localhost:5001/sws-burger:1.0.0']['labels']={'sws.project':'systems-with-ski'}"
lib 'tag_owned sws-burger:1.0.0 localhost:5001/sws-burger:1.0.0; echo "tag=$?"'
yes  "a registry tag that is ours may be overwritten" grep -q "tag=0" "$P/out.txt"

echo "12. If the Kubernetes setup step fails, nothing after it runs"
fresh_world k00-fails
lib 'create_cluster sws-k8s kubernetes/kind-config.yaml'; world "s['kubectl_fail_on']=['apply']"; : > "$FAKE_LOG"
script run-kubernetes.sh; rc=$?
yes  "the cluster is this project's and passes the context check" bash -c "cd '$P' && PATH='$FAKES':\$PATH bash -c 'source demo/common.sh; guard_context kind-sws-k8s sws-k8s'"
is   "k00 is ERROR" "$(status kubernetes k00-cluster)" ERROR
is   "the ten experiments after it are SKIPPED" "$(count kubernetes SKIPPED)" 10
yes  "with the reason recorded" grep -q "depends on k00-cluster" "$P/results/kubernetes/status.tsv"
no   "no later experiment touched the cluster" called '^kubectl .*(scale|delete pod|set image|patch|rollout restart|exec)'
no   "no node was stopped" called '^docker stop'
is   "the lesson exits non-zero" "$rc" 1
yes  "and the results were packaged" zipped kubernetes summary.json

echo "13. Node failure is judged from timestamps"
fresh_world k10
lg() { python3 "$P/demo/k10_report.py" "$1" "$2" "$3" | sed -n "s/^$4=//p"; }
base='"sent":900,"ok":880,"failed":3,"started_at":1000,"slowest_request_s":2.0,"every_5s_answered_failed":{"0":[40,0],"15":[30,2],"40":[39,1]},"stopped_by_file":true'
is   "load that ended 5 s after recovery is reported as 5 s of coverage, not assumed to be enough" "$(lg "{$base,\"ended_at\":1075,\"failure_times\":[1016,1017,1040]}" 1015 1070 post_recovery_seconds)" 5.0
is   "load that ran 30 s past recovery is reported as 30 s" "$(lg "{$base,\"ended_at\":1100,\"failure_times\":[1016,1017,1040]}" 1015 1070 post_recovery_seconds)" 30.0
is   "a failure after the recovery timestamp is counted as after recovery, wherever it falls in the run" "$(lg "{$base,\"ended_at\":1100,\"failure_times\":[1016,1017,1072]}" 1015 1070 failures_after_recovery)" 1
is   "failures in the gap are counted separately" "$(lg "{$base,\"ended_at\":1100,\"failure_times\":[1016,1017,1072]}" 1015 1070 failures_between)" 2
is   "a failure before the stop is counted as before" "$(lg "{$base,\"ended_at\":1100,\"failure_times\":[1005,1017,1040]}" 1015 1070 failures_before_stop)" 1
is   "when recovery was never seen, nothing after it is reported" "$(lg "{$base,\"ended_at\":1300,\"failure_times\":[1016]}" 1015 TIMEOUT post_recovery_seconds)" not-measured
yes  "the run script asserts coverage from that number" grep -q "fact post_recovery_seconds.*>= 15" "$P/demo/run-kubernetes.sh"
no   "and no longer looks at 'the last three buckets'" grep -q 'b\[-3:\]' "$P/demo/run-kubernetes.sh"
( sleep 1.5; touch "$P/stop-now" ) & out=$(python3 "$P/app/loadgen.py" http://127.0.0.1:9/ 0 60 0.1 "$P/stop-now"); wait
yes  "the load generator stops when told to, not after a fixed time" bash -c "echo '$out' | python3 -c \"import json,sys; r=json.load(sys.stdin); sys.exit(0 if r['stopped_by_file'] and r['seconds'] < 10 and len(r['failure_times']) == r['failed'] else 1)\""

echo "14. A failed build cannot pass the secret check"
fresh_world secret-build; world "
own={'sws.project':'systems-with-ski'}
for t in ('sws-burger:1.0.0','sws-burger:2.0.0','sws-burger:3.0.0-broken'): s['images'][t]={'labels':own,'id':'i'}
s['images']['sws-buildsecret']={'labels':own,'id':'left-over-from-before'}
s['fail_build']=['sws-buildsecret']"
script run-docker.sh ONLY=d10
is   "when the secret-mount build fails, the experiment is ERROR" "$(status docker d10-secrets)" ERROR
no   "the 'history has no key' assertion was never reported as ok" grep -q "ASSERT ok:     nothing in that image's history" "$P/results/docker/d10-secrets.txt"
yes  "it says plainly that nothing is claimed" grep -q "Nothing is claimed about it" "$P/results/docker/d10-secrets.txt"
no   "a leftover image from an earlier run could not stand in for the failed build" has images sws-buildsecret

echo "15. Earlier results cannot be mistaken for fresh ones"
fresh_world stale
lib 'good() { true; }; step a good; step b good; step c good'; is "first run: all pass, exit 0" "$?" 0
lib 'need a-tool-that-is-not-installed'; rc=$?
is   "second run fails in setup: exit non-zero" "$rc" 1
yes  "its table marks the earlier passes as from an EARLIER RUN" grep -q "PASS     a .*EARLIER RUN" "$P/out.txt"
yes  "and says how many were not measured in this run" grep -q "3 result(s) above were NOT measured in this run" "$P/out.txt"
is   "summary.json: nothing passed in this run" "$(python3 -c "import json; print(json.load(open('$P/results/probe/summary.json'))['measured_in_this_run']['PASS'])")" 0
is   "summary.json lists what was carried over" "$(python3 -c "import json; print(','.join(json.load(open('$P/results/probe/summary.json'))['carried_over_from_earlier_runs_on_the_same_code']))")" a,b,c
lib 'good() { true; }; step a good; step b good; step c good'
is   "a later clean run is not failed by the old setup error" "$?" 0
no   "the old setup error is gone from the record" grep -q "^setup" "$P/results/probe/status.tsv"
echo "# a change to the code" >> "$P/app/server.py"
lib 'need a-tool-that-is-not-installed'
no   "after a code change, old passes are not in the record at all" grep -q "PASS" "$P/results/probe/status.tsv"
is   "the experiments show as SKIPPED, not PASS" "$(status probe a)$(status probe b)$(status probe c)" SKIPPEDSKIPPEDSKIPPED
yes  "the old results were kept on disk, set aside" bash -c "ls '$P'/results/probe/previous-code-*/a.txt"
no   "but they are not in the zip" zipped probe previous-code
yes  "the run says so" grep -q "Earlier results were moved" "$P/out.txt"

echo
echo "passed $pass, failed $fail"
[ "$fail" -eq 0 ]
