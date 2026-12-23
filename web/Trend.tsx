import { SaveFigure } from "./figures";
import React, { useState, useEffect, useMemo } from "react";
import { Segmented, InputNumber, Select, Empty, Spin } from "antd";
import { api, Chart, fmt } from "./lib";

type Point = { label: string; value: number };
const sizes = {
  天: [1, 7, 14, 30],
  月: [3, 6, 12],
  季度: [4, 8, 12],
  年: [3, 5, 10],
};
type Period = keyof typeof sizes;

function bucket(date: string, mode: Period) {
  const [y, m, d] = date.slice(0, 10).split("-").map(Number);
  if (mode === "年") return y;
  if (mode === "季度") return y * 4 + Math.floor((m - 1) / 3);
  if (mode === "月") return y * 12 + m - 1;
  return Date.UTC(y, m - 1, d) / 86400000;
}
function display(i: number, mode: Period) {
  if (mode === "年") return i + "年";
  if (mode === "季度") return Math.floor(i / 4) + " Q" + ((i % 4) + 1);
  if (mode === "月")
    return Math.floor(i / 12) + "-" + String((i % 12) + 1).padStart(2, "0");
  return new Date(i * 86400000).toISOString().slice(0, 10);
}

export default function Trend({ d, jobs, dark }: any) {
  const [info, setPoints] = useState<{
      points: Point[];
      field: string | null;
      article: boolean;
      hourly: boolean;
      excluded: number;
    }>(),
    [error, fail] = useState(false);
  const [period, change] = useState<Period>("天"),
    [sizesByMode, setSize] = useState({ 天: 7, 月: 12, 季度: 4, 年: 5 }),
    [start, setStart] = useState(""),
    [end, setEnd] = useState<number>();
  useEffect(() => {
    let live = true;
    api("datasets/" + d.id + "/trend?detail=true")
      .then((v) => {
        if (live) {
          setPoints(v);
          if (
            v.points.length &&
            v.points[0].label.slice(0, 10) ===
              v.points[v.points.length - 1].label.slice(0, 10)
          )
            setSize((old) => ({ ...old, 天: 1 }));
        }
      })
      .catch(() => {
        if (live) fail(true);
      });
    return () => {
      live = false;
    };
  }, [d.id]);
  const points = info?.points;
  const yearly = points?.[0]?.label.length === 4;
  const mode = yearly ? "年" : period;
  const size = sizesByMode[mode];
  const hourly = mode === "天" && size === 1 && info?.hourly;
  const data = useMemo(() => {
    const source: Point[] = info?.field
      ? info.points
      : jobs
          .filter((j: any) => j.query.dataset === d.id && j.status === "已完成")
          .map((j: any) => ({ label: j.created.slice(0, 10), value: j.rows }));
    const counts = new Map<number, number>();
    let low = Infinity,
      high = -Infinity;
    for (const p of source) {
      const index = bucket(p.label, mode);
      if (!Number.isFinite(index)) continue;
      low = Math.min(low, index);
      high = Math.max(high, index);
      counts.set(index, (counts.get(index) || 0) + p.value);
    }
    const manual = mode === "天" && start ? bucket(start, "天") : undefined;
    const last =
      manual !== undefined
        ? manual + size - 1
        : mode === "年" && end != null
          ? Math.min(high, Math.max(low, end))
          : high;
    const first =
      mode === "天" ? last - size + 1 : Math.max(low, last - size + 1);
    const rows: Point[] = [];
    if (hourly && Number.isFinite(first)) {
      const hours = new Map(source.map((p) => [p.label, p.value]));
      for (let h = 0; h < 24; h++) {
        const hh = String(h).padStart(2, "0");
        rows.push({
          label: hh + ":00",
          value: hours.get(display(first, "天") + " " + hh) ?? 0,
        });
      }
    } else if (Number.isFinite(first)) {
      for (let i = first; i <= last; i++)
        rows.push({ label: display(i, mode), value: counts.get(i) ?? 0 });
    }
    const range = rows.length
      ? display(first, mode) +
        (last === first ? "" : " 至 " + display(last, mode))
      : "";
    return {
      rows,
      range,
      first,
      high,
      low,
      last,
      total: rows.reduce((s, r) => s + r.value, 0),
    };
  }, [info, jobs, d.id, mode, size, end, start, hourly]);
  const { rows, range, first, low, high, last, total } = data;
  const metric = info?.article
    ? "新闻发布量"
    : info?.field
      ? "记录数"
      : "任务处理行数";
  const unit = info?.article ? "篇" : "行";
  const chartType =
    mode === "天" && rows.length > 1 && !hourly ? "area" : "bar";
  const resize = (v: number | null) => {
    if (v && Number.isInteger(v) && v >= 1 && v <= (mode === "天" ? 366 : 9000))
      setSize({ ...sizesByMode, [mode]: v });
  };
  return (
    <article className="trendPanel">
      <div className="row wrap">
        <h3>{info ? metric + "趋势" : "数据量趋势"}</h3>
        <Segmented
          value={mode}
          options={(Object.keys(sizes) as Period[]).map((k) => ({
            label: k,
            value: k,
            disabled: yearly && k !== "年",
          }))}
          onChange={(v) => change(v as Period)}
        />
      </div>
      <div
        className="row wrap"
        style={{ marginTop: 12, gap: 8, justifyContent: "flex-start" }}
      >
        <Segmented
          size="small"
          options={sizes[mode].map((n) => ({
            value: n,
            label: n + (mode === "季度" ? " 个季度" : mode),
          }))}
          value={size}
          onChange={(v) => resize(Number(v))}
        />
        {mode === "天" && (
          <>
            <label>
              共{" "}
              <InputNumber
                aria-label="显示天数"
                size="small"
                style={{ width: 68 }}
                min={1}
                max={366}
                precision={0}
                value={size}
                onChange={resize}
              />{" "}
              天
            </label>
            {rows.length > 0 && (
              <>
                <label>
                  开始日期{" "}
                  <input
                    type="date"
                    aria-label="开始日期"
                    style={{
                      border: "1px solid var(--border)",
                      borderRadius: 6,
                      background: "transparent",
                      color: "inherit",
                      colorScheme: dark ? "dark" : "light",
                      padding: 4,
                    }}
                    value={start || display(first, "天")}
                    onChange={(e) => setStart(e.target.value)}
                  />
                </label>
                {start && (
                  <button
                    style={{
                      color: dark ? "#97dfff" : "#5145cd",
                      cursor: "pointer",
                      background: "none",
                      border: 0,
                    }}
                    onClick={() => setStart("")}
                  >
                    回到最近
                  </button>
                )}
              </>
            )}
          </>
        )}
        {mode === "年" && (
          <>
            <label>
              共{" "}
              <InputNumber
                aria-label="显示年数"
                size="small"
                style={{ width: 70 }}
                min={1}
                max={9000}
                precision={0}
                value={size}
                onChange={resize}
              />{" "}
              年
            </label>
            {!!rows.length && (
              <label>
                截至{" "}
                <Select
                  size="small"
                  aria-label="截止年份"
                  value={last}
                  style={{ width: 95 }}
                  onChange={setEnd}
                  options={Array.from({ length: high - low + 1 }, (_, i) => ({
                    value: high - i,
                    label: display(high - i, "年"),
                  }))}
                />
              </label>
            )}
          </>
        )}
      </div>
      <div className="legend">
        <i />
        {!info ? (
          "加载趋势"
        ) : info.field ? (
          <span>
            {info.article
              ? "按「" + info.field + "」统计新闻篇数，每行计 1 篇"
              : "按「" + info.field + "」统计数据行数"}
            {info.excluded > 0
              ? " · 排除 " +
                info.excluded +
                " 行无有效" +
                (info.article ? "标题或时间" : "日期") +
                "的记录"
              : ""}
          </span>
        ) : (
          "无日期字段，按任务创建日累加已完成任务的处理行数，同一数据可能重复计入。"
        )}
      </div>
      {error ? (
        <Empty description="趋势加载失败" />
      ) : !points ? (
        <Spin />
      ) : !rows.length ? (
        <Empty
          description={
            info?.field
              ? "未能解析有效日期，请检查「" + info.field + "」"
              : "没有日期字段或已完成的任务"
          }
        />
      ) : (
        <>
          <div style={{ marginTop: 6, fontSize: 13 }}>
            {mode === "天" && !start ? "截至数据最新日 · " : ""}
            {range} · 共{" "}
            <b>
              {fmt(total)} {unit}
            </b>
            {hourly ? " · 按小时统计" : ""}
            {mode === "天" && (first < low || last > high)
              ? " · 数据范围外按 0 显示"
              : ""}
          </div>
          <SaveFigure
            dataset={d.id}
            kind="trend"
            title={
              metric + "趋势 · 按" + (hourly ? "小时" : mode) + " · " + range
            }
            props={{ rows, metric, unit, type: chartType }}
          />
          <Chart
            dark={dark}
            height={225}
            metric={metric}
            unit={unit}
            rows={rows}
            type={chartType}
          />
        </>
      )}
    </article>
  );
}
