import { Evaluation } from "./Discovery";
import { SaveFigure } from "./figures";
import React, { useEffect, useState } from "react";
import { Alert, Spin, Segmented, Button } from "antd";
import { api, download } from "./lib";
type Node = {
  condition: string;
  validationN: number;
  validationPositive: number;
  n: number;
  lost: number;
  field?: string;
  rule?: string;
  children?: Node[];
};
type Model = {
  root: Node;
  minimum: number;
  excluded: number;
  filtered?: Record<string, string>;
  ensemble?: { trees: number; accuracy: number; recall: number };
  evaluation?: any;
  imputed: string[];
  test: number;
  accuracy: number;
  baseline: number;
  recall: number;
  importance: { name: string; share: number }[];
};
const percent = (v: number) => (v * 100).toFixed(2) + "%";
function condition(text: string) {
  const parts = text.split(" · ");
  if (parts.length !== 2) return text;
  const [field, value] = parts;
  if (/^(年龄|age)$/i.test(field)) return field + " " + value;
  return field + (value.includes("、") ? " 属于 " : " 为 ") + value;
}
function rules(node: Node) {
  const threshold = node.rule?.match(/^≤ (.+)$/)?.[1];
  if (!threshold)
    return node.children?.map((child) => condition(child.condition)) || [];
  const unit = /^(年龄|age)$/i.test(node.field || "") ? " 岁" : "";
  return ["≤", ">"].map(
    (sign) => node.field + " " + sign + " " + threshold + unit,
  );
}
function paths(
  node: Node,
  steps: string[] = [],
): { node: Node; steps: string[] }[] {
  return node.children
    ? node.children.flatMap((child) =>
        paths(child, [...steps, condition(child.condition)]),
      )
    : [{ node, steps }];
}
function Branch({
  node,
  base,
  event,
  edge,
}: {
  node: Node;
  base: number;
  event: string;
  edge?: string;
}) {
  const [open, setOpen] = useState(true);
  const rate = node.lost / node.n;
  return (
    <div className="ctBranch">
      <div
        className="ctBox"
        style={{ borderLeftColor: rate > base ? "#d87650" : "#26968d" }}
      >
        <strong>
          {edge && <small className="ctEdge">{edge}</small>}
          {condition(node.condition)}
        </strong>
        <div className="ctValue">
          <b>{percent(rate)}</b>
          <span>
            {event} {node.lost} / {node.n}
          </span>
        </div>
        <div className="ctMeter">
          <i
            style={{
              width: percent(rate),
              background: rate > base ? "#d87650" : "#26968d",
            }}
          />
        </div>
        {node.children && (
          <>
            <button
              type="button"
              aria-expanded={open}
              onClick={() => setOpen(!open)}
            >
              分组条件 <span>{open ? "收起分支 −" : "展开分支 +"}</span>
            </button>
            <div className="ctRules">
              {rules(node).map((rule, i) => (
                <div key={i}>
                  <small>{i ? "下支" : "上支"}</small>
                  <div>{rule}</div>
                </div>
              ))}
            </div>
          </>
        )}
      </div>
      {open && node.children && (
        <div className="ctKids">
          {node.children.map((child, i) => (
            <Branch
              key={i}
              node={child}
              base={base}
              event={event}
              edge={i ? "下支" : "上支"}
            />
          ))}
        </div>
      )}
    </div>
  );
}
export default function ChurnTree({
  id,
  target,
  positive,
}: {
  id: string;
  target: string;
  positive?: string;
}) {
  const [compare, setCompare] = useState(false);
  const [depth, set] = useState(3),
    [model, update] = useState<Model>(),
    [err, error] = useState("");
  useEffect(() => {
    let live = true;
    api(
      "datasets/" +
        id +
        "/churn-tree?" +
        new URLSearchParams({
          target,
          depth: String(depth),
          ensemble: String(compare),
          ...(positive !== undefined ? { positive } : {}),
        }),
    )
      .then((v) => {
        if (live) update(v);
      })
      .catch((e) => {
        if (live) error([e.message, e.problem?.suggestion].join(" "));
      });
    return () => {
      live = false;
    };
  }, [id, target, depth, positive, compare]);

  const event = positive ?? "流失";
  const metric =
    event === "流失" || event === "已流失" ? "流失率" : "「" + event + "」占比";
  const leaves = model
    ? paths(model.root).sort(
        (a, b) => b.node.lost / b.node.n - a.node.lost / a.node.n,
      )
    : [];
  return (
    <article className="churn">
      <div className="row wrap">
        <h3>
          {target} · {metric}分组规则
        </h3>
        {model && (
          <SaveFigure
            dataset={id}
            kind="tree"
            title={target + " · " + metric + "决策树 · " + depth + " 层分支"}
            props={{ model, event, metric }}
          />
        )}
        <Segmented
          value={depth}
          options={[1, 2, 3].map((value) => ({
            label: value + " 层分支",
            value,
          }))}
          onChange={(v) => {
            update(undefined);
            error("");
            set(Number(v));
          }}
        />
        <Button
          disabled={!model}
          onClick={() =>
            download(
              JSON.stringify({ target, positive, depth, ...model }, null, 2),
              "分类决策树.json",
            )
          }
        >
          导出树结构
        </Button>
      </div>
      {err ? (
        <Alert message={err} type="warning" />
      ) : !model ? (
        <Spin />
      ) : (
        <>
          <div className="flowSummary">
            <div className="row wrap">
              <b>特征筛选 · 保留 {model.importance.length} 项</b>
              <Button
                disabled={!model.importance.length}
                onClick={() => {
                  update(undefined);
                  error("");
                  setCompare(!compare);
                }}
              >
                {compare ? "仅看单树" : "对比集成学习"}
              </Button>
            </div>
            <details open={!model.importance.length}>
              <summary style={{ cursor: "pointer" }}>
                已排除 {Object.keys(model.filtered || {}).length} 项 · 查看原因
              </summary>
              {Object.entries(model.filtered || {}).map(([k, v]) => (
                <div key={k}>
                  {k} · {v}
                </div>
              ))}
              <small>
                仅对本次建模生效，原表保留。未参与分裂的特征不一定无用。
              </small>
            </details>
            {model.ensemble && (
              <div>
                <h4>同一验证集 · {model.test} 条</h4>
                <div>
                  单棵树　准确率 {percent(model.accuracy)}　召回率{" "}
                  {percent(model.recall)}
                </div>
                <div>
                  {model.ensemble.trees} 棵树投票　准确率{" "}
                  {percent(model.ensemble.accuracy)}　召回率{" "}
                  {percent(model.ensemble.recall)}
                </div>
                <small>
                  对训练集有放回抽样，按多数票预测。召回率表示实际「{event}
                  」中被识别出的比例。下方规则和重要性仍来自单棵树。
                </small>
              </div>
            )}
          </div>
          <TreeFigure {...{ model, event, metric }} />
          {model.evaluation && (
            <details>
              <summary style={{ cursor: "pointer" }}>
                查看单树验证 · 混淆矩阵与 ROC 曲线
              </summary>
              <Evaluation evaluation={model.evaluation} event={event} />
              <SaveFigure
                dataset={id}
                kind="evaluation"
                title={target + " · 单树验证 · " + event}
                props={{ evaluation: model.evaluation, event }}
              />
            </details>
          )}
          <h3>最终分组 · 按训练集{metric}从高到低</h3>
          <p>
            同一条记录只属于一组。下表列出完整条件，验证集未参与训练，样本少时比例容易波动。
          </p>
          <div style={{ overflowX: "auto", marginBottom: 24 }}>
            <table className="ctPaths">
              <thead>
                <tr>
                  <th>同时满足的条件</th>
                  <th>训练集 · {metric}</th>
                  <th>验证集 · {metric}</th>
                </tr>
              </thead>
              <tbody>
                {leaves.map(({ node: n, steps }, i) => (
                  <tr key={i}>
                    <td>{steps.length ? steps.join(" → ") : "全部样本"}</td>
                    <td>
                      {percent(n.lost / n.n)}（{n.lost}/{n.n}）
                    </td>
                    <td>
                      {n.validationN
                        ? percent(n.validationPositive / n.validationN) +
                          "（" +
                          n.validationPositive +
                          "/" +
                          n.validationN +
                          "）"
                        : "暂无样本"}
                      {n.validationN > 0 && n.validationN < 10 && (
                        <small> · 样本少</small>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h3>留出验证</h3>
          <div className="churnTotals">
            {[
              ["验证记录", model.test + " 条"],
              ["预测准确率", percent(model.accuracy)],
              ["始终预测多数类", percent(model.baseline)],
              ["关注类召回率", percent(model.recall)],
            ].map(([label, v]) => (
              <div key={label}>
                {label}
                <strong>{v}</strong>
              </div>
            ))}
          </div>
          <small>
            目标字段「{target}」 · 本地 CART 分类树 ·
            按目标类别分层随机划分，训练 {model.root.n} 条，验证 {model.test}{" "}
            条，排除 {model.excluded} 条。每个叶节点至少 {model.minimum}{" "}
            条。重要性按加权基尼不纯度下降计算，0 表示本次未使用。
            {model.imputed.length > 0
              ? "按训练集中位数填补了" + model.imputed.join("、") + "。"
              : ""}
            单次验证仅反映当前样本，不能保证未来表现。
          </small>
        </>
      )}
    </article>
  );
}

export function TreeFigure({
  model,
  event,
  metric,
}: {
  model: Model;
  event: string;
  metric: string;
}) {
  const top = model.importance[0],
    leaves = paths(model.root);
  return (
    <>
      <div className="flowSummary">
        {top?.share ? (
          <>
            模型首先根据「{model.root.field}」分组。
            {model.importance
              .filter((a) => a.share > 0)
              .slice(0, 3)
              .map((a) => a.name + " " + percent(a.share))
              .join("、")}
            ，是这棵树中区分两个类别最有用的因素。
          </>
        ) : (
          "在当前样本量限制下，没有找到可用分支。"
        )}{" "}
        重要性表示各因素对降低分组混杂程度的贡献，不代表事件概率或因果关系。
      </div>
      <div className="ctWeights">
        {model.importance.map((a) => (
          <div key={a.name}>
            {a.name}
            <b>{percent(a.share)}</b>
            <div>
              <i style={{ width: percent(a.share) }} />
            </div>
          </div>
        ))}
      </div>
      <h3>
        决策路径 · 训练集{metric} {percent(model.root.lost / model.root.n)}
      </h3>
      <p>
        从全部训练样本出发，沿连线逐层判断。每一步都要同时满足之前的条件。橙色表示高于整体，绿色表示低于或等于整体。
        {leaves.some((l) => l.steps.some((s) => /^年龄 |^age /i.test(s))) &&
          " 年龄按原始阈值划分，整岁数据在子节点显示为对应的年龄段。"}
      </p>
      <div className="ctCanvas">
        <Branch
          node={model.root}
          event={event}
          base={model.root.lost / model.root.n}
        />
      </div>
    </>
  );
}
