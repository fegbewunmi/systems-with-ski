#!/usr/bin/env python3
"""Stand-ins for docker, kind, kubectl, helm, lsof and temporal, used only by demo/tests/run-tests.sh.
They keep a pretend machine in $FAKE_STATE (a JSON file) and write every call to $FAKE_LOG, so a test can say
"this command was never issued". No real Docker, cluster or server is involved."""
import json, os, re, sys, uuid

tool, args = os.path.basename(sys.argv[0]), sys.argv[1:]
path = os.environ["FAKE_STATE"]
state = json.load(open(path))
open(os.environ["FAKE_LOG"], "a").write(tool + " " + " ".join(args) + "\n")
def save(): json.dump(state, open(path, "w"), indent=1)
def opt(*names):
    for i, a in enumerate(args):
        for n in names:
            if a == n and i + 1 < len(args): return args[i + 1]
            if a.startswith(n + "="): return a[len(n) + 1:]
    return None
def all_opts(name): return [args[i + 1] for i, a in enumerate(args) if a == name and i + 1 < len(args)]
def labelled(kind, flt):
    k, _, v = (flt or "").removeprefix("label=").partition("=")
    return [n for n, o in state[kind].items() if not flt or o["labels"].get(k) == v]

if tool == "docker":
    if not args: sys.exit(0)
    kinds = {"container": "containers", "image": "images", "volume": "volumes", "network": "networks"}
    cmd = args[0]
    if cmd == "info":
        if not state["docker_running"]: sys.exit(1)
        fmt = opt("--format") or ""
        print("8000000000" if "MemTotal}}" == fmt[-10:] and fmt.count("{{") == 1 else "Docker fake · 8 CPUs · 8000000000 bytes of memory · arm64"); sys.exit(0)
    if cmd == "context": print(state["docker_context_host"]); sys.exit(0)
    if cmd in ("version", "compose", "port", "tag", "push", "pull", "exec", "stop", "start", "logs", "load"): sys.exit(0)
    if cmd == "inspect" or (cmd in kinds and len(args) > 1 and args[1] == "inspect"):
        fmt = opt("--format", "-f") or ""
        names = [a for a in args[(1 if cmd == "inspect" else 2):] if not a.startswith("-") and a != fmt]
        name = names[0]
        pools = [kinds[cmd]] if cmd in kinds else ["containers", "images"]
        obj = next((state[p][name] for p in pools if name in state[p]), None)
        if obj is None: sys.exit(1)
        m = re.search(r'index \.(?:Config\.)?Labels "([^"]+)"', fmt)
        print(obj["labels"].get(m.group(1), "") if m else obj["id"] if ".Id" in fmt else "fake")
        sys.exit(0)
    if cmd == "ps":
        flt = opt("--filter")
        names = labelled("containers", flt) if (flt or "").startswith("label=") else list(state["containers"])
        if "{{.Ports}}" in (opt("--format") or ""): sys.exit(0)
        print("\n".join(names)); sys.exit(0)
    if cmd in ("volume", "network", "image") and args[1] == "ls":
        print("\n".join(labelled(kinds[cmd], opt("--filter")))); sys.exit(0)
    if cmd in ("rm", "rmi") or (cmd in kinds and args[1] == "rm"):
        pool = "images" if cmd == "rmi" else "containers" if cmd == "rm" else kinds[cmd]
        for name in [a for a in args[1:] if not a.startswith("-") and a != "rm"]:
            if state[pool].pop(name, None) is None and "-f" not in args: sys.exit(1)
        save(); sys.exit(0)
    if cmd in ("build", "run") or (cmd in ("volume", "network") and args[1] == "create"):
        labels = dict(l.split("=", 1) for l in all_opts("--label"))
        if cmd == "build" and opt("-t") in state.get("fail_build", []): print("ERROR: failed to solve"); sys.exit(1)
        if cmd == "build": state["images"][opt("-t")] = {"labels": labels, "id": uuid.uuid4().hex}
        elif cmd == "run":
            if opt("--name"): state["containers"][opt("--name")] = {"labels": labels, "id": uuid.uuid4().hex}
        else: state[kinds[cmd]][args[-1]] = {"labels": labels, "id": uuid.uuid4().hex}
        save(); sys.exit(0)
    sys.exit(0)

if tool == "kind":
    if args[:1] == ["version"]: print(f"kind v{state['kind_version']} go1.23.0 darwin/arm64"); sys.exit(0)
    if args[:2] == ["get", "clusters"]: print("\n".join(state["clusters"])); sys.exit(0)
    name = opt("--name")
    if args[:2] == ["create", "cluster"]:
        state["clusters"].append(name); state["containers"][name + "-control-plane"] = {"labels": {"io.x-k8s.kind.cluster": name}, "id": uuid.uuid4().hex}
    if args[:2] == ["delete", "cluster"]:
        state["clusters"].remove(name); state["containers"].pop(name + "-control-plane", None)
    save(); sys.exit(0)

if tool == "kubectl":
    if "config" in args and "view" in args: print(state["kube_server"])
    if any(word in args for word in state.get("kubectl_fail_on", [])): print("error: the server could not complete the request"); sys.exit(1)
    sys.exit(0)

if tool == "lsof":
    port = next((a.split(":")[-1] for a in args if a.startswith("-iTCP:") or a.startswith("-i:")), "")
    if port not in [str(p) for p in state["ports_in_use"]]: sys.exit(1)
    print("99999"); sys.exit(0)

if tool == "temporal":
    if args[:1] == ["--version"]: print("temporal version fake"); sys.exit(0)
    sys.exit(state.get("temporal_exit", 1))          # "server start-dev" dies at once

sys.exit(0)
