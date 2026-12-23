import React, { useEffect, useState } from "react";
import { Alert, Button, Select, Spin, Progress } from "antd";
import { api, Grid, fmt, Chart, download } from "./lib";
import { SaveFigure } from "./figures";
import "./discovery.css";

export function DiscoveryPlot({ rows, metric, dark }: any) {
  return (
    <Chart
      type="bar"
      rows={rows}
      color="#159989"
      dark={dark}
      metric={metric}
      unit={metric === "群组规模" ? " 条" : ""}
    />
  );
}

export function Evaluation({ evaluation, event }: any) {
  const { matrix, roc, auc } = evaluation;
  const [[tn, fp], [fn, tp]] = matrix;
  return (
    <div className="evalGrid">
      <div>
        <h3>单树验证 · 混淆矩阵</h3>
        <p>关注类别「{event}」· 单位为条</p>
        <table>
          <thead>
            <tr>
              <th>实际 / 预测</th>
              <th>关注类</th>
              <th>其他类</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th>关注类</th>
              <td className="hit">{tp}</td>
              <td>{fn}</td>
            </tr>
            <tr>
              <th>其他类</th>
              <td>{fp}</td>
              <td className="hit">{tn}</td>
            </tr>
          </tbody>
        </table>
        <p>
          漏判 {fn} 条，误报 {fp} 条。
          {tp + fp
            ? "精确率 " + ((100 * tp) / (tp + fp)).toFixed(1) + "%"
            : "未预测出关注类，精确率无法计算。"}
        </p>
      </div>
      <div>
        <h3>ROC 曲线 · AUC {auc.toFixed(3)}</h3>
        <svg
          viewBox="0 0 300 180"
          width="100%"
          style={{ maxHeight: 220 }}
          role="img"
          aria-label="误报率与召回率的关系"
        >
          <path d="M42 12 V147 H276" stroke="currentColor" fill="none" />
          <path d="M42 147 L276 12" stroke="#8996aa" strokeDasharray="4 4" />
          <polyline
            points={roc
              .map(([x, y]: number[]) =>
                [42 + x * 234, 147 - y * 135].join(","),
              )
              .join(" ")}
            stroke="#16a394"
            strokeWidth="3"
            fill="none"
          />
          <g fontSize="11" fill="currentColor">
            <text x="26" y="149">
              0
            </text>
            <text x="10" y="15">
              100%
            </text>
            <text x="255" y="163">
              100%
            </text>
            <text x="132" y="169">
              误报率
            </text>
            <text transform="translate(24 98) rotate(-90)">召回率</text>
          </g>
        </svg>
        <small>
          按叶节点训练占比调整阈值。虚线为随机排序基准，AUC 越接近
          1，区分能力越强。
        </small>
      </div>
    </div>
  );
}

export default function Discovery({
  d,
  mode = "体检",
  fields = [],
  dark,
}: any) {
  const eda = mode === "自动探索" || mode === "体检",
    reg = mode === "线性回归";
  const [chosen, choose] = useState<string[]>(() => fields.slice(0, 2)),
    [k, K] = useState(3);
  const [r, set] = useState<any>(),
    [err, fail] = useState("");
  const kind = eda ? "eda" : reg ? "regression" : "cluster";
  useEffect(() => {
    let live = true;
    set(undefined);
    fail("");
    if (!eda && (chosen.length < 2 || new Set(chosen).size !== chosen.length)) {
      fail("请选择至少两个不同的数值字段。");
      return;
    }
    api("datasets/" + d.id + "/explore", { kind, fields: chosen, k })
      .then((v) => {
        if (live) set(v);
      })
      .catch((e) => {
        if (live) fail(e.message);
      });
    return () => {
      live = false;
    };
  }, [d.id, chosen, k, kind]);
  const options = fields.map((value: string) => ({ label: value, value }));
  const pairs = r?.pairs || [];
  const lead = pairs[0];
  const plot = eda
    ? pairs
        .slice(0, 6)
        .map((v: any) => ({
          label: v.字段一 + " × " + v.字段二,
          value: v.相关系数,
        }))
    : reg
      ? []
      : r?.rows.map((v: any) => ({ label: v.分群, value: v.记录数 }));
  const metric = eda ? "皮尔逊相关系数" : "群组规模";
  return (
    <article className="discovery">
      <div className="row wrap">
        <h3>{mode === "体检" ? "数据体检" : mode}</h3>
        {r && (
          <Button
            size="small"
            onClick={() =>
              download(
                JSON.stringify(
                  {
                    dataset: d.name,
                    mode,
                    fields: eda ? undefined : chosen,
                    ...r,
                  },
                  null,
                  2,
                ),
                mode + ".json",
              )
            }
          >
            导出结果
          </Button>
        )}
      </div>
      {!eda && (
        <div className="specialTools">
          {reg ? (
            ["解释变量", "预测目标"].map((label, i) => (
              <label key={label}>
                {label}　
                <Select
                  style={{ minWidth: 150 }}
                  value={chosen[i]}
                  options={options}
                  onChange={(v) =>
                    choose(chosen.map((a, j) => (i === j ? v : a)))
                  }
                />
              </label>
            ))
          ) : (
            <>
              <b>分群依据</b>
              <Select
                mode="multiple"
                maxCount={6}
                style={{ minWidth: 230 }}
                options={options}
                value={chosen}
                onChange={choose}
              />
              <b>群组数</b>
              <Select
                value={k}
                onChange={K}
                options={[2, 3, 4, 5, 6].map((value) => ({
                  value,
                  label: value + " 组",
                }))}
              />
            </>
          )}
        </div>
      )}
      {err ? (
        <Alert type="warning" message={err} />
      ) : !r ? (
        <Spin />
      ) : eda ? (
        <>
          <div className="specialTools">
            <Progress
              type="circle"
              size={88}
              percent={r.score}
              strokeColor="#159989"
              format={() => r.score + " 分"}
            />
            <div>
              <b>完整性与去重评分 · 全表 {fmt(r.rows)} 行</b>
              <p>
                缺失 {fmt(r.missing)} 个值 · 重复 {fmt(r.duplicates)} 行 ·
                常量或空列 {r.constants.length} 个
              </p>
              <small>
                得分 = 100 × 单元格完整率 × 非重复行占比。未评估业务准确性。
              </small>
            </div>
          </div>
          {r.constants.length > 0 && (
            <div>建议核对无变化字段「{r.constants.join("、")}」</div>
          )}
          <div className="flowSummary">
            {r.duplicates > 0 ? "先核查重复行是否为正常重复事件。" : ""}
            {r.missing > 0 ? "填补缺失值前请确认缺失原因。" : ""}
            {r.issues.length
              ? "下表列出需要核查的位置，行号从 1 开始，不含表头。"
              : "检查范围内未发现缺失、重复或四分位距异常。"}
            {lead && mode !== "体检" && (
              <>
                {" "}
                绝对相关性最高的是「{lead.字段一}」和「{lead.字段二}」，r ={" "}
                {lead.相关系数}，共同有效 {lead.共同有效行}{" "}
                行。相关性不代表因果关系。
              </>
            )}
          </div>
          <small>
            详细检查前 {fmt(r.inspected)} 行，数值分析最多取前 24
            个非标识数值字段。异常按 1.5 倍四分位距标记，少于 8
            条或四分位距为零时不判定。
          </small>
          {r.issues.length > 0 && <Grid rows={r.issues} />}
          {mode !== "体检" && r.stats.length > 0 && (
            <>
              <h3>数值分布概览</h3>
              <Grid rows={r.stats} />
            </>
          )}
          {mode !== "体检" && !lead && (
            <p>
              暂无可比较的数值字段对。每对字段需至少 10
              条共同有效记录且均有变化。
            </p>
          )}
        </>
      ) : (
        <>
          <p>
            前 {fmt(Math.min(50000, d.rows))} 行中使用 {fmt(r.n)}{" "}
            条完整记录，忽略所选字段有缺失的行。
          </p>
          {reg ? (
            <>
              <div className="flowSummary">
                <b>
                  {chosen[1]} ≈ {r.slope} × {chosen[0]}{" "}
                  {r.offset < 0 ? "−" : "+"} {Math.abs(r.offset)}
                </b>
                <p>
                  训练 {r.train} 条 · 验证 {r.test} 条 · R² {r.r2 ?? "无法计算"}{" "}
                  · 平均绝对误差 {r.mae}（与目标同单位）
                </p>
                以训练集中位数预测的误差为 {r.base}。
                {r.mae < r.base
                  ? "本次误差较低。"
                  : "本次未优于基准，谨慎使用。"}{" "}
                仅作关联探索。下表展示前 50 条验证结果。
              </div>
            </>
          ) : (
            <div className="flowSummary">
              K-Means 按标准化后的数值距离分为 {r.rows.length}{" "}
              群。表中均值保留原单位，群组编号不表示优劣。
            </div>
          )}
          <Grid rows={r.rows} />
        </>
      )}
      {mode !== "体检" && plot?.length > 0 && (
        <>
          <div className="row wrap">
            <h3>{metric}</h3>
            <SaveFigure
              kind="discovery"
              dataset={d.id}
              title={eda ? metric : "分群 · " + chosen.join("、")}
              props={{ rows: plot, metric }}
            />
          </div>
          <DiscoveryPlot rows={plot} metric={metric} dark={dark} />
          {eda && <Grid rows={pairs} />}
        </>
      )}
    </article>
  );
}
