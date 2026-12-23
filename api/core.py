import os
import uuid
import time
import re
from datetime import datetime
from pathlib import Path
import pandas as pd
import numpy as np
import sqlalchemy as sa
from summary import quality_summary

root = Path(os.getenv("DATA_DIR", "storage")).resolve()
root.mkdir(exist_ok=True)
cluster = bool(os.getenv("SPARK_MASTER"))
db = sa.create_engine(
    os.getenv("DATABASE_URL", "sqlite:///" + str(root / "flow.db")), pool_pre_ping=True
)
meta = sa.MetaData()
items = sa.Table(
    "records",
    meta,
    sa.Column("id", sa.String, primary_key=True),
    sa.Column("kind", sa.String, index=True),
    sa.Column("stamp", sa.Float),
    sa.Column("data", sa.JSON),
)


def save(kind, data, key=None):
    with db.begin() as c:
        if key:
            c.execute(
                items.update()
                .where(items.c.id == key, items.c.kind == kind)
                .values(data=data)
            )
        else:
            key = uuid.uuid4().hex
            c.execute(
                items.insert().values(id=key, kind=kind, stamp=time.time(), data=data)
            )
    return dict(data, id=key)


def records(kind, key=None):
    q = sa.select(items).where(items.c.kind == kind).order_by(items.c.stamp.desc())
    if key:
        q = q.where(items.c.id == key)
    with db.connect() as c:
        return [dict(r.data, id=r.id) for r in c.execute(q)]


def get(kind, key):
    rows = records(kind, key)
    if not key or not rows:
        raise ValueError("记录不存在")
    if kind == "dataset" and rows[0].get("source"):
        for src in rows[0].get("sources") or [rows[0]["source"]]:
            check_source(src)
    return rows[0]


def check_source(src):
    from sources import resolve, Denied

    current = resolve(src["url"])
    if (
        current["version"] != src["version"]
        or not current["export"]
        or not src["export"]
    ):
        raise Denied("RESTRICTED", "来源版本或用途权限已变化。", "请重新核验来源。")


def path(key):
    return root / (key + ".parquet")


def read(key):
    get("dataset", key)
    return pd.read_parquet(path(key))


def profile(d):
    fields = []
    for k, a in d.items():
        typ = (
            "时间"
            if a.dtype.kind == "M"
            else "数值"
            if a.dtype.kind in "iuf"
            else "地域"
            if re.search("城市|省份|city|region", k, re.I)
            else "类别"
            if a.nunique() < max(50, len(a) * 0.2)
            else "文本"
        )
        fields.append(
            dict(name=k, type=typ, null=int(a.isna().sum()), unique=int(a.nunique()))
        )
    return dict(
        rows=len(d),
        fields=fields,
        duplicates=int(d.duplicated().sum()),
        missing=int(d.isna().sum().sum()),
    )


def register(d, name, parent=None, types=None, **extra):
    if parent:
        base = get("dataset", parent)
        src = base.get("source")
        if src:
            extra["source"] = src
            extra.setdefault("sources", base.get("sources") or [src])
    info = profile(d)
    for f in info["fields"]:
        f["type"] = (types or {}).get(f["name"], f["type"])
    info["summary"] = quality_summary(info)
    key = uuid.uuid4().hex
    d.to_parquet(
        path(key), index=False, coerce_timestamps="us", allow_truncated_timestamps=True
    )
    obj = dict(
        info,
        name=name,
        format="PARQUET"
        if extra.get("parents")
        else base["format"]
        if parent
        else name.split(".")[-1].upper(),
        created=datetime.now().isoformat(timespec="seconds"),
        parent=parent,
        **extra,
    )
    with db.begin() as c:
        c.execute(
            items.insert().values(id=key, kind="dataset", stamp=time.time(), data=obj)
        )
    return dict(obj, id=key)


def seed():
    meta.create_all(db)
    if records("dataset"):
        return
    rng = np.random.default_rng(36)
    for name, dim, vals, metric, n in [
        ("城市气象记录.json", "天气", "晴 多云 阴 雨", "气温", 18320),
        ("电商订单明细.parquet", "品类", "数码 服饰 食品 家居 运动", "金额", 62500),
        ("岗位招聘信息.csv", "学历", "本科 硕士 大专 博士", "月薪", 34860),
    ]:
        d = pd.DataFrame(
            {
                "城市": rng.choice(
                    "北京 上海 深圳 广州 杭州 成都 南京 武汉".split(), n
                ),
                dim: rng.choice(vals.split(), n),
                metric: rng.integers(10, 40, n) * (500 if metric == "月薪" else 1),
                "日期": pd.Timestamp.today().normalize()
                - pd.to_timedelta(rng.integers(0, 30, n), unit="D"),
            }
        )
        register(d, name, sample=True)
