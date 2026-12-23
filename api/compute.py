import json
from core import (
    cluster,
    os,
    path,
    get,
    read,
    pd,
    np,
    records,
    db,
    items,
    time,
    save,
    register,
)
from functools import lru_cache
from collections import Counter
from threading import Thread
from summary import analysis_summary


@lru_cache
def session():
    from pyspark.sql import SparkSession

    return (
        SparkSession.builder.master(os.environ["SPARK_MASTER"])
        .appName("DataFlow")
        .config("spark.driver.host", "worker")
        .config("spark.sql.shuffle.partitions", 4)
        .getOrCreate()
    )


def analyze(q):
    key, x, y, op = q["dataset"], q["x"], q.get("y"), q["op"]
    fields = {a["name"]: a["type"] for a in get("dataset", key)["fields"]}
    if x not in fields or op not in ("count", "sum", "avg", "min", "max", "corr"):
        raise ValueError("无效维度或计算方式")
    if op != "count" and fields.get(y) != "数值":
        raise ValueError("需要数值指标")
    if op == "corr" and fields[x] != "数值":
        raise ValueError("相关性需要两个数值字段")
    limit = max(1, min(200, int(q.get("limit", 10))))
    asc = q.get("sort") == "asc"
    chronological = q.get("sort") == "x"
    match = q.get("filter", "")
    if cluster:
        import pyspark.sql.functions as F

        d = session().read.parquet(str(path(key)))
        # Alias every input column before referencing names with punctuation.
        names = {name: f"c{i}" for i, name in enumerate(d.columns)}
        d = d.toDF(*names.values())
        a = F.col(names[x])
        if match:
            d = d.where(a.cast("string").contains(match))
        if op == "corr":
            pairs = [
                (
                    "Pearson",
                    d.na.drop(subset=[names[x], names[y]]).corr(names[x], names[y]),
                )
            ]
        else:
            metric = F.count("*") if op == "count" else getattr(F, op)(F.col(names[y]))
            r = d.groupBy(a.alias("dimension")).agg(metric.alias("v"))
            r = r.orderBy(
                "dimension" if chronological else "v", ascending=chronological or asc
            )
            pairs = r.limit(limit).collect()
    else:
        d = read(key)
        if match:
            d = d[d[x].astype(str).str.contains(match, regex=False)]
        if op == "corr":
            pairs = [("Pearson", d[x].corr(d[y]))]
        else:
            g = d.groupby(x, dropna=False, observed=True)
            v = g.size() if op == "count" else g[y].agg("mean" if op == "avg" else op)
            pairs = (
                (v.sort_index() if chronological else v.sort_values(ascending=asc))
                .head(limit)
                .items()
            )
    return [
        dict(
            label="空值" if pd.isna(k) else str(k).removesuffix(" 00:00:00"),
            value=round(float(v), 4) if pd.notna(v) and np.isfinite(float(v)) else None,
        )
        for k, v in pairs
    ]


def clean(q):
    key = q["dataset"]
    d = read(key)
    before = len(d)
    filled = clipped = 0
    if q.get("dedup"):
        d = d.drop_duplicates()
    unique = len(d)
    if q.get("null") == "drop":
        d = d.dropna()
    for k in d.select_dtypes("number"):
        if not q.get("clip") and (q.get("null") != "mean" or not d[k].isna().any()):
            continue
        a = d[k].astype(float)
        if q.get("null") == "mean":
            missing = int(a.isna().sum())
            a = a.fillna(a.mean())
            filled += missing - int(a.isna().sum())
        if q.get("clip"):
            low, high = a.quantile([0.25, 0.75])
            span = 1.5 * (high - low)
            clipped += int(((a < low - span) | (a > high + span)).sum())
            a = a.clip(low - span, high + span)
        d[k] = a
    if d.empty:
        raise ValueError("清洗后数据为空")
    note = f"原始 {before:,} 行，删除重复 {before - unique:,} 行、含缺失值 {unique - len(d):,} 行，保留 {len(d):,} 行。均值填补 {filled:,} 个值，截尾调整 {clipped:,} 个值。剩余缺失 {int(d.isna().sum().sum()):,} 个。"
    return register(d, "清洗_" + get("dataset", key)["name"], key, cleaning=note)["id"]


def process(job):
    try:
        q = job["query"]
        job["result"] = clean(q) if job["kind"] == "清洗" else analyze(q)
        job["summary"] = (
            get("dataset", job["result"])["cleaning"]
            if job["kind"] == "清洗"
            else analysis_summary(q, job["result"])
        )
        job["status"] = "已完成"
    except Exception as e:
        job.update(status="失败", error=str(e)[:600])
    job["seconds"] = round(time.time() - job["start"], 3)
    save("job", job, job["id"])


def flink_ready():
    import httpx

    try:
        jobs = httpx.get("http://flink-jobmanager:8081/jobs/overview", timeout=3).json()
        return any(
            j["state"] == "RUNNING" and j["tasks"]["running"] == j["tasks"]["total"] > 0
            for j in jobs["jobs"]
        )
    except (httpx.HTTPError, KeyError, ValueError):
        return False


def wait_flink():
    for _ in range(120):
        if flink_ready():
            time.sleep(3)
            return
        time.sleep(2)
    raise TimeoutError("Flink SQL 未就绪，请检查 flink-submit 日志")


def replay_plan(frame, s):
    """Return ordered categories and exclusive endpoints for each playback second."""
    mode = s.get("mode", "fixed")
    values = frame[s["field"]].astype("string").fillna("未填写")
    if s.get("topic"):
        from news import classify

        summaries = (
            frame["简介"].fillna("").astype(str)
            if "简介" in frame
            else [""] * len(values)
        )
        values = pd.Series(
            [classify(t, brief)[0] for t, brief in zip(values, summaries)],
            index=frame.index,
        )
    if values.empty:
        raise ValueError("数据集没有记录")
    seconds = s.get("duration", 60)
    clock = []
    if mode == "timeline":
        raw = frame[s["timeField"]].astype("string").str.strip()
        dates = pd.to_datetime(raw, format="mixed", errors="coerce", utc=True)
        zoned = raw.str.contains(
            r"(?:[T ]\d{2}:\d{2}.*(?:Z|[+-]\d{2}:?\d{2}))$", na=False
        )
        dates.loc[zoned] += pd.Timedelta(hours=8)
        for digits, unit in [(10, "s"), (13, "ms")]:
            mask = raw.str.fullmatch(r"\d{%d}" % digits, na=False)
            if mask.any():
                dates.loc[mask] = pd.to_datetime(
                    pd.to_numeric(raw[mask]), unit=unit, utc=True, errors="coerce"
                )
                dates.loc[mask] = dates.loc[mask] + pd.Timedelta(hours=8)
        dates = dates.dropna().sort_values(kind="stable")
        s["skipped"] = len(raw) - len(dates)
        if dates.empty or dates.iloc[0] == dates.iloc[-1]:
            raise ValueError(
                "该列不足两个不同的有效时间，请更换时间字段或使用均匀演示。"
            )
        values = values.loc[dates.index]
        start, end = dates.iloc[0], dates.iloc[-1]
        edges = pd.date_range(start, end, periods=seconds + 1)
        stops = dates.searchsorted(edges[1:], side="left")
        stops[-1] = len(values)
        clock = [t.strftime("%Y-%m-%d %H:%M:%S") for t in edges]
        s.update(firstTime=clock[0], lastTime=clock[-1])
    elif mode == "uniform":
        stops = (np.arange(1, seconds + 1) * len(values)) // seconds
    else:
        stops = None
    s["size"] = len(values)
    return values.tolist(), stops, clock


def replay_batches(values, stops, clock, s):
    cycle = 0
    while True:
        cycle += 1
        if stops is None:
            idx = s["total"] % len(values)
            size = s["rate"] if s["loop"] else min(s["rate"], len(values) - idx)
            yield [values[(idx + i) % len(values)] for i in range(size)]
            if not s["loop"] and idx + size >= len(values):
                return
            continue
        pos = 0
        for i, stop in enumerate(stops):
            s.update(cycle=cycle, tick=i + 1)
            if clock:
                s.update(cursor=clock[i], until=clock[i + 1])
            while stop - pos > 10000:
                yield values[pos : pos + 10000]
                pos += 10000
            yield values[pos:stop]
            pos = stop
        if not s["loop"]:
            return


def replay(s):
    sid = s["id"]
    producer = None
    try:
        frame = read(s["dataset"]).reset_index(drop=True)
        values, stops, clock = replay_plan(frame, s)
        del frame
        batches = replay_batches(values, stops, clock, s)
        if cluster:
            from kafka import KafkaProducer

            wait_flink()
            producer = KafkaProducer(bootstrap_servers="kafka:9092", acks="all")
        counts = Counter()
        cumulative = Counter()
        numeric_total, numeric_n = 0.0, 0
        start = time.monotonic()
        while True:
            state = get("control", "c" + sid)["state"]
            if state == "停止":
                break
            if state == "暂停":
                time.sleep(0.25)
                start = time.monotonic()
                continue
            chunk = next(batches, None)
            if chunk is None:
                break
            final = (
                not s["loop"]
                and s["total"] + len(chunk) >= len(values)
                and (stops is None or s["tick"] == len(stops))
            )
            if producer:
                futures = [
                    producer.send(
                        "flow-in", json.dumps(dict(sid=sid, category=v)).encode()
                    )
                    for v in chunk
                ]
                for f in futures:
                    f.get(timeout=20)
            else:
                counts.update(chunk)
                if (s.get("elapsed", 0) + 1) % 5 == 0 or final:
                    s["ranking"] = counts.most_common(10)
                    s["window"] = sum(counts.values())
                    counts.clear()
            cumulative.update(chunk)
            s["cumulative"] = cumulative.most_common(10)
            # Display source-side metrics separately from the Flink processing window.
            if s.get("numeric"):
                for value in chunk:
                    try:
                        num = float(value)
                    except ValueError:
                        continue
                    if np.isfinite(num) and np.isfinite(numeric_total + num):
                        numeric_total += num
                        numeric_n += 1
                s.update(numericTotal=numeric_total, numericCount=numeric_n)
            if s.get("positive") is not None:
                n = sum(cumulative.values()) - cumulative["未填写"]
                ratio = round(cumulative[s["positive"]] * 100 / n, 2) if n else None
                s.setdefault("rates", []).append(ratio)
                s["rates"] = s["rates"][-600:]
            s["elapsed"] = s.get("elapsed", 0) + 1
            s["total"] += len(chunk)
            s["history"].append(len(chunk))
            s["history"] = s["history"][-600:]
            if clock:
                s.setdefault("intervals", []).append([s["cursor"], s["until"]])
                s["intervals"] = s["intervals"][-600:]
            save("stream", s, sid)
            time.sleep(max(0, 1 - (time.monotonic() - start)))
            start = time.monotonic()
            if final:
                break
        s["done"] = True
    except Exception as e:
        s.update(done=True, error=str(e)[:400])
    finally:
        save("stream", s, sid)
        if producer:
            producer.close()


def consume():
    from kafka import KafkaConsumer

    while True:
        try:
            for m in KafkaConsumer(
                "flow-out",
                bootstrap_servers="kafka:9092",
                group_id="flow-dashboard",
                auto_offset_reset="earliest",
            ):
                v = json.loads(m.value)
                sid = v["sid"]
                rows = records("window", "w" + sid)
                w = rows[0] if rows else {}
                if v["ts"] < w.get("ts", ""):
                    continue
                if v["ts"] != w.get("ts"):
                    w = dict(ts=v["ts"], counts={})
                w["counts"][v["category"]] = v["n"]
                put("window", "w" + sid, w)
        except Exception as e:
            print(e, flush=True)
            time.sleep(4)


def put(kind, key, data):
    # Independent control and window rows avoid races with producer updates.
    with db.begin() as c:
        if not c.execute(
            items.update().where(items.c.id == key).values(data=data)
        ).rowcount:
            c.execute(
                items.insert().values(id=key, kind=kind, stamp=time.time(), data=data)
            )


def batch_loop():
    while True:
        jobs = [j for j in records("job") if j["status"] == "排队中"]
        if jobs:
            j = jobs[-1]
            j.update(status="运行中", start=time.time())
            save("job", j, j["id"])
            process(j)
        time.sleep(0.5)


def run():
    for j in records("job"):
        if j["status"] == "运行中":
            j.update(status="失败", error="计算进程重启，请重新提交")
            save("job", j, j["id"])
    for s in records("stream"):
        if s.get("started") and not s.get("done"):
            s.update(done=True, error="回放进程已重启")
            save("stream", s, s["id"])
    Thread(target=batch_loop, daemon=True).start()
    if cluster:
        Thread(target=consume, daemon=True).start()
    while True:
        for s in records("stream"):
            if not s.get("started") and records("control", "c" + s["id"]):
                s["started"] = True
                save("stream", s, s["id"])
                Thread(target=replay, args=(s,), daemon=True).start()
        time.sleep(0.5)


if __name__ == "__main__":
    run()
