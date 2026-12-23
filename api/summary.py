def quality_summary(d):
    total = d["rows"] * len(d["fields"])
    text = f"共 {d['rows']:,} 行、{len(d['fields'])} 列，单元格完整率 {1 - d['missing'] / total:.2%}。"
    if d["missing"]:
        f = max(d["fields"], key=lambda x: x["null"])
        text += f"缺失 {d['missing']:,} 个值，其中「{f['name']}」缺失 {f['null']:,} 个，建议优先核对。"
    if d["duplicates"]:
        text += f"发现 {d['duplicates']:,} 行完全重复，去重前请确认是否代表独立事件。"
    if not d["missing"] and not d["duplicates"]:
        text += "未发现缺失值或完全重复行。"
    return text


def analysis_summary(q, rows):
    if not rows:
        return "没有匹配记录，请放宽筛选条件。"
    valid = [r for r in rows if r["value"] is not None]
    if q["op"] == "corr":
        if not valid:
            return "无法计算相关系数，请检查成对有效样本数及两列是否存在变化。"
        v = valid[0]["value"]
        direction = "正相关" if v > 0 else "负相关" if v < 0 else "无线性相关"
        return f"「{q['x']}」与「{q['y']}」的 Pearson 相关系数为 {v}（{direction}）。相关性不代表因果关系。"
    if not valid:
        return "当前分组均无有效数值，请检查缺失值和筛选条件。"
    metric = (
        "记录数"
        if q["op"] == "count"
        else f"「{q['y']}」"
        + {"avg": "平均值", "sum": "总和", "min": "最小值", "max": "最大值"}[q["op"]]
    )
    hi = max(valid, key=lambda r: r["value"])
    lo = min(valid, key=lambda r: r["value"])
    text = f"按「{q['x']}」分组，仅统计当前返回的 {len(rows)} 组。"
    if hi["value"] == lo["value"]:
        text += f"{len(valid)} 个有效组的{metric}为 {hi['value']:,}。"
    else:
        text += f"{metric}最高的是「{hi['label']}」（{hi['value']:,}），最低的是「{lo['label']}」（{lo['value']:,}），相差 {round(hi['value'] - lo['value'], 4):,}。"
    if len(valid) < len(rows):
        text += f"另有 {len(rows) - len(valid)} 组缺少有效数值。"
    return text
