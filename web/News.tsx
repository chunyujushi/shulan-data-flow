import { SaveFigure } from "./figures";
import React, { useState, useEffect } from "react";
import { Button, Select, Segmented, Spin, Alert } from "antd";
import { Sparkles } from "lucide-react";
import { api, Grid, fmt } from "./lib";
import "./news.css";

const regions = ["国内", "国际", "跨境", "未判定"];
const colors = ["#248579", "#536ac5", "#c9843d", "#98a6b4"];
export default function News({ d, ask, model, busy }: any) {
  const names: string[] = d.fields.map((f: any) => f.name);
  const match = (re: RegExp) => names.find((k) => re.test(k)) || "";
  const [opts, set] = useState({
    summary: match(
      /^(简介|摘要|新闻摘要|内容摘要|summary|brief|description)$/i,
    ),
    title: match(/标题|新闻名|headline|^title$/i),
    date: match(/发布时间|发布日期|新闻时间|日期|published|^date$|^time$/i),
    click: match(
      /点击量|阅读量|浏览量|点击数|阅读数|浏览数|^(views|clicks|hits|viewcount|readcount)$/i,
    ),
    area: match(
      /^(国内外|新闻地区|新闻范围|地域|region|国家|国家地区|country)$/i,
    ),
    span: "day",
  });
  const [data, show] = useState<any>(),
    [review, filter] = useState("全部"),
    [error, fail] = useState(""),
    [counts, preferCounts] = useState(false);
  useEffect(() => {
    let live = true;
    if (opts.title)
      api("datasets/" + d.id + "/news", opts)
        .then((v) => {
          if (live) show(v);
        })
        .catch((e) => {
          if (live) fail(e.message);
        });
    return () => {
      live = false;
    };
  }, [opts, d.id]);
  function change(key: string, value: string) {
    filter("全部");
    show(undefined);
    fail("");
    set({ ...opts, [key]: value });
  }
  const hits = !!data?.coverage && !counts,
    metric = hits ? "clicks" : "n",
    unit = hits ? "次" : "篇";
  const topics = [...(data?.topics || [])].sort(
    (a, b) => (b[metric] || 0) - (a[metric] || 0),
  );
  const max = topics[0]?.[metric] || 1;
  const peak = Math.max(
    1,
    ...(data?.timeline || []).map((row: any) =>
      regions.reduce((n, k) => n + (row.regions[k]?.[metric] || 0), 0),
    ),
  );
  const unknown = data?.regions.find((r: any) => r.label === "未判定")?.n || 0;
  const options = names.map((value) => ({ value, label: value }));
  return (
    <div className="newsView">
      <article>
        <div className="row wrap">
          <h3>新闻热点与国内外趋势</h3>
          {data?.coverage > 0 && (
            <Segmented
              options={["点击 / 阅读量", "报道量"]}
              value={counts ? "报道量" : "点击 / 阅读量"}
              onChange={(v) => preferCounts(v === "报道量")}
            />
          )}
        </div>
        <div className="newsPick">
          {(
            [
              ["title", "新闻标题"],
              ["summary", "辅助判断的摘要"],
              ["date", "发布时间"],
              ["click", "点击或阅读量"],
              ["area", "国内外标记"],
            ] as const
          ).map(([key, label]) => (
            <label key={key}>
              {label}
              <Select
                aria-label={label}
                value={opts[key] || undefined}
                placeholder={
                  key === "area"
                    ? "按标题与简介估计"
                    : key === "title"
                      ? "请选择标题字段"
                      : "未提供"
                }
                allowClear
                showSearch
                options={options}
                onChange={(v) => change(key, v || "")}
              />
            </label>
          ))}
        </div>
        {!opts.title ? (
          <Alert message="选择标题字段即可开始，时间、阅读量与地区字段可选。" />
        ) : error ? (
          <Alert type="warning" message={error} />
        ) : !data ? (
          <Spin />
        ) : (
          <>
            <div className="churnTotals">
              {[
                ["有效标题", fmt(data.n) + " 篇"],
                [
                  hits ? opts.click + "合计" : "主题分组",
                  hits ? fmt(data.clicks) + " 次" : data.topics.length + " 组",
                ],
                ["有热度数据", fmt(data.coverage) + " 篇"],
                ["主题待判定", fmt(data.pending) + " 篇"],
                ["地区未判定", fmt(unknown) + " 篇"],
              ].map(([k, v]) => (
                <div key={k}>
                  {k}
                  <strong>{v}</strong>
                </div>
              ))}
            </div>
            <p>
              {data.coverage
                ? "点击或阅读量覆盖 " +
                  data.coverage +
                  "/" +
                  data.n +
                  " 篇，缺失不计入热度。"
                : "没有可用的点击或阅读量，当前按报道篇数统计，不能据此判断读者关注度。"}{" "}
              地区优先使用明确标记，否则按标题与简介估计。主题根据标题中的明确用词、组合线索或摘要佐证判断，线索不足或冲突时暂不归类。
            </p>
            <div className="flowSummary">
              <b>想知道哪些话题更受关注，国内外报道有何变化？</b>
              <div className="newsButtons">
                <Button
                  disabled={busy}
                  icon={<Sparkles size={15} />}
                  onClick={() => ask(opts, false)}
                >
                  问小澜 · 本地解读
                </Button>
                {model && (
                  <Button
                    disabled={busy}
                    type="primary"
                    onClick={() => ask(opts, true)}
                  >
                    发送汇总给 {model} 解读
                  </Button>
                )}
              </div>
              <small>
                {model
                  ? "仅点击发送后共享分类汇总和最近 12 个发布时段的统计，不发送原文。"
                  : "未配置模型时，小澜使用本地统计。"}
                {data.coverage > 0 ? " 解读优先使用有效热度数据。" : ""}
              </small>
            </div>
          </>
        )}
      </article>
      {data && (
        <>
          <div className="newsSplit">
            <article>
              <h3>主题排行 · {hits ? opts.click : "报道量"}</h3>
              <p>
                已归类 {fmt(data.n - data.pending)} / {fmt(data.n)} 篇 · 覆盖率{" "}
                {(((data.n - data.pending) * 100) / data.n).toFixed(1)}%
              </p>
              {data.pending > 0 && (
                <Button
                  onClick={() => {
                    filter("待判定");
                    document
                      .getElementById("newsReview")
                      ?.scrollIntoView({ behavior: "smooth", block: "center" });
                  }}
                >
                  查看 {data.pending} 篇待判定原因
                </Button>
              )}
              {!topics.length && <p>当前没有证据充分的主题，暂不排名。</p>}
              {topics.length > 0 && (
                <SaveFigure
                  dataset={d.id}
                  kind="topics"
                  title={"新闻主题排行 · " + (hits ? opts.click : "报道量")}
                  props={{ topics, metric, max, unit }}
                />
              )}
              <TopicsFigure {...{ topics, metric, max, unit }} />
              <h3>地区构成</h3>
              <SaveFigure
                dataset={d.id}
                kind="regions"
                title={"新闻地区构成 · " + (hits ? opts.click : "报道量")}
                props={{
                  data: { regions: data.regions, [metric]: data[metric] },
                  metric,
                  unit,
                }}
              />
              <RegionsFigure {...{ data, metric, unit }} />
            </article>
            <article>
              <div className="row wrap">
                <h3>按发布时间比较</h3>
                <Segmented
                  size="small"
                  value={opts.span}
                  options={[
                    { label: "小时", value: "hour" },
                    { label: "天", value: "day" },
                    { label: "月", value: "month" },
                  ]}
                  onChange={(v) => change("span", String(v))}
                />
              </div>
              <p>
                {hits
                  ? "按文章发布时间汇总累计热度，并非实际点击发生时间。"
                  : "每个时段统计发布篇数。"}{" "}
                {data.missingTime} 篇缺少有效时间。
                {data.periods > 60 ? "仅显示最近 60 个有数据的时段。" : ""}
              </p>
              {data.periods < 2 && (
                <Alert
                  message={
                    data.periods
                      ? "只有一个发布时段，可切换到小时或补充其他日期。"
                      : "请指定发布时间，才能比较时段变化。"
                  }
                  type="info"
                  showIcon
                />
              )}
              {data.timeline.length > 0 && (
                <SaveFigure
                  dataset={d.id}
                  kind="timeline"
                  title={
                    "新闻发布时间 · 按" +
                    (opts.span === "hour"
                      ? "小时"
                      : opts.span === "day"
                        ? "天"
                        : "月") +
                    " · " +
                    (hits ? opts.click + "（按发布时间累计）" : "报道量")
                  }
                  props={{
                    data: { timeline: data.timeline },
                    metric,
                    unit,
                    peak,
                    opts: { span: opts.span },
                  }}
                />
              )}
              <TimelineFigure {...{ data, metric, unit, peak, opts }} />
            </article>
          </div>
          <article>
            <h3>{data.coverage ? "单篇热度排行" : "新闻明细"} · 最多 20 篇</h3>
            <Grid
              rows={data.articles.map((a: any) => ({
                标题: a.title,
                主题: a.topic,
                地区: a.region,
                发布时间: a.time,
                ...(data.coverage ? { "热度（次）": a.click } : {}),
              }))}
            />
          </article>
          <article id="newsReview">
            <div className="row wrap">
              <h3>分类依据</h3>
              <Select
                aria-label="按主题复核"
                style={{ minWidth: 165 }}
                value={review}
                onChange={filter}
                options={[
                  "全部",
                  "地区未判定",
                  "待判定",
                  ...topics.map((t) => t.label),
                ].map((value) => ({ value, label: value }))}
              />
            </div>
            <p>
              待判定新闻保留在总数和地区统计中，不参与主题排名。覆盖率表示已归类比例，不能代表准确率。
              {data.n > 1000 ? "仅展示前 1,000 篇的依据。" : ""}
            </p>
            <Grid
              key={review}
              rows={data.review
                .filter(
                  (r: any) =>
                    review === "全部" ||
                    (review === "地区未判定"
                      ? r.region === "未判定"
                      : r.topic === review),
                )
                .map((r: any) => ({
                  主题: r.topic,
                  主题依据: r.evidence,
                  标题: r.title,
                  地区: r.region,
                  地区依据: r.regionEvidence,
                }))}
            />
          </article>
        </>
      )}
    </div>
  );
}

export function TopicsFigure({
  topics,
  metric,
  max,
  unit,
}: {
  topics: any[];
  metric: string;
  max: number;
  unit: string;
}) {
  return (
    <>
      {topics.map((t) => (
        <div className="newsRank" key={t.label}>
          <span>{t.label}</span>
          <div>
            <i style={{ width: (100 * (t[metric] || 0)) / max + "%" }} />
          </div>
          <b>{t[metric] == null ? "—" : fmt(t[metric]) + unit}</b>
        </div>
      ))}
    </>
  );
}

export function RegionsFigure({ data, metric, unit }: any) {
  return (
    <>
      {regions.map((k, i) => {
        const g = data.regions.find((r: any) => r.label === k);
        return (
          <div className="newsRank" key={k}>
            <span>{k}</span>
            <div>
              <i
                style={{
                  background: colors[i],
                  width: (100 * (g?.[metric] || 0)) / (data[metric] || 1) + "%",
                }}
              />
            </div>
            <b>{g?.[metric] == null ? "—" : fmt(g[metric]) + unit}</b>
          </div>
        );
      })}
    </>
  );
}

export function TimelineFigure({ data, metric, unit, peak, opts }: any) {
  return (
    <>
      <div className="newsButtons">
        {regions.map((k, i) => (
          <span key={k}>
            <b style={{ color: colors[i] }}>● </b>
            {k}
          </span>
        ))}
      </div>
      <div className="newsTimeline">
        {data.timeline.map((t: any) => (
          <div key={t.label}>
            <b>
              {t.label}
              {opts.span === "hour" ? ":00" : ""}
            </b>
            <div className="newsStack">
              {regions.map((k, i) => (
                <i
                  key={k}
                  style={{
                    background: colors[i],
                    width: (100 * (t.regions[k]?.[metric] || 0)) / peak + "%",
                  }}
                />
              ))}
            </div>
            <small>
              {regions
                .map(
                  (k) =>
                    k +
                    " " +
                    (t.regions[k]?.[metric] == null
                      ? "—"
                      : fmt(t.regions[k][metric]) + unit),
                )
                .join("　")}
            </small>
          </div>
        ))}
      </div>
    </>
  );
}
