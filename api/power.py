import pandas as pd
from core import read
from ingest import Problem

meter, area, name, start, end, wh = (
    "电表编号",
    "小区编号",
    "小区名称",
    "时段开始时间",
    "时段结束时间",
    "用电量_Wh",
)


def monitor(q: dict, raw=None, export=False):
    meta = read(q["meters"])
    if raw is None:
        raw = read(q["events"])
    if not {meter, area, name} <= set(meta) or not {meter, start, end, wh} <= set(raw):
        raise Problem("FIELDS", "字段不匹配", "请选择电表信息和分时用电记录。")
    meta = meta[[meter, area, name]].copy()
    meta[meter] = meta[meter].astype("string").str.strip()
    if (
        meta.isna().any().any()
        or meta[meter].duplicated().any()
        or meta.groupby(area)[name].nunique().max() != 1
    ):
        raise Problem("KEY", "电表档案缺字段或映射不唯一", "请先核对电表和小区编号。")
    x = raw[[meter, start, end, wh]].copy()
    x[meter] = x[meter].astype("string").str.strip()
    for c in [start, end]:
        x[c] = pd.to_datetime(x[c], errors="coerce")
    x[wh] = pd.to_numeric(x[wh], errors="coerce")
    x = x[
        x[wh].between(0, 1e12)
        & (x[end] - x[start] == pd.Timedelta(minutes=15))
        & (x[start].dt.floor("15min") == x[start])
        & x[meter].isin(meta[meter])
    ]
    invalid = len(raw) - len(x)
    before = len(x)
    x = x.drop_duplicates()
    duplicates = before - len(x)
    conflict = x.duplicated([meter, start], keep=False)
    x = x[~conflict].merge(meta, on=meter, validate="many_to_one")
    if x.empty or (x[start].max() - x[start].min()).days > 365:
        raise Problem(
            "TIME", "无有效记录或跨度超过一年", "请检查关联字段、时间和电量。"
        )
    times = pd.date_range(x[start].min(), x[start].max(), freq="15min")
    if len(times) * meta[area].nunique() > 150000:
        raise Problem("SIZE", "监测范围过大", "请缩小时间范围。")
    zones = []
    for code, m in meta.groupby(area):
        g = x[x[area] == code].groupby(start)[wh].agg(["sum", "count"]).reindex(times)
        zones.append(
            dict(
                id=str(code),
                name=str(m[name].iloc[0]),
                meters=len(m),
                energy=g["sum"].astype(object).where(g["sum"].notna(), None).tolist(),
                counts=g["count"].fillna(0).astype(int).tolist(),
            )
        )
    result = dict(
        times=times.strftime("%Y-%m-%d %H:%M").tolist(),
        zones=zones,
        invalid=invalid,
        duplicates=duplicates,
        conflicts=int(conflict.sum()),
        valid=len(x),
        total=len(raw),
    )

    return (x, result) if export else result


# Local push buffer. Keep live events isolated from uploaded history.
from threading import Lock
from collections import deque
from fastapi import APIRouter
from pydantic import BaseModel, Field
from datetime import datetime

router = APIRouter()
feeds = {}
lock = Lock()


class Reading(BaseModel):
    meter: str = Field(min_length=1, max_length=80)
    start: datetime
    wh: float = Field(ge=0, le=1e12)


@router.post("/power/feed/{key}")
def receive(key: str, batch: list[Reading]):
    if not 1 <= len(batch) <= 2000:
        raise Problem("SIZE", "每批限 1 至 2000 条", "请拆分数据。")
    meta = read(key)
    known = set(meta[meter].astype(str)) if meter in meta else set()
    rows = []
    for item in batch:
        t = item.start
        if (
            item.meter not in known
            or t.tzinfo
            or t.minute % 15
            or t.second
            or t.microsecond
            or abs((datetime.utcnow() - t).total_seconds()) > 86400 * 8
        ):
            raise Problem(
                "EVENT", "电表或时段不匹配", "请提交近期北京时间整刻钟读数，不附时区。"
            )
        rows.append(
            {
                meter: item.meter,
                start: t,
                end: t + pd.Timedelta(minutes=15),
                wh: item.wh,
            }
        )
    with lock:
        if key not in feeds and len(feeds) >= 8:
            raise Problem("SIZE", "监测源过多", "最多八组电表。")
        feeds.setdefault(key, deque(maxlen=210000)).extend(rows)
    return {"received": len(rows)}


@router.post("/power/monitor")
def report(q: dict):
    if q.get("live"):
        with lock:
            rows = list(feeds.get(q["meters"], []))
        if not rows:
            return {"waiting": True}
        return monitor(q, pd.DataFrame(rows))
    return monitor(q)
