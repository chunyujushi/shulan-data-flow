import { BoardContext } from "./Board";
import { useViews, remember } from "./views";
import React, { useEffect, useState } from "react";
import {
  Modal,
  Alert,
  ConfigProvider,
  Steps,
  Upload,
  Button,
  Checkbox,
  Input,
  Select,
  Space,
  message,
  InputNumber,
  Progress,
  Slider,
  Tag,
  Spin,
} from "antd";
import { CloudUpload, Play, Save } from "lucide-react";
import { api, Chart, Grid, download, store, fmt } from "./lib";
export function Pick({ items, value, set, ...props }: any) {
  return (
    <Select
      style={{ minWidth: 110 }}
      value={value}
      onChange={set}
      options={items.map((a: any) =>
        typeof a === "string" ? { label: a, value: a } : a,
      )}
      {...props}
    />
  );
}
function Fields({ d, types, set }: any) {
  return (
    <div className="fields">
      {d.fields.map((a: any) => (
        <div key={a.name}>
          <b>{a.name}</b>
          <small>
            缺失 {a.null} · 唯一值 {a.unique}
          </small>
          <Pick
            items={["数值", "时间", "地域", "类别", "文本"]}
            value={types[a.name] || a.type}
            set={(v: string) => set({ ...types, [a.name]: v })}
          />
        </div>
      ))}
    </div>
  );
}
export function Summary({ d, text, title = "数据摘要" }: any) {
  const summary = text || d?.summary;
  if (!summary) return null;
  return (
    <div className="flowSummary">
      <b>{title}</b>
      <small>本地统计</small>
      <div>{summary}</div>
      {d?.cleaning && <div>{d.cleaning}</div>}
      {d?.notes?.map((t: string, i: number) => (
        <div key={i} className="qualityNote">
          {t}
        </div>
      ))}
    </div>
  );
}
export function Importer({ close, done }: any) {
  const [file, F] = useState<any>(),
    [step, S] = useState(0),
    [d, D] = useState<any>(),
    [types, T] = useState({}),
    [busy, B] = useState(false);
  const [encoding, E] = useState(""),
    [header, H] = useState(true),
    [sheet, W] = useState(""),
    [node, N] = useState("");
  const [repair, R] = useState(false),
    [err, fail] = useState<any>(),
    [delimiter, sep] = useState("");
  const reset = () => {
    R(false);
    fail(null);
  };
  async function next(fix = repair) {
    fail(null);
    if (step === 1) return S(2);
    if (file.size > 128 * 1024 ** 2) {
      fail({ message: "文件超过 128 MB，请拆分为更小的文件。" });
      return;
    }
    const form = new FormData();
    form.append("file", file);
    B(true);
    try {
      const res = await api(
        "datasets/upload?" +
          new URLSearchParams({
            preview: String(step !== 3),
            repair: String(fix),
            delimiter,
            encoding,
            header: String(header),
            sheet,
            node,
            types: JSON.stringify(step ? types : {}),
          }),
        form,
      );
      if (step === 3) done(res);
      else {
        D(res);
        R(fix);
        if (!step) T({});
        S(step === 2 ? 3 : 1);
      }
    } catch (e: any) {
      fail(e);
    } finally {
      B(false);
    }
  }
  return (
    <Modal
      open
      title="导入数据集"
      width={810}
      onCancel={close}
      footer={
        <Space>
          {step > 0 && (
            <Button
              disabled={busy}
              onClick={() => {
                fail(null);
                S(step - 1);
              }}
            >
              上一步
            </Button>
          )}
          <Button
            type="primary"
            loading={busy}
            disabled={!file}
            onClick={() => next()}
          >
            {step === 3 ? "确认导入" : "下一步"}
          </Button>
        </Space>
      }
    >
      <Steps
        current={step}
        size="small"
        className="my-6"
        items={["上传文件", "数据预览", "字段识别", "确认导入"].map(
          (title) => ({ title }),
        )}
      />
      {err && (
        <Alert
          type="error"
          showIcon
          className="my-4"
          message={err.message}
          description={err.problem?.suggestion}
          action={
            err.problem?.repairable && (
              <Button loading={busy} onClick={() => next(true)}>
                修复并预览
              </Button>
            )
          }
        />
      )}
      {!step ? (
        <>
          <Upload.Dragger
            disabled={busy}
            beforeUpload={(f) => {
              reset();
              F(f);
              return false;
            }}
            showUploadList={false}
          >
            <CloudUpload className="mx-auto my-4" color="#5954ed" size={48} />
            <h3>{file?.name || "点击或拖放数据文件至此"}</h3>
            <p>
              CSV / TSV / XLS / XLSX / JSON / JSONL / XML / Parquet / LOG · 最大
              128 MB
            </p>
          </Upload.Dragger>
          <ConfigProvider componentDisabled={busy}>
            <Space wrap className="my-4">
              <Checkbox
                checked={header}
                onChange={(e) => {
                  reset();
                  H(e.target.checked);
                }}
              >
                首行表头
              </Checkbox>
              <Pick
                items={[
                  { value: "", label: "自动编码" },
                  "utf-8-sig",
                  "gb18030",
                  "utf-16",
                ]}
                value={encoding}
                set={(v: string) => {
                  reset();
                  E(v);
                }}
              />
              <Pick
                items={["自动分隔符", "逗号", "制表符", "竖线", "分号"].map(
                  (label, i) => ({
                    label,
                    value: ["", "comma", "tab", "pipe", "semi"][i],
                  }),
                )}
                value={delimiter}
                set={(v: string) => {
                  reset();
                  sep(v);
                }}
              />
              <Input
                placeholder="Excel 工作表名"
                value={sheet}
                onChange={(e) => {
                  reset();
                  W(e.target.value);
                }}
              />
              <Input
                placeholder="XML 节点，如 .//row"
                value={node}
                onChange={(e) => {
                  reset();
                  N(e.target.value);
                }}
              />
            </Space>
          </ConfigProvider>
          <Checkbox
            disabled={busy}
            checked={repair}
            onChange={(e) => {
              R(e.target.checked);
              fail(null);
            }}
          >
            辅助修复（重命名空白或重复表头、短行末尾补空、纯空白值标为缺失）
          </Checkbox>
          <p>
            仅当短行缺少末尾列时使用补空。请先核对预览，确认导入前不会写入数据集。
          </p>
        </>
      ) : step === 1 ? (
        <>
          <Summary d={d} title={repair ? "修复预览" : "导入检查"} />
          <Grid rows={d.sample} />
        </>
      ) : step === 2 ? (
        <ConfigProvider componentDisabled={busy}>
          <Fields {...{ d, types, set: T }} />
        </ConfigProvider>
      ) : (
        <>
          <h3>
            {file.name} · {fmt(d.rows)} 行 · {d.fields.length} 列 · {d.missing}{" "}
            个缺失值
          </h3>
          <Summary d={d} title="导入摘要" />
          <Grid rows={d.sample} />
        </>
      )}
    </Modal>
  );
}
export function Govern({ d, done, submit }: any) {
  const [types, T] = useState({}),
    [dedup, D] = useState(true),
    [clip, C] = useState(false),
    [mode, M] = useState("keep");
  return (
    <div className="split">
      <article>
        <h3>字段管理</h3>
        <Fields {...{ d, types, set: T }} />
        <Button
          onClick={async () =>
            done(await api("datasets/" + d.id + "/schema", types, "PUT"))
          }
        >
          另存为新版本
        </Button>
      </article>
      <article className="form">
        <h3>质量检测与清洗</h3>
        <Summary d={d} />
        <p>
          {d.missing} 个缺失值 · {d.duplicates} 行重复记录
        </p>
        <Checkbox checked={dedup} onChange={(e) => D(e.target.checked)}>
          删除重复行
        </Checkbox>
        <Checkbox checked={clip} onChange={(e) => C(e.target.checked)}>
          按 1.5 倍四分位距截尾
        </Checkbox>
        缺失值处理
        <Pick
          value={mode}
          set={M}
          items={["保留", "删除所在行", "数值均值填充"].map((label, i) => ({
            label,
            value: ["keep", "drop", "mean"][i],
          }))}
        />
        <Button
          type="primary"
          onClick={() =>
            submit("cleaning", { dataset: d.id, dedup, clip, null: mode })
          }
        >
          清洗并生成新版本
        </Button>
      </article>
    </div>
  );
}
function measure(q: any, d: any) {
  if (q.op === "count") return { dimension: q.x, metric: "记录数", unit: "条" };
  if (q.op === "corr")
    return { dimension: "计算方法", metric: "相关系数", unit: "" };
  const match = q.y?.match(/^(.+?)[（(]([^()（）]{1,16})[）)]$/);
  const sample: Record<string, string> = {
    金额: "元",
    气温: "℃",
    月薪: "元/月",
  };
  const unit =
    q.unit?.trim() || match?.[2] || (d?.sample ? sample[q.y] : "") || "";
  const op: Record<string, string> = {
    avg: "平均",
    sum: "合计",
    max: "最大",
    min: "最小",
  };
  return { dimension: q.x, metric: op[q.op] + (match?.[1] || q.y), unit };
}
function analysisView(job: any, d: any) {
  const q = job.query;
  const { dimension, metric, unit } = measure(q, d);
  const corr = q.op === "corr";
  const heading =
    metric + "（" + (unit || (corr ? "无量纲" : "单位未注明")) + "）";
  const label = dimension === heading ? "分组 · " + dimension : dimension;
  const rows = job.result.map((r: any) => ({
    [label]: r.label,
    [heading]: r.value,
  }));
  const valid = job.result.filter((r: any) => Number.isFinite(r.value));
  const fmt = (v: number) =>
    v.toLocaleString("zh-CN", { maximumFractionDigits: 8 }) + unit;
  let summary = job.summary;
  if (!corr && valid.length) {
    const hi = valid.reduce((a: any, b: any) => (a.value >= b.value ? a : b));
    const lo = valid.reduce((a: any, b: any) => (a.value <= b.value ? a : b));
    summary =
      "在本次返回的 " +
      rows.length +
      " 组中，" +
      (hi.value === lo.value
        ? "有效分组的" + metric + "均为 " + fmt(hi.value) + "。"
        : hi.label +
          "的" +
          metric +
          "最高（" +
          fmt(hi.value) +
          "），" +
          lo.label +
          "最低（" +
          fmt(lo.value) +
          "），相差 " +
          fmt(hi.value - lo.value) +
          "。");
    if (valid.length < rows.length)
      summary += "另有 " + (rows.length - valid.length) + " 组无有效值。";
  }
  return { rows, summary, metric, unit, heading, dimension };
}
export function Result({ job, d }: any) {
  const board = React.useContext(BoardContext);
  const drill = React.useCallback(
    (label: string) => board?.pick(job.query.dataset, job.query.x, label),
    [board, job],
  );
  if (!job) return <p>选择字段和聚合方式后运行分析。</p>;
  if (job.error) return <pre>{job.error}</pre>;
  if (!job.result) return <Spin />;
  const rows = job.result;
  const { summary, metric, unit, heading, dimension } = analysisView(job, d);
  return (
    <>
      <div className="row wrap">
        <b>
          {job.query.op === "corr"
            ? job.query.x + " 与 " + job.query.y + " 的相关系数（无量纲）"
            : "按" + dimension + "分组 · " + heading}
        </b>
        {job.query.op === "avg" && (
          <small>每组有效数值之和 ÷ 该组有效数值个数</small>
        )}
      </div>
      <Chart
        rows={rows}
        metric={metric}
        unit={unit}
        color={job.query.color}
        type={job.query.chart}
        onPoint={board && job.query.op !== "corr" ? drill : undefined}
        highlight={
          board?.selected?.dataset === job.query.dataset &&
          board?.selected?.field === job.query.x
            ? board?.selected?.label
            : undefined
        }
      />
      <Summary text={summary} title="分析摘要" />
      {rows.length > 0 && (
        <p>
          共 {rows.length} 组 · 用时 {job.seconds} 秒
        </p>
      )}
    </>
  );
}
export function Explore({ d, jobs, submit, pin }: any) {
  const nums = d.fields
    .filter((f: any) => f.type === "数值")
    .map((f: any) => f.name);
  const view = useViews((s) => s.byDataset[d.id]);
  const q: any = view?.query ?? {
    x: d.fields[0].name,
    y: nums[0],
    op: "count",
    limit: 10,
    sort: "desc",
    chart: "bar",
  };
  const Q = (query: any) => remember(d.id, { query });
  const [search, S] = useState("");
  const [posting, post] = useState(false);
  useEffect(() => {
    if (view?.query) return;
    let active = true;
    api("charts/recommend", { dataset: d.id })
      .then((v) => {
        if (active && !useViews.getState().byDataset[d.id]?.query)
          Q({ ...q, ...v });
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [d.id]);
  const id = view?.job;
  const job = jobs.find((j: any) => j.id === id && j.query?.dataset === d.id);
  async function run() {
    if (posting) return;
    post(true);
    remember(d.id, { query: q, mode: "自由分析" });
    try {
      const key = await submit("analysis", { ...q, dataset: d.id });
      remember(d.id, { job: key });
    } catch (e: any) {
      message.error(e.message);
    } finally {
      post(false);
    }
  }
  const set = (k: string) => (v: any) =>
    Q({ ...q, [k]: v, ...(k === "y" ? { unit: "" } : {}) });
  function pick(k: string, label: string, values: any[], labels?: string[]) {
    return (
      <label
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          const v = e.dataTransfer.getData("text");
          if (values.includes(v)) set(k)(v);
        }}
      >
        {label}
        <Pick
          items={
            labels
              ? values.map((value, i) => ({ value, label: labels[i] }))
              : values
          }
          value={q[k]}
          set={set(k)}
        />
      </label>
    );
  }
  return (
    <div className="explore">
      <article>
        <h3>数据字段</h3>
        <Input placeholder="搜索字段" onChange={(e) => S(e.target.value)} />
        {d.fields
          .filter((a: any) => a.name.includes(search))
          .map((a: any) => (
            <div
              key={a.name}
              className="field"
              draggable
              onDragStart={(e) => e.dataTransfer.setData("text", a.name)}
              onClick={() => set(a.type === "数值" ? "y" : "x")(a.name)}
            >
              {a.name}
              <Tag>{a.type}</Tag>
            </div>
          ))}
      </article>
      <article>
        <h3>分析结果</h3>
        {job?.result &&
          Object.keys(q).some((k) => (q[k] ?? "") !== (job.query[k] ?? "")) && (
            <p>配置已修改，图表仍显示上次运行结果。点击「运行分析」更新。</p>
          )}
        <Result job={job} d={d} />
        {job?.result && (
          <>
            <Space wrap>
              <Button icon={<Save size={15} />} onClick={() => pin(id)}>
                保存图表
              </Button>
              <Button
                onClick={() =>
                  download(
                    JSON.stringify(analysisView(job, d).rows, null, 2),
                    "分析结果.json",
                  )
                }
              >
                导出 JSON
              </Button>
            </Space>
            <Grid rows={analysisView(job, d).rows} />
          </>
        )}
      </article>
      <article className="form">
        <h3>分析配置</h3>
        {pick(
          "x",
          "分组维度",
          d.fields.map((a: any) => a.name),
        )}
        {pick(
          "op",
          "聚合方式",
          ["count", "avg", "sum", "min", "max", "corr"],
          ["计数", "平均值", "求和", "最小值", "最大值", "相关系数"],
        )}
        {q.op !== "count" && pick("y", "数值指标", nums)}
        {q.op !== "count" && q.op !== "corr" && (
          <label>
            显示单位（不换算数值）
            <Input
              maxLength={16}
              value={q.unit || ""}
              placeholder={
                measure({ ...q, unit: "" }, d).unit ||
                "未注明，可填写元、件、千克等"
              }
              onChange={(e) => set("unit")(e.target.value)}
            />
          </label>
        )}
        {pick(
          "chart",
          "图表类型",
          ["bar", "line", "area", "pie", "scatter"],
          ["柱状图", "折线图", "面积图", "环形图", "分类散点图"],
        )}
        {pick(
          "sort",
          "排序",
          ["desc", "asc", "x"],
          ["指标降序", "指标升序", "维度升序"],
        )}
        <Input
          placeholder="维度包含…"
          value={q.filter || ""}
          onChange={(e) => set("filter")(e.target.value)}
        />
        <div className="row">
          显示组数
          <Input
            type="number"
            style={{ width: 78 }}
            min={1}
            max={200}
            value={q.limit}
            onChange={(e) => set("limit")(Number(e.target.value))}
          />
          <input
            type="color"
            value={q.color || "#5954ed"}
            onChange={(e) => set("color")(e.target.value)}
          />
        </div>
        <Button
          type="primary"
          icon={<Play size={14} />}
          loading={
            posting || job?.status === "排队中" || job?.status === "运行中"
          }
          onClick={run}
        >
          运行分析
        </Button>
      </article>
    </div>
  );
}
import { SaveFigure } from "./figures";
export function ReplayFigure({ rows, dark, range, total, mode }: any) {
  return (
    <>
      <small>
        {mode} · 已发送 {fmt(total)} 条 · 横轴为回放秒序
        {range ? " · 原始时段 " + range : ""}
      </small>
      <Chart
        dark={dark}
        type="area"
        replay
        color="#16b7ba"
        metric="发送速率"
        unit=" 条/s"
        rows={rows}
      />
    </>
  );
}
export function Live({ d, s, update, dark, health, runningName }: any) {
  const fields: any[] = d.fields;
  const timeCandidate =
    fields.find(
      (f) =>
        f.unique > 1 &&
        /发布时间|发生时间|交易时间|timestamp|published/i.test(f.name),
    ) ||
    fields.find(
      (f) =>
        f.unique > 1 &&
        (f.type === "时间" || /日期|时间|date|年份/i.test(f.name)),
    );
  const headline = fields.find((f) =>
    /^(标题|新闻标题|headline|title)$/i.test(f.name),
  );
  const topic = "新闻主题（本地识别）";
  const statistics = fields.map((f) => f.name);
  if (headline && timeCandidate && !statistics.includes(topic))
    statistics.unshift(topic);
  const [positive, focus] = useState("");
  const [levels, levelsSet] = useState<string[]>([]);
  const [overall, showOverall] = useState(false);
  const category =
    fields.find((f) => f.unique === 2 && /流失|churn/i.test(f.name)) ||
    fields.find(
      (f) =>
        f.unique > 1 &&
        /流失|类别|分类|地区|城市|渠道|状态|类型|主题|来源$/.test(f.name),
    ) ||
    fields.find(
      (f) =>
        f.unique > 1 &&
        f.unique <= 80 &&
        f.type === "类别" &&
        !/编号|ID|手机|姓名/i.test(f.name),
    );
  const [rate, R] = useState(1000),
    [loop, L] = useState(false),
    [mode, M] = useState(timeCandidate ? "timeline" : "uniform"),
    [timeField, T] = useState(timeCandidate?.name || fields[0].name),
    [duration, D] = useState(60),
    [starting, begin] = useState(false),
    [field, F] = useState(
      (headline && timeCandidate ? topic : category?.name) ||
        fields.find((f) => !/编号|ID|手机|姓名/i.test(f.name))?.name ||
        fields[0].name,
    );
  useEffect(() => {
    let live = true;
    focus("");
    levelsSet([]);
    if (fields.find((f) => f.name === field)?.unique === 2) {
      api(
        "datasets/" +
          d.id +
          "/insight?" +
          new URLSearchParams({ field, kind: "binary" }),
      )
        .then((result) => {
          if (!live) return;
          const vals = result.rows.map((v: any) => v.label);
          levelsSet(vals);
          focus(
            vals.find((v: string) =>
              /^(流失|已流失|是|yes|true|1|1.0|churned)$/i.test(v),
            ) || vals[0],
          );
        })
        .catch(() => {});
    }
    return () => {
      live = false;
    };
  }, [field, d.id]);
  const active = !!s.id && !s.done;
  const same = s.dataset === d.id;
  const [previous, setPrevious] = useState<any>({});
  useEffect(() => {
    let live = true;
    if (!active && !same)
      api("streams?dataset=" + encodeURIComponent(d.id))
        .then((v) => {
          if (live) setPrevious(v);
        })
        .catch(() => {
          if (live) setPrevious({});
        });
    return () => {
      live = false;
    };
  }, [active, same, d.id, s.id]);
  const shown = active || same ? s : previous;
  const locked = active || starting;
  const currentMode = active ? s.mode || "fixed" : mode;
  const options = [
    { label: "历史时间轴", value: "timeline" },
    { label: "均匀演示", value: "uniform" },
    { label: "固定速率", value: "fixed" },
  ];
  const series = (shown.history || []).map((value: number, i: number) => ({
    label:
      (shown.elapsed || shown.history.length) -
      shown.history.length +
      i +
      1 +
      "秒",
    value,
  }));
  const figure = {
    rows: series,
    mode: options.find((o) => o.value === shown.mode)?.label || "固定速率",
    total: shown.total,
    range: shown.firstTime
      ? (shown.intervals?.[0]?.[0] || shown.firstTime) +
        " 至 " +
        (shown.until || shown.lastTime)
      : "",
  };
  const rateProps = {
    type: "line",
    color: "#13998d",
    unit: "%",
    metric: "累计「" + shown.positive + "」占比",
    rows: series.map((v: any, i: number) => ({
      ...v,
      value: shown.rates?.[i] ?? null,
    })),
  };
  const ranking = overall ? shown.cumulative : shown.ranking;
  const base = overall ? shown.total : shown.window;
  const startReplay = async () => {
    begin(true);
    try {
      update(
        await api("streams/start", {
          dataset: d.id,
          rate,
          loop,
          field: field === topic && headline ? headline.name : field,
          topic: field === topic && !!headline,
          positive,
          mode,
          timeField,
          duration,
        }),
      );
    } catch (e: any) {
      message.error(e.message);
    } finally {
      begin(false);
    }
  };
  const control = async (action: string) =>
    update(await api("streams/" + s.id + "/" + action, {}));
  return (
    <>
      <article>
        <div className="row wrap">
          <b>{health.cluster ? "Kafka → Flink SQL" : "本地回放"}</b>
          <Pick
            aria-label="回放模式"
            items={options}
            value={currentMode}
            set={M}
            disabled={locked}
          />
          {currentMode === "timeline" && (
            <Space>
              时间列
              <Pick
                aria-label="时间列"
                items={fields.map((f) => f.name)}
                value={active ? s.timeField : timeField}
                set={T}
                disabled={locked}
              />
            </Space>
          )}
          <Space>
            统计字段
            <Pick
              aria-label="统计字段"
              items={statistics}
              value={active ? (s.topic ? topic : s.field) : field}
              set={F}
              disabled={locked}
            />
          </Space>
          {((!active && levels.length > 0) || (active && s.positive)) && (
            <Space>
              关注类别
              <Pick
                value={active ? s.positive : positive}
                set={focus}
                items={levels}
                disabled={locked}
              />
            </Space>
          )}
          {currentMode === "fixed" ? (
            <Space>
              <Slider
                style={{ width: 125 }}
                min={1}
                max={10000}
                step={1}
                value={active ? s.rate : rate}
                onChange={R}
                disabled={locked}
              />
              <InputNumber
                aria-label="每秒条数"
                min={1}
                max={10000}
                precision={0}
                value={active ? s.rate : rate}
                onChange={(v) => v && R(v)}
                disabled={locked}
              />
              条/s
            </Space>
          ) : (
            <Space>
              每轮约
              <InputNumber
                aria-label="回放秒数"
                min={5}
                max={600}
                precision={0}
                value={active ? s.duration : duration}
                onChange={(v) => v && D(v)}
                disabled={locked}
              />
              秒
            </Space>
          )}
          <Checkbox
            disabled={locked}
            checked={active ? s.loop : loop}
            onChange={(e) => L(e.target.checked)}
          >
            循环
          </Checkbox>
          {active ? (
            <Space>
              <Button
                onClick={() => control(s.state === "暂停" ? "resume" : "pause")}
              >
                {s.state === "暂停" ? "恢复" : "暂停"}
              </Button>
              <Button danger onClick={() => control("stop")}>
                停止
              </Button>
            </Space>
          ) : (
            <Button type="primary" loading={starting} onClick={startReplay}>
              开始回放
            </Button>
          )}
        </div>
        <div className="flowSummary">
          {active && !same && (
            <div>
              当前运行数据集为「{runningName || s.dataset}
              」，下方指标和图表均归属该任务。
            </div>
          )}
          {currentMode === "timeline"
            ? "按原始时间从早到晚回放，每秒代表等长的历史区间。密集时多发，空档不发，缺失或无效时间跳过。"
            : currentMode === "uniform"
              ? "模拟进度 · 保留原表行序，按所选时长分批发送。适合会员等静态快照，不能据此推断历史变化。"
              : "按原表顺序以指定速率发送，适合观察吞吐量。"}
          {!active && (
            <div>
              当前数据集 {fmt(d.rows)} 条 ·{" "}
              {currentMode === "fixed"
                ? "预计每轮 " + Math.ceil(d.rows / rate) + " 秒"
                : "每秒最多发送 10,000 条，密集区间可能延长回放。"}
            </div>
          )}
        </div>
        {shown.id && (
          <div>
            <div className="row wrap">
              <b>
                {active ? "本次" : "上次"}回放 ·{" "}
                {options.find((o) => o.value === shown.mode)?.label ||
                  "固定速率"}{" "}
                · {shown.topic ? topic : shown.field}
              </b>
              {shown.cursor && (
                <span>
                  {shown.timeField}　{shown.cursor} 至 {shown.until}
                </span>
              )}
              <span>
                {shown.cycle
                  ? "第 " +
                    shown.cycle +
                    " 轮 · " +
                    shown.tick +
                    " / " +
                    shown.duration +
                    " 秒 · "
                  : ""}
                {fmt(shown.total)} 条已发送
                {shown.skipped
                  ? " · 跳过 " + shown.skipped + " 条无效时间"
                  : ""}
              </span>
            </div>
            {shown.size && (
              <Progress
                showInfo={false}
                strokeColor="#15988c"
                percent={Math.min(
                  100,
                  100 *
                    (shown.tick
                      ? shown.tick / shown.duration
                      : shown.total
                        ? (((shown.total - 1) % shown.size) + 1) / shown.size
                        : 0),
                )}
              />
            )}
          </div>
        )}
      </article>
      <div className="split">
        <article>
          <div className="row wrap">
            <h3>
              发送速率 · 条/s{" · "}
              {active
                ? s.state
                : shown.error
                  ? "失败"
                  : shown.id
                    ? "已结束"
                    : "待回放"}
            </h3>
            {series.length > 0 && (
              <SaveFigure
                kind="replay"
                dataset={shown.dataset}
                title={
                  figure.mode +
                  " · " +
                  (shown.topic ? "新闻主题" : shown.field) +
                  " · 发送速率"
                }
                props={figure}
              />
            )}
          </div>
          {series.length > 0 && (
            <div className="row wrap">
              <div>
                <strong>{series.at(-1).value}</strong> 条/s · 最近
              </div>
              <div>
                <strong>{Math.max(...shown.history)}</strong> 条/s · 峰值
              </div>
              <div>
                <strong>{shown.elapsed || series.length}</strong> 秒已回放
              </div>
            </div>
          )}
          {series.length ? (
            <ReplayFigure {...figure} dark={dark} />
          ) : (
            <div className="flowSummary">
              {active
                ? "等待首批数据…"
                : "开始回放后，这里会显示每秒发送的记录数。"}
            </div>
          )}
          {shown.elapsed > series.length && (
            <small>仅展示和保存最近 {series.length} 秒</small>
          )}
          {shown.numericCount > 0 && (
            <div className="flowSummary">
              发送端累计 · {shown.field}　总和{" "}
              {fmt(+shown.numericTotal.toFixed(3))}　均值{" "}
              {fmt(+(shown.numericTotal / shown.numericCount).toFixed(3))}　有效{" "}
              {shown.numericCount} 条（原字段单位）
            </div>
          )}
          <pre>{shown.error}</pre>
        </article>
        <article>
          <div className="row wrap">
            <h3>{shown.topic ? topic : shown.field || field} · 前 10 名</h3>
            <Space>
              <Button
                type={!overall ? "primary" : "text"}
                onClick={() => showOverall(false)}
              >
                最近 5 秒窗口
              </Button>
              <Button
                disabled={!shown.cumulative}
                type={overall ? "primary" : "text"}
                onClick={() => showOverall(true)}
              >
                累计发送
              </Button>
            </Space>
          </div>
          <strong>{fmt((overall ? shown.total : shown.window) || 0)}</strong>{" "}
          {overall ? "条已发送（包含循环）" : "条已处理 · 最近完成窗口"}
          {ranking?.map(([k, n]: any, i: number) => (
            <div
              key={k}
              style={{
                display: "grid",
                gridTemplateColumns: "minmax(0,1fr) 30% auto",
                gap: 10,
                alignItems: "center",
                marginTop: 12,
              }}
            >
              <span
                title={k}
                style={{
                  overflow: "hidden",
                  whiteSpace: "nowrap",
                  textOverflow: "ellipsis",
                }}
              >
                {i + 1}　{k}
              </span>
              <Progress
                percent={base ? (100 * n) / base : 0}
                size="small"
                strokeColor={i === 0 ? "#16b7ba" : "#818cf8"}
                showInfo={false}
              />
              <b>
                {fmt(n)} · {base ? ((100 * n) / base).toFixed(1) : 0}%
              </b>
            </div>
          ))}
        </article>
      </div>
      {shown.rates?.length > 0 && (
        <article style={{ marginTop: 16 }}>
          <div className="row wrap">
            <h3>
              {rateProps.metric} · {shown.rates.at(-1) ?? "—"}%
            </h3>
            <SaveFigure
              dataset={shown.dataset}
              kind="trend"
              title={shown.field + " · " + rateProps.metric + "（回放）"}
              props={rateProps}
            />
          </div>
          <small>
            发送端累计关注记录 ÷
            累计有效记录，包含循环。按回放秒序展示，静态数据的变化仅反映行序。
          </small>
          <Chart {...rateProps} dark={dark} />
        </article>
      )}
    </>
  );
}
