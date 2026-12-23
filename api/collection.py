import io
import json
import re
import secrets
import time
import threading
import zipfile
from datetime import datetime
from hashlib import sha256
import httpx
import pandas as pd
from fastapi import APIRouter, Header, Response, Query, Depends
from core import register, profile, read, get, path, records, db, items
from sources import catalog, resolve, Denied
from collector import collect
from ingest import convert, Problem, names
from summary import quality_summary

router = APIRouter()
sessions = {}
lock = threading.RLock()


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def owner(x_flow_session: str = Header("")):
    if not re.fullmatch("[a-f0-9]{32}", x_flow_session):
        raise Problem("SESSION", "采集会话无效。", "刷新后重新检查。", status=403)
    return sha256(x_flow_session.encode()).hexdigest()


def purge():
    with lock:
        for k in list(sessions):
            if sessions[k]["expires"] <= time.time():
                sessions.pop(k)


def cleanup():
    while True:
        time.sleep(20)
        purge()


def session(key, sid):
    purge()
    s = sessions.get(key)
    if not s or s["owner"] != sid:
        raise Problem("EXPIRED", "采集预览已失效。", "请重新检查网址。", status=410)
    return s


def require(source):
    if not source:
        return
    src = resolve(source["url"])
    if src["version"] != source["version"] or not src["export"] or not source["export"]:
        raise Problem(
            "RESTRICTED",
            "来源规则已改变或限制导出。",
            "请重新核验使用条件。",
            status=403,
        )


def visible(s):
    return {
        k: v
        for k, v in s.items()
        if k
        in (
            "id",
            "state",
            "source",
            "error",
            "expires",
            "dataset",
            "fields",
            "count",
            "created",
            "skipped",
        )
    }


def retrieve(key, url, proof="", table=0, pages=1, news=""):
    try:
        src = resolve(url)
        if src["id"] == "demo":
            data = collect(url)
        else:
            result = httpx.post(
                "http://collector:8099/collect",
                json=dict(
                    url=src["url"], proof=proof, table=table, pages=pages, news=news
                ),
                timeout=45 * pages + (50 if news else 0),
                trust_env=False,
            )
            result.raise_for_status()
            data = result.json()
        if "error" in data:
            changes = dict(state="blocked", error=data["error"])
        else:
            if src["id"] == "public":
                src.update(data["meta"])
            if data.get("pagination"):
                src["pagination"] = data["pagination"]
            frame = pd.DataFrame(data["rows"])
            if src["id"] != "public" and "时间（UTC）" in frame:
                frame["时间（UTC）"] = pd.to_datetime(
                    frame["时间（UTC）"], errors="raise"
                )
            changes = dict(
                source=src,
                state="ready",
                frame=frame,
                fields=profile(frame)["fields"],
                count=len(frame),
                skipped=data["skipped"],
            )
    except Denied as e:
        changes = dict(state="blocked", error=e.body)
    except Exception:
        changes = dict(
            state="blocked",
            error=dict(
                code="UNAVAILABLE",
                stage="来源连接",
                detail="采集服务或数据源暂不可用。",
                suggestion="稍后重试或使用教学样例。",
            ),
        )
    with lock:
        if key in sessions:
            sessions[key].update(changes)


@router.get("/sources")
def sources():
    return catalog()


@router.get("/collections")
def history(sid: str = Depends(owner)):
    with lock:
        purge()
        return [
            visible(s) for s in reversed(list(sessions.values())) if s["owner"] == sid
        ]


@router.post("/collections")
def start(q: dict, sid: str = Depends(owner)):
    url = q.get("url", "")
    proof = q.get("proof", "")
    table = q.get("table", 0)
    pages = q.get("pages", 1)
    news = q.get("news", "")
    if (
        not isinstance(news, str)
        or len(news) > 400
        or type(pages) is not int
        or not 1 <= pages <= (5 if news else 3)
        or not isinstance(proof, str)
        or len(proof) > 320
        or type(table) is not int
        or not 0 <= table < 20
    ):
        raise Problem(
            "PARAMETERS", "授权依据、页数或表格编号格式不正确。", "请检查采集选项。"
        )
    if not isinstance(url, str) or not url.strip():
        raise Problem("URL", "请输入网址。", "请选择下方模板。")
    with lock:
        purge()
        if (
            len(sessions) >= 50
            or sum(s["state"] == "checking" for s in sessions.values()) >= 3
        ):
            raise Problem(
                "BUSY", "待处理任务过多。", "取消旧预览或稍后再试。", status=429
            )
        key = secrets.token_hex(16)
        s = dict(
            id=key,
            state="checking",
            owner=sid,
            created=now(),
            expires=int(time.time()) + 900,
        )
        try:
            s["source"] = resolve(url.strip())
        except Denied as e:
            s.update(state="blocked", error=e.body)
        sessions[key] = s
        if s["state"] == "checking":
            threading.Thread(
                target=retrieve,
                args=(key, s["source"]["url"], proof, table, pages, news),
                daemon=True,
            ).start()
        return visible(s)


@router.get("/collections/{key}")
def status(key: str, sid: str = Depends(owner)):
    with lock:
        return visible(session(key, sid))


@router.delete("/collections/{key}")
def cancel(key: str, sid: str = Depends(owner)):
    with lock:
        session(key, sid)
        sessions.pop(key)
    return {"cancelled": True}


def stats(d):
    info = profile(d)
    label = quality_summary(info)
    for k, a in d.items():
        if not a.notna().any():
            continue
        if a.dtype.kind in "iuf":
            label += f"「{k}」范围 {a.min():,.2f} 至 {a.max():,.2f}。"
        elif a.dtype.kind == "M" or k == "年份":
            label += f"「{k}」覆盖 {a.min()} 至 {a.max()}。"
    return dict(info, summary=label)


@router.post("/collections/{key}/preview")
def preview(key: str, q: dict, sid: str = Depends(owner)):
    with lock:
        s = session(key, sid)
        if s["state"] not in ("ready", "preview"):
            raise Problem("STATE", "尚不可预览。", "等待检查完成。")
        require(s["source"])
        fields = q.get("fields")
        if (
            not isinstance(fields, list)
            or not fields
            or len(fields) > len(s["fields"])
            or not all(isinstance(f, dict) for f in fields)
        ):
            raise Problem("FIELDS", "请选择有效字段。", "至少保留一列。")
        cols = [f.get("key") for f in fields]
        if not all(isinstance(c, str) and c in s["frame"] for c in cols) or len(
            set(cols)
        ) != len(cols):
            raise Problem("FIELDS", "字段选择无效。", "仅允许使用审核后的字段。")
        labels = [f.get("name") for f in fields]
        if not all(
            isinstance(c, str)
            and re.fullmatch(r"[\w（）%℃ /().·-]{1,48}", c)
            and not c.startswith(("-", " "))
            for c in labels
        ):
            raise Problem("NAME", "字段名称不合规。", "请使用简短的文字、数字或单位。")
        labels = names(labels, False, [])
        d = s["frame"][cols].copy()
        types = {
            c: f["type"]
            for f, c in zip(fields, cols)
            if f.get("type")
            and f["type"] != next(x["type"] for x in s["fields"] if x["name"] == c)
        }
        d = convert(d, types)
        d.columns = labels
        summary = stats(d)
        token = secrets.token_hex(24)
        s.update(
            state="preview",
            snapshot=d,
            token=token,
            mapping=[
                dict(key=c, name=label, type=f.get("type"))
                for c, label, f in zip(cols, labels, fields)
            ],
            summary=summary["summary"],
        )
        return dict(
            summary,
            token=token,
            sample=json.loads(d.head(50).to_json(orient="records", date_format="iso")),
        )


@router.post("/collections/{key}/preview/page")
def preview_page(key: str, q: dict, sid: str = Depends(owner)):
    with lock:
        s = session(key, sid)
        if s["state"] != "preview" or s.get("token") != q.get("token"):
            raise Problem("VERSION", "预览已变更。", "请重新生成预览。", status=409)
        require(s["source"])
        d = s["snapshot"]
    size = 8
    page = q.get("page", 1)
    index = q.get("missingIndex")
    target = None
    if index is not None:
        mask = d.isna().to_numpy()
        counts = mask.sum(axis=1).cumsum()
        if type(index) is not int or not len(counts) or not 0 <= index < counts[-1]:
            raise Problem("INDEX", "缺失值序号无效。", "请重新生成预览。")
        pos = int(counts.searchsorted(index, side="right"))
        offset = index - int(counts[pos - 1] if pos else 0)
        col = mask[pos].nonzero()[0][offset]
        page = pos // size + 1
        target = dict(row=pos + 1, field=d.columns[col], index=index)
    if type(page) is not int or page < 1 or (page - 1) * size >= len(d):
        raise Problem("PAGE", "预览页码超出范围。", "请检查预览页码。")
    rows = d.iloc[(page - 1) * size : page * size]
    return dict(
        page=page,
        target=target,
        rows=json.loads(rows.to_json(orient="records", date_format="iso")),
    )


@router.post("/collections/{key}/confirm")
def confirm(key: str, q: dict, sid: str = Depends(owner)):
    with lock:
        s = session(key, sid)
        if not s.get("token") or s["token"] != q.get("token"):
            raise Problem("VERSION", "预览已变更。", "请重新预览。", status=409)
        if s.get("dataset"):
            return get("dataset", s["dataset"])
        src = s["source"]
        require(src)
        name = q.get("name")
        if (
            not isinstance(name, str)
            or not 1 <= len(name.strip()) <= 80
            or re.search(r"[\x00-\x1f/\\]", name)
        ):
            raise Problem("NAME", "请输入有效名称。", "使用 1 至 80 字名称。")
        source = dict(
            src,
            retrieved=s["created"],
            skipped=s["skipped"],
            mapping=s["mapping"],
            externalAI=False,
        )
        d = register(
            s["snapshot"],
            name.strip() + "." + src["fmt"].lower(),
            source=source,
            overview=s["summary"],
        )
        s.update(state="saved", dataset=d["id"])
        for field in ("snapshot", "frame", "mapping"):
            s.pop(field, None)
        return d


@router.delete("/datasets/{key}")
def remove_source(key: str, q: dict):
    with lock:
        datasets = records("dataset")
        item = next((d for d in datasets if d["id"] == key), None)
        if not item or not item.get("source") or q.get("confirm") != key:
            raise Problem(
                "DELETE", "只可确认删除当前采集版本。", "检查选中的数据集。", status=403
            )
        if any(
            p.get("enabled") and key in (p["dataset"], p["latest"])
            for p in records("refresh_plan")
        ):
            raise Problem(
                "BUSY", "该版本正在用于定时更新。", "请在任务中心停用对应计划。"
            )
        if any(d.get("parent") == key or key in d.get("parents", []) for d in datasets):
            raise Problem(
                "DEPENDENCY",
                "存在派生版本，请先处理派生版本。",
                "保留父版本以便追溯。",
                status=409,
            )
        jobs = [
            j
            for j in records("job")
            if j["query"]["dataset"] == key or j.get("result") == key
        ]
        streams = [s for s in records("stream") if s["dataset"] == key]
        if any(j["status"] in ("排队中", "运行中") for j in jobs) or any(
            not s.get("done") for s in streams
        ):
            raise Problem(
                "BUSY", "存在进行中的计算任务。", "请等待任务结束。", status=409
            )
        ids = (
            [key]
            + [j["id"] for j in jobs]
            + [m["id"] for m in records("chat") if m["dataset"] == key]
        )
        for st in streams:
            ids.extend([st["id"], "c" + st["id"], "w" + st["id"]])
        with db.begin() as c:
            c.execute(items.delete().where(items.c.id.in_(ids)))
        path(key).unlink(missing_ok=True)
        for k in list(sessions):
            if sessions[k].get("dataset") == key:
                sessions.pop(k)
        return dict(deleted=key)


@router.get("/datasets/{key}/rows")
def rows(
    key: str,
    page: int = Query(1, ge=1),
    size: int = Query(25, ge=1, le=100),
    search: str = "",
    sort: str = "",
    desc: bool = False,
):
    d = read(key)
    if search:
        mask = d.astype("string").apply(
            lambda a: a.str.contains(search[:100], regex=False, case=False, na=False)
        )
        d = d[mask.any(axis=1)]
    if sort in d:
        d = d.sort_values(sort, ascending=not desc, kind="stable")
    return dict(
        total=len(d),
        rows=json.loads(
            d.iloc[(page - 1) * size : page * size].to_json(
                orient="records", date_format="iso"
            )
        ),
    )


@router.get("/datasets/{key}/export")
def export(key: str, fmt: str = "csv"):
    item = get("dataset", key)
    src = item.get("source")
    require(src)
    d = read(key)
    if fmt == "csv":

        def safe(v):
            return (
                "'" + v
                if isinstance(v, str) and re.match(r"^\s*[=+@-]|^[\t\r\n]", v)
                else v
            )

        d.columns = [safe(c) for c in d.columns]
        data = d.map(safe).to_csv(index=False).encode("utf-8-sig")
    elif fmt == "json":
        data = d.to_json(
            orient="records", date_format="iso", force_ascii=False
        ).encode()
    elif fmt == "parquet":
        data = path(key).read_bytes()
    else:
        raise Problem("FORMAT", "不支持该格式。", "选择 CSV、JSON 或 Parquet。")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("data." + fmt, data)
        z.writestr(
            "source.json",
            json.dumps(
                dict(
                    name=item["name"],
                    source=src,
                    sources=item.get("sources") or [src],
                    parents=item.get("parents"),
                    fields=item["fields"],
                    cleaning=item.get("cleaning"),
                    summary=item["summary"],
                ),
                ensure_ascii=False,
                indent=2,
            ),
        )
    return Response(
        out.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="dataflow-{key[:8]}-{fmt}.zip"'
        },
    )
