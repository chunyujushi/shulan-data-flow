"""Bounded extraction of static lists and grouped table headings."""

import re
from collections import defaultdict

FIELDS = {
    "标题": "title headline productname moviename bookname pagetitle cardtitle",
    "简介": "summary excerpt abstract lead carddescription",
    "价格": "price saleprice currentprice totalprice amount pricewrapper productprice pricetext",
    "单价": "unitprice avgprice averageprice",
    "面积": "area floorsize size",
    "户型": "layout housetype rooms",
    "区域": "district region city",
    "评分": "rating score ratingvalue ratingnum stars",
    "评价数": "ratingcount reviewcount votes",
    "播放量": "views viewcount playcount plays",
    "销量": "sales sold",
    "点赞数": "likes likecount",
    "日期": "date datepublished published publishtime year time",
    "分类": "category genre type",
    "排名": "rank position",
    "数值": "value",
}
KEYS = {key: field for field, keys in FIELDS.items() for key in keys.split()}
VOID = set(
    "area base br col embed hr img input link meta param source track wbr".split()
)


def records(grid, convert):
    """Expand header spans only. Never guess missing body values."""
    if not grid or len(grid) > 10010:
        return []
    n = 1
    while (
        n < len(grid)
        and n < 8
        and (
            any(c[3] for c in grid[n])
            and all(c[3] for c in grid[n])
            or any(c[1] > n for c in grid[0])
        )
    ):
        n += 1
    if n == len(grid):
        return []
    cells = {}
    for i, row in enumerate(grid[:n]):
        col = 0
        for val, h, w, _ in row:
            while (i, col) in cells:
                col += 1
            if h < 1 or w < 1 or i + h > n or col + w > 100:
                return []
            for y in range(i, i + h):
                for x in range(col, col + w):
                    if (y, x) in cells:
                        return []
                    cells[y, x] = val
            col += w
    width = len(grid[n])
    if width > 100 or len(cells) != n * width:
        return []
    headers = [
        " · ".join(
            dict.fromkeys(cells.get((i, j), "") for i in range(n) if cells.get((i, j)))
        )
        for j in range(width)
    ]
    body = []
    for row in grid[n:]:
        if len(row) != width or any(h != 1 or w != 1 for _, h, w, _ in row):
            return []
        body.append([c[0] for c in row])
    # Some statistical bulletins print identical column groups side by side.
    for size in range(2, width // 2 + 1):
        if width % size == 0 and headers[:size] * (width // size) == headers:
            return convert(
                [headers[:size]]
                + [
                    r[j : j + size]
                    for r in body
                    for j in range(0, width, size)
                    if any(r[j : j + size])
                ]
            )
    return convert([headers] + body)


class Lists:
    def __init__(self):
        self.groups = defaultdict(list)
        self.stack = []
        self.serial = 0
        self.next = ""

    def start(self, tag, a):
        classes = (a.get("class") or "").lower().split()
        if (
            tag in ("a", "link")
            and not self.next
            and (
                "next" in (a.get("rel") or "").lower().split()
                or "next" in classes
                or (self.stack and "next" in self.stack[-1]["classes"] and tag == "a")
            )
        ):
            self.next = a.get("href") or ""
        if len(self.stack) >= 128:
            raise ValueError("HTML nesting")
        self.serial += 1
        prop = (a.get("itemprop") or "").lower()
        keys = [x.replace("-", "").replace("_", "") for x in [prop, *classes]]
        field = next((KEYS[x] for x in keys if x in KEYS), None)
        if prop == "name" and not any(e["person"] for e in self.stack):
            field = "标题"
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            field = "标题"
        if tag == "p" and not field:
            field = "简介"
        if tag == "a" and self.stack and self.stack[-1]["field"] == "标题":
            href = a.get("href") or ""
            if re.fullmatch(r"(?:/[a-zA-Z][\w-]{0,35}){1,6}/?", href) and not re.search(
                r"login|account|user|profile|contact|token|secret|password|member|author|private|admin|session",
                href,
                re.I,
            ):
                self.stack[-1]["values"]["站内路径"] = href
        if tag == "time":
            field = "日期"
        if tag == "data" and not field:
            field = "数值"
        parent = self.stack[-1]["id"] if self.stack else 0
        entry = dict(
            id=self.serial,
            classes=classes,
            group=(parent, tag),
            tag=tag,
            person=tag in ("nav", "footer", "address", "form")
            or (bool(self.stack) and self.stack[-1]["person"])
            or "person" in (a.get("itemtype") or "").lower()
            or prop in ("author", "seller", "agent")
            or bool(
                set(classes)
                & {
                    "agent",
                    "contact",
                    "user",
                    "author",
                    "seller",
                    "profile",
                    "person",
                    "broker",
                    "phone",
                    "email",
                }
            ),
            field=field,
            values={},
            text=[],
            attr=a.get("datetime") or a.get("content"),
        )
        self.stack.append(entry)
        if tag in VOID:
            self.end(tag)

    def data(self, text):
        for node in reversed(self.stack):
            if node["person"]:
                break
            if node["field"]:
                node["text"].append(text)
                break

    def end(self, tag):
        if not any(e["tag"] == tag for e in self.stack):
            return
        while self.stack:
            node = self.stack.pop()
            values = node["values"]
            if node["field"]:
                value = " ".join((node["attr"] or " ".join(node["text"])).split())
                if value:
                    values.setdefault(node["field"], value)
            if not node["person"] and values:
                if len(values) >= 2 and node["tag"] in (
                    "li",
                    "article",
                    "div",
                    "section",
                    "a",
                    "tr",
                    "dl",
                ):
                    self.groups[node["group"]].append(values)
                if self.stack:
                    for k, v in values.items():
                        self.stack[-1]["values"].setdefault(k, v)
            if node["tag"] == tag:
                break

    def tables(self):
        for group in self.groups.values():
            if len(group) < 2:
                continue
            keys = set().union(*group)
            common = [
                k for k in keys if sum(k in row for row in group) >= len(group) * 0.6
            ]
            if len(common) < 2 or not any(
                k in common for k in ("标题", "区域", "日期", "排名")
            ):
                continue
            # Only use descriptive text for directories without richer fields.
            if {"标题", "简介"} <= set(common) and not set(common) - {
                "标题",
                "简介",
                "站内路径",
            }:
                columns = ["标题", "简介"]
                if "站内路径" in common:
                    columns.append("站内路径")
                group = [r for r in group if r.get("标题") and r.get("简介")]
            else:
                columns = [k for k in FIELDS if k in keys and k != "简介"]
                if len(columns) < 2:
                    continue
            rows = [{k: row.get(k) for k in columns} for row in group]
            if len({tuple(r.values()) for r in rows}) < 2:
                continue
            yield normalize(rows)


def structured_lists(doc):
    """Use only explicitly typed, non-person listing fields from JSON-LD."""
    roots = doc if isinstance(doc, list) else [doc]
    nodes = list(roots)
    for node in roots:
        if not isinstance(node, dict):
            continue
        if isinstance(node.get("@graph"), list):
            nodes.extend(node["@graph"])
    for node in nodes:
        if not isinstance(node, dict) or node.get("@type") != "ItemList":
            continue
        items = node.get("itemListElement")
        if not isinstance(items, list) or len(items) > 10000:
            continue
        rows = []
        for entry in items:
            item = entry.get("item", entry) if isinstance(entry, dict) else None
            if not isinstance(item, dict) or item.get("@type") not in (
                "Movie",
                "Product",
                "Book",
                "VideoObject",
                "Article",
                "NewsArticle",
                "Apartment",
                "House",
            ):
                continue
            row = {
                "标题": item.get("name") or item.get("headline"),
                "日期": item.get("datePublished"),
                "分类": item.get("genre") or item.get("category"),
            }
            rating = item.get("aggregateRating")
            if isinstance(rating, dict):
                row.update(
                    {
                        "评分": rating.get("ratingValue"),
                        "评价数": rating.get("ratingCount")
                        or rating.get("reviewCount"),
                    }
                )
            offer = item.get("offers")
            if isinstance(offer, dict):
                row.update(
                    {"价格": offer.get("price"), "币种": offer.get("priceCurrency")}
                )
            row = {
                k: str(v)
                for k, v in row.items()
                if isinstance(v, (str, int, float)) and v != ""
            }
            if "标题" in row and len(row) > 1:
                rows.append(row)
        if len(rows) >= 2:
            keys = dict.fromkeys(k for row in rows for k in row)
            yield normalize([{k: r.get(k) for k in keys} for r in rows])


def normalize(rows):
    for k in (
        "价格",
        "单价",
        "面积",
        "评分",
        "评价数",
        "播放量",
        "销量",
        "点赞数",
        "排名",
    ):
        if k not in rows[0]:
            continue

        # A trailing euro sign and two fractional digits disambiguate decimal commas.
        def decimal_price(value):
            if k == "价格" and (
                m := re.fullmatch(r"(\d{1,10})(?:[,.](\d{2}))?\s*€", value)
            ):
                return "€" + m[1] + "." + (m[2] or "00")
            return value

        matches = [
            re.fullmatch(
                r"([￥£€]?)\s*(\d{1,3}(?:,\d{3}){1,3}|\d{1,10})(\.\d+)?\s*(万元|元/㎡|元/平方米|元|万|㎡|平方米|m²|分|次|人)?",
                decimal_price(r[k]),
            )
            for r in rows
            if r[k]
        ]
        if not matches or not all(matches):
            continue
        units = {m[1] + (m[4] or "") for m in matches}
        if len(units) != 1:
            continue
        unit = (
            units.pop()
            .replace("㎡", "平方米")
            .replace("m²", "平方米")
            .replace("￥", "元")
            .replace("£", "英镑")
            .replace("€", "欧元")
        )
        dest = k + (f"（{unit}）" if unit else "")
        it = iter(matches)
        for row in rows:
            val = row.pop(k)
            m = next(it) if val else None
            row[dest] = m[2].replace(",", "") + (m[3] or "") if m else None
    return rows
