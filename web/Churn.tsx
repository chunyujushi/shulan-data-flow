import { SaveFigure } from "./figures";
import React, { useState, useEffect } from "react";
import { Select, Button, Spin, Alert } from "antd";
import { api, download, fmt } from "./lib";
import "./churn.css";

type Group = { label: string; n: number; lost: number };
type Stats = Group & {
  rows: Group[];
  eventLabel?: string;
  otherLabel?: string;
  unique: boolean;
  excluded: number;
  positive: string[];
  negative: string[];
};
const pct = (g: Group) => (100 * g.lost) / g.n;
const rate = (g: Group) => pct(g).toFixed(2) + "%";
export default function Churn({ d, children, target, positive, other, churn = true }: any) {
  const dims: string[] = d.fields
    .filter(
      (f: any) =>
        f.name !== target &&
        f.unique > 1 &&
        !/id$|编号|手机|电话|住址|姓名|邮箱|身份证|地址|网址|链接|采集来源|页面位置/i.test(f.name) &&
        (f.type === "数值" || f.unique <= 80),
    )
    .map((f: any) => f.name);
  const [dim, setDim] = useState(
    dims[0],
  );
  const event = churn && (positive === undefined || /^(流失|已流失|是|1(?:\.0)?|yes|true|churned)$/i.test(positive)) ? "流失" : positive;
  const negative = event === "流失" ? "留存" : other;
  const metric = event === "流失" ? "流失率" : "「"+event+"」占比";
  const [s, update] = useState<Stats>(),
    [error, fail] = useState("");
  useEffect(() => {
    if (!target || !dim) return;
    let live = true;
    update(undefined);
    fail("");
    api(
      "datasets/" +
        d.id +
        "/churn?" +
        new URLSearchParams({ target, dimension: dim, ...(positive !== undefined ? { positive } : {}) }),
    )
      .then((v) => {
        if (live) update({...v,eventLabel:event,otherLabel:negative});
      })
      .catch((e) => {
        if (live) fail(e.message);
      });
    return () => {
      live = false;
    };
  }, [dim, target, d.id, positive, other, churn]);
  if (!target || !dim) return <Alert type="info" message="暂无适合对比的分组字段，可在上方查看两类数量及占比。" />;
  const unit = s?.unique ? "人" : "条";
  const hi = s?.rows[0],
    lo = s?.rows[s.rows.length - 1];
  return (
    <>
      <article className="churn">
        <div className="row wrap">
          <h3>{metric}概览</h3>
          <small>
            按「{target}」统计 · {s?.unique ? "每位会员一条记录" : "按记录统计"}
          </small>
        </div>
        {error ? (
          <Alert message={error} type="warning" />
        ) : !s ? (
          <Spin />
        ) : (
          <>
            <div className="churnTotals">
              {[
                ["整体"+metric, rate(s)],
                [s.unique ? "会员总数" : "有效记录", fmt(s.n) + unit],
                [event, fmt(s.lost) + unit],
                [negative, fmt(s.n - s.lost) + unit],
              ].map(([label, v]) => (
                <div key={label}>
                  {label}
                  <strong>{v}</strong>
                </div>
              ))}
            </div>
            <div className="row wrap">
              <h3>分组{metric}</h3>
              <SaveFigure
                dataset={d.id}
                kind="churn"
                title={target + " · 按" + dim + "分组的"+metric}
                props={{ s, dim }}
              />
              <Select
                aria-label="对比分组"
                style={{ minWidth: 160 }}
                value={dim}
                onChange={(v) => {
                  update(undefined);
                  setDim(v);
                }}
                options={dims.map((value) => ({ label: value, value }))}
              />
              <Button
                onClick={() =>
                  download(
                    JSON.stringify(
                      s.rows.map((g) => ({
                        [dim]: g.label,
                        有效记录: g.n,
                        [event+"记录数"]: g.lost,
                        [negative+"记录数"]: g.n - g.lost,
                        [metric+"（%）"]: +pct(g).toFixed(2),
                      })),
                      null,
                      2,
                    ),
                    target+"分析.json",
                  )
                }
              >
                导出 JSON
              </Button>
            </div>
            {hi && lo && pct(hi) > pct(lo) && (
              <div className="flowSummary">
                按{dim}分组，「{hi.label}」组{metric}最高（{rate(hi)}），「
                {lo.label}」组最低（{rate(lo)}），相差{" "}
                <b>{(pct(hi) - pct(lo)).toFixed(2)} 个百分点</b>
                。分组差异不能证明因果关系。
              </div>
            )}
            <ChurnFigure {...{ s, dim }} />
          </>
        )}
      </article>
    </>
  );
}

export function ChurnFigure({ s, dim }: { s: Stats; dim: string }) {
  const event = s.eventLabel ?? "流失";
  const negative = s.otherLabel ?? "留存";
  const metric = event === "流失" ? "流失率" : "「"+event+"」占比";
  return (
    <>
      <div style={{ overflowX: "auto" }}>
        <table>
          <thead>
            <tr>
              {[dim, metric, event, negative, "合计", "与整体相比"].map(
                (v, i) => (
                  <th key={i}>{v}</th>
                ),
              )}
            </tr>
          </thead>
          <tbody>
            {s.rows.map((g) => (
              <tr key={g.label}>
                <td>
                  {g.label}
                  {g.n < 10 && <small> · 样本少</small>}
                </td>
                <td>
                  <div className="churnRate">
                    <div>
                      <i
                        style={{
                          width: rate(g),
                          background: pct(g) > pct(s) ? "#db7859" : "#28968d",
                        }}
                      />
                      <em style={{ left: rate(s) }} />
                    </div>
                    {rate(g)}
                  </div>
                </td>
                <td>{fmt(g.lost)}</td>
                <td>{fmt(g.n - g.lost)}</td>
                <td>{fmt(g.n)}</td>
                <td>
                  {pct(g) > pct(s) ? "+" : ""}
                  {(pct(g) - pct(s)).toFixed(2)} 个百分点
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        {metric} = 组内「{event}」记录数 ÷
        组内有效总数。竖线表示整体{metric}，橙色表示高于整体。
      </p>
      <small>
        关注标记「{s.positive.join("、") || "无"}」 · 对照标记「
        {s.negative.join("、") || "无"}」 · 排除 {s.excluded}{" "}
        条空白或未识别的记录。
        {!s.unique && "未确认会员唯一性，按记录计算。"}
      </small>
    </>
  );
}
