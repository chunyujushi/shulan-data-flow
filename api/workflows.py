"""Ordered, non-destructive table transforms and opt-in template refresh."""

import json
import threading
import time
import httpx
import pandas as pd
from fastapi import APIRouter
from core import get, read, register, save, records, profile
from ingest import convert, Problem
from sources import resolve
from collector import collect
from summary import quality_summary

router = APIRouter()
lock = threading.Lock()
steps = {
    "dedup": "删除重复行",
    "drop": "删除缺失行",
    "mean": "均值填补",
    "clip": "四分位距截尾",
}


def transform(df, action):
    df = df.copy()
    if action == "dedup":
        df = df.drop_duplicates().copy()
    elif action == "drop":
        df = df.dropna().copy()
    else:
        for col in df.select_dtypes("number"):
            x = df[col].astype(float)
            if action == "mean":
                if x.isna().any():
                    df[col] = x.fillna(x.mean())
            else:
                a, b = x.quantile([0.25, 0.75])
                if b > a:
                    df[col] = x.clip(a - 1.5 * (b - a), b + 1.5 * (b - a))
    if df.empty:
        raise Problem(
            "EMPTY", "当前流程会移除全部记录。", "请调整节点顺序或移除删除节点。"
        )
    return df


@router.post("/workflows/run")
def run(q: dict):
    key = q["dataset"]
    meta = get("dataset", key)
    actions = q["steps"]
    if (
        not isinstance(actions, list)
        or len(actions) > 4
        or not all(isinstance(k, str) and k in steps for k in actions)
        or len(set(actions)) != len(actions)
    ):
        raise Problem("STEPS", "流程节点无效。", "请检查步骤。")
    if meta["rows"] * len(meta["fields"]) > 10000000:
        raise Problem("SIZE", "流程输入超过 1000 万个单元格。", "请分批处理。")
    df = read(key)
    trace = []

    def record(label):
        trace.append(
            {
                "节点": label,
                "行数": len(df),
                "缺失值": int(df.isna().sum().sum()),
                "重复行": int(df.duplicated().sum()),
            }
        )

    record("读取数据")
    for action in actions:
        df = transform(df, action)
        record(steps[action])
    info = profile(df)
    summary = quality_summary(info)
    lines = [
        meta["name"] + " · 数据处理报告",
        summary,
        *[" · ".join(f"{k} {v}" for k, v in r.items()) for r in trace],
    ]
    for f in info["fields"]:
        lines.append(f"{f['name']} · 不同值 {f['unique']} · 缺失 {f['null']}")
    if q.get("confirm") is True and actions:
        return register(
            df.reset_index(drop=True),
            "流程_" + meta["name"],
            key,
            workflow=actions,
            cleaning=summary,
        )
    return dict(
        trace=trace,
        summary=summary,
        report="\n\n".join(lines),
        preview=json.loads(df.head(10).to_json(orient="records", date_format="iso")),
    )


def template(key):
    d = get("dataset", key)
    src = d.get("source")
    if (
        not src
        or src.get("id") not in ("demo", "worldbank", "usgs", "books")
        or d.get("parent")
        or not src.get("mapping")
        or src.get("pagination")
        or resolve(src["url"])["id"] != src["id"]
    ):
        raise Problem(
            "SOURCE", "定时更新仅支持单页模板原表。", "请使用已确认保存的模板数据。"
        )
    return d


@router.get("/refresh-plans")
def plans():
    return records("refresh_plan")


@router.post("/refresh-plans")
def configure(q: dict):
    key = q["dataset"]
    with lock:
        old = next((p for p in plans() if p["dataset"] == key), {})
        if q.get("enabled") is not True:
            if not old:
                return {}
            old.update(enabled=False, status="已停用")
            return save("refresh_plan", old, old["id"])
        template(key)
        hours = q.get("hours")
        if hours not in (6, 12, 24) or q.get("confirmed") is not True:
            raise Problem(
                "PLAN", "请确认周期和定时采集权限。", "可选每 6、12 或 24 小时。"
            )
        return save(
            "refresh_plan",
            dict(
                dataset=key,
                latest=old.get("latest", key),
                enabled=True,
                hours=hours,
                due=int(time.time() + hours * 3600),
                status="等待执行",
            ),
            old.get("id"),
        )


def refresh(plan):
    base = template(plan["dataset"])
    src = base["source"]
    if src["id"] == "demo":
        data = collect(src["url"])
    else:
        reply = httpx.post(
            "http://collector:8099/collect",
            json=dict(url=src["url"], pages=1),
            timeout=50,
            trust_env=False,
        )
        reply.raise_for_status()
        data = reply.json()
    if "error" in data:
        raise ValueError(data["error"]["detail"])
    new = pd.DataFrame(data["rows"])
    fields = src["mapping"]
    if "时间（UTC）" in new:
        new["时间（UTC）"] = pd.to_datetime(new["时间（UTC）"], errors="raise")
    new = new[[f["key"] for f in fields]]
    new = convert(new, {f["key"]: f["type"] for f in fields if f.get("type")})
    new.columns = [f["name"] for f in fields]
    prev = read(plan["latest"])
    if list(new) != list(prev) or (len(prev) + len(new)) * len(new.columns) > 10000000:
        raise ValueError("结构变化或超过容量上限")
    combined = pd.concat([prev, new], ignore_index=True)
    delta = combined.iloc[len(prev) :][~combined.duplicated().iloc[len(prev) :]]
    if len(delta):
        version = register(
            pd.concat([prev, delta], ignore_index=True),
            "增量_" + base["name"],
            base["id"],
            refreshOf=plan["latest"],
        )
        plan["latest"] = version["id"]
    plan.update(
        status=f"上次新增 {len(delta)} 行", due=int(time.time() + plan["hours"] * 3600)
    )


def scheduler():
    while True:
        time.sleep(30)
        try:
            for p in plans():
                if p["enabled"] and p["due"] <= time.time():
                    with lock:
                        plan = get("refresh_plan", p["id"])
                        if not plan["enabled"] or plan["due"] > time.time():
                            continue
                        try:
                            refresh(plan)
                        except Exception as e:
                            plan.update(
                                enabled=False,
                                status="已暂停，请核查来源或字段：" + str(e)[:120],
                            )
                        save("refresh_plan", plan, plan["id"])
        except Exception:
            import logging

            logging.exception("Scheduled update failed")
