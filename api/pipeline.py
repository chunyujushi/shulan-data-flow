"""Bounded, read-only DAG executor. Never evaluates expressions from the client."""

import json
import re
from graphlib import TopologicalSorter, CycleError
import httpx
import pandas as pd
import numpy as np
from core import get, read
from workflows import transform, steps
from sources import resolve, DEMO, Denied
from collector import collect
from ingest import Problem

sources = {"dataset", "collect"}
kinds = sources | set(steps) | {"union", "filter", "group", "plot"}
ops = {"count", "sum", "mean", "min", "max"}


def fail(reason):
    raise Problem("GRAPH", reason, "请检查连线和节点参数。")


def validate(q):
    nodes, edges = q.get("nodes"), q.get("edges")
    if (
        not isinstance(nodes, list)
        or not 1 <= len(nodes) <= 32
        or not isinstance(edges, list)
        or len(edges) > 64
    ):
        fail("请添加 1–32 个节点，连线不超过 64 条。")
    lookup = {}
    for n in nodes:
        if (
            not isinstance(n, dict)
            or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", str(n.get("id", "")))
            or not isinstance(n["id"], str)
            or not isinstance(n.get("kind"), str)
            or n.get("kind") not in kinds
        ):
            fail("节点格式不正确。")
        lookup[n["id"]] = n
    if len(lookup) != len(nodes):
        fail("节点标识不能重复。")
    parents = {k: [] for k in lookup}
    for edge in edges:
        if not isinstance(edge, dict) or not all(
            isinstance(edge.get(x), str) for x in ("source", "target")
        ):
            fail("连线格式不正确。")
        a, b = edge["source"], edge["target"]
        if a not in lookup or b not in lookup or a == b or a in parents[b]:
            fail("存在重复、自连或悬空连线。")
        if lookup[a]["kind"] == "plot" or (lookup[b]["kind"] == "plot") != (
            lookup[a]["kind"] == "group"
        ):
            fail("可视化需要连接分组分析，且只能作为终点。")
        parents[b].append(a)
    for key, n in lookup.items():
        k = n["kind"]
        size = len(parents[key])
        if (k == "union" and size < 2) or (
            k != "union" and size != int(k not in sources)
        ):
            fail(
                f"节点 {key} 的输入数量不正确。合并需要至少两个输入，其他处理节点只能有一个输入。"
            )
        if not all(
            isinstance(n.get(x, ""), str)
            for x in ("dataset", "url", "by", "op", "field", "metric", "grain")
        ):
            fail("节点参数格式不正确。")
        if k == "dataset" and not n.get("dataset"):
            fail("请选择数据集。")
        if k == "group" and n.get("op", "count") not in ops:
            fail("不支持的统计方法。")
        if k == "collect":
            resolve(n.get("url") or DEMO)
        if k == "dataset":
            get("dataset", n["dataset"])
    if sum(n["kind"] == "collect" for n in nodes) > 3:
        fail("每个流程最多三个采集节点。")
    try:
        order = list(TopologicalSorter(parents).static_order())
    except CycleError:
        fail("存在循环连线，请断开回路。")
    return lookup, parents, order


def fetch(n):
    src = resolve(n.get("url") or DEMO)
    if src["id"] == "demo":
        result = collect(DEMO)
    else:
        reply = httpx.post(
            "http://collector:8099/collect",
            json=dict(
                url=src["url"],
                pages=1,
                proof="terms" if n.get("confirmed") is True else "",
            ),
            timeout=55,
            trust_env=False,
        )
        reply.raise_for_status()
        result = reply.json()
    if "error" in result:
        raise ValueError(result["error"]["detail"])
    return pd.DataFrame(result["rows"])


def aggregate(df, n):
    op = n.get("op", "count")
    by = n.get("by")
    if not by:
        choices = [c for c in df if 1 < df[c].nunique() <= 80]
        by = (
            next((c for c in choices if not pd.api.types.is_numeric_dtype(df[c])), None)
            or (choices or [df.columns[0]])[0]
        )
    if by not in df:
        raise ValueError("找不到分组字段，请重新选择。")
    label = df[by].astype("string").fillna("未填写")
    grain = n.get("grain")
    if grain:
        pattern = {"day": "%Y-%m-%d", "month": "%Y-%m", "hour": "%Y-%m-%d %H:00"}.get(
            grain
        )
        if not pattern:
            raise ValueError("时间粒度无效。")
        label = pd.to_datetime(label, errors="coerce").dt.strftime(pattern)
        if label.isna().all():
            raise ValueError("请选择日期或时间字段。")
    if op == "count":
        values = label.value_counts()
    else:
        metric = n.get("metric")
        if metric not in df:
            raise ValueError("请选择数值指标。")
        nums = pd.to_numeric(df[metric], errors="coerce").replace(
            [np.inf, -np.inf], np.nan
        )
        if not nums.notna().any():
            raise ValueError("指标没有有效数值。")
        groups = nums.groupby(label)
        values = groups.sum(min_count=1) if op == "sum" else groups.agg(op)
    values = values.dropna()
    values = values.sort_index() if grain else values.sort_values(ascending=False)
    limit = min(100, max(1, int(n.get("limit", 10))))
    result = values.head(limit).rename_axis("label").reset_index(name="value")
    title = {
        "count": "记录数",
        "mean": "平均值",
        "max": "最大值",
        "min": "最小值",
        "sum": "合计",
    }[op]
    return result, dict(
        dimension=by,
        excluded=int(label.isna().sum()),
        metric=title if op == "count" else n["metric"] + " · " + title,
        groups=len(values),
    )


def execute(q: dict):
    nodes, parents, order = validate(q)
    frames = {}
    results = {}
    remaining = {k: sum(k in v for v in parents.values()) for k in nodes}
    for key in order:
        n = nodes[key]
        k = n["kind"]
        inputs = parents[key]
        extra = {}
        try:
            if any(p not in frames for p in inputs):
                results[key] = dict(error="上游未成功，已跳过。", skipped=True)
                continue
            if k == "dataset":
                info = get("dataset", n["dataset"])
                if info["rows"] * len(info["fields"]) > 10000000:
                    raise ValueError("输入超过一千万个单元格。")
                df = read(n["dataset"])
                extra["dataset"] = n["dataset"]
            elif k == "collect":
                df = fetch(n)
            elif k == "union":
                parts = [frames[p] for p in inputs]
                if any(set(part.columns) != set(parts[0].columns) for part in parts):
                    raise ValueError("合并分支需要字段名称一致。")
                if sum(part.size for part in parts) > 10000000:
                    raise ValueError("合并结果过大。")
                df = pd.concat(parts, ignore_index=True)
            else:
                df = frames[inputs[0]]
                if "dataset" in results[inputs[0]]:
                    extra["dataset"] = results[inputs[0]]["dataset"]
                if k in steps:
                    df = transform(df, k)
                elif k == "filter":
                    col = n.get("field")
                    if col not in df or not n.get("text"):
                        raise ValueError("请设置筛选字段和内容。")
                    df = df[
                        df[col]
                        .astype("string")
                        .str.contains(str(n["text"]), regex=False, na=False)
                    ]
                elif k == "group":
                    df, summary = aggregate(df, n)
                    extra.update(summary)
                elif k == "plot":
                    extra.update(
                        {
                            f: results[inputs[0]][f]
                            for f in ("metric", "dimension", "groups")
                        }
                    )
            if df.empty:
                raise ValueError("没有符合条件的记录。")
            if sum(f.size for f in frames.values()) + df.size > 25000000:
                raise ValueError("并行分支数据量过大，请缩小范围。")
            cols = list(df.columns)
            results[key] = dict(
                count=len(df),
                missing=int(df.isna().sum().sum()),
                columns=cols,
                rows=json.loads(
                    df.iloc[: 100 if k in ("plot", "group") else 8, :30].to_json(
                        orient="records", date_format="iso"
                    )
                ),
                **extra,
            )
            frames[key] = df
        except (Denied, Problem) as exc:
            results[key] = dict(error=exc.body["detail"])
        except httpx.HTTPError:
            results[key] = dict(error="采集服务连接失败，请稍后重试。")
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            results[key] = dict(error=str(exc)[:180])
        finally:
            for p in inputs:
                remaining[p] -= 1
                if not remaining[p]:
                    frames.pop(p, None)
            if not remaining[key]:
                frames.pop(key, None)
    return dict(results=results, order=order)
