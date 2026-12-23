import json
import re
import collection
import churn_tree
import discovery
import workflows
import pipeline, power
import news
from sources import Denied
from core import (
    cluster,
    os,
    path,
    get,
    read,
    pd,
    records,
    save,
    register,
    seed,
    profile,
    root,
    datetime,
)
from compute import run, put, Thread, Counter
from ingest import parse, convert, Problem
from summary import quality_summary, analysis_summary
import asyncio
import socket
import httpx
from fastapi import FastAPI, APIRouter, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, FileResponse
from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(app):
    seed()
    Thread(target=workflows.scheduler, daemon=True).start()
    Thread(target=collection.cleanup, daemon=True).start()
    if not cluster:
        Thread(target=run, daemon=True).start()
    yield


app = FastAPI(title="数澜 DataFlow", lifespan=lifespan)
api = APIRouter(prefix="/api/v1")
api.include_router(collection.router)
api.include_router(workflows.router)


@app.middleware("http")
async def no_cache(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(Denied)
async def denied(req, e):
    return JSONResponse(e.body, 403)


@app.exception_handler(Problem)
async def invalid_file(req, e):
    return JSONResponse(e.body, e.status)


@app.exception_handler(Exception)
async def bad(req, e):
    return JSONResponse({"detail": str(e)[:300]}, 400)


@api.get("/datasets")
def datasets():
    datasets = records("dataset")
    for item in datasets:
        if "summary" not in item:
            item["summary"] = quality_summary(item)
    return datasets


@api.patch("/datasets/{key}/name")
def rename_dataset(key: str, q: dict):
    name = q.get("name")
    if (
        not isinstance(name, str)
        or not 1 <= len(name.strip()) <= 100
        or re.search(r'[\x00-\x1f\\/:*?"<>|\x7f]', name)
        or name.strip() in (".", "..")
    ):
        raise Problem(
            "NAME",
            "数据集名称无效。",
            "请输入 1 至 100 个字符，避免路径分隔符或文件名特殊字符。",
        )
    name = name.strip()
    item = get("dataset", key)
    if name == item["name"]:
        return item
    if any(
        other["id"] != key and other["name"].strip().casefold() == name.casefold()
        for other in records("dataset")
    ):
        raise Problem(
            "NAME", "已有同名数据集，请换一个名称。", "可添加日期或版本号。", status=409
        )
    item.pop("id")
    item.setdefault("originalName", item["name"])
    item["name"] = name
    return save("dataset", item, key)


@api.post("/datasets/upload")
def upload(
    file: UploadFile,
    encoding: str = "",
    header: bool = True,
    sheet: str = "",
    node: str = "",
    preview: bool = False,
    types: str = "{}",
    repair: bool = False,
    delimiter: str = "",
):
    b = file.file.read(128 * 1024**2 + 1)
    if len(b) > 128 * 1024**2:
        raise Problem("SIZE", "单文件超过 128 MB。", "请拆分文件后再上传。", status=413)
    try:
        mapping = json.loads(types)
    except json.JSONDecodeError:
        raise Problem(
            "TYPES", "字段映射不是有效 JSON。", "请传入字段名到类型的 JSON 对象。"
        )
    notes = []
    d = convert(
        parse(
            file.filename, b, encoding, header, sheet, node, repair, notes, delimiter
        ),
        mapping,
    )
    if preview:
        info = profile(d)
        return dict(info, sample=sample(d), summary=quality_summary(info), notes=notes)
    info = register(d, file.filename, types=mapping, notes=notes)
    (root / (info["id"] + ".raw")).write_bytes(b)
    return info


def sample(d):
    return json.loads(d.head(50).to_json(orient="records", date_format="iso"))


@api.get("/datasets/{key}/preview")
def preview(key: str):
    return sample(read(key))


@api.get("/datasets/{key}/download")
def download(key: str):
    if get("dataset", key).get("source"):
        return collection.export(key, "parquet")
    return FileResponse(path(key), filename=key + ".parquet")


@api.get("/datasets/{key}/schema")
def schema(key: str):
    return get("dataset", key)["fields"]


@api.put("/datasets/{key}/schema")
def edit(key: str, q: dict):
    return register(convert(read(key), q), get("dataset", key)["name"], key, q)


@api.get("/datasets/{key}/quality")
def quality(key: str):
    return get("dataset", key)


def submit(kind, q):
    d = get("dataset", q["dataset"])
    return save(
        "job",
        dict(
            kind=kind,
            query=q,
            name=d["name"],
            status="排队中",
            created=datetime.now().isoformat(timespec="seconds"),
            rows=d["rows"],
            engine="Spark" if cluster and kind == "分析" else "Pandas",
        ),
    )


@api.post("/cleaning/jobs")
def clean_job(q: dict):
    return submit("清洗", q)


@api.post("/analysis/jobs")
def analysis_job(q: dict):
    return submit("分析", q)


@api.get("/jobs")
def jobs():
    rows = records("job")
    for item in rows:
        if (
            item["kind"] == "分析"
            and item["status"] == "已完成"
            and "summary" not in item
        ):
            item["summary"] = analysis_summary(item["query"], item["result"])
    return rows


@api.get("/jobs/{key}")
@api.get("/jobs/{key}/result")
def job(key: str):
    return get("job", key)


@api.post("/streams/start")
def start(q: dict):
    if q["field"] not in [x["name"] for x in schema(q["dataset"])]:
        raise ValueError("请选择字段")
    mode = q.get("mode", "fixed")
    duration = q.get("duration", 60)
    time_field = q.get("timeField")
    if (
        mode not in ("fixed", "timeline", "uniform")
        or type(duration) is not int
        or not 5 <= duration <= 600
    ):
        raise Problem("REPLAY", "回放参数无效。", "请选择 5 至 600 秒的回放时长。")
    if mode == "timeline" and time_field not in [
        f["name"] for f in schema(q["dataset"])
    ]:
        raise Problem("TIME", "缺少时间列。", "请选择事件发生时间。")
    s = save(
        "stream",
        dict(
            dataset=q["dataset"],
            field=q["field"],
            topic=q.get("topic") is True,
            numeric=any(
                f["name"] == q["field"] and f["type"] == "数值"
                for f in schema(q["dataset"])
            ),
            positive=q.get("positive")
            if isinstance(q.get("positive"), str)
            and q.get("positive")
            and not q.get("topic")
            else None,
            mode=mode,
            duration=duration,
            timeField=time_field if mode == "timeline" else None,
            rate=max(1, min(10000, int(q.get("rate", 1000)))),
            loop=bool(q.get("loop")),
            total=0,
            history=[],
            ranking=[],
            window=0,
        ),
    )
    put("control", "c" + s["id"], dict(state="运行"))
    return s


@api.post("/streams/{key}/{action}")
def control(key: str, action: str):
    get("stream", key)
    put(
        "control",
        "c" + key,
        dict(state={"stop": "停止", "pause": "暂停", "resume": "运行"}[action]),
    )
    return metrics(key)


@api.get("/streams/{key}/metrics")
def metrics(key: str):
    s = get("stream", key)
    s["state"] = "结束" if s.get("done") else get("control", "c" + key)["state"]
    w = records("window", "w" + key)
    if w:
        counts = Counter(w[0]["counts"])
        s.update(
            ranking=counts.most_common(10), window=sum(counts.values()), ts=w[0]["ts"]
        )
    return s


@api.get("/streams")
def streams(dataset: str | None = None):
    rows = records("stream")
    if dataset:
        rows = [r for r in rows if r.get("dataset") == dataset]
    return metrics(rows[0]["id"]) if rows else {}


@app.websocket("/ws/{kind}/{key}")
async def ws(sock: WebSocket, kind: str, key: str):
    await sock.accept()
    try:
        while True:
            obj = await asyncio.to_thread(metrics if kind == "streams" else job, key)
            await sock.send_json(obj)
            if obj.get("status") in ("失败", "已完成"):
                break
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        pass


@api.get("/system/health")
def health():
    services = {}
    if cluster:
        for host, port in [
            ("postgres", 5432),
            ("kafka", 9092),
            ("spark-master", 7077),
            ("flink-jobmanager", 8081),
        ]:
            try:
                with socket.create_connection((host, port), 1):
                    services[host] = True
            except OSError:
                services[host] = False
    else:
        services = dict(SQLite=True, Pandas=True)
    return dict(
        cluster=cluster,
        services=services,
        model=os.getenv("AI_MODEL") if os.getenv("AI_KEY") else None,
    )


@api.post("/charts/recommend")
def recommend(q: dict):
    fs = schema(q["dataset"])
    x = next((a for a in fs if a["type"] in ("地域", "类别", "时间")), fs[0])
    y = next((a["name"] for a in fs if a["type"] == "数值"), None)
    return dict(
        x=x["name"],
        y=y,
        op="avg" if y else "count",
        chart="line" if x["type"] == "时间" else "bar",
    )


@api.post("/reports/generate")
def report(q: dict):
    d = quality(q["dataset"])
    rows = [
        f"# {d['name']} 数据分析报告",
        quality_summary(d),
        *d.get("notes", []),
        d.get("cleaning", ""),
    ]
    if d.get("source"):
        for src in d.get("sources") or [d["source"]]:
            rows.extend([src["license"], src["url"], src["retrieved"]])
    for a in d["fields"]:
        rows.append(
            f"- {a['name']}（{a['type']}）有 {a['unique']} 个不同值，缺失 {a['null']} 个。"
        )
    for j in jobs():
        if (
            j["kind"] == "分析"
            and j["query"]["dataset"] == d["id"]
            and j["status"] == "已完成"
        ):
            rows.extend(
                [
                    "## 最近一次计算",
                    analysis_summary(j["query"], j["result"]),
                    json.dumps(j["query"], ensure_ascii=False),
                    json.dumps(j["result"], ensure_ascii=False),
                ]
            )
            break
    return dict(text="\n\n".join(rows))


@api.get("/ai/history")
def history():
    return records("chat")[:50]


@api.post("/datasets/{key}/news")
def news_summary(key: str, q: dict):
    cols = list(
        dict.fromkeys(
            q.get(k) for k in ("title", "date", "area", "click", "summary") if q.get(k)
        )
    )
    if not cols or not set(cols).issubset({f["name"] for f in schema(key)}):
        raise Problem("NEWS", "请选择已有的新闻字段。", "请检查标题字段。")
    return news.analyze(pd.read_parquet(path(key), columns=cols), q)


@api.post("/ai/chat")
def chat(q: dict):
    d = quality(q["dataset"])
    question = q["question"][:1500]
    params = recommend(q)
    answer = ""
    if q.get("news"):
        answer = news.explain(
            news_summary(d["id"], q["news"]), q.get("shareNewsStats") is True
        )
    elif "报告" in question:
        answer = report(q)["text"]
    elif "质量" in question:
        answer = f"共 {d['rows']} 行，{d['duplicates']} 行重复，缺失 {d['missing']} 个值。可在数据治理中按需去重或填补。"
    elif "实时" in question:
        answer = json.dumps(streams(), ensure_ascii=False)
    elif not d.get("source") and os.getenv("AI_KEY") and os.getenv("AI_MODEL"):
        names = [a["name"] for a in d["fields"]]
        props = {
            k: dict(type="string", enum=v)
            for k, v in dict(
                x=names,
                y=names,
                op=["avg", "sum", "min", "max", "count", "corr"],
                chart=["line", "bar", "pie"],
            ).items()
        }
        props["limit"] = dict(type="integer", minimum=1, maximum=200)
        tool = dict(
            type="function",
            function=dict(
                name="analyze",
                description="按 x 分组计算 y",
                parameters=dict(type="object", properties=props, required=["x", "op"]),
            ),
        )
        res = httpx.post(
            os.getenv("AI_BASE", "https://api.openai.com/v1").rstrip("/")
            + "/chat/completions",
            headers={"Authorization": "Bearer " + os.environ["AI_KEY"]},
            timeout=45,
            json=dict(
                model=os.environ["AI_MODEL"],
                tools=[tool],
                messages=[
                    dict(
                        role="system",
                        content="你是小澜。涉及统计必须调用工具。字段 "
                        + json.dumps(d["fields"], ensure_ascii=False),
                    ),
                    dict(role="user", content=question),
                ],
            ),
        )
        res.raise_for_status()
        msg = res.json()["choices"][0]["message"]
        if msg.get("tool_calls"):
            args = json.loads(msg["tool_calls"][0]["function"]["arguments"])
            params.update({k: v for k, v in args.items() if k in props})
        else:
            answer = msg.get("content") or "请指定分析字段"
    else:
        for f in d["fields"]:
            if f["name"] in question:
                params["y" if f["type"] == "数值" else "x"] = f["name"]
        for word, op in [
            ("总和", "sum"),
            ("最高", "max"),
            ("最低", "min"),
            ("数量", "count"),
            ("占比", "count"),
        ]:
            if word in question:
                params["op"] = op
        if "占比" in question:
            params["chart"] = "pie"
    task = None
    if not answer:
        params["dataset"] = d["id"]
        task = analysis_job(params)["id"]
        answer = f"按 {params['x']} 分组，计算 " + (
            "记录数"
            if params["op"] == "count"
            else f"{params.get('y')} 的 {params['op']}"
        )
    return save(
        "chat", dict(dataset=d["id"], question=question, answer=answer, task=task)
    )


@api.get("/datasets/{key}/trend")
def trend(key: str, detail: bool = False):
    fields = schema(key)

    def match(pattern):
        return next(
            (f["name"] for f in fields if re.search(pattern, f["name"], re.I)), None
        )

    published = match("发布时间|发布日期|新闻时间|^published(_?at|_?date)?$")
    field = (
        published
        or next((f["name"] for f in fields if f["type"] == "时间"), None)
        or match("日期$|^date$|^time$|^年份$|^年度$|^year$")
    )
    if not field:
        return dict(points=[], field=None) if detail else []
    title = match("标题|新闻名|headline|^title$")
    article = bool(title and published)
    df = pd.read_parquet(
        path(key), columns=list(dict.fromkeys([field, title] if article else [field]))
    )
    a = df[field].astype("string").str.strip()
    hourly = False
    if re.fullmatch("年份|年度|year", field, re.I):
        y = pd.to_numeric(a, errors="coerce")
        dates = y[y.between(1000, 9999) & (y % 1 == 0)].astype(int).astype(str)
    else:
        if article:
            a = a[df[title].astype("string").str.strip().fillna("") != ""]
        dt = pd.to_datetime(a, format="mixed", errors="coerce")
        if not pd.api.types.is_datetime64_any_dtype(dt):
            dt = pd.to_datetime(
                a, format="mixed", errors="coerce", utc=True
            ).dt.tz_convert("Asia/Shanghai")
        hourly = bool(
            detail
            and dt.notna().any()
            and a[dt.notna()].str.contains(r"[0-9]{1,2}:[0-9]{2}").all()
        )
        dates = dt.dt.strftime("%Y-%m-%d %H" if hourly else "%Y-%m-%d")
    counts = dates.value_counts().sort_index()
    points = [dict(label=k, value=int(n)) for k, n in counts.items()]
    if not detail:
        return points
    return dict(
        points=points,
        field=field,
        article=article,
        hourly=hourly,
        excluded=len(df) - int(counts.sum()),
    )


@api.get("/datasets/{key}/churn")
def churn(key: str, target: str, dimension: str, positive: str | None = None):
    fields = {f["name"]: f["type"] for f in schema(key)}
    if target not in fields or dimension not in fields or target == dimension:
        raise Problem("FIELDS", "目标字段或分组字段无效。", "请重新选择字段。")
    member = next(
        (
            c
            for c in fields
            if c.lower() in ("会员id", "会员编号", "客户id", "customerid", "memberid")
        ),
        None,
    )
    data = pd.read_parquet(
        path(key),
        columns=list(dict.fromkeys([target, dimension] + ([member] if member else []))),
    )
    unique = bool(member and data[member].notna().all() and data[member].is_unique)
    status, lost, keep = churn_tree.outcomes(data[target], positive)
    valid = lost | keep
    if not valid.any():
        raise Problem("STATUS", "没有可识别的流失标记。", "请使用流失、留存或 1、0。")
    x = data.loc[valid, dimension]
    if fields[dimension] == "数值" and x.nunique() > 8:
        if dimension.lower() in ("年龄", "age"):
            x = pd.cut(
                x,
                [-float("inf"), 25, 35, 45, 55, float("inf")],
                right=False,
                labels=["25 岁以下", "25–34 岁", "35–44 岁", "45–54 岁", "55 岁及以上"],
            )
        else:
            x = pd.qcut(x, 4, duplicates="drop")
    x = x.astype("string").fillna("未填写")
    if x.nunique() > 80:
        raise Problem("GROUPS", "分组过多，不适合直接比较。", "请选择类别或数值字段。")
    groups = lost[valid].groupby(x).agg(["size", "sum"])
    rows = [
        dict(label=str(k), n=int(r["size"]), lost=int(r["sum"]))
        for k, r in groups.iterrows()
    ]
    rows.sort(key=lambda r: r["lost"] / r["n"], reverse=True)
    return dict(
        rows=rows,
        n=int(valid.sum()),
        lost=int(lost.sum()),
        excluded=int((~valid).sum()),
        unique=unique
        and (positive is None or bool(re.search("流失|churn", target, re.I))),
        positive=sorted(status[lost].unique().tolist()),
        negative=sorted(status[keep].unique().tolist()),
    )


@api.post("/datasets/{key}/explore")
def discover(key: str, q: dict):
    info = get("dataset", key)
    eligible = [
        f["name"]
        for f in info["fields"]
        if f["type"] == "数值"
        and not re.search("编号|id$|手机|电话|身份证|邮编|账号", f["name"], re.I)
    ]
    kind = q.get("kind", "eda")
    import pyarrow.parquet as pq

    def sample(columns=None):
        batch = next(
            pq.ParquetFile(path(key)).iter_batches(batch_size=50000, columns=columns),
            None,
        )
        if batch is None:
            raise Problem("EMPTY", "数据集为空。", "请导入有效记录。")
        return batch.to_pandas()

    if kind == "eda":
        return discovery.explore(sample(), eligible, info)
    fields = q.get("fields")
    if (
        kind not in ("regression", "cluster")
        or not isinstance(fields, list)
        or not 2 <= len(fields) <= 6
        or not all(isinstance(f, str) and f in eligible for f in fields)
        or len(set(fields)) != len(fields)
        or (kind == "regression" and len(fields) != 2)
    ):
        raise Problem("FIELDS", "所选数值字段无效。", "请选择不同的数值字段。")
    return discovery.model(sample(fields), fields, kind, q.get("k", 3))


@api.get("/datasets/{key}/analysis-options")
def analysis_options(key: str):
    info = get("dataset", key)
    fields = info["fields"]
    candidates = [
        f["name"]
        for f in fields
        if f["unique"] == 2
        and f["type"] != "时间"
        and not re.search(
            "性别|婚姻|户口|^sex$|^gender$|所在区域|页面位置|来源页面|采集来源|年份|年度|^year$|日期|时间|编号|id$|姓名|地址|住址|手机|电话|邮箱",
            f["name"],
            re.I,
        )
    ]
    statuses = [
        f["name"]
        for f in fields
        if re.fullmatch(
            r"(会员|客户|用户)?(是否流失|流失情况|流失状态|流失标记|流失|churn|churned)(new)?",
            f["name"],
            re.I,
        )
    ]
    member = next(
        (
            f
            for f in fields
            if f["name"].lower()
            in ("会员id", "会员编号", "客户id", "customerid", "memberid")
        ),
        None,
    )
    descriptive = candidates.copy() if info["rows"] <= 100000 else []
    if not 50 <= info["rows"] <= 100000 or (
        member and (member["null"] or member["unique"] != info["rows"])
    ):
        candidates = []
    features = [
        f
        for f in fields
        if churn_tree.allowed(f["name"]) and f["type"] in ("数值", "类别", "地域")
    ]
    candidates = [
        t
        for t in candidates
        if 1 <= sum(f["name"] != t for f in features) <= 40
        and any(
            f["name"] != t
            and f["unique"] > 1
            and (f["type"] == "数值" or f["unique"] <= 16)
            for f in features
        )
    ]
    cols = list(dict.fromkeys(statuses + descriptive))
    if not cols:
        return dict(binary=[], treeTargets=[], churn=None)
    data = pd.read_parquet(path(key), columns=cols)
    binary = []
    tree_targets = []
    for k in descriptive:
        counts = data[k].astype("string").str.strip().replace("", pd.NA).value_counts()
        if len(counts) == 2:
            binary.append(k)
            if k in candidates and counts.min() >= 10 and counts.sum() >= 50:
                tree_targets.append(k)
    for k in statuses:
        _, lost, keep = churn_tree.labels(data[k])
        if lost.any() and keep.any():
            return dict(binary=binary, treeTargets=tree_targets, churn=k)
    return dict(binary=binary, treeTargets=tree_targets, churn=None)


@api.get("/datasets/{key}/churn-tree")
def tree(
    key: str,
    target: str,
    depth: int = 3,
    positive: str | None = None,
    ensemble: bool = False,
):
    info = get("dataset", key)
    fields = {f["name"]: f["type"] for f in info["fields"]}
    if depth not in (1, 2, 3) or target not in fields or info["rows"] > 100000:
        raise Problem(
            "TREE", "请使用十万行以内的数据和有效分类字段。", "树深度可选 1 至 3。"
        )
    features = {
        k: v
        for k, v in fields.items()
        if k != target and churn_tree.allowed(k) and v in ("数值", "类别", "地域")
    }
    member = next(
        (
            k
            for k in fields
            if k.lower() in ("会员id", "会员编号", "客户id", "customerid", "memberid")
        ),
        None,
    )
    if len(features) > 40:
        raise Problem("TREE", "候选字段超过 40 个。", "请先精简数据。")
    data = pd.read_parquet(
        path(key),
        columns=list(dict.fromkeys([target, *features] + ([member] if member else []))),
    )
    if member and (data[member].isna().any() or not data[member].is_unique):
        raise Problem("MEMBER", "会员标识缺失或重复。", "请先整理为每位会员一条记录。")
    result = churn_tree.fit(data, target, features, depth, positive, ensemble)
    for name in fields:
        if name != target and name not in features:
            result["filtered"][name] = (
                "标识、敏感或结果字段"
                if not churn_tree.allowed(name)
                else "非数值或分类字段"
            )
    return result


@api.get("/datasets/{key}/insight")
def insight(key: str, field: str, kind: str):
    fields = {f["name"]: f for f in schema(key)}
    if field not in fields or kind not in ("distribution", "categories", "binary"):
        raise Problem("FIELD", "无效的分析字段。", "请重新选择。")
    col = pd.read_parquet(path(key), columns=[field])[field].dropna()
    if kind == "distribution":
        import numpy as np

        x = pd.to_numeric(col, errors="coerce").dropna().to_numpy(dtype=float)
        x = x[np.isfinite(x)]
        if not len(x):
            raise Problem("EMPTY", "没有可分析的数值。", "请选择其他字段。")
        q1, median, q3 = np.quantile(x, [0.25, 0.5, 0.75])
        margin = 1.5 * (q3 - q1)
        counts, edges = np.histogram(x, bins=min(10, len(np.unique(x))))
        return dict(
            n=len(x),
            median=float(median),
            q1=float(q1),
            q3=float(q3),
            outliers=int(((x < q1 - margin) | (x > q3 + margin)).sum()),
            rows=[
                dict(label=f"{edges[i]:.6g} ~ {edges[i + 1]:.6g}", value=int(v))
                for i, v in enumerate(counts)
            ],
        )
    x = col.astype("string").str.strip()
    counts = x[x != ""].value_counts()
    if counts.empty or (kind == "binary" and len(counts) != 2):
        raise Problem("EMPTY", "字段的有效类别数量不匹配。", "请检查空值或切换字段。")
    return dict(
        n=int(counts.sum()),
        groups=len(counts),
        rows=[dict(label=str(k), value=int(v)) for k, v in counts.head(15).items()],
    )


@api.post("/datasets/merge")
def merge_datasets(q: dict):
    keys = q.get("ids")
    if (
        not isinstance(keys, list)
        or not 2 <= len(keys) <= 20
        or not all(isinstance(k, str) and k for k in keys)
        or len(set(keys)) != len(keys)
    ):
        raise Problem("MERGE", "请选择 2 至 20 张不同的数据表。", "请检查所选数据集。")
    items = [get("dataset", k) for k in keys]
    types = {f["name"]: f["type"] for f in items[0]["fields"]}
    text_types = {"类别", "文本", "地域"}
    sources = []
    for item in items:
        other = {f["name"]: f["type"] for f in item["fields"]}
        diff = types.keys() ^ other.keys()
        bad = [
            k
            for k, t in types.items()
            if k in other and t != other[k] and not {t, other[k]} <= text_types
        ]
        if diff or bad:
            raise Problem(
                "SCHEMA",
                f"「{item['name']}」的字段或类型不一致："
                + "、".join(sorted(diff) + bad)[:200],
                "请统一列名和数值、时间等字段类型。",
            )
        if item.get("source"):
            for src in item.get("sources") or [item["source"]]:
                if src not in sources:
                    sources.append(src)
    if sum(i["rows"] for i in items) * len(types) > 10000000:
        raise Problem("SIZE", "合并超过 1000 万个单元格。", "请先筛选需要的行和列。")
    frames = []
    for key in keys:
        frame = pd.read_parquet(path(key)).loc[:, list(types)]
        for k, t in types.items():
            if t in text_types:
                frame[k] = frame[k].astype("string")
        frames.append(frame)
    data = pd.concat(frames, ignore_index=True)
    for k in types:
        if data[k].dtype.kind == "f" and any(
            f[k].dtype.kind in "iu" and ((f[k] > 2**53) | (f[k] < -(2**53))).any()
            for f in frames
        ):
            raise Problem(
                "PRECISION",
                f"「{k}」合并后可能丢失整数精度。",
                "请统一为文本后再合并。",
            )
    duplicate = data.duplicated()
    total = len(data)
    if q.get("dedup") is True:
        data = data.loc[~duplicate]
    if q.get("confirm") is not True:
        return dict(
            total=total,
            duplicates=int(duplicate.sum()),
            rows=len(data),
            fields=types,
            preview=json.loads(
                data.head(10).to_json(orient="records", date_format="iso")
            ),
        )
    name = derived_name(q)
    return register(
        data.reset_index(drop=True),
        name.strip(),
        parent=keys[0],
        parents=keys,
        types=types,
        mergeRemoved=total - len(data),
        **(dict(source=sources[0], sources=sources) if sources else {}),
    )


def derived_name(q):
    name = q.get("name")
    if (
        not isinstance(name, str)
        or not 1 <= len(name.strip()) <= 80
        or re.search(r'[\\/:*?"<>|\x00-\x1f]', name)
        or name.strip() in (".", "..")
    ):
        raise Problem(
            "NAME", "请输入有效的新数据集名称。", "名称长度为 1 至 80 个字符。"
        )
    if any(
        r["name"].strip().casefold() == name.strip().casefold()
        for r in records("dataset")
    ):
        raise Problem("NAME", "已有同名数据集，请换一个名称。", "可增加日期或版本号。")
    return name.strip()


@api.post("/datasets/join")
def join_tables(q: dict):
    a, b = q.get("left"), q.get("right")
    x, y = q.get("x"), q.get("y")
    how = q.get("how")
    if (
        not all(isinstance(v, str) and v for v in (a, b, x, y))
        or a == b
        or how not in ("inner", "left")
    ):
        raise Problem("JOIN", "请选择两张不同表的关联字段。", "请选择内连接或左连接。")
    left, right = get("dataset", a), get("dataset", b)
    types = [{f["name"]: f["type"] for f in t["fields"]} for t in (left, right)]
    if x not in types[0] or y not in types[1]:
        raise Problem("JOIN", "无效关联字段。", "请重新选择。")
    width = sum(map(len, types))
    if (left["rows"] + right["rows"]) * width > 10000000:
        raise Problem("SIZE", "输入表过大。", "请先精简数据。")
    lhs, r = read(a), read(b)
    r = r[r[y].notna()].copy()
    if r[y].duplicated().any():
        raise Problem(
            "JOIN",
            "右表关联键有重复，可能造成行数膨胀。",
            "请将唯一键表放在右侧，或先汇总右表。",
        )
    used = set(lhs.columns)
    mapping = {}
    for col in r:
        name = col
        while name in used:
            name = "右表_" + name
        used.add(name)
        mapping[col] = name
    hit = int(lhs[x].isin(r[y]).sum())
    if hit == 0:
        raise Problem(
            "JOIN", "两列没有相同的非空键。", "请核对数据类型、前导零和空格。"
        )
    out = lhs.merge(
        r.rename(columns=mapping),
        left_on=x,
        right_on=mapping[y],
        how=how,
        validate="many_to_one",
    )
    if q.get("confirm") is not True:
        return dict(
            hit=hit,
            miss=len(lhs) - hit,
            rows=len(out),
            preview=json.loads(
                out.head(10).to_json(orient="records", date_format="iso")
            ),
        )
    src = []
    for t in (left, right):
        for v in t.get("sources") or ([t["source"]] if t.get("source") else []):
            if v not in src:
                src.append(v)
    return register(
        out,
        derived_name(q),
        parent=a,
        parents=[a, b],
        joined=dict(x=x, y=y, how=how, hit=hit),
        types={**types[0], **{mapping[k]: v for k, v in types[1].items()}},
        **(dict(source=src[0], sources=src) if src else {}),
    )


@api.post("/datasets/{key}/drill")
def drill(key: str, q: dict):
    field, label = q.get("field"), q.get("label")
    if field not in [f["name"] for f in schema(key)] or not isinstance(label, str):
        raise Problem("FIELD", "分组无效。", "请重新选择。")
    df = read(key)
    text = df[field].astype("string").str.removesuffix(" 00:00:00").fillna("空值")
    subset = df[text.eq(label)]
    return dict(count=len(subset), rows=sample(subset))


api.post("/workflows/graph")(pipeline.execute)
api.include_router(power.router)
app.include_router(api)

