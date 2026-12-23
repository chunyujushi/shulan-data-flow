import os
import pandas as pd
from main import join_tables, drill
import workflows as w
from core import meta, db, register, read
from sources import DEMO, resolve
from collector import collect
from ingest import Problem
from unittest.mock import patch
import compute


def test():
    assert not os.getenv("DATABASE_URL") and os.getenv("DATA_DIR")
    meta.create_all(db)
    a = register(pd.DataFrame({"k": ["A", "A", None, "B"], "v": [1, 1, 5, 6]}), "a.csv")
    b = register(pd.DataFrame({"k": ["A", "B", None], "v": [2, 3, 4]}), "b.csv")
    q = dict(left=a["id"], right=b["id"], x="k", y="k", how="left")
    j = join_tables(q)
    assert (j["rows"], j["miss"]) == (4, 1) and j["preview"][2]["右表_v"] is None
    assert join_tables(dict(q, how="inner"))["rows"] == 3
    try:
        join_tables(dict(q, left=b["id"], right=a["id"]))
    except Problem:
        pass
    else:
        raise AssertionError()
    assert drill(a["id"], {"field": "k", "label": "A"})["count"] == 2
    assert (
        w.run(dict(dataset=a["id"], steps=["dedup", "drop"]))["trace"][-1]["行数"] == 2
    )
    assert len(read(a["id"])) == 4
    df = pd.DataFrame(collect(DEMO)["rows"])
    df["时间（UTC）"] = pd.to_datetime(df["时间（UTC）"])
    src = dict(resolve(DEMO), mapping=[dict(key=k, name=k) for k in df])
    base = register(df.head(5), "source.csv", source=src)
    p = w.configure(dict(dataset=base["id"], enabled=True, confirmed=True, hours=6))
    w.refresh(p)
    assert len(read(p["latest"])) == len(df)
    prev = p["latest"]
    w.refresh(p)
    assert p["latest"] == prev
    assert not w.configure(dict(dataset=base["id"], enabled=False))["enabled"]
    with (
        patch.object(compute, "cluster", False),
        patch.object(compute, "get", return_value={"state": "运行"}),
        patch.object(compute, "save"),
        patch("compute.time.sleep"),
    ):
        s = dict(
            dataset=a["id"],
            total=0,
            id="demo",
            history=[],
            field="k",
            positive="A",
            loop=False,
            rate=2,
        )
        compute.replay(s)
        assert s["rates"] == [100, 66.67], s
    print("PASS join, drill, workflow, increment, schedule and KPI")


if __name__ == "__main__":
    test()
