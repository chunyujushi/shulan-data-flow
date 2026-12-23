"""Single-page public data extraction. No scripting, subrequests or raw-page storage."""

import csv
import io
import json
import re
import math
from html.parser import HTMLParser

from sources import Denied
from html_lists import Lists, records as table_records, structured_lists


def reject(msg, tip="请尝试公开 CSV、JSON 或带表头的静态网页表格。"):
    raise Denied("STRUCTURE", msg, tip, "结构校验")


def privacy():
    raise Denied(
        "PRIVACY",
        "疑似个人明细、敏感数据或过滤后无可用字段。",
        "请使用不包含个人记录的汇总数据。",
        "字段过滤",
    )


def compact(x):
    return " ".join(x.split())


def to_records(rows):
    if len(rows) < 2 or len(rows[0]) < 2 or len(rows[0]) > 100:
        return []
    header = [compact(k).lstrip("\ufeff") for k in rows[0]]
    header = ["正负差" if re.sub(r"\s", "", k) == "+/-" else k for k in header]
    if not all(header) or len({k.casefold() for k in header}) != len(header):
        return []
    if any(len(row) != len(header) for row in rows[1:]):
        return []
    return [dict(zip(header, row)) for row in rows[1:]]


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self.lists = Lists()
        self.ld = None
        self.embedded = []
        self.quotes = []
        self.quote = None
        self.capture = None
        self.depth = 0
        self.skip = None
        self.licenses = []
        self.password = False
        self.text = []
        self.card = None
        self.cards = []
        self.heading = False
        self.anchor = None
        self.headlines = {}
        self.summaries = {}
        self.field = None
        self.cell = None
        self.row = None

    def handle_starttag(self, tag, attrs):
        if self.skip:
            return
        a = dict(attrs)
        if tag in ("script", "style", "noscript", "template", "svg", "iframe"):
            if (
                tag == "script"
                and (a.get("type") or "").lower() == "application/ld+json"
            ):
                self.ld = []
            self.skip = tag
            return
        if (
            tag == "meta"
            and (a.get("name") or "").lower() == "robots"
            and re.search(r"noarchive|nosnippet", (a.get("content") or ""), re.I)
        ):
            raise Denied(
                "FORBIDDEN",
                "页面限制内容收录。",
                "请使用官方开放数据入口。",
                "访问规则",
            )
        if tag == "input" and (a.get("type") or "").lower() == "password":
            self.password = True
        self.lists.start(tag, a)
        if tag in ("h1", "h2", "h3", "h4"):
            self.heading = True
        if tag == "a":
            href = a.get("href") or ""
            self.anchor = (
                (href, self.heading, [])
                if re.fullmatch(
                    r"(?:https?://|//|/)[^?#\s]{1,500}\.s?html?", href, re.I
                )
                else None
            )
        if tag in ("link", "a") and "license" in (a.get("rel") or "").lower().split():
            self.licenses.append(a.get("href") or "")
        if (
            self.quote is None
            and tag in ("div", "article", "blockquote")
            and (
                "quote" in (a.get("class") or "").split()
                or (a.get("itemtype") or "").endswith("/Quotation")
            )
        ):
            self.quote = {"text": [], "author": [], "keywords": []}
            self.container = tag
            self.level = 1
        elif self.quote is not None:
            if tag == self.container:
                self.level += 1
            prop = a.get("itemprop")
            if prop in ("text", "author"):
                self.capture = (tag, prop)
            elif tag == "meta" and prop == "keywords":
                self.quote["keywords"].extend((a.get("content") or "").split(","))
        if tag == "table":
            self.depth += 1
            if self.depth == 1:
                self.rows = []
                self.invalid = False
            else:
                self.invalid = True
        elif self.depth == 1:
            if tag == "tr":
                self.row = []
            if tag in ("td", "th") and self.row is not None:
                try:
                    self.span = (
                        int(a.get("rowspan", "1")),
                        int(a.get("colspan", "1")),
                        tag == "th",
                    )
                except (TypeError, ValueError):
                    self.invalid = True
                    self.span = (1, 1, False)
                self.cell = []
        elif tag == "article":
            self.card = {}
        elif self.card is not None and tag in ("h1", "h2", "h3", "h4", "time", "data"):
            self.field = {"time": "时间", "data": "数值"}.get(tag, "标题")
            self.card.setdefault(self.field, [])

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip:
                if self.ld is not None:
                    try:
                        doc = json.loads("".join(self.ld))
                        for rows in structured_lists(doc):
                            if len(self.embedded) >= 20:
                                break
                            self.embedded.append(rows)
                    except (ValueError, RecursionError):
                        pass
                    self.ld = None
                self.skip = None
            return
        self.lists.end(tag)
        if tag in ("h1", "h2", "h3", "h4"):
            self.heading = False
        if tag == "a" and self.anchor:
            href, heading, parts = self.anchor
            self.anchor = None
            label = compact("".join(parts))
            if heading and 6 <= len(label) <= 150:
                self.headlines[href] = label
            elif not heading and 18 <= len(label) <= 500:
                self.summaries[href] = label
        if self.quote is not None:
            if self.capture and tag == self.capture[0]:
                self.capture = None
            if tag == self.container:
                self.level -= 1
                if not self.level:
                    q = self.quote
                    body = compact(" ".join(q["text"]))
                    tags = list(
                        dict.fromkeys(t.strip() for t in q["keywords"] if t.strip())
                    )
                    if body:
                        self.quotes.append(
                            {
                                "名言": body,
                                "作者": compact(" ".join(q["author"])),
                                "标签": ", ".join(tags),
                                "标签数": len(tags),
                                "字符数": len(body),
                            }
                        )
                    self.quote = self.capture = None
        if tag == "table" and self.depth:
            self.depth -= 1
            if not self.depth and not self.invalid:
                records = table_records(self.rows, to_records)
                if records:
                    self.tables.append(records)
        elif self.depth == 1:
            if tag in ("td", "th") and self.cell is not None and self.row is not None:
                self.row.append((compact(" ".join(self.cell)), *self.span))
                self.cell = None
            if tag == "tr":
                if self.row:
                    self.rows.append(self.row)
                self.row = None
        elif tag == "article" and self.card is not None:
            row = {k: compact(" ".join(v)) for k, v in self.card.items()}
            if row.get("标题") and len(row) > 1:
                self.cards.append(row)
            self.card = None
            self.field = None
        elif tag in ("h1", "h2", "h3", "h4", "time", "data"):
            self.field = None

    def handle_data(self, text):
        if self.skip:
            if self.ld is not None:
                self.ld.append(text)
            return
        self.lists.data(text)
        if self.anchor:
            self.anchor[2].append(text)
        if self.capture:
            self.quote[self.capture[1]].append(text)
        self.text.append(text)
        if self.depth == 1 and self.cell is not None:
            self.cell.append(text)
        if self.card is not None and self.field:
            self.card[self.field].append(text)


def license_for(links, text, proof, sandbox=False):
    if re.search(
        r"(?:scraping|crawling|automated access)\s+(?:(?:is|are)\s+)?(?:prohibited|forbidden|not allowed)|(?:禁止|不得|严禁|不允许).{0,18}(?:爬取|爬虫|抓取|自动访问|自动采集)|no scraping|do not (?:scrape|crawl)",
        text,
        re.I,
    ):
        raise Denied(
            "FORBIDDEN",
            "页面声明限制自动获取。",
            "请使用官方允许的下载方式。",
            "访问规则",
        )
    if sandbox:
        return "ToScrape 官方练习站 · 仅限本地教学 · https://toscrape.com/"
    for link in links:
        if re.fullmatch(
            r"https?://creativecommons\.org/(?:publicdomain/zero/1\.0|licenses/by/(?:3\.0|4\.0))/?",
            link,
            re.I,
        ):
            return "资源声明开放许可 · " + link + " · 数据已筛选整理"
    if re.search(
        r"\bthis is (?:a |an )?(?:sandbox|practice|demo|test) (?:website|site|page|playground) (?:used|designed|built|created|intended) for (?:web |data )?scraping\b"
        r"|(?:sandbox|site|website|page|playground).{0,65}(?:practi[cs]e|learn(?:ing)?|train|test).{0,25}(?:scraping|scrapers)|practice building a (?:web )?scraper|(?:practice|test) (?:your )?web scraping (?:skills|here)|we love being scraped|专供爬虫练习",
        text,
        re.I,
    ):
        return "页面标注为采集练习用途 · 仅限本地教学"
    if proof == "terms":
        return "用户已确认来源条款允许采集、保存及导出 · 仅限本地教学 · 未独立核验"
    if proof == "owner":
        return "用户声明为自有数据并有权采集、保存及导出 · 未独立核验"
    if isinstance(proof, str) and re.fullmatch(
        r"https://[A-Za-z0-9.-]+\.[A-Za-z]{2,}/[A-Za-z0-9_./-]{1,220}", proof
    ):
        return "用户提供许可依据（未独立核验） · " + proof
    raise Denied(
        "LICENSE_UNVERIFIED",
        "网页没有可自动核验的使用依据。",
        "请查看网站条款。若明确允许本次使用，可选「已核对条款」继续，无需填写链接。也可提供单独授权或使用自有数据。",
    )


SENSITIVE = re.compile(
    r"姓名|联系人|手机|电话|邮箱|住址|地址|个人|用户|身份证|证件|账号|密码|密钥|经度|纬度|坐标|生日|车牌|学号|性别|年龄|作者|头像|person|first.?name|last.?name|full.?name|user|author|phone|mobile|mail|contact|address|street|password|secret|token|cookie|passport|(?:^|[_. -])(?:ip|lat|lng|lon|dob|ssn|id|name|zip|gender|age)(?:$|[_. -])|latitude|longitude|avatar|profile|credit.?card|birth|url|link|comment|description|评论|详情",
    re.I,
)
HIGH = re.compile(
    r"medical|patient|diagnos|biometric|bank.?account|病历|医疗|诊断|指纹|银行卡|未成年|身份证|行踪",
    re.I,
)
PRIVATE = re.compile(
    r"@|(?:\d[ -]?){11,}|(?:\d{1,3}\.){3}\d{1,3}|https?://|[<>]|[\x00-\x08\x0b-\x1f]|(?:\+?\d{1,3}[-. ])?\(?\d{3}\)?[-. ]\d{3}[-. ]\d{4}|[A-Za-z0-9_-]{45,}"
)


def screen(rows, quotes=False, directory=False):
    if not rows or len(rows) > 10000:
        reject("有效记录数须介于 1 和 10,000 之间。")
    fields = {}
    for row in rows:
        if not isinstance(row, dict):
            reject("每条记录需要是一个对象。")
        fields.update(dict.fromkeys(row))
        if len(fields) > 100:
            reject("字段超过 100 列。")
    if len({k.strip().casefold() for k in fields}) != len(fields):
        reject("存在重名字段，请检查原始数据。")
    if len(rows) * len(fields) > 200000:
        reject("数据表过大，请缩小查询范围。")
    if any(HIGH.search(k) for k in fields):
        privacy()
    result = [{} for _ in rows]
    removed = 0
    for k in fields:
        if (
            not k.strip()
            or k in ("__proto__", "constructor", "prototype")
            or len(k) > 48
            or (
                SENSITIVE.search(k)
                and not re.fullmatch(
                    r"(team|country|city|product|book|company|region|item)[_ ]name",
                    k,
                    re.I,
                )
            )
            or PRIVATE.search(k)
            or not re.fullmatch(r"[\w（）%℃ /().·-]+", k)
            or k.startswith("-")
        ):
            removed += 1
            continue
        values = [r.get(k) for r in rows]
        if any(
            isinstance(v, (dict, list))
            or len(str(v))
            > (
                2000
                if quotes and k == "名言"
                else 600
                if directory and k == "简介"
                else 160
            )
            or PRIVATE.search(str(v))
            or HIGH.search(str(v))
            or (isinstance(v, float) and not math.isfinite(v))
            for v in values
        ):
            removed += 1
            continue
        numeric = all(
            v is None
            or v == ""
            or re.fullmatch(r"-?(?:0|[1-9]\d{0,9})(?:\.\d+)?", str(v))
            for v in values
        )
        for r, v in zip(result, values):
            if v == "":
                v = None
            if numeric and isinstance(v, str):
                v = float(v) if "." in v else int(v)
            r[k] = v
    if not result[0] or not any(any(v is not None for v in r.values()) for r in result):
        privacy()
    return result, removed


def structured(obj):
    for _ in range(4):
        if not isinstance(obj, dict):
            break
        wrappers = [
            obj[k]
            for k in ("data", "result", "response", "payload")
            if isinstance(obj.get(k), dict)
        ]
        if len(wrappers) != 1 or any(
            isinstance(obj.get(k), list)
            for k in ("items", "list", "rows", "records", "results")
        ):
            break
        obj = wrappers[0]
    if isinstance(obj, dict):
        for name in (
            "data",
            "results",
            "items",
            "records",
            "rows",
            "products",
            "entries",
            "list",
        ):
            if isinstance(obj.get(name), list):
                obj = obj[name]
                break
        else:
            if obj and all(isinstance(v, list) for v in obj.values()):
                if len({len(v) for v in obj.values()}) != 1:
                    reject("列式数组长度不同，未进行截断。")
                obj = [dict(zip(obj, values)) for values in zip(*obj.values())]
            else:
                obj = [obj]
    if not isinstance(obj, list) or not all(isinstance(x, dict) for x in obj):
        reject("没有找到 JSON 记录数组。")
    return obj


def parse_public(
    body, mime, links, proof, table=0, *, url="", paging=None, news_feed=None
):
    quotes = False
    directories = set()
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = body.decode("gb18030")
    if "\0" in text:
        reject("不支持二进制内容。")
    choices = []
    if mime == "text/html":
        page = Page()
        page.feed(text)
        page.close()
        visible = compact(" ".join(page.text))
        if page.password or re.search(
            r"verify you are human|captcha|安全验证|请登录后", visible, re.I
        ):
            raise Denied(
                "AUTH_REQUIRED",
                "检测到登录或验证码。",
                "请使用免登录的公开资源。",
                "访问规则",
            )
        sandbox = bool(
            re.fullmatch(
                r"https://quotes\.toscrape\.com(?:/(?:tag/[\w-]+/)?(?:page/[1-9]\d*/)?|)",
                url,
            )
        )
        try:
            license = license_for(links + page.licenses, visible, proof, sandbox)
        except Denied as exc:
            if news_feed and exc.body["code"] == "LICENSE_UNVERIFIED":
                exc.body["suggestion"] = (
                    "已识别同站新闻列表 "
                    + news_feed
                    + " 。请核对栏目及列表的使用范围，确认允许本地教学采集、保存与导出后再补充依据。"
                )
            raise
        if paging is not None:
            paging["next"] = page.lists.next
        tables = page.tables
        if page.quotes:
            tables.append(page.quotes)
        for group in page.lists.tables():
            if len(tables) >= 20:
                break
            if "简介" in group[0]:
                directories.add(len(tables))
            tables.append(group)
        if not tables and len(page.cards) > 1:
            tables.append(page.cards)
        tables.extend(page.embedded[: max(0, 20 - len(tables))])
        # A single lead story can have separate heading and summary anchors.
        if not tables:
            stories = [
                {"标题": title, "简介": page.summaries[href]}
                for href, title in page.headlines.items()
                if href in page.summaries and page.summaries[href] != title
            ]
            if stories:
                directories.add(0)
                tables.append(stories)
        if not tables and news_feed and proof and table == 0 and paging is None:
            return dict(
                rows=[],
                skipped=0,
                meta=dict(fmt="HTML", license=license, removed=0, tables=[], table=0),
            )
        if not tables and news_feed:
            reject(
                "此栏目通过同站新闻列表加载。", "请选择单页并核对栏目和列表的使用依据。"
            )
        if not tables:
            reject(
                "当前 HTML 中没有可识别的表格或重复列表。",
                "如果浏览器中有数据，可能由脚本动态加载。请使用公开数据接口、CSV 下载链接或导入已获授权的文件。",
            )
        choices = [len(t) for t in tables[:20]]
        if type(table) is not int or not 0 <= table < len(choices):
            reject("表格序号无效。")
        rows = tables[table]
        quotes = rows is page.quotes
        if sandbox and quotes:
            for row in rows:
                row["公开署名"] = row.pop("作者")
        fmt = "HTML · 目录列表" if table in directories else "HTML"
    else:
        license = license_for(links, "", proof)
        if mime.endswith("json") or text.lstrip().startswith(("[", "{")):

            def unique(items):
                d = dict(items)
                if len(d) != len(items):
                    reject("JSON 字段重名。")
                return d

            rows = structured(json.loads(text, object_pairs_hook=unique))
            fmt = "JSON"
        else:
            try:
                sep = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|").delimiter
            except csv.Error:
                reject("未识别到一致分隔符。")
            rows = to_records(
                [
                    r
                    for r in csv.reader(
                        io.StringIO(text, newline=""), delimiter=sep, strict=True
                    )
                    if r
                ]
            )
            if not rows:
                reject("表头为空、字段重复或行列数不一致。")
            fmt = "TSV" if sep == "\t" else "CSV"
    safe, removed = screen(rows, quotes, table in directories)
    if table in directories and ("标题" not in safe[0] or len(safe[0]) < 2):
        privacy()
    if quotes and "名言" not in safe[0]:
        privacy()
    return dict(
        rows=safe,
        skipped=0,
        meta=dict(
            fmt=fmt, license=license, removed=removed, tables=choices, table=table
        ),
    )
