"""Read-only exploratory statistics and small deterministic numeric models."""

import numpy as np
import pandas as pd
from ingest import Problem


def rounded(x):
    return round(float(x), 5) if np.isfinite(x) else None


def numbers(df, names):
    return (
        df[names]
        .apply(pd.to_numeric, errors="coerce")
        .replace([np.inf, -np.inf], np.nan)
    )


def explore(frame, names, meta):
    n = len(frame)
    stats, pairs, issues = [], [], []

    def flag(mask, field, label):
        ids = np.flatnonzero(mask)
        if len(ids):
            issues.append(
                {
                    "字段": field,
                    "问题": label,
                    "数量": len(ids),
                    "数据行号（前 10 个）": "、".join(str(i + 1) for i in ids[:10]),
                }
            )

    flag(
        frame.duplicated(),
        "整行",
        "重复",
    )
    for col in frame:
        flag(frame[col].isna(), col, "缺失")
    cols = numbers(frame, names[:24])
    for name, x in cols.items():
        v = x.dropna()
        if v.empty:
            continue
        q1, median, q3 = v.quantile([0.25, 0.5, 0.75])
        margin = 1.5 * (q3 - q1)
        mask = (
            ((x < q1 - margin) | (x > q3 + margin))
            if margin > 0 and len(v) >= 8
            else None
        )
        if mask is not None:
            flag(mask, name, "潜在异常")
        stats.append(
            {
                "字段": name,
                "有效数": len(v),
                "均值": rounded(v.mean()),
                "中位数": rounded(median),
                "最小值": rounded(v.min()),
                "最大值": rounded(v.max()),
                "潜在异常": int(mask.sum()) if mask is not None else None,
            }
        )
    corr = cols.corr(min_periods=10)
    for i, a in enumerate(cols):
        for b in cols.columns[:i]:
            value = rounded(corr.loc[a, b])
            if value is not None:
                pairs.append(
                    {
                        "字段一": b,
                        "字段二": a,
                        "相关系数": value,
                        "共同有效行": int((cols[a].notna() & cols[b].notna()).sum()),
                    }
                )
    pairs.sort(key=lambda x: -abs(x["相关系数"]))
    rows = meta["rows"]
    missing = meta["missing"] / max(1, rows * len(meta["fields"]))
    duplicates = meta["duplicates"] / max(1, rows)
    return dict(
        score=round(100 * (1 - missing) * (1 - duplicates), 2) if rows else None,
        missing=meta["missing"],
        duplicates=meta["duplicates"],
        rows=rows,
        inspected=n,
        numeric=len(cols.columns),
        stats=stats,
        pairs=pairs[:15],
        issues=issues,
        constants=[f["name"] for f in meta["fields"] if f["unique"] <= 1],
    )


def model(df, fields, kind, k=3):
    x = numbers(df, fields).dropna().to_numpy(dtype=float)
    n = len(x)
    if n < 30 or not np.isfinite(x).all() or np.any(x.std(axis=0) == 0):
        raise Problem(
            "SAMPLE",
            "需要至少 30 条完整数值记录，且字段不能为常量。",
            "请换用其他字段或先处理缺失值。",
        )
    if kind == "regression":
        a, b = x.T
        test, train = np.split(
            np.random.default_rng(42).permutation(n), [round(n * 0.2)]
        )
        if not a[train].std():
            raise Problem("SAMPLE", "训练集自变量为常量。", "请选择其他字段。")
        slope, offset = np.polyfit(a[train], b[train], 1)
        y = b[test]
        pred = a[test] * slope + offset
        return dict(
            n=n,
            train=len(train),
            test=len(test),
            slope=rounded(slope),
            offset=rounded(offset),
            mae=rounded(abs(y - pred).mean()),
            base=rounded(abs(y - np.median(b[train])).mean()),
            r2=rounded(1 - ((y - pred) ** 2).sum() / ((y - y.mean()) ** 2).sum())
            if y.std()
            else None,
            rows=[
                {
                    "实际值": rounded(v),
                    "预测值": rounded(w),
                    "误差（预测－实际）": rounded(w - v),
                }
                for v, w in zip(y[:50], pred[:50])
            ],
        )
    if type(k) is not int or not 2 <= k <= 6 or len(np.unique(x, axis=0)) < k:
        raise Problem(
            "CLUSTER", "分群数需要在 2–6 之间且不超过不同记录数。", "请减少分群数。"
        )
    z = (x - x.mean(axis=0)) / x.std(axis=0)
    centers = [z[0]]
    while len(centers) < k:
        dist = np.min([((z - c) ** 2).sum(axis=1) for c in centers], axis=0)
        centers.append(z[dist.argmax()])
    for _ in range(60):
        labels = np.argmin([((z - c) ** 2).sum(axis=1) for c in centers], axis=0)
        new = [
            z[labels == i].mean(axis=0) if (labels == i).any() else centers[i]
            for i in range(k)
        ]
        if np.allclose(new, centers):
            break
        centers = new
    rows = []
    for i in range(k):
        part = x[labels == i]
        if len(part):
            rows.append(
                {
                    "分群": f"群组 {i + 1}",
                    "记录数": len(part),
                    "占比": f"{len(part) / n:.1%}",
                    **{
                        f + "均值": rounded(v)
                        for f, v in zip(fields, part.mean(axis=0))
                    },
                }
            )
    return dict(n=n, rows=rows)
