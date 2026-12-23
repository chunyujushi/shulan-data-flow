"""Standalone network process. No DB, API credentials or raw response persistence."""

import csv
from html.parser import HTMLParser
import io
import json
import math
import re
import ipaddress
import socket
import ssl
import time
from datetime import datetime, timezone
from http.client import HTTPSConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit, urljoin, unquote, parse_qsl
from fnmatch import fnmatchcase
from html_lists import Lists
from urllib.robotparser import RobotFileParser
from sources import resolve, Denied, INDICATORS
from public_reader import parse_public, screen, structured, license_for, reject, privacy

UA = "DataFlowCourse/1.0"
cooldown = {}


def stop(code, msg, tip="请稍后重试，或使用本地教学样例。", stage="访问规则"):
    raise Denied(code, msg, tip, stage)


def request(host, path, limit, deadline, links=None, locations=None):
    ips = [
        r[4][0]
        for r in socket.getaddrinfo(
            host + ".", 443, family=socket.AF_INET, type=socket.SOCK_STREAM
        )
    ]
    if not ips or any(
        not ipaddress.ip_address(ip).is_global or ipaddress.ip_address(ip).is_multicast
        for ip in ips
    ):
        stop("URL_UNSAFE", "解析地址不符合公网要求。", stage="地址安全")
    # Connect only to the vetted IP, preserving certificate and SNI checks.
    conn = HTTPSConnection(host, timeout=max(0.1, deadline - time.monotonic()))
    try:
        raw = socket.create_connection((ips[0], 443), timeout=conn.timeout)
        conn.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=host)
        transport = conn.sock
        conn.request(
            "GET",
            path,
            headers={"User-Agent": UA, "Accept-Encoding": "identity", "Accept": "*/*"},
        )
        r = conn.getresponse()
        if locations is not None:
            locations.extend(r.headers.get_all("Location", []))
        if links is not None:
            for line in r.headers.get_all("Link", []):
                links.extend(
                    re.findall(
                        r'<([^>]+)>\s*;\s*rel="?license"?(?=[\s,;]|$)', line, re.I
                    )
                )
            if re.search(r"noarchive|nosnippet", r.getheader("X-Robots-Tag", ""), re.I):
                stop("FORBIDDEN", "来源明确限制内容收录。", "请改用官方开放资源。")
        if r.status == 429:
            from email.utils import parsedate_to_datetime

            after = r.getheader("Retry-After", "60")
            try:
                delay = (
                    int(after)
                    if after.isdigit()
                    else parsedate_to_datetime(after).timestamp() - time.time()
                )
            except Exception:
                delay = 120
            cooldown[host] = time.monotonic() + max(60, delay)
            stop("RATE_LIMITED", "来源已限流，请等待冷却。")
        if r.status != 200:
            return r.status, "", b""
        data = bytearray()
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError()
            rawsock = transport if transport.fileno() != -1 else None
            if rawsock:
                rawsock.settimeout(remaining)
            part = r.read1(65536)
            if not part:
                break
            data.extend(part)
            if len(data) > limit:
                stop("LIMIT", "响应体超过安全上限。", "请选择更短的时间范围。")
        return r.status, r.headers.get_content_type(), bytes(data)
    finally:
        conn.close()


def path_denied(rules, target):
    if not rules.can_fetch(UA, target):
        return True
    # Newer Python releases already apply wildcard and longest-match semantics.
    if hasattr(rules, "groups"):
        return False
    entries = [e for e in rules.entries if e.applies_to(UA)]
    if not entries and rules.default_entry:
        entries = [rules.default_entry]
    for entry in entries:
        for rule in entry.rulelines:
            pattern = unquote(rule.path)
            if rule.allowance or ("*" not in pattern and not pattern.endswith("$")):
                continue
            if len(pattern) > 2048:
                return True
            pattern = pattern[:-1] if pattern.endswith("$") else pattern + "*"
            pattern = pattern.replace("[", "[[]").replace("?", "[?]")
            if fnmatchcase(unquote(target), pattern):
                return True
    return False


def robots_response(host, deadline, proof):
    url = f"https://{host}/robots.txt"
    seen = set()
    for _ in range(6):
        if url in seen or time.monotonic() >= deadline:
            break
        seen.add(url)
        p = urlsplit(url)
        locations = []
        code, mime, body = request(
            p.hostname, p.path, 512000, deadline, locations=locations
        )
        if code in (301, 302, 303, 307, 308):
            if len(locations) != 1 or not locations[0]:
                break
            candidate = urljoin(url, locations[0])
            if "?" in candidate or "#" in candidate:
                break
            url = resolve(candidate)["url"]
            if not re.fullmatch(
                r"/(?:[\w-]+/)*(?:robots\.txt|error\.html|404\.html)",
                urlsplit(url).path,
            ):
                break
            continue
        if code in (401, 403):
            stop("ROBOTS_DENIED", "站点限制访问规则文件。", "请使用已授权的文件。")
        if (
            code == 200
            and mime == "text/html"
            and len(seen) > 1
            and p.path.endswith(("/error.html", "/404.html"))
            and not re.search(
                rb"(?im)^\s*(?:user-agent|disallow|crawl-delay)\s*:", body
            )
        ):
            if not proof:
                stop(
                    "ROBOTS_REVIEW",
                    "访问规则跳转到了错误页，暂时无法核实。",
                    "若已确认网站允许本次自动采集、保存和导出，可补充依据后仅检查当前页。教育用途本身不会自动放行。",
                )
            license_for([], "", proof)
            return None
        return code, mime, body
    stop("ROBOTS_UNKNOWN", "访问规则跳转异常，无法安全核实。")


def fetch(src, proof=""):
    p = urlsplit(src["url"])
    host = p.hostname
    if len(cooldown) > 500:
        for h, until in list(cooldown.items()):
            if until <= time.monotonic():
                cooldown.pop(h)
    target = (p.path or "/") + ("?" + p.query if p.query else "")
    deadline = time.monotonic() + 35
    if cooldown.get(host, 0) > time.monotonic():
        stop("RATE_LIMITED", "同一来源请求过于频繁。")
    cooldown[host] = time.monotonic() + 5
    response = robots_response(host, deadline, proof)
    if response is not None and response[0] == 200:
        code, mime, b = response
        if mime != "text/plain":
            stop("ROBOTS_UNKNOWN", "站点规则格式不明确。")
        rules = RobotFileParser()
        txt = b.decode("utf-8-sig")
        rules.parse(txt.splitlines())
        if (
            path_denied(rules, target)
            or rules.crawl_delay(UA)
            or rules.request_rate(UA)
        ):
            stop(
                "ROBOTS_DENIED",
                "站点限制当前路径或另有访问频率要求。",
                "请使用站点允许的公开下载入口或导入已授权的文件。",
            )
    elif response is not None and response[0] not in (404, 410):
        stop("ROBOTS_UNKNOWN", "未能核验站点访问规则。")
    time.sleep(5)
    cooldown[host] = time.monotonic() + 5
    generic = src["id"] == "public"
    links = []
    code, mime, b = request(
        host, target, (2 if generic else 10) * 1024**2, deadline, links
    )
    if code != 200:
        stop(
            "SOURCE_HTTP",
            f"来源返回 HTTP {code}，未跟随跳转或重试。",
            "请使用有效的公开数据链接。",
        )
    if generic:
        if (
            mime
            not in {
                "text/html",
                "text/csv",
                "application/csv",
                "text/tab-separated-values",
                "text/plain",
                "application/json",
                "application/geo+json",
            }
            and not mime.endswith("+json")
            and not (
                src.get("news_feed")
                and mime
                in (
                    "application/javascript",
                    "text/javascript",
                    "application/x-javascript",
                )
            )
        ):
            stop(
                "CONTENT",
                "不支持该内容类型。",
                "请使用公开的 JSON、CSV、TSV 或静态网页。",
                "结构校验",
            )
        return b, mime, links
    if mime not in (
        ("text/html",)
        if src["id"] == "books"
        else ("text/csv", "application/csv")
        if src["fmt"] == "CSV"
        else ("application/json", "application/geo+json", "application/vnd.geo+json")
    ):
        stop(
            "CONTENT",
            "响应类型不符合模板。",
            "请检查链接是否指向数据文件。",
            "结构校验",
        )
    return b


def number(v, low, high):
    if v is None or v == "":
        return None
    if isinstance(v, bool) or not re.fullmatch(
        r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", str(v)
    ):
        raise ValueError()
    x = float(v)
    if not math.isfinite(x) or not low <= x <= high:
        raise ValueError()
    return x if not x.is_integer() else int(x)


class Books(HTMLParser):
    """Parse product cards only. Never follow links or load page assets."""

    stars = ("One", "Two", "Three", "Four", "Five")

    def __init__(self):
        super().__init__()
        self.rows = []
        self.card = None
        self.heading = False
        self.capture = None

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        classes = (attr.get("class") or "").split()
        if tag == "article" and "product_pod" in classes:
            if self.card is not None:
                raise ValueError()
            self.card = {}
        if self.card is None:
            return
        if tag == "h3":
            self.heading = True
        if tag == "a" and self.heading:
            self.card["title"] = " ".join((attr.get("title") or "").split())
        if tag == "p":
            if "star-rating" in classes:
                (rating,) = [i for i, v in enumerate(self.stars, 1) if v in classes]
                self.card["rating"] = rating
            if "price_color" in classes or "availability" in classes:
                self.capture = "price" if "price_color" in classes else "stock"
                self.card[self.capture] = ""

    def handle_data(self, text):
        if self.card is not None and self.capture:
            self.card[self.capture] += text

    def handle_endtag(self, tag):
        if tag == "h3":
            self.heading = False
        if tag == "p":
            self.capture = None
        if tag != "article" or self.card is None:
            return
        a = self.card
        title = a["title"]
        price = a["price"].strip()
        if not 0 < len(title) <= 512 or not re.fullmatch(r"£\d{1,5}\.\d{2}", price):
            raise ValueError()
        if re.search(
            r"[\x00-\x1f]|[\w.+-]+@[\w.-]+\.\w+|(?<!\d)1[3-9]\d{9}(?!\d)", title
        ):
            stop(
                "PRIVACY",
                "图书标题包含疑似敏感内容，已停止。",
                "请更换列表。",
                "字段过滤",
            )
        stock = {"In stock": "有货", "Out of stock": "缺货"}[
            " ".join(a["stock"].split())
        ]
        self.rows.append(
            {
                "书名": title,
                "价格（英镑）": float(price[1:]),
                "星级": a["rating"],
                "库存状态": stock,
            }
        )
        self.card = None


def normalize(src, b):
    rows = []
    skipped = 0

    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError()
        return obj

    try:
        text = b.decode("utf-8-sig")
        if src["id"] == "books":
            parser = Books()
            try:
                parser.feed(text)
                parser.close()
                if parser.card is not None or not 1 <= len(parser.rows) <= 20:
                    raise ValueError()
            except Denied:
                raise
            except Exception:
                stop(
                    "BOOK_STRUCTURE",
                    "未找到完整图书卡片或页面结构已变化。",
                    "请使用 Books to Scrape 的图书列表页。",
                    "结构校验",
                )
            return dict(rows=parser.rows, skipped=0)
        if src["fmt"] != "CSV":
            obj = json.loads(text, object_pairs_hook=unique)
        if src["id"] == "worldbank":
            meta, records = obj
            if str(meta["sourceid"]) != "2":
                raise ValueError()
            for a in records:
                code = a["countryiso3code"]
                if (
                    not re.fullmatch("[A-Z0-9]{3}", code)
                    or not re.fullmatch(r"(19|20)\d\d", a["date"])
                    or a["indicator"]["id"] != src["indicator"]
                ):
                    raise ValueError()
                rows.append(
                    {
                        "经济体代码": code,
                        "年份": a["date"],
                        INDICATORS[src["indicator"]]: number(a["value"], 0, 1e16),
                    }
                )
        else:
            if src["fmt"] == "CSV":
                records = csv.DictReader(io.StringIO(text), strict=True)
                if len(set(records.fieldnames)) != len(records.fieldnames):
                    raise ValueError()
            else:
                records = (
                    a["properties"] | {"depth": a["geometry"]["coordinates"][2]}
                    for a in obj["features"]
                )
            for i, a in enumerate(records):
                if i >= 50000 or None in a:
                    raise ValueError()
                if a["net"] != "us" or a["type"] != "earthquake":
                    skipped += 1
                    continue
                dt = (
                    datetime.fromisoformat(a["time"].replace("Z", "+00:00"))
                    if isinstance(a["time"], str)
                    else datetime.fromtimestamp(a["time"] / 1000, timezone.utc)
                )
                if dt.tzinfo is None:
                    raise ValueError()
                rows.append(
                    {
                        "时间（UTC）": dt.astimezone(timezone.utc).strftime(
                            "%Y-%m-%d %H:%M:%S"
                        ),
                        "震级": number(a["mag"], -10, 12),
                        "深度（km）": number(a["depth"], -100, 1000),
                    }
                )
        if len(rows) > 50000:
            raise ValueError()
    except Denied:
        raise
    except Exception:
        stop(
            "STRUCTURE",
            "响应结构或字段值不符合审核模板。",
            "请更换有效指标、国家代码或时间范围，检查提供方是否更改结构。",
            "结构校验",
        )
    if not rows:
        stop(
            "NO_ROWS", "该范围没有符合条件的记录。", "请选择更长时间范围。", "结构校验"
        )
    return dict(rows=rows, skipped=skipped)


ECONOMY_FEED = (
    "https://news.cctv.com/2019/07/gaiban/cmsdatainterface/page/economy_zixun_1.jsonp"
)


def news_source(body, src):
    """Read one literal list URL only. Never evaluate page code."""
    text = body.decode("utf-8", "ignore")
    if not re.search(
        r"""(?:id|class)\s*=\s*['"][^'"]*\b(?:news|article|post|story)[-_]?(?:list|feed)\b""",
        text,
        re.I,
    ):
        return None
    for match in re.finditer(
        r"""\b(?:jsonpurl|newsurl|listurl|feedurl|data-(?:news|list|feed)-url)['"]?\s*[:=]\s*['"]((?:(?:https://|//|/)[a-zA-Z0-9_./-]{1,350}|[a-zA-Z0-9_-]{1,80})\.jsonp?(?:\?(?:page|p|pageNum|pageNo)=1)?)['"]""",
        text,
        re.I,
    ):
        try:
            feed = resolve(urljoin(src["url"], match[1]))
        except Denied:
            continue
        if feed["id"] == "public" and (
            urlsplit(feed["url"]).netloc == urlsplit(src["url"]).netloc
            or (
                urlsplit(src["url"]).hostname == "jingji.cctv.com"
                and feed["url"] == ECONOMY_FEED
            )
        ):
            return feed


def read_batch(body, links, proof):
    text = body.decode("utf-8-sig").strip()
    wrapper = re.fullmatch(r"[a-zA-Z_$][\w$]{0,64}\s*\((.*)\)\s*;?", text, re.S)
    obj = json.loads(wrapper[1] if wrapper else text)
    license_for(links, "", proof)
    items = structured(obj)
    container = obj.get("data", obj) if isinstance(obj, dict) else {}
    total = container.get("total") if isinstance(container, dict) else None
    return items, int(total) if str(total).isdigit() else None


def merge_news(data, body, links, proof, pages=1):
    items, total = read_batch(body, links, proof)
    count = 1
    note = ""
    first = data["meta"].get("newsUrl", "")
    pattern = re.fullmatch(
        r"(.+(?:[/_-]|[?](?:page|p|pageNum|pageNo)=))1(\.jsonp?|)", first
    )
    seen = {"".join(str(row.get("title", "")).split()) for row in items}
    for number in range(2, pages + 1):
        if total is not None and len(seen) >= total:
            note = "已达到来源声明的总条数"
            break
        if not pattern:
            note = "未识别连续页码，仅保留首批"
            break
        candidate = resolve(f"{pattern[1]}{number}{pattern[2]}")
        if (
            candidate["id"] != "public"
            or urlsplit(candidate["url"]).netloc != urlsplit(first).netloc
        ):
            note = "列表来源发生变化"
            break
        try:
            time.sleep(5)
            raw, _, refs = fetch(dict(candidate, news_feed=True))
            batch, _ = read_batch(raw, refs, proof)
            titles = {"".join(row["title"].split()) for row in batch}
            if not titles - seen or "" in titles:
                note = "后续页面没有新增有效标题"
                break
            if len(items) + len(batch) + len(data["rows"]) > 10000:
                note = "达到采集条数上限"
                break
        except Denied as exc:
            note = f"第{number}页停止：" + exc.body["detail"]
            break
        except (ValueError, TypeError, AttributeError, KeyError, OSError):
            note = f"第{number}页不可用或结构变化"
            break
        items.extend(batch)
        seen.update(titles)
        count += 1
    data["meta"].update(newsPages=count, newsRequested=pages, newsNote=note)
    if not items or len(items) + len(data["rows"]) > 10000:
        reject("新闻列表为空或合并后超过一万条。")
    rows = {}
    for item in items:
        title = item.get("title")
        if not isinstance(title, str) or not title.strip():
            reject("新闻列表缺少有效标题。")
        key = "".join(title.split())
        rows.setdefault(
            key,
            {
                "标题": title.strip(),
                "简介": item.get("brief") or item.get("summary"),
                "发布时间": item.get("focus_date") or item.get("publishedAt"),
                "点击量": next(
                    (
                        item[k]
                        for k in ("clicks", "clickCount", "click_count", "hits")
                        if item.get(k) is not None
                    ),
                    None,
                ),
                "阅读量": next(
                    (
                        item[k]
                        for k in ("views", "viewCount", "readCount", "view_count")
                        if item.get(k) is not None
                    ),
                    None,
                ),
                "所在区域": "新闻列表",
            },
        )
    for row in data["rows"]:
        key = "".join(str(row["标题"]).split())
        if key in rows:
            rows[key]["所在区域"] = "页面及列表"
            rows[key]["简介"] = rows[key]["简介"] or row.get("简介")
        else:
            rows[key] = {
                "标题": row["标题"],
                "简介": row.get("简介"),
                "发布时间": row.get("日期"),
                "所在区域": "页面",
            }
    merged = []
    hidden = 0
    for record in rows.values():
        safe, removed = screen([record], directory=True)
        if "标题" not in safe[0]:
            continue
        hidden += removed
        merged.append({key: safe[0].get(key) for key in record})
    if not merged:
        privacy()
    for key in ("点击量", "阅读量"):
        if not any(r.get(key) is not None for r in merged):
            for record in merged:
                record.pop(key, None)
    data["skipped"] += len(rows) - len(merged)
    data["meta"].update(
        newsCount=len(items),
        newsDuplicates=len(data["rows"]) + len(items) - len(rows),
        newsHidden=hidden,
        fmt="HTML + 新闻列表",
    )
    data["rows"] = merged


def one_page(src, proof, table, paging, news="", batches=1):
    if src["id"] == "public":
        if news:
            time.sleep(
                max(
                    0, cooldown.get(urlsplit(src["url"]).hostname, 0) - time.monotonic()
                )
            )
        body, mime, links = fetch(src, proof) if paging is None else fetch(src)
        try:
            feed = news_source(body, src) if mime == "text/html" else None
            data = parse_public(
                body,
                mime,
                links,
                proof,
                table,
                url=src["url"],
                paging=paging,
                news_feed=feed["url"] if feed else None,
            )
            if data["rows"] and "标题" not in data["rows"][0]:
                feed = None
            if not data["rows"] and feed and not news:
                news = feed["url"]
            if feed:
                data["meta"]["newsUrl"] = feed["url"]
            if news:
                if not feed or news != feed["url"] or not proof:
                    reject(
                        "新闻来源已变化或缺少使用依据。",
                        "请重新核对网页与列表的使用范围。",
                    )
                time.sleep(5)
                raw, _, refs = fetch(dict(feed, news_feed=True))
                merge_news(data, raw, refs, proof, batches)
            return data
        except Denied:
            raise
        except Exception:
            stop(
                "STRUCTURE",
                "无法可靠解析该资源。",
                "请检查编码、表头与记录结构。",
                "结构校验",
            )
    if src["id"] == "demo":
        return dict(
            rows=[
                {
                    "时间（UTC）": f"2026-01-{i // 24 + 1:02d} {i % 24:02d}:00:00",
                    "气温（℃）": round(12 + 6 * math.sin(i * 0.26), 1),
                    "湿度（%）": None if i == 9 else 50 + i % 26,
                }
                for i in range(168)
            ],
            skipped=0,
        )
    body = fetch(src)
    data = normalize(src, body)
    if src["id"] == "books" and paging is not None:
        parser = Links()
        parser.feed(body.decode("utf-8"))
        paging["next"] = parser.links.next
    return data


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = Lists()

    def handle_starttag(self, tag, attrs):
        self.links.start(tag, dict(attrs))

    def handle_endtag(self, tag):
        self.links.end(tag)


def next_source(src, href):
    current = urlsplit(src["url"])
    candidate = resolve(urljoin(src["url"], href))
    nxt = urlsplit(candidate["url"])
    if current.netloc != nxt.netloc or candidate["id"] != src["id"]:
        return None
    if src["id"] == "books":
        return candidate
    if current.path == nxt.path:
        before, after = (
            dict(parse_qsl(current.query, keep_blank_values=True)),
            dict(parse_qsl(nxt.query, keep_blank_values=True)),
        )
        for key in ("page", "p", "pageNo", "pageNum", "pageNumber"):
            if key not in after:
                continue
            a = before.pop(key, "1")
            b = after.pop(key)
            if before == after and re.fullmatch(r"\d{1,6}", a) and b == str(int(a) + 1):
                return candidate
    elif current.query == nxt.query:
        m = re.fullmatch(r"(.*?/)(?:page/|page-)(\d{1,6})(/|\.html)?", nxt.path)
        if m and int(m[2]) >= 2:
            prev = nxt.path[: m.start(2)] + str(int(m[2]) - 1) + nxt.path[m.end(2) :]
            if current.path == prev or (m[2] == "2" and current.path == m[1]):
                return candidate
    return None


def collect(url, proof="", table=0, pages=1, news=""):
    if type(pages) is not int or not 1 <= pages <= (5 if news else 3):
        stop("PARAMETERS", "网页最多 3 页，新闻列表最多 5 页。")
    src = resolve(url)
    if news:
        return one_page(src, proof, table, None, news, pages)
    paging = {} if pages > 1 else None
    data = one_page(src, proof, table, paging, news)
    if pages == 1:
        return data
    urls = [src["url"]]
    note = ""
    previous = data["rows"]
    for _ in range(1, pages):
        href = paging.pop("next", "")
        if not href:
            note = "没有下一页链接或当前资源不支持分页。"
            break
        try:
            candidate = next_source(src, href)
            if not candidate or candidate["url"] in urls:
                note = "下一页不属于同站连续分页，已停止。"
                break
            time.sleep(5)
            more = one_page(candidate, proof, table, paging)
        except Denied as exc:
            note = "下一页未通过检查：" + exc.body["detail"]
            break
        except Exception:
            note = "下一页读取失败，已停止。"
            break
        rows = more["rows"]
        count = len(data["rows"]) + len(rows)
        if (
            not rows
            or not previous
            or set(rows[0]) != set(previous[0])
            or more.get("meta", {}).get("license")
            != data.get("meta", {}).get("license")
        ):
            note = "下一页的字段或使用依据已变化，未合并。"
            break
        if count > 10000 or count * len(rows[0]) > 200000:
            note = "继续合并将超过记录上限。"
            break
        if rows == previous:
            note = "下一页内容重复，未合并。"
            break
        data["rows"] = data["rows"] + rows
        data["skipped"] += more["skipped"]
        previous = rows
        src = candidate
        urls.append(src["url"])
    data["pagination"] = dict(urls=urls, requested=pages, note=note)
    return data


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        try:
            n = int(self.headers["Content-Length"])
            if self.path != "/collect" or not 0 < n < 4096:
                raise ValueError()
            payload = self.rfile.read(n).decode()
            data = (
                collect(**json.loads(payload))
                if payload.startswith("{")
                else collect(payload)
            )
        except Denied as e:
            data = {"error": e.body}
        except TimeoutError:
            data = {
                "error": dict(
                    code="TIMEOUT",
                    detail="读取来源超时。",
                    suggestion="请稍后重试，或选择更小的单页数据。",
                    stage="来源连接",
                )
            }
        except Exception:
            data = {
                "error": dict(
                    code="UNAVAILABLE",
                    detail="数据源暂不可用。",
                    suggestion="请稍后重试。",
                    stage="来源连接",
                )
            }
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8099), Handler).serve_forever()
