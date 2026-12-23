import FlowStudio from "./FlowStudio";
import { Segmented } from "antd";
import React, { useEffect, useState } from "react";
import { Alert, Button, Input, Select, Checkbox, message, Space } from "antd";
import { GripVertical } from "lucide-react";
import { api, Grid, Chart, download } from "./lib";

const labels: Record<string, string> = {
  dedup: "删除重复行",
  drop: "删除缺失行",
  mean: "数值均值填补",
  clip: "四分位距截尾",
};
const key = "dataflow.workflows.v1";
function presets() {
  try {
    return JSON.parse(localStorage.getItem(key) || "[]");
  } catch {
    return [];
  }
}
export default function Workflow({ d, ds, done, dark }: any) {
  const [mode, setMode] = useState("流程画布");
  const [steps, S] = useState<string[]>(["dedup"]),
    [saved, save] = useState<any[]>(presets),
    [name, N] = useState("常规清洗"),
    [result, R] = useState<any>(),
    [busy, B] = useState(false),
    [plans, P] = useState<any[]>([]),
    [hours, H] = useState(24),
    [ok, O] = useState(false),
    [err, E] = useState("");
  const plan = plans.find((p) => p.dataset === d.id);
  const supported =
    ["books", "usgs", "worldbank", "demo"].includes(d.source?.id) &&
    !d.parent &&
    d.source.mapping &&
    !d.source.pagination;
  function reload() {
    api("refresh-plans")
      .then(P)
      .catch((e) => E(e.message));
  }
  useEffect(reload, []);
  function edit(next: string[]) {
    S(next);
    R(null);
    E("");
  }
  function move(i: number, j: number) {
    if (
      busy ||
      i === j ||
      i < 0 ||
      i >= steps.length ||
      j < 0 ||
      j >= steps.length
    )
      return;
    const next = [...steps];
    next.splice(j, 0, ...next.splice(i, 1));
    edit(next);
  }
  function persist(next: any[]) {
    try {
      localStorage.setItem(key, JSON.stringify(next));
      save(next);
      message.success("流程模板已更新");
    } catch {
      message.error("无法保存到浏览器");
    }
  }
  async function execute(confirm = false) {
    B(true);
    E("");
    try {
      const r = await api("workflows/run", { steps, dataset: d.id, confirm });
      if (confirm) done(r);
      else R(r);
    } catch (e: any) {
      E(e.message);
    } finally {
      B(false);
    }
  }
  async function schedule(enabled: boolean, dataset = d.id) {
    B(true);
    try {
      await api("refresh-plans", { dataset, hours, enabled, confirmed: ok });
      reload();
      O(false);
      message.success(enabled ? "已启用，首轮将在所选周期后执行" : "已停用");
    } catch (e: any) {
      message.error(e.message);
    } finally {
      B(false);
    }
  }
  return (
    <>
      <Segmented
        options={["流程画布", "快捷流程"]}
        value={mode}
        onChange={setMode}
      />
      <div hidden={mode !== "流程画布"}>
        <FlowStudio {...{ d, ds, dark }} />
      </div>
      <article hidden={mode === "流程画布"} className="discovery">
        <div className="specialTools">
          <h3>数据处理流程</h3>
          <Input
            disabled={busy}
            style={{ width: 160 }}
            maxLength={40}
            value={name}
            onChange={(e) => N(e.target.value)}
            placeholder="流程名称"
          />
          <Button
            disabled={!name.trim() || busy}
            onClick={() =>
              persist([
                { name: name.trim(), steps },
                ...saved.filter((t) => t.name !== name.trim()),
              ])
            }
          >
            {saved.some((t) => t.name === name.trim())
              ? "更新同名模板"
              : "保存为模板"}
          </Button>
          <Select
            disabled={busy}
            style={{ minWidth: 165 }}
            placeholder="加载模板"
            value={null}
            options={saved.map((t) => ({ value: t.name, label: t.name }))}
            onChange={(v) => {
              N(v);
              edit(saved.find((t) => t.name === v).steps);
            }}
          />
          {saved.some((t) => t.name === name.trim()) && (
            <Button
              disabled={busy}
              onClick={() =>
                persist(saved.filter((t) => t.name !== name.trim()))
              }
            >
              移除模板
            </Button>
          )}
        </div>
        <small>
          拖动调整执行顺序。模板仅保存在本浏览器，切换数据集后可重新加载。
        </small>
        <div className="flowSummary specialTools">
          <b>{d.name}</b> →
          {steps.map((s, i) => (
            <React.Fragment key={s}>
              <Space
                draggable={!busy}
                onDragStart={(e) => e.dataTransfer.setData("text/plain", s)}
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  move(steps.indexOf(e.dataTransfer.getData("text/plain")), i);
                }}
                style={{
                  background: "var(--paper)",
                  border: "1px solid #7f89ab44",
                  borderRadius: 10,
                  padding: 7,
                  cursor: "grab",
                }}
              >
                <GripVertical size={14} />
                {i + 1}. {labels[s]}
                <Button
                  disabled={busy}
                  type="text"
                  size="small"
                  aria-label={"移除" + labels[s]}
                  onClick={() => edit(steps.filter((a) => a !== s))}
                >
                  ×
                </Button>
              </Space>{" "}
              →
            </React.Fragment>
          ))}
          <b>质量检查与报告</b>
        </div>
        <div className="specialTools">
          {Object.entries(labels)
            .filter(([v]) => !steps.includes(v))
            .map(([v, l]) => (
              <Button
                disabled={busy}
                type="dashed"
                key={v}
                onClick={() => edit([...steps, v])}
              >
                ＋ {l}
              </Button>
            ))}
          <Button loading={busy} type="primary" onClick={() => execute()}>
            运行预览
          </Button>
          {result && !!steps.length && (
            <Button disabled={busy} onClick={() => execute(true)}>
              另存为新版本
            </Button>
          )}
        </div>
        {err && <Alert type="warning" message={err} />}
        {result && (
          <section className="flowReport">
            <h3>{d.name} · 数据处理报告</h3>
            <p>{result.summary}</p>
            <Grid rows={result.trace} />
            <Chart
              rows={result.trace.map((r: any) => ({
                label: r.节点,
                value: r.行数,
              }))}
              metric="节点输出行数"
              unit=" 行"
            />
            <div className="specialTools">
              <Button onClick={() => download(result.report, name + ".md")}>
                导出 Markdown
              </Button>
              <Button
                onClick={async () => {
                  try {
                    const { exportReport } = await import("./WordReport");
                    await exportReport(result, d);
                  } catch (e: any) {
                    message.error(e.message);
                  }
                }}
              >
                导出 Word
              </Button>
              <Button onClick={() => window.print()}>打印 / 保存 PDF</Button>
            </div>
            <details>
              <summary>查看输出前 10 行</summary>
              <Grid rows={result.preview} />
            </details>
          </section>
        )}
      </article>
      <article className="discovery">
        <h3>定时增量采集</h3>
        {supported && !plan?.enabled ? (
          <div className="specialTools">
            <Select
              value={hours}
              onChange={H}
              options={[6, 12, 24].map((value) => ({
                value,
                label: "每 " + value + " 小时",
              }))}
            />
            <Checkbox checked={ok} onChange={(e) => O(e.target.checked)}>
              我已确认许可涵盖定时采集、保存和导出
            </Checkbox>
            <Button disabled={!ok || busy} onClick={() => schedule(true)}>
              启用定时更新
            </Button>
          </div>
        ) : (
          !supported && (
            <p>
              请选择从教学样例、图书、世界银行或 USGS
              单页模板保存的原表。通用网页仍需手动核对。
            </p>
          )
        )}
        <small>
          服务运行期间按周期检查，整行去重，有新增才生成版本。异常自动暂停。刷新数据中心查看新版本。
        </small>
        {plans.map((p) => (
          <div className="field" key={p.id}>
            <span>
              {ds.find((a: any) => a.id === p.dataset)?.name || "已删除来源"} ·{" "}
              {p.status}{" "}
              {p.enabled
                ? " · 下次 " + new Date(p.due * 1000).toLocaleString()
                : ""}
            </span>
            {p.enabled && (
              <Button
                disabled={busy}
                onClick={() => schedule(false, p.dataset)}
              >
                停用
              </Button>
            )}
          </div>
        ))}
      </article>
    </>
  );
}
