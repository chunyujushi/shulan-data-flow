from fastapi.testclient import TestClient
from main import app
from unittest.mock import patch
import os
import io
import json
import pandas as pd


def check():
    with (
        TestClient(app) as c,
        patch("httpx.post", side_effect=AssertionError("external call")),
    ):

        def send(name, body, preview=True, **opts):
            return c.post(
                "/api/v1/datasets/upload",
                params=dict(preview=preview, **opts),
                files={"file": (name, body)},
            )

        count = len(c.get("/api/v1/datasets").json())
        ids = send("codes.csv", "\ncode,name\n0012,北京\n\n0045,上海").json()
        assert ids["rows"] == 2 and ids["sample"][0]["code"] == "0012", ids
        cases = [
            ("a.csv", "", "EMPTY"),
            ("a.csv", "a,b\n", "EMPTY"),
            ("a.exe", "abc", "FORMAT"),
            ("a.csv", "A,A\n1,2", "HEADER"),
            ("a.csv", "A,,b\n1,2,3", "HEADER"),
            ("a.csv", "a;b\n1;2;3", "LONG_ROW"),
            ("a.csv", "a,b\n1", "SHORT_ROW"),
            ("a.csv", 'a,b\n1,"2', "QUOTE"),
            ("a.csv", b"\x00ABC", "ENCODING"),
            ("a.json", "[1,2]", "JSON_SHAPE"),
            ("a.json", '{"a":1,"a":2}', "JSON_KEY"),
            ("a.json", '{"a_b":2,"a":{"b":1}}', "JSON_PATH"),
            ("a.jsonl", '{"a":1}\nbad', "JSON"),
            ("a.xml", "<row>", "XML"),
            ("a.xml", "<root/>", "XML_NODE"),
            ("a.parquet", "bad", "READ"),
            ("a.xlsx", "bad", "READ"),
            ("a.xls", "bad", "READ"),
            ("a.csv", ",".join(map(str, range(501))) + "\n1", "WIDTH"),
        ]
        for name, b, code in cases:
            for preview in [True, False]:
                r = send(name, b, preview)
                assert (
                    r.status_code in (415, 422)
                    and r.json()["code"] == code
                    and r.json()["suggestion"]
                ), (name, code, r.text[:300])
        for fmt, b, opts in [
            ("csv", "city,price\n北京,1".encode("gb18030"), {}),
            ("txt", "城市;价格\n北京;1".encode("utf-16"), {}),
            ("tsv", "a\tb\n1\t2", {}),
            ("csv", 'a,b\n"hello,\nthere",3', {}),
            ("log", "abc\ndef", {}),
            ("json", '{"items":[{"a":1,"b":[1,2]}]}', {}),
            ("ndjson", '{"x":1}\n{"x":2}', {}),
            ("xml", '<r><i x="1"/></r>', {"node": ".//i"}),
            ("parquet", pd.DataFrame({"x": [1]}).to_parquet(), {}),
            ("csv", "a|b\n1|2", {"delimiter": "pipe"}),
            ("csv", "A,B\n1,2", {"header": False}),
        ]:
            r = send("a." + fmt, b, **opts)
            assert r.is_success and r.json()["summary"], r.text[:300]
        buf = io.BytesIO()
        pd.DataFrame([[1, 2]], columns=["a", "a"]).to_excel(
            buf, index=False, engine="openpyxl"
        )
        assert send("a.xlsx", buf.getvalue()).json()["code"] == "HEADER"
        assert send("a.xlsx", buf.getvalue(), sheet="missing").json()["code"] == "SHEET"
        assert send("a.xlsx", buf.getvalue(), repair=True).json()["sample"] == [
            {"a": 1, "a_2": 2}
        ]
        a = send(
            "a.csv",
            "日期\n2020-01-01\n2020-01-02\n2020-01-03\n2020-01-04\n2020-01-05\nbad",
        ).json()
        assert a["missing"] == 0 and a["notes"] and a["sample"][-1]["日期"] == "bad"
        for m, code in [
            ("bad", "TYPES"),
            ("[]", "TYPES"),
            (json.dumps({"value": "数值"}), "CONVERSION"),
        ]:
            assert send("a.csv", "value\nabc", types=m).json()["code"] == code
        assert len(c.get("/api/v1/datasets").json()) == count
        b = "城市,值,值\n上海,1,2\n杭州,3"
        a = send("a.csv", b, repair=True).json()
        assert (
            a["missing"] == 1
            and len(a["notes"]) == 2
            and a["sample"][1]["值_2"] is None
        ), a
        d = send("a.csv", b, False, repair=True).json()
        assert d["notes"] == a["notes"] and d["summary"] == a["summary"]
        assert c.get("/api/v1/datasets/" + d["id"] + "/preview").json() == a["sample"]
        print(
            "PASS invalid inputs, multi-format uploads, conversion, repair, preview parity"
        )


if __name__ == "__main__":
    assert not os.getenv("DATABASE_URL") and os.getenv("DATA_DIR")
    check()
