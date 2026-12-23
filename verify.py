import urllib.request as u
import json
import time
import sys

base = "http://127.0.0.1:" + (sys.argv[1] if len(sys.argv) > 1 else "8000") + "/api/v1/"


def call(p, q=None):
    req = u.Request(
        base + p,
        None if q is None else json.dumps(q).encode(),
        {"Content-Type": "application/json"},
    )
    return json.load(u.urlopen(req, timeout=30))


if call("system/health")["cluster"]:
    for _ in range(120):
        try:
            jobs = json.load(u.urlopen("http://127.0.0.1:8081/jobs", timeout=3))["jobs"]
            if any(j["status"] == "RUNNING" for j in jobs):
                break
        except OSError:
            pass
        time.sleep(2)
    else:
        raise TimeoutError("Flink SQL not ready")
d = next(d for d in call("datasets") if d.get("sample"))
assert sum(r["value"] for r in call("datasets/" + d["id"] + "/trend")) == d["rows"]
q = dict(dataset=d["id"], x="城市", op="count")
j = call("analysis/jobs", q)
s = call("streams/start", dict(dataset=d["id"], field="城市", rate=2000, loop=False))
for _ in range(90):
    j = call("jobs/" + j["id"])
    s = call("streams/" + s["id"] + "/metrics")
    print(
        j["engine"],
        j["status"],
        s["total"],
        s["window"],
        s.get("error", ""),
        flush=True,
    )
    assert not j.get("error"), j
    assert not s.get("error"), s
    if j["status"] == "已完成" and s["window"] and s.get("done"):
        assert sum(r["value"] for r in j["result"]) == d["rows"] == s["total"]
        print("PASS", s.get("ts", "local"))
        break
    time.sleep(2)
else:
    raise TimeoutError
