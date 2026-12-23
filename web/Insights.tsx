import Discovery from "./Discovery";
import { useViews, remember } from "./views";
import { SaveFigure } from "./figures";
import React, { useState, useEffect } from "react";
import { Alert, Button, Select, Spin, Dropdown, notification } from "antd";
import { GitBranch, Plus, X } from "lucide-react";
import { api, Chart, Grid, fmt } from "./lib";
import ChurnTree from "./ChurnTree";
import Churn from "./Churn";
import Trend from "./Trend";
import News from "./News";

const scenarios = [
  {
    name: "流失",
    field: /流失|churn|attrition|exited/i,
    focus: /^(流失|已流失|churned|exited)$/i,
  },
  {
    name: "违约",
    field: /违约|逾期|default|delinquent/i,
    focus: /^(逾期|违约|已违约|default)$/i,
  },
  {
    name: "转化",
    field: /转化|成交|购买|下单|convert|purchase/i,
    focus: /^(成交|成功|购买|已购买|已转化|converted)$/i,
  },
  {
    name: "质量",
    field: /合格|质检|缺陷|defect|pass(ed)?$/i,
    focus: /^(不合格|缺陷|失败|fail|defective)$/i,
  },
  {
    name: "异常",
    field: /异常|故障|欺诈|fraud|anomaly|fault/i,
    focus: /^(异常|故障|欺诈|fraud|anomaly)$/i,
  },
  {
    name: "续费",
    field: /续费|续订|renew/i,
    focus: /^(续费|已续费|renewed)$/i,
  },
];
const scenario = (field: string) =>
  scenarios.find((rule) => rule.field.test(field));

function usePlan(d: any) {
  const fs: any[] = d.fields;
  const names = (a: any[]) => a.map((f) => String(f.name));
  const title = names(fs).find((k) => /标题|新闻名|headline|^title$/i.test(k));
  const news =
    title &&
    (/新闻|资讯|news/i.test(d.originalName || d.name) ||
      fs.some((f) =>
        /发布|报道|阅读量|点击|新闻|published|views|clicks/i.test(f.name),
      ));
  const [options, setOptions] = useState<{
    failed?: boolean;
    treeTargets?: string[];
    binary: string[];
    churn: string | null;
  }>();
  useEffect(() => {
    if (news) return;
    let active = true;
    api("datasets/" + d.id + "/analysis-options")
      .then((result) => {
        if (active) setOptions(result);
      })
      .catch(() => {
        if (active) setOptions({ binary: [], churn: null, failed: true });
      });
    return () => {
      active = false;
    };
  }, [d.id, news]);
  const churn = news ? null : options?.churn;
  const binary = news ? [] : options?.binary || [];
  const treeTargets = options?.treeTargets || [];
  const fields = fs.filter(
    (f) =>
      f.unique > 1 &&
      !/(id$|编号|姓名|电话|手机|身份证|邮箱|住址|所在区域|页面位置|来源页面|采集来源|年份|年度|^year$|日期|时间|网址|链接)/i.test(
        f.name,
      ),
  );
  const numeric = names(fields.filter((f) => f.type === "数值"));
  const categories = names(
    fields.filter(
      (f) =>
        f.unique > 1 &&
        (f.type === "类别" || f.type === "地域" || f.unique === 2),
    ),
  );
  const date = fs.find(
    (f) =>
      f.unique > 1 && (f.type === "时间" || /^(年份|年度|year)$/i.test(f.name)),
  );
  const target =
    binary.find((k) => k === churn) ||
    binary.find((k) => scenario(k)) ||
    binary.find((k) =>
      /是否|成功|转化|违约|合格|标签|target|label|结果/i.test(k),
    ) ||
    binary[0];
  const modes: string[] = [];
  if (news) modes.push("新闻模式");
  else {
    if (churn && !binary.includes(churn)) modes.push("流失分析");
    if (target) modes.push("二分类分析");
    if (date && date.unique > 1) modes.push("时间趋势");
    if (numeric.length) modes.push("数值分布");
    if (categories.length) modes.push("类别构成");
  }
  modes.push("自动探索");
  const factors = numeric.filter((k) => !/邮编|账号/.test(k));
  if (!news && factors.length >= 2) modes.push("线性回归", "数值聚类");
  const type = news
    ? "新闻热点与趋势"
    : churn
      ? "会员流失"
      : target
        ? (scenario(target)?.name || "") + "二分类"
        : date
          ? "时间序列"
          : numeric.length
            ? "数值型"
            : "分类型";
  const reason = news
    ? "发现新闻标题和关联字段，可比较主题热度、国内外报道量与发布时间趋势。"
    : churn
      ? "检测到「" + churn + "」，可比较各组流失率。"
      : target
        ? "「" +
          target +
          "」只有两个取值，可选定关注类别，查看哪些因素最能区分两组。"
        : date
          ? "可按「" + date.name + "」观察不同时间段的记录量变化。"
          : numeric.length
            ? "可查看「" + numeric[0] + "」的中位数、分布与潜在异常值。"
            : !categories.length
              ? "可检查缺失、重复与常量字段。"
              : "可比较「" + categories[0] + "」中不同类别的数量和占比。";
  return {
    factors,
    ready: !!news || !!options,
    failed: options?.failed,
    churn,
    treeTargets,
    binary,
    numeric,
    categories,
    target,
    modes,
    type,
    reason,
  };
}
const free = "自由分析";
function useSpecial(
  d: any,
  plan: ReturnType<typeof usePlan>,
  open: (mode: string) => void,
) {
  const key = "dataflow.special.v1:" + d.id;
  const [notice, holder] = notification.useNotification({ maxCount: 1 });
  const [added, setAdded] = useState<string[] | null>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(key) || "null");
      if (Array.isArray(saved))
        return saved.filter((v) => typeof v === "string");
      if (localStorage.getItem("hideInsights:" + d.id) === "1") return [];
    } catch {}
    return null;
  });
  const recommended = plan.modes[0];
  const active = (added ?? []).filter((m) => plan.modes.includes(m));
  const available = plan.modes.filter((m) => !active.includes(m));
  function save(next: string[]) {
    setAdded(next);
    try {
      localStorage.setItem(key, JSON.stringify(next));
    } catch {}
    notice.destroy(key);
  }
  useEffect(() => {
    if (!plan.ready || plan.failed || added !== null || !recommended) return;
    const previous = useViews.getState().byDataset[d.id]?.mode;
    const prior =
      previous === "流失分析" || previous === "决策树"
        ? "二分类分析"
        : previous;
    const first = prior && plan.modes.includes(prior) ? prior : recommended;
    setAdded([first]);
    try {
      localStorage.setItem(key, JSON.stringify([first]));
    } catch {}
    notice.success({
      key,
      duration: 10,
      placement: "topRight",
      message: "适合" + plan.type + "分析 · 已添加「" + first + "」",
      description: (
        <div style={{ overflowWrap: "anywhere" }}>
          <b>{d.name}</b>
          <div>{plan.reason}</div>
        </div>
      ),
      btn: (
        <div className="row wrap">
          <Button
            type="text"
            onClick={() => {
              save([]);
              remember(d.id, { mode: free });
            }}
          >
            撤销添加
          </Button>
          <Button
            type="primary"
            onClick={() => {
              notice.destroy(key);
              open(first);
            }}
          >
            查看分析
          </Button>
        </div>
      ),
    });
  }, [plan.ready, plan.failed, recommended, added]);
  const addMenu = available.length ? (
    <Dropdown
      trigger={["click"]}
      menu={{
        items: available.map((m) => ({ key: m, label: m })),
        onClick: ({ key: m }) => {
          save([...active, m]);
          open(m);
        },
      }}
    >
      <Button type="dashed" icon={<Plus size={16} />}>
        添加分析
      </Button>
    </Dropdown>
  ) : null;
  function tab(m: string, selected: boolean) {
    return (
      <span className="specialTab" key={m}>
        <Button
          type={selected ? "primary" : "default"}
          onClick={() => open(m)}
          icon={m === "二分类分析" ? <GitBranch size={16} /> : undefined}
        >
          {m}
        </Button>
        <Button
          type={selected ? "primary" : "default"}
          aria-label={"移除" + m}
          title={"移除" + m}
          icon={<X size={14} />}
          onClick={() => {
            save(active.filter((x) => x !== m));
            if (selected || useViews.getState().byDataset[d.id]?.mode === m)
              remember(d.id, { mode: free });
          }}
        />
      </span>
    );
  }
  return { active, holder, tab, addMenu };
}
export function Suggest({ d, open }: any) {
  const plan = usePlan(d);
  const { active, holder, tab, addMenu } = useSpecial(d, plan, open);
  if (!plan.ready || !plan.modes.length) return null;
  return (
    <article style={{ marginBottom: 16 }}>
      {holder}
      <div className="specialTools">
        <b>专属分析</b>
        {active.map((m) => tab(m, false))}
        {addMenu}
      </div>
      <small>{plan.reason}</small>
    </article>
  );
}
function View({ d, mode, fields, initial, dark, treeTargets, churn }: any) {
  const [field, choose] = useState<string>(initial || fields[0]),
    [result, set] = useState<any>(),
    [error, fail] = useState(""),
    [positive, focus] = useState("");
  const [showTree, toggleTree] = useState(false);
  const tree = mode === "二分类分析",
    dist = mode === "数值分布";
  useEffect(() => {
    let live = true;
    api(
      "datasets/" +
        d.id +
        "/insight?" +
        new URLSearchParams({
          field,
          kind: tree ? "binary" : dist ? "distribution" : "categories",
        }),
    )
      .then((data) => {
        if (!live) return;
        if (tree)
          focus(
            (
              data.rows.find((r: any) =>
                scenario(field)?.focus.test(r.label),
              ) ||
              data.rows.find((r: any) =>
                /^(流失|已流失|是|1(?:\.0)?|true|yes|churned|成功|违约)$/i.test(
                  r.label,
                ),
              ) ||
              data.rows[1]
            ).label,
          );
        set(data);
      })
      .catch((e) => {
        if (live) fail(e.message);
      });
    return () => {
      live = false;
    };
  }, [d.id, field, mode]);
  return (
    <>
      <article style={{ marginBottom: 14 }}>
        <div
          style={{
            display: "flex",
            gap: 12,
            alignItems: "center",
            flexWrap: "wrap",
          }}
        >
          {!tree && result && (
            <SaveFigure
              dataset={d.id}
              kind={dist ? "distribution" : "categories"}
              title={field + " · " + mode}
              props={{ dist, result }}
            />
          )}
          <b>{tree ? "分类目标" : "分析字段"}</b>
          <Select
            aria-label="分析字段"
            style={{ minWidth: 165 }}
            value={field}
            options={fields.map((value: string) => ({ value, label: value }))}
            onChange={(v) => {
              set(undefined);
              fail("");
              toggleTree(false);
              choose(v);
            }}
          />
          {tree && result && (
            <>
              <b>关注类别</b>
              <Select
                aria-label="关注类别"
                style={{ minWidth: 145 }}
                value={positive}
                onChange={focus}
                options={result.rows.map((r: any) => ({
                  value: r.label,
                  label: r.label + " · " + fmt(r.value) + " 条",
                }))}
              />
              <span>
                整体占比{" "}
                {(
                  ((result.rows.find((r: any) => r.label === positive)?.value ||
                    0) *
                    100) /
                  result.n
                ).toFixed(2)}
                %
              </span>
            </>
          )}
        </div>
        {error ? (
          <Alert type="warning" message={error} />
        ) : !result ? (
          <Spin />
        ) : tree ? null : (
          <>
            <div className="flowSummary">
              {dist ? (
                <>
                  共 {fmt(result.n)} 个有效值，中位数 {result.median}，中间 50%
                  位于 {result.q1} 至 {result.q3}。按 1.5 倍四分位距规则识别出{" "}
                  {fmt(result.outliers)} 个潜在异常值。
                </>
              ) : (
                <>
                  共 {fmt(result.n)} 条有效记录、{result.groups} 个类别。「
                  {result.rows[0].label}」占比最高，为{" "}
                  {((100 * result.rows[0].value) / result.n).toFixed(2)}%。
                  {result.groups > 15 ? "仅列出数量前 15 名。" : ""}
                </>
              )}
            </div>
            <DistributionFigure {...{ dist, result, dark }} />
            <Grid
              rows={result.rows.map((r: any) => ({
                [dist ? "数值区间" : "类别"]: r.label,
                记录数: r.value,
                占比: ((100 * r.value) / result.n).toFixed(2) + "%",
              }))}
            />
          </>
        )}
      </article>
      {tree && result && (
        <>
          <div className="ctSwitch">
            <Button
              type={!showTree ? "primary" : "text"}
              onClick={() => toggleTree(false)}
            >
              分组对比
            </Button>
            <Button
              type={showTree ? "primary" : "text"}
              disabled={!treeTargets.includes(field)}
              onClick={() => toggleTree(true)}
              icon={<GitBranch size={16} />}
            >
              决策树与集成学习
            </Button>
            <small>
              {treeTargets.includes(field)
                ? "按当前关注类别统计 · 可切换类别重新分析"
                : result.n < 50 || result.rows.some((r: any) => r.value < 10)
                  ? "决策树需要至少 50 条有效记录，两类各至少 10 条。"
                  : "请检查可用分析因素数量（1–40）和会员编号唯一性。"}
            </small>
          </div>
          {showTree ? (
            <ChurnTree
              key={JSON.stringify([field, positive])}
              id={d.id}
              target={field}
              positive={positive}
            />
          ) : (
            <Churn
              key={JSON.stringify([field, positive])}
              d={d}
              target={field}
              positive={positive}
              other={result.rows.find((r: any) => r.label !== positive)?.label}
              churn={field === churn}
            />
          )}
        </>
      )}
    </>
  );
}
export default function Insights({
  d,
  children,
  jobs,
  dark,

  onNews,
  model,
  busy,
}: any) {
  const p = usePlan(d);
  const saved = useViews((s) => s.byDataset[d.id]?.mode);
  const picked =
    saved === "决策树" || (saved === "流失分析" && !p.modes.includes(saved))
      ? "二分类分析"
      : saved;
  const select = (mode: string) => remember(d.id, { mode });
  const { active, holder, tab, addMenu } = useSpecial(d, p, select);
  const mode =
    picked && (picked === free || active.includes(picked))
      ? picked
      : active[0] || free;
  if (!p.ready) return <Spin />;
  if (!p.modes.length) return children;
  return (
    <>
      {holder}
      <div className="specialTools">
        <Button
          type={mode === free ? "primary" : "default"}
          onClick={() => select(free)}
        >
          {free}
        </Button>
        {active.map((m) => tab(m, m === mode))}
        {addMenu}
      </div>
      {["自动探索", "线性回归", "数值聚类"].includes(mode) ? (
        <Discovery
          key={mode}
          d={d}
          mode={mode}
          fields={p.factors}
          dark={dark}
        />
      ) : mode === "新闻模式" ? (
        <News d={d} ask={onNews} model={model} busy={busy} />
      ) : mode === free ? (
        <>
          <div className="flowSummary">{p.reason}</div>
          {children}
        </>
      ) : mode === "流失分析" ? (
        <Churn d={d} target={p.churn} />
      ) : mode === "时间趋势" ? (
        <Trend d={d} jobs={jobs} dark={dark} />
      ) : (
        <View
          key={d.id + mode}
          treeTargets={p.treeTargets}
          churn={p.churn}
          mode={mode}
          d={d}
          dark={dark}
          fields={
            mode === "二分类分析"
              ? p.binary
              : mode === "数值分布"
                ? p.numeric
                : p.categories
          }
          initial={mode === "二分类分析" ? p.target : undefined}
        />
      )}
    </>
  );
}

export function DistributionFigure({ dist, result, dark }: any) {
  return (
    <>
      {dist ? (
        <>
          <p>
            横轴为数值区间，纵轴为记录数。区间包含左端点，仅最后一组包含右端点。
          </p>
          <Chart
            rows={result.rows}
            dark={dark}
            metric="记录数"
            unit="条"
            histogram
          />
        </>
      ) : (
        <div>
          {result.rows.map((r: any) => (
            <div className="newsRank" key={r.label}>
              <span style={{ width: "30%", overflowWrap: "anywhere" }}>
                {r.label}
              </span>
              <div>
                <i style={{ width: (100 * r.value) / result.n + "%" }} />
              </div>
              <b>{((100 * r.value) / result.n).toFixed(2)}%</b>
            </div>
          ))}
        </div>
      )}
    </>
  );
}
