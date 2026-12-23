import os
import time
import io
import zipfile
from unittest.mock import patch
from fastapi.testclient import TestClient
from main import app
from sources import resolve, Denied, BASE, FEED
from collector import normalize, fetch
from collection import sessions, purge


def test():
    books = resolve("https://books.toscrape.com/")
    for path in [
        "",
        "catalogue/page-2.html",
        "catalogue/category/books/travel_2/index.html",
    ]:
        assert resolve("https://books.toscrape.com/" + path)["id"] == "books"
    card = """<article class="product_pod"><p class="star-rating Three"></p>
    <h3><a title="A &amp; B">A...</a></h3><p class="price_color">£51.77</p>
    <p class="instock availability"><i></i>In stock</p></article>"""
    assert normalize(books, card.encode())["rows"] == [
        {"书名": "A & B", "价格（英镑）": 51.77, "星级": 3, "库存状态": "有货"}
    ]
    for body in [
        card.replace("Three", "bad"),
        card.replace("A &amp; B", "hello@example.org"),
        "<html></html>",
    ]:
        try:
            normalize(books, body.encode())
        except Denied:
            continue
        raise AssertionError("unverified book card")
    for url in [
        "https://books.toscrape.com.evil.example/",
        "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html",
        "https://books.toscrape.com/?next=external",
        "http://127.0.0.1",
        "https://10.0.0.1/a",
        "https://api.worldbank.org.fake.net/",
        "https://api.open-meteo.com/v1/forecast",
        BASE + "CHN/indicator/SP.POP.TOTL?token=123",
        "https://foo@api.worldbank.org",
        "https://localhost:8000",
    ]:
        try:
            resolve(url)
        except Denied:
            continue
        raise AssertionError(url)
    src = resolve(FEED + "all_day.csv")
    with patch(
        "collector.request",
        return_value=(200, "text/plain", b"User-agent: *\nDisallow: /"),
    ) as req:
        try:
            fetch(src)
        except Denied as e:
            assert e.body["code"] == "ROBOTS_DENIED"
        else:
            raise AssertionError()
        assert req.call_count == 1
    data = normalize(
        src,
        b"time,net,type,mag,depth,email\n"
        + b"2026-01-01T00:00:00Z,us,earthquake,4.4,10,hidden@example.org\n" * 55,
    )
    assert len(data["rows"]) == 55 and "hidden" not in str(data)
    with TestClient(app, headers={"X-Flow-Session": "a" * 32}) as c:
        base = "/api/v1/"
        coll = base + "collections"

        def start(url):
            a = c.post(coll, json={"url": url}).json()
            url = coll + "/" + a["id"]
            for _ in range(80):
                s = c.get(url).json()
                if s["state"] != "checking":
                    return url, s
                time.sleep(0.05)
            raise TimeoutError()

        with patch(
            "collection.httpx.post", side_effect=AssertionError("unexpected request")
        ):
            _, s = start("https://localhost:8000")
            assert s["state"] == "blocked"
            u, s = start("demo://dataflow/weather")
            assert s["count"] == 168
            assert c.get(u, headers={"X-Flow-Session": "b" * 32}).status_code == 410
            assert (
                c.post(
                    u + "/preview", json={"fields": [{"key": "phone", "name": "xx"}]}
                ).status_code
                == 422
            )
            fields = [dict(key=f["name"], name=f["name"]) for f in s["fields"]]

            def preview():
                return c.post(u + "/preview", json={"fields": fields}).json()

            p = preview()
            assert len(p["sample"]) == 50, p

            def locate(**opts):
                return c.post(u + "/preview/page", json={"token": p["token"], **opts})

            assert locate(missingIndex=0).json()["target"]["row"] == 10
            assert locate(missingIndex=1).status_code == 422
            assert len(locate(page=21).json()["rows"]) == 8
            assert locate(page=22).status_code == 422
            assert (
                c.post(
                    u + "/preview/page",
                    json={"token": p["token"]},
                    headers={"X-Flow-Session": "b" * 32},
                ).status_code
                == 410
            )
            p2 = preview()
            assert locate(page=1).status_code == 409

            def save(t):
                return c.post(u + "/confirm", json={"name": "demo", "token": t})

            assert save(p["token"]).status_code == 409
            d = save(p2["token"]).json()
            assert save(p2["token"]).json()["id"] == d["id"]
            target = base + "datasets/" + d["id"]
            assert len(c.get(target + "/rows?page=3").json()["rows"]) == 25
            for fmt in ["csv", "json", "parquet"]:
                res = c.get(target + "/export?fmt=" + fmt)
                with zipfile.ZipFile(io.BytesIO(res.content)) as z:
                    assert (
                        len(z.read("data." + fmt)) > 100
                        and "source.json" in z.namelist()
                    )
            derived = c.put(target + "/schema", json={}).json()
            assert derived["source"] == d["source"]
            assert (
                c.request("DELETE", target, json={"confirm": d["id"]}).status_code
                == 409
            )
            assert c.request("DELETE", target, json={}).status_code == 403
            with patch.dict(os.environ, AI_MODEL="test", AI_KEY="test"):
                assert (
                    c.post(
                        base + "ai/chat",
                        json={"question": "推荐图表", "dataset": derived["id"]},
                    ).status_code
                    == 200
                )
            u, s = start("demo://dataflow/weather")
            c.delete(u)
            assert c.get(u).status_code == 410
            u, s = start("demo://dataflow/weather")
            sessions[s["id"]]["expires"] = 0
            purge()
            assert c.get(u).status_code == 410
    print(
        "PASS policy, redaction, preview, idempotency, expiry, paging, exports and local-only AI"
    )


if __name__ == "__main__":
    assert not os.getenv("DATABASE_URL") and os.getenv("DATA_DIR")
    test()
