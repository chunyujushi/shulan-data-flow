"""Binary CART with train-only imputation and stratified holdout."""

import re
import numpy as np
import pandas as pd
from ingest import Problem


def labels(status):
    status = status.astype("string").str.strip().str.lower()
    lost = status.isin(["流失", "已流失", "是", "1", "1.0", "yes", "true", "churned"])
    keep = status.isin(
        ["留存", "未流失", "在籍", "否", "0", "0.0", "no", "false", "retained"]
    )
    return status, lost, keep


def outcomes(values, positive=None):
    if positive is None:
        return labels(values)
    status = values.astype("string").str.strip().replace("", pd.NA)
    if status.nunique() != 2 or positive not in status.dropna().unique():
        raise Problem(
            "BINARY", "目标字段需要两个有效取值。", "请选择二分类字段和关注类别。"
        )
    lost = status.eq(positive).fillna(False)
    return status, lost, status.notna() & ~lost


def fit(data, target, features, depth, positive=None, ensemble=False):
    status, lost, keep = outcomes(data[target], positive)
    valid = lost | keep
    data = data.loc[valid].reset_index(drop=True)
    y = lost[valid].to_numpy(dtype=int)
    if len(y) < 50 or min(sum(y), len(y) - sum(y)) < 10:
        raise Problem(
            "SAMPLE",
            "至少需要 50 条有效记录，两类各至少 10 条。",
            "请使用更完整的样本。",
        )
    rng = np.random.default_rng(42)
    train = []
    test = []
    for label in (0, 1):
        ids = rng.permutation(np.flatnonzero(y == label))
        k = round(len(ids) * 0.2)
        train.extend(ids[k:])
        test.extend(ids[:k])
    train, test = np.array(train), np.array(test)
    cols = {}
    imputed = []
    filtered = {}
    for name, kind in features.items():
        col = data[name]
        if kind == "数值":
            col = pd.to_numeric(col, errors="coerce").replace([np.inf, -np.inf], np.nan)
        else:
            col = col.astype("string").str.strip().replace("", pd.NA)
        sample = col.iloc[train]
        if sample.isna().mean() >= 0.9:
            filtered[name] = "训练集缺失率至少 90%"
            continue
        if sample.nunique() < 2:
            filtered[name] = "有效值没有变化"
            continue
        if kind == "数值":
            x = col.to_numpy(dtype=float, na_value=np.nan, copy=True)
            if np.isnan(x).any():
                imputed.append(name)
                x[np.isnan(x)] = np.nanmedian(x[train])
        else:
            if (
                sample.nunique() > 16
                or sample.str.contains(r"@|\d{8}|https?://|.{31}").any()
            ):
                filtered[name] = "类别过多、长文本或疑似标识"
                continue
            x = col.fillna("未填写").to_numpy(dtype=str)
        duplicate = next(
            (
                k
                for k, v in cols.items()
                if v.dtype.kind == x.dtype.kind and np.array_equal(v[train], x[train])
            ),
            None,
        )
        if duplicate is not None:
            filtered[name] = f"与「{duplicate}」训练值重复"
            continue
        if np.array_equal(
            x[train].astype(str), status.iloc[train].to_numpy(dtype=str)
        ) or (
            kind == "数值"
            and np.array_equal(
                x[train],
                pd.to_numeric(status.iloc[train], errors="coerce").to_numpy(
                    dtype=float, na_value=np.nan
                ),
            )
        ):
            filtered[name] = "与目标字段取值相同"
            continue
        cols[name] = x
    imputed = [k for k in imputed if k in cols]
    minimum = max(10, int(np.ceil(len(train) * 0.04)))
    scores = dict.fromkeys(cols, 0.0)
    probability = np.zeros(len(y))
    pred = np.zeros(len(y), dtype=int)

    def grow(ids, hold, level, bounds, condition):
        n = len(ids)
        total = int(y[ids].sum())
        node = dict(
            n=n,
            lost=total,
            condition=condition,
            validationN=len(hold),
            validationPositive=int(y[hold].sum()),
        )
        best = 0.0
        split = None
        if level < depth and n >= 2 * minimum and 0 < total < n:
            for name, x in cols.items():
                a = x[ids]
                # Binary categorical CART: order levels by local training event rate.
                if x.dtype.kind == "U":
                    keys, codes = np.unique(a, return_inverse=True)
                    order = np.argsort(
                        np.bincount(codes, weights=y[ids]) / np.bincount(codes)
                    )
                    a = np.argsort(order)[codes]
                idx = np.argsort(a)
                v = a[idx]
                cuts = np.flatnonzero(v[:-1] != v[1:]) + 1
                cuts = cuts[(cuts >= minimum) & (cuts <= n - minimum)]
                if not len(cuts):
                    continue
                left = np.cumsum(y[ids[idx]])[cuts - 1]
                gains = 2 * (
                    left**2 / cuts + (total - left) ** 2 / (n - cuts) - total**2 / n
                )
                j = int(np.argmax(gains))
                if gains[j] <= best + 1e-9:
                    continue
                best = float(gains[j])
                k = cuts[j]
                if x.dtype.kind == "U":
                    values = keys[order[: int(v[k])]]
                    mask = np.isin(x, values)
                    rule = "属于 " + "、".join(values.tolist())
                    rest = keys[order[int(v[k]) :]]
                    branches = [
                        (bounds, name + " · " + "、".join(group.tolist()))
                        for group in (values, rest)
                    ]
                else:
                    threshold = float(v[k - 1] / 2 + v[k] / 2)
                    if not v[k - 1] <= threshold < v[k]:
                        threshold = float(v[k - 1])
                    mask = x <= threshold
                    rule = "≤ " + str(threshold)
                    lower, upper = bounds.get(name, (None, None))
                    integer_age = name.lower() in ("年龄", "age") and np.all(
                        x == np.floor(x)
                    )
                    branches = []
                    for low, high in [(lower, threshold), (threshold, upper)]:
                        if integer_age:
                            a = int(np.floor(low)) + 1 if low is not None else None
                            b = int(np.floor(high)) if high is not None else None
                            label = (
                                f"{b} 岁及以下"
                                if a is None
                                else f"{a} 岁及以上"
                                if b is None
                                else f"{a}–{b} 岁"
                            )
                            label = name + " · " + label
                        else:
                            label = (
                                (f"{low} < " if low is not None else "")
                                + name
                                + (f" ≤ {high}" if high is not None else "")
                            )
                            if high is None:
                                label = f"{name} > {low}"
                        branches.append(({**bounds, name: (low, high)}, label))
                split = name, rule, mask, branches
        if split is None:
            probability[hold] = total / n
            pred[hold] = int(total > n / 2)
            return node
        name, rule, mask, branches = split
        scores[name] += best
        node.update(
            field=name,
            rule=rule,
            children=[
                grow(
                    ids[mask[ids] == side], hold[mask[hold] == side], level + 1, *branch
                )
                for side, branch in zip((True, False), branches)
            ],
        )
        return node

    root = grow(train, test, 0, {}, "全部训练样本")
    truth = y[test]
    scores_test = probability[test]
    roc = [[0.0, 0.0]]
    for threshold in np.unique(scores_test)[::-1]:
        above = scores_test >= threshold
        roc.append([float(above[truth == 0].mean()), float(above[truth == 1].mean())])
    auc = sum((b[0] - a[0]) * (b[1] + a[1]) / 2 for a, b in zip(roc, roc[1:]))
    matrix = np.bincount(truth * 2 + pred[test], minlength=4).reshape(2, 2).tolist()
    comparison = None
    if ensemble and cols:
        # Keep the displayed CART independent of the bootstrap models.
        original_pred, original_scores = pred, scores
        votes = np.zeros(len(test), dtype=int)
        trees = 15
        for _ in range(trees):
            pred = np.zeros(len(y), dtype=int)
            scores = dict.fromkeys(cols, 0.0)
            grow(rng.choice(train, size=len(train), replace=True), test, 0, {}, "")
            votes += pred[test]
        majority = votes > trees / 2
        comparison = dict(
            trees=trees,
            accuracy=float((majority == y[test]).mean()),
            recall=float(majority[y[test] == 1].mean()),
        )
        pred, scores = original_pred, original_scores
    weight = sum(scores.values())
    return dict(
        root=root,
        evaluation=dict(matrix=matrix, roc=roc, auc=auc),
        filtered=filtered,
        ensemble=comparison,
        excluded=int((~valid).sum()),
        minimum=minimum,
        imputed=imputed,
        test=len(test),
        accuracy=float((pred[test] == y[test]).mean()),
        baseline=float((y[test] == int(y[train].mean() > 0.5)).mean()),
        recall=float(pred[test[y[test] == 1]].mean()),
        importance=[
            dict(name=k, share=v / weight if weight else 0)
            for k, v in sorted(scores.items(), key=lambda t: -t[1])
        ],
    )


def allowed(name):
    return not re.search(
        "流失|留存|churn|retention|编号|id$|手机号?|电话|姓名|住址|地址|证件|账号|邮箱|性别|sex|gender|户口|婚姻",
        name,
        re.I,
    )
