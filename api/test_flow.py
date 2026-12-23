import os
import io
import time
import json
from fastapi.testclient import TestClient
from core import pd
from ingest import parse
from main import app


def test_formats():
    rows = [{"a": 1, "b": "hi"}, {"a": 2, "b": "hi"}]
    for fmt, b in [
        ("csv", b"a,b\n1,hi\n2,hi"),
        ("tsv", b"a\tb\n1\thi\n2\thi"),
        ("json", json.dumps(rows).encode()),
        ("jsonl", b'{"a":1,"b":"hi"}\n{"a":2,"b":"hi"}'),
        (
            "xml",
            b"<root><row><a>1</a><b>hi</b></row><row><a>2</a><b>hi</b></row></root>",
        ),
        ("parquet", pd.DataFrame(rows).to_parquet()),
    ]:
        assert parse("example." + fmt, b, "", True, "", "").shape == (2, 2), fmt
    buf = io.BytesIO()
    pd.DataFrame(rows).to_excel(buf, index=False, engine="openpyxl")
    assert parse("book.xlsx", buf.getvalue(), "", True, "", "").shape == (2, 2)


def test_ui_api():
    with TestClient(app) as c:
        base = "/api/v1/"
        files = {"file": ("test.csv", b"city,price\nA,2\nA,2\nB,4\nC,\n")}
        assert (
            c.post(base + "datasets/upload?preview=true", files=files).json()["missing"]
            == 1
        )
        d = c.post(base + "datasets/upload", files=files).json()
        assert d["duplicates"] == 1

        def run(path, **opts):
            j = c.post(base + path + "/jobs", json=dict(dataset=d["id"], **opts)).json()
            for _ in range(50):
                r = c.get(base + "jobs/" + j["id"]).json()
                if r.get("result"):
                    assert r["summary"]
                    if path == "cleaning":
                        assert (
                            "删除重复 1 行" in r["summary"]
                            and "保留 2 行" in r["summary"]
                        )
                    else:
                        assert (
                            "当前返回的 3 组" in r["summary"]
                            and "「A」" in r["summary"]
                        )
                    return r["result"]
                time.sleep(0.1)
            raise AssertionError(r)

        clean = run("cleaning", dedup=True, null="drop")
        assert len(c.get(base + "datasets/" + clean + "/preview").json()) == 2
        assert run("analysis", x="city", op="count")[0]["value"] == 2
        assert (
            "test.csv"
            in c.post(base + "reports/generate", json={"dataset": d["id"]}).json()[
                "text"
            ]
        )
        assert (
            "重复"
            in c.post(
                base + "ai/chat", json={"question": "质量", "dataset": d["id"]}
            ).json()["answer"]
        )


if __name__ == "__main__":
    assert not os.getenv("DATABASE_URL") and os.getenv("DATA_DIR"), (
        "Use an isolated test DATA_DIR"
    )
    test_formats()
    test_ui_api()
    print("PASS formats, preview, import, cleaning, analysis, report, assistant")
