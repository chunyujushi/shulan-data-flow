from pipeline import execute, Problem


def run(nodes, lines):
    return execute(
        dict(
            nodes=[
                dict(id=k, kind=v) if isinstance(v, str) else dict(id=k, **v)
                for k, v in nodes.items()
            ],
            edges=[dict(source=a, target=b) for a, b in lines],
        )
    )["results"]


nodes = dict(
    a="collect",
    b="mean",
    c=dict(kind="group", by="时间（UTC）", grain="day", op="mean", metric="湿度（%）"),
    d="plot",
    e="filter",
    f="group",
    g="union",
)
results = run(nodes, ["ab", "bc", "cd", "ae", "ef", "ag", "bg"])
assert results["a"]["missing"] == 1 and results["b"]["missing"] == 0
assert results["d"]["count"] == 7 and results["g"]["count"] == 336
assert results["e"]["error"] and results["f"]["skipped"]
for invalid in ["ab ba", "aa", "ab ab", "ac", ""]:
    try:
        run(dict(a="dedup", b="mean"), invalid.split())
    except Problem:
        pass
    else:
        raise AssertionError(invalid)
print("graph OK")
