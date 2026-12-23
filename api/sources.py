"""Specialized templates and public HTTPS resources share URL checks."""

import os
import re
from datetime import date
from urllib.parse import urlsplit, parse_qsl, urlencode, unquote, quote

WB = "api.worldbank.org"
US = "earthquake.usgs.gov"
BOOKS = "books.toscrape.com"
DEMO = "demo://dataflow/weather"
BASE = "https://api.worldbank.org/v2/country/"
FEED = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/"
INDICATORS = {"SP.POP.TOTL": "总人口（人）", "NY.GDP.MKTP.CD": "GDP（现价美元）"}
VERSION = "2026-12-15.1"
REVIEW = "2027-03-15"


class Denied(ValueError):
    def __init__(self, code, detail, suggestion, stage="来源授权"):
        self.body = dict(code=code, detail=detail, suggestion=suggestion, stage=stage)
        super().__init__(detail)


def invalid():
    raise Denied(
        "PARAMETERS",
        "该路径或参数不在已审核范围内。",
        "请使用下方模板，保留原接口路径和受支持的参数。",
    )


TRACKING = {
    "spm",
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "utm_id",
    "gclid",
    "fbclid",
    "msclkid",
}


def tracking_names(parts):
    if (
        parts.hostname == "www.taobao.com"
        and parts.path.rstrip("/") == "/wow/z/tbhome/pcsem/alimama"
    ):
        return TRACKING | {
            "refpid",
            "keyword",
            "bc_fl_src",
            "channelsrp",
            "clk1",
            "upsid",
        }
    return TRACKING


def resolve(url):
    if url == DEMO:
        return dict(
            id="demo",
            url=url,
            name="教学样例",
            title="模拟气象观测",
            fmt="JSON",
            license="本地生成 · 仅演示",
            link="",
            version=VERSION,
            export=True,
        )
    try:
        if len(url) > 1500 or re.search(r"[\s\\@]", url):
            raise ValueError()
        p = urlsplit(url)
        if (
            p.scheme != "https"
            or not p.hostname
            or p.netloc.lower() != p.hostname
            or not re.fullmatch(
                r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", p.hostname
            )
            or p.hostname.endswith(
                (
                    ".local",
                    ".localhost",
                    ".internal",
                    ".lan",
                    ".home",
                    ".arpa",
                    ".onion",
                )
            )
            or any(p.hostname.startswith(h + ".") for h in [WB, US, BOOKS])
        ):
            raise ValueError()
        # Keep the original encoding and order of functional parameters.
        raw = p.query.split("&") if p.query else []
        parsed = parse_qsl(
            p.query, strict_parsing=True, keep_blank_values=True, max_num_fields=32
        )
        tracking = tracking_names(p)
        kept = [
            (part, pair)
            for part, pair in zip(raw, parsed, strict=True)
            if pair[0].lower() not in tracking
        ]
        if len(kept) > 6:
            raise ValueError()
        if len(kept) != len(raw):
            p = p._replace(query="&".join(part for part, _ in kept))
            url = p.geturl()
        params = [pair for _, pair in kept]
        q = dict(params)
        if len(q) != len(params) or any(
            re.search(
                "key|token|auth|password|sign|secret|cookie|session|credential|email|phone|redirect|callback|url|^ip$",
                k,
                re.I,
            )
            for k in q
            if k.lower() not in ("keyword", "keywords")
        ):
            raise ValueError()
    except ValueError:
        raise Denied(
            "URL_UNSAFE",
            "请输入不带凭据、端口或片段的公开 HTTPS 地址。",
            "请移除密钥和签名，或选择已审核的模板。",
            "地址安全",
        )
    if p.hostname in ("api.open-meteo.com", "api.weather.gov"):
        raise Denied(
            "ROBOTS_DENIED",
            "该来源目前的站点访问规则不允许采集。",
            "请改用已审核的开放数据源。",
            "访问规则",
        )
    if p.hostname == BOOKS:
        path = p.path or "/"
        if q or not re.fullmatch(
            r"/(?:index\.html|catalogue/(?:category/books/(?:[a-z0-9-]+_\d{1,3}/)?|category/books_1/)?(?:index|page-(?:[1-9]|[1-4]\d|50))\.html)?",
            path,
        ):
            raise Denied(
                "BOOK_LIST",
                "仅支持图书列表页。",
                "请粘贴首页、分类列表或分页地址，不要使用图书详情或附带查询参数的链接。",
                "结构校验",
            )
        url = "https://" + BOOKS + path
        src = dict(
            id="books",
            name="Books to Scrape",
            title="图书目录 · 练习数据",
            fmt="HTML",
            license="Books to Scrape · 仅用于采集练习，价格和星级为模拟数据，不代表真实市场。",
            link="https://books.toscrape.com/",
        )
    elif p.hostname == WB:
        m = re.fullmatch(r"/v2/country/([A-Za-z]{2,3})/indicator/([A-Za-z.]+)", p.path)
        if (
            not m
            or m[2].upper() not in INDICATORS
            or set(q) - {"date", "format", "per_page", "page"}
            or q.get("format", "json") != "json"
        ):
            invalid()
        country, indicator = m[1].upper(), m[2].upper()
        if "date" in q and not re.fullmatch(
            r"(?:19|20)\d\d(?::(?:19|20)\d\d)?", q["date"]
        ):
            invalid()
        if any(
            not re.fullmatch(r"[1-9]\d{0,2}", q[k])
            for k in ("per_page", "page")
            if k in q
        ):
            invalid()
        args = {"format": "json", "per_page": q.get("per_page", "100")}
        for k in ("date", "page"):
            if k in q:
                args[k] = q[k]
        url = (
            BASE + country + "/indicator/" + indicator + "?" + urlencode(args, safe=":")
        )
        src = dict(
            id="worldbank",
            name="世界银行 · WDI",
            title=country + " · " + INDICATORS[indicator],
            fmt="JSON",
            license="World Bank · World Development Indicators · "
            + indicator
            + " · CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ · 已筛选整理",
            link="https://data.worldbank.org/indicator/" + indicator,
            indicator=indicator,
        )
    elif p.hostname == US:
        if q or not re.fullmatch(
            r"/earthquakes/feed/v1\.0/summary/(?:all|significant|[124]\.5)_(?:hour|day|week)\.(csv|geojson)",
            p.path,
        ):
            invalid()
        url = FEED + p.path.split("/")[-1]
        src = dict(
            id="usgs",
            name="USGS",
            title="地震观测 · "
            + {"hour": "近一小时", "day": "近一天", "week": "近一周"}[
                p.path.split("_")[-1].split(".")[0]
            ],
            fmt="CSV" if url.endswith(".csv") else "GeoJSON",
            license="USGS Earthquake Hazards Program · 仅选取 USGS（us）地震事件 · 已筛选整理",
            link="https://earthquake.usgs.gov/earthquakes/feed/",
        )
    else:
        decoded = unquote(p.path + "?" + p.query)
        if (
            re.search(
                r"[\x00-\x1f\\@]|://|(?:^|[/=?&])(?:admin|login|logout|signin|account|profile|users?|members?|contacts?|patient|medical|password|private|payment|delete|remove|unsubscribe|checkout|wp-admin|\.git|\.env)(?:[/=?&.]|$)|\d{11,}|[a-z0-9_-]{48,}|%[a-f0-9]{2}",
                decoded,
                re.I,
            )
            or p.path.startswith("//")
            or ".." in unquote(p.path).split("/")
        ):
            raise Denied(
                "URL_UNSAFE",
                "地址可能含有凭据、个人信息或受限操作。",
                "请使用不含个人信息的公开数据地址。",
                "地址安全",
            )
        url = (
            "https://"
            + p.hostname
            + quote(p.path or "/", safe="/%:;,-._~!$&'()*+=")
            + ("?" + quote(p.query, safe="%&=+,:;/-._~") if p.query else "")
        )
        if len(url) > 1500:
            invalid()
        src = dict(
            id="public",
            url=url,
            name=p.hostname,
            title=p.hostname + " · 公开数据",
            fmt="自动识别",
            license="正在检查使用依据",
            link=url,
        )
    if date.today().isoformat() > REVIEW or src["id"] in os.getenv(
        "DISABLED_SOURCES", ""
    ).split(","):
        raise Denied(
            "REVIEW_REQUIRED", "该来源已暂停或到期。", "请维护者复核条款和数据结构。"
        )
    return dict(src, url=url, version=VERSION, review=REVIEW, export=True)


def catalog():
    result = []
    for url in [
        "https://books.toscrape.com/",
        BASE + "CHN/indicator/SP.POP.TOTL?format=json&per_page=100",
        BASE + "CHN/indicator/NY.GDP.MKTP.CD?format=json&per_page=100",
        FEED + "all_day.csv",
        FEED + "all_week.geojson",
        DEMO,
    ]:
        try:
            result.append(resolve(url))
        except Denied:
            pass
    return result
