"""Generic extraction, permission signals and privacy checks; no live connections."""

import json
from unittest.mock import patch
from collector import collect, request, fetch, cooldown
from public_reader import parse_public
from sources import resolve, Denied


def denied(code, fn):
    try:
        fn()
    except Denied as e:
        assert e.body["code"] == code, e.body
        return
    raise AssertionError(code)


def test():
    lead = """<h3><a href="//example.org/story.shtml">今日财经重点新闻</a></h3>
    <p><a href="//example.org/story.shtml">本期栏目为您带来本周市场经济发展动态和最新资讯。</a></p>"""
    result = parse_public(lead.encode(), "text/html", [], "terms")
    assert len(result["rows"]) == 1 and result["rows"][0]["标题"] == "今日财经重点新闻"
    assert result["rows"][0]["简介"].startswith("本期栏目")
    base = "https://quotes.toscrape.com/"
    card = (
        b'<div class="quote"><span itemprop="text">'
        + b"word " * 60
        + b'</span><small itemprop="author">Writer</small><div><meta itemprop="keywords" content="life,science"></div></div>'
    )

    def read(url, prefix=b""):
        return parse_public(prefix + card * 2, "text/html", [], "", url=url)["rows"]

    for path in ("", "page/2/", "tag/love/page/1/"):
        rows = read(base + path)
        assert len(rows) == 2 and rows[1]["公开署名"] == "Writer"
        assert rows[0]["标签数"] == 2 and len(rows[0]["名言"]) > 160
    denied("FORBIDDEN", lambda: read(base, b"No scraping"))
    denied("LICENSE_UNVERIFIED", lambda: read(base + "author/name"))
    other = "https://quotes.toscrape.com.example.org/"
    denied("LICENSE_UNVERIFIED", lambda: read(other))
    assert "作者" not in read(other, b"Practice web scraping here")[0]
    url = "https://statistics.example.org/data/items?page=2"
    assert resolve(url)["id"] == "public"
    for x in (
        "https://localhost/private",
        "https://127.0.0.1/",
        "https://test.local/a",
        "https://site.org/login/",
        "https://site.org/page?api_key=abc",
        "https://site.org/%2e%2e/admin",
    ):
        denied("URL_UNSAFE", lambda: resolve(x))
    with (
        patch(
            "collector.socket.getaddrinfo",
            return_value=[(0, 0, 0, 0, ("127.0.0.1", 443))],
        ),
        patch("collector.socket.create_connection") as conn,
    ):
        denied("URL_UNSAFE", lambda: request("test.example", "/", 100, 0))
        conn.assert_not_called()
    table = "<table><tr><th>城市</th><th>温度</th></tr><tr><td>杭州</td><td>18</td></tr></table>"
    page = (
        "<title>A sandbox for learning web scraping</title>"
        + table
        + table.replace("18", "31")
    ).encode()
    with (
        patch(
            "collector.request",
            side_effect=[
                (200, "text/plain", b"User-agent: *\nDisallow: /private"),
                (200, "text/html", page),
            ],
        ),
        patch("collector.time.sleep"),
    ):
        result = collect(url, table=1)
        assert result["meta"]["tables"] == [1, 1] and result["rows"][0]["温度"] == 31
    cooldown.clear()
    with patch("collector.request", return_value=(302, "", b"")) as redirect:
        denied("ROBOTS_UNKNOWN", lambda: fetch(resolve(url)))
        assert redirect.call_count == 1
    for dest, expected in [
        ("/robots.txt", "ROBOTS_UNKNOWN"),
        ("https://www.cntv.cn/error.html", "ROBOTS_REVIEW"),
        ("/rules/robots.txt", "ROBOTS_DENIED"),
    ]:

        def redirected(host, path, *args, locations):
            if path == "/robots.txt":
                locations.append(dest)
                return 302, "", b""
            if path == "/error.html":
                return 200, "text/html", b"<html>error</html>"
            return 200, "text/plain", b"User-agent: *\nDisallow: /"

        cooldown.clear()
        with patch("collector.request", side_effect=redirected):
            denied(expected, lambda: fetch(resolve(url)))
            if expected == "ROBOTS_DENIED":
                cooldown.clear()
                denied(expected, lambda: fetch(resolve(url), "terms"))
    cooldown.clear()
    with patch(
        "collector.request",
        return_value=(200, "text/plain", b"User-agent: *\nDisallow: /data"),
    ) as req:
        denied("ROBOTS_DENIED", lambda: fetch(resolve(url)))
        assert req.call_count == 1

    def parse(text, proof="", mime="text/html", links=None):
        return parse_public(text.encode(), mime, links or [], proof)

    denied("LICENSE_UNVERIFIED", lambda: parse(table))
    directory = "".join(
        f'<div><h3><a href="{path}">Topic <em>{i}</em></a></h3><p>{"sample " * 30} lesson {i}</p><hr></div>'
        for i, path in enumerate(
            ("/pages/simple/", "/pages/forms/", "/private/?token=test")
        )
    )
    result = parse(
        "<nav>" + directory + "</nav><main>" + directory + "</main>", "terms"
    )
    assert result["meta"]["tables"] == [3]
    assert result["rows"][0]["站内路径"] == "/pages/simple/"
    assert result["rows"][2]["站内路径"] is None
    assert len(result["rows"][0]["简介"]) > 160
    assert (
        "简介"
        not in parse(directory.replace("lesson 1", "abc@example.org"), "terms")["rows"][
            0
        ]
    )
    denied("LICENSE_UNVERIFIED", lambda: parse(directory))
    from collector import news_source, merge_news

    feed = b'<ul id="newslist"></ul><script>var jsonpurl="//example.org/page/news_1.jsonp";</script>'
    src = resolve("https://example.org/")
    assert news_source(feed, src)["url"] == "https://example.org/page/news_1.jsonp"
    alt = b'<div class="article-feed" data-feed-url="/posts.json?page=1"></div>'
    assert news_source(alt, src)["url"].endswith("/posts.json?page=1")
    assert not news_source(feed.replace(b"example.org", b"other.example.org"), src)
    from collector import ECONOMY_FEED

    economy = feed.replace(
        b"//example.org/page/news_1.jsonp", ECONOMY_FEED[6:].encode()
    )
    finance = resolve("https://jingji.cctv.com/")
    assert news_source(economy, finance)["url"] == ECONOMY_FEED
    assert not news_source(economy, src)
    assert not news_source(economy.replace(b"zixun", b"other"), finance)
    ad = "https://www.taobao.com/wow/z/tbhome/pcsem/alimama"
    tracking = "?refpid=mm_123456789012&keyword=test&bc_fl_src=foo&channelSrp=bing&msclkid=x&clk1=y&upsId=z"
    assert resolve(ad + tracking)["url"] == ad
    assert resolve(ad + tracking + "&page=2")["url"] == ad + "?page=2"
    assert (
        resolve("https://example.org/?keyword=tea&msclkid=x")["url"]
        == "https://example.org/?keyword=tea"
    )
    denied("URL_UNSAFE", lambda: resolve(ad + tracking + "&api_key=secret"))
    denied("URL_UNSAFE", lambda: resolve(ad + tracking + "&token=secret"))
    column = "https://example.org/china/?spm=C94212.P4YnMod9m2uD.EWZW7h07k3Vs.2"
    assert resolve(column)["url"] == "https://example.org/china/"
    assert resolve(column + "&page=2&utm_source=demo&category=a%2Bb")["url"].endswith(
        "?page=2&category=a%2Bb"
    )
    denied("URL_UNSAFE", lambda: resolve(column + "&token=secret"))
    html = (feed, "text/html", [])
    with patch("collector.fetch", return_value=html) as request_page:
        denied("LICENSE_UNVERIFIED", lambda: collect(column))
        assert request_page.call_count == 1
    with (
        patch(
            "collector.fetch",
            side_effect=[
                html,
                (
                    b'china({"data":{"list":[{"title":"A"},{"title":"B"}]}});',
                    "application/javascript",
                    [],
                ),
            ],
        ),
        patch("collector.time.sleep"),
    ):
        dynamic = collect(column, "terms")
        assert dynamic["meta"]["newsCount"] == 2 and dynamic["rows"][0]["标题"] == "A"

    def batch(*titles):
        return (
            json.dumps({"data": {"list": [{"title": t} for t in titles]}}).encode(),
            "application/json",
            [],
        )

    with (
        patch(
            "collector.fetch",
            side_effect=[html, batch("A", "B"), batch("B", "C"), batch("C", "B")],
        ) as fetch_page,
        patch("collector.time.sleep"),
    ):
        multi = collect(
            column, "terms", pages=5, news="https://example.org/page/news_1.jsonp"
        )
        assert multi["meta"]["newsPages"] == 2 and multi["meta"]["newsDuplicates"] == 1
        assert multi["meta"]["newsNote"] and len(multi["rows"]) == 3
        assert fetch_page.call_args_list[-1].args[0]["url"].endswith("news_3.jsonp")
    result = {"rows": [{"标题": "A", "简介": "intro"}], "meta": {}, "skipped": 0}
    merge_news(
        result,
        b'news({"data":{"list":[{"title":"A"},{"title":"B","brief":"private@example.org"},{"title":"test@example.org"}]}})',
        [],
        "terms",
    )
    assert (
        result["skipped"] == 1
        and len(result["rows"]) == 2
        and result["rows"][1]["简介"] is None
    )
    assert (
        result["meta"]["newsDuplicates"] == 1 and result["rows"][0]["简介"] == "intro"
    )
    statement = "This is a sandbox website used for web scraping."
    cards = "".join(
        f'<div class="product-card"><h4>Game {n}</h4><p class="category"><span>Action</span><span>Fantasy</span></p><div class="rating"></div><div class="price-wrapper css-test">{n},99 €</div></div>'
        for n in (91, 32)
    )
    assert parse(statement + cards)["rows"] == [
        {"标题": "Game " + str(n), "分类": "Action Fantasy", "价格（欧元）": n + 0.99}
        for n in (91, 32)
    ]
    denied("LICENSE_UNVERIFIED", lambda: parse("This is a sandbox website." + cards))
    denied("FORBIDDEN", lambda: parse(statement + " No scraping " + cards))
    items = [
        {
            "@type": "Product",
            "name": "商品" + str(n),
            "offers": {"price": n, "priceCurrency": "CNY"},
            "seller": "private",
        }
        for n in (30, 40)
    ]
    ld = json.dumps({"@type": "ItemList", "itemListElement": items})
    assert parse('<script type="application/ld+json">' + ld + "</script>", "terms")[
        "rows"
    ][0] == {"标题": "商品30", "价格": 30, "币种": "CNY"}
    assert parse(
        '{"data":{"result":{"rows":[{"score":8}]}}}', "terms", "application/json"
    )["rows"] == [{"score": 8}]
    housing = """<ul><li><h3>江南</h3><div class="unit-price">12,000元/㎡</div><span class="area">85㎡</span><span class="phone">13912345678</span></li>
    <li><h3>城北</h3><div class="unit-price">10,000元/㎡</div><span class="area">90㎡</span></li></ul>"""
    assert parse(housing, "terms")["rows"][0] == {
        "标题": "江南",
        "单价（元/平方米）": 12000,
        "面积（平方米）": 85,
    }
    denied("FORBIDDEN", lambda: parse("严禁自动抓取" + housing, "terms"))
    movies = (
        "<ol>"
        + "".join(
            f'<li><span class="title">电影{i}</span><span class="rating_num">{i}.5</span><time datetime="2025-12-12"></time></li>'
            for i in (7, 8)
        )
        + "</ol>"
    )
    assert parse(movies, "owner")["rows"][1] == {
        "标题": "电影8",
        "评分": 8.5,
        "日期": "2025-12-12",
    }
    grouped = '<table><tr><th rowspan="2">城市</th><th colspan="2">房价</th></tr><tr><th>同比</th><th>环比</th></tr><tr><td>苏州</td><td>101</td><td>102</td></tr></table>'
    assert parse(grouped, "terms")["rows"][0] == {
        "城市": "苏州",
        "房价 · 同比": 101,
        "房价 · 环比": 102,
    }
    from collector import path_denied
    from urllib.robotparser import RobotFileParser

    rules = RobotFileParser()
    rules.parse(["User-agent: *", "Disallow: /private/*", "Disallow: /*?key=*$"])
    assert not path_denied(rules, "/prices")
    assert path_denied(rules, "/private/stats") and path_denied(
        rules, "/prices?key=abc"
    )

    def multi(link, more=table.replace("18", "19")):
        with (
            patch(
                "collector.fetch",
                side_effect=[
                    (
                        (table + f'<a rel="next" href="{link}">next</a>').encode(),
                        "text/html",
                        [],
                    ),
                    (more.encode(), "text/html", []),
                ],
            ),
            patch("collector.time.sleep"),
        ):
            return collect("https://example.org/list", proof="terms", pages=3)

    assert [row["温度"] for row in multi("?page=2")["rows"]] == [18, 19]
    assert len(multi("https://other.example.org/list?page=2")["rows"]) == 1
    assert "重复" in multi("?page=2", table)["pagination"]["note"]
    assert "变化" in multi("?page=2", housing)["pagination"]["note"]
    assert (
        "禁止" in multi("?page=2", "禁止抓取" + table)["pagination"]["note"]
        or "限制" in multi("?page=2", "禁止抓取" + table)["pagination"]["note"]
    )
    denied("FORBIDDEN", lambda: parse("No scraping" + table, "owner"))
    denied("AUTH_REQUIRED", lambda: parse("<input type=password>" + table, "owner"))
    denied("STRUCTURE", lambda: parse("<p>No records</p>", "owner"))
    assert parse(table, "https://data.example.org/terms")["rows"][0]["城市"] == "杭州"
    assert (
        parse(
            '<link rel="license" href="https://creativecommons.org/licenses/by/4.0/">'
            + table
        )["meta"]["fmt"]
        == "HTML"
    )
    rows = [dict(city="杭州", temperature=i, note="ok") for i in range(70)]
    rows[-1]["note"] = "private@example.org"
    r = parse(json.dumps({"data": rows}), "owner", "application/json")
    assert (
        len(r["rows"]) == 70
        and r["meta"]["removed"] == 1
        and "note" not in str(r["rows"])
    )
    assert parse(
        "city,score,email\nA,6,a@b.cn\nB,3,b@c.cn",
        "",
        "text/csv",
        ["https://creativecommons.org/publicdomain/zero/1.0/"],
    )["rows"][0] == {"city": "A", "score": 6}
    assert (
        parse("team\twins\nA\t5\nB\t6", "owner", "text/plain")["meta"]["fmt"] == "TSV"
    )
    denied("PRIVACY", lambda: parse("city,patient\nA,unknown", "owner", "text/csv"))
    denied(
        "STRUCTURE", lambda: parse('{"x":[1,2],"y":[1]}', "owner", "application/json")
    )
    print(
        "PASS generic URL, DNS, permissions, multi-table HTML, JSON, CSV, TSV, privacy"
    )


if __name__ == "__main__":
    test()
