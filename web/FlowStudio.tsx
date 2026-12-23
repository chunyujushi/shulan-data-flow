import React, { useState, useRef } from "react";
import {
  Button,
  Input,
  Select,
  Checkbox,
  message,
  Modal,
  InputNumber,
} from "antd";
import {
  Database,
  Globe,
  Brush,
  Filter,
  Merge,
  ChartColumn,
  ChartPie,
  Play,
  Save,
  Trash2,
  Maximize,
  Minimize,
  Undo2,
  Workflow,
} from "lucide-react";
import {
  ReactFlow,
  ReactFlowProvider,
  Handle,
  Position,
  Controls,
  Background,
  useReactFlow,
  addEdge,
  MarkerType,
  Node,
  Edge,
  useNodesState,
  useEdgesState,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import "./studio.css";
import { api, Grid, Chart, download } from "./lib";
import { SaveFigure } from "./figures";

const demo = "demo://dataflow/weather",
  time = "时间（UTC）",
  temp = "气温（℃）",
  hum = "湿度（%）",
  key = "dataflow.studio.v1";
const tools: any = {
  dataset: ["数据集", Database, "#307ae5"],
  collect: ["网址采集", Globe, "#307ae5"],
  clean: ["数据清洗", Brush, "#009589"],
  filter: ["条件筛选", Filter, "#009589"],
  union: ["合并分支", Merge, "#009589"],
  group: ["分组分析", ChartColumn, "#7961e8"],
  plot: ["可视化", ChartPie, "#dc6380"],
};
const clean: any = {
    mean: "均值填补",
    drop: "删除缺失行",
    dedup: "删除重复行",
    clip: "四分位距截尾",
  },
  ops: any = {
    count: "记录数",
    mean: "平均值",
    sum: "合计",
    min: "最小值",
    max: "最大值",
  },
  charts: any = { bar: "柱状图", line: "折线图", pie: "饼图", area: "面积图" };
const source = (k: string) => ["dataset", "collect"].includes(k);
function block(
  id: string,
  kind: string,
  x: number,
  y: number,
  data: any = {},
): Node {
  return { id, type: "step", position: { x, y }, data: { kind, ...data } };
}
function example(d: any, weather = true) {
  const group = (metric: string) =>
    weather
      ? { by: time, grain: "day", op: "mean", metric }
      : { op: "count", by: metric };
  const fields = d.fields.filter((f: any) => !/id|编号/i.test(f.name));
  return {
    name: weather ? "气象观测 · 每日双指标" : "数据集 · 双维度对比",
    nodes: [
      weather
        ? block("a", "collect", 0, 85, { url: demo })
        : block("a", "dataset", 0, 85, { dataset: d.id }),
      block("b", "clean", 218, 85, { action: weather ? "mean" : "dedup" }),
      block(
        "c",
        "group",
        436,
        0,
        group(weather ? temp : fields[0]?.name || ""),
      ),
      block(
        "d",
        "group",
        436,
        170,
        group(weather ? hum : fields[1]?.name || ""),
      ),
      block("e", "plot", 654, 0, { chart: "line" }),
      block("f", "plot", 654, 170, { chart: "bar" }),
    ],
    edges: ["ab", "bc", "bd", "ce", "df"].map((id) => ({
      id,
      source: id[0],
      target: id[1],
    })),
  };
}
function Step({ data: a, selected }: any) {
  const [title, Icon, color] = tools[a.kind];
  return (
    <div
      className={"flowStep " + (selected ? "picked" : "")}
      style={{ "--ink": color } as any}
    >
      {!source(a.kind) && <Handle type="target" position={Position.Left} />}
      <Icon size={30} />
      <div>
        <b>{title}</b>
        <span title={a.sub}>{a.sub}</span>
      </div>
      {a.r && (
        <small style={{ color: a.r.error ? "#ed7758" : undefined }}>
          {a.r.error
            ? a.r.skipped
              ? "已跳过"
              : "运行失败"
            : a.r.count + (["plot", "group"].includes(a.kind) ? " 组" : " 行")}
        </small>
      )}
      {a.kind !== "plot" && <Handle type="source" position={Position.Right} />}
    </div>
  );
}
const nodeTypes = { step: Step };
function saved() {
  try {
    return JSON.parse(localStorage.getItem(key) || "[]");
  } catch {
    return [];
  }
}
export default function FlowStudio(props: any) {
  return (
    <ReactFlowProvider>
      <Editor {...props} />
    </ReactFlowProvider>
  );
}
function Editor({ d, ds, dark }: any) {
  const init = example(d),
    [nodes, N, onNodes] = useNodesState<Node>(init.nodes),
    [edges, E, onEdges] = useEdgesState<Edge>(init.edges),
    [name, T] = useState(init.name),
    [templates, L] = useState<any[]>(saved),
    [active, A] = useState("a"),
    [results, R] = useState<any>({}),
    [busy, B] = useState(false),
    [wide, W] = useState(false),
    [preview, P] = useState(false),
    [undo, U] = useState<any[]>([]);
  const flow = useReactFlow(),
    host = useRef<HTMLDivElement>(null);
  const node = nodes.find((n) => n.id === active),
    a: any = node?.data,
    r = results[active];
  const get = (id: string): any => nodes.find((n) => n.id === id)?.data;
  const data = (id: string) => ds.find((v: any) => v.id === id);
  function fields(id: string, depth = 0): string[] {
    const v = get(id);
    if (!v || depth > 32) return [];
    if (v.kind === "dataset")
      return data(v.dataset)?.fields.map((f: any) => f.name) || [];
    if (v.kind === "collect")
      return v.url === demo ? [time, temp, hum] : results[id]?.columns || [];
    return fields(edges.find((e) => e.target === id)?.source || "", depth + 1);
  }
  const fit = () =>
    setTimeout(() => flow.fitView({ padding: 0.1, duration: 250 }), 80);
  function snapshot() {
    return { nodes, edges, name };
  }
  function remember() {
    U([...undo.slice(-29), snapshot()]);
    R({});
  }
  function restore(v: any) {
    N(v.nodes);
    E(v.edges);
    T(v.name);
    A(v.nodes[0]?.id || "");
    R({});
    fit();
  }
  function edit(p: any) {
    remember();
    N(
      nodes.map((n) =>
        n.id === active ? { ...n, data: { ...n.data, ...p } } : n,
      ),
    );
  }
  function remove(id: string) {
    remember();
    N(nodes.filter((n) => n.id !== id));
    E(edges.filter((e) => e.target !== id && e.source !== id && e.id !== id));
    A("");
  }
  function insert(k: string, x?: number, y?: number) {
    if (busy) return;
    if (nodes.length >= 32) return message.warning("最多 32 个节点");
    const rect = host.current!.getBoundingClientRect();
    const pos = flow.screenToFlowPosition({
      x: x ?? rect.x + rect.width / 2,
      y: y ?? rect.y + rect.height / 2,
    });
    pos.x -= 84;
    pos.y -= 34;
    if (x === undefined)
      while (
        nodes.some(
          (n) =>
            Math.abs(pos.x - n.position.x) < 172 &&
            Math.abs(pos.y - n.position.y) < 80,
        )
      )
        pos.y += 95;
    const id = "n" + Date.now();
    remember();
    N([
      ...nodes,
      block(
        id,
        k,
        pos.x,
        pos.y,
        (
          {
            dataset: { dataset: d.id },
            clean: { action: "dedup" },
            group: { op: "count" },
            plot: { chart: "bar" },
            collect: { url: "" },
          } as any
        )[k],
      ),
    ]);
    A(id);
    if (x === undefined) fit();
  }
  function connect(c: any) {
    const from = get(c.source).kind,
      to = get(c.target).kind;
    if ((from === "group") !== (to === "plot"))
      return message.warning("分组分析的输出请连接可视化节点");
    if (
      edges.some(
        (e) =>
          e.target === c.target && (to !== "union" || e.source === c.source),
      )
    )
      return message.warning("已有输入。多路输入请使用合并分支");
    const seen = new Set([c.target]);
    for (const id of seen)
      edges.filter((e) => e.source === id).forEach((e) => seen.add(e.target));
    if (seen.has(c.source)) return message.warning("不能连接成环");
    remember();
    E(addEdge(c, edges));
    A(c.target);
  }
  function save() {
    if (!name.trim()) return message.warning("请输入流程名称");
    const item = {
      ...snapshot(),
      nodes: nodes.map((n) => ({
        ...n,
        data: { ...n.data, confirmed: false },
      })),
    };
    const next = [item, ...templates.filter((v) => v.name !== name)];
    try {
      localStorage.setItem(key, JSON.stringify(next));
      L(next);
      message.success("模板已保存在本机，同名模板已更新");
    } catch {
      message.error("本机存储空间不足");
    }
  }
  async function run() {
    const invalid = nodes.find(
      ({ id, data: v }) =>
        (v.kind === "collect" && !String(v.url || "").trim()) ||
        (!source(String(v.kind)) &&
          edges.filter((e) => e.target === id).length <
            (v.kind === "union" ? 2 : 1)),
    );
    if (invalid) {
      A(invalid.id);
      return message.warning("请补全所选节点的网址或输入连线");
    }
    B(true);
    R({});
    try {
      const res = await api("workflows/graph", {
        nodes: nodes.map(({ id, data: v }) => ({
          ...v,
          id,
          kind: v.kind === "clean" ? v.action : v.kind,
        })),
        edges: edges.map(({ source, target }) => ({ source, target })),
      });
      R(res.results);
      const err = res.order.find((id: string) => res.results[id].error);
      A(err || res.order.at(-1));
      if (err) message.warning("部分节点失败，点击节点查看原因");
      else message.success("流程已完成，点击节点可查看输出");
    } catch (e: any) {
      message.error(e.message);
    } finally {
      B(false);
    }
  }
  function select(title: string, k: string, options: any, blank?: string) {
    return (
      <label>
        {title}
        <Select
          showSearch
          optionFilterProp="label"
          placeholder={blank || "请选择"}
          value={a[k] || undefined}
          allowClear={!!blank}
          onChange={(v) => edit({ [k]: v || "" })}
          options={Object.entries(options).map(([value, label]) => ({
            value,
            label: String(label),
          }))}
        />
      </label>
    );
  }
  const cols = Object.fromEntries(fields(active).map((c) => [c, c]));
  const pick = (title: string, k: string, blank?: string) =>
    Object.keys(cols).length ? (
      select(title, k, cols, blank)
    ) : (
      <label>
        {title}
        <Input
          placeholder={blank || "输入字段名"}
          value={a[k]}
          onChange={(e) => edit({ [k]: e.target.value })}
        />
      </label>
    );
  const display = nodes.map((n) => {
    const v: any = n.data;
    return {
      ...n,
      data: {
        ...v,
        r: results[n.id],
        sub: (
          {
            dataset: data(v.dataset)?.name || "请选择数据集",
            collect: v.url === demo ? "本地气象示例" : v.url || "待填写网址",
            clean: clean[v.action],
            filter: v.text || "设置条件",
            union: "同名字段追加",
            group:
              (v.op === "count" ? v.by || "自动分组" : v.metric || "待选指标") +
              " · " +
              ops[v.op],
            plot: charts[v.chart],
          } as any
        )[v.kind],
      },
      selected: n.id === active,
    };
  });

  return (
    <div className={"studio " + (wide ? "studioWide" : "")}>
      <div className="studioBar">
        <Workflow color="#7865ea" />
        <Input
          aria-label="流程名称"
          variant="borderless"
          style={{ width: 190, fontWeight: 600 }}
          value={name}
          onChange={(e) => T(e.target.value)}
        />
        <Select
          disabled={busy}
          value={null}
          placeholder="加载模板"
          style={{ width: 145 }}
          options={[
            "气象双分支",
            "当前数据集",
            "空白画布",
            ...templates.map((t) => "已存 · " + t.name),
          ].map((label, value) => ({ label, value }))}
          onChange={(i: number) => {
            remember();
            restore(
              i < 2
                ? example(d, i === 0)
                : i === 2
                  ? { name: "新流程", nodes: [], edges: [] }
                  : templates[i - 3],
            );
          }}
        />
        <Button
          disabled={busy || !undo.length}
          title="撤销"
          icon={<Undo2 size={16} />}
          onClick={() => {
            restore(undo.at(-1));
            U(undo.slice(0, -1));
          }}
        />
        <Button disabled={busy} icon={<Save size={15} />} onClick={save}>
          保存模板
        </Button>
        <Button
          title={wide ? "退出全屏" : "展开画布"}
          icon={wide ? <Minimize size={15} /> : <Maximize size={15} />}
          onClick={() => {
            W(!wide);
            fit();
          }}
        />
        <Button
          style={{ marginLeft: "auto" }}
          type="primary"
          loading={busy}
          disabled={!nodes.length}
          icon={<Play size={15} />}
          onClick={run}
        >
          运行流程
        </Button>
      </div>
      <div className="studioGrid">
        <div className="studioShelf">
          <b>节点库</b>
          {Object.entries(tools).map(([k, [title, Icon, color]]: any, i) => (
            <React.Fragment key={k}>
              {[0, 2, 5].includes(i) && (
                <small>
                  {i === 0 ? "数据输入" : i === 2 ? "加工处理" : "分析展示"}
                </small>
              )}
              <Button
                disabled={busy}
                draggable
                onDragStart={(e) =>
                  e.dataTransfer.setData("application/step", k)
                }
                onClick={() => insert(k)}
              >
                <Icon size={16} color={color} />
                {title}
              </Button>
            </React.Fragment>
          ))}
        </div>
        <div
          ref={host}
          className="studioCanvas"
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            const k = e.dataTransfer.getData("application/step");
            if (Object.hasOwn(tools, k)) insert(k, e.clientX, e.clientY);
          }}
        >
          <ReactFlow
            nodes={display}
            edges={edges}
            nodeTypes={nodeTypes}
            colorMode={dark ? "dark" : "light"}
            minZoom={0.22}
            maxZoom={2}
            fitView
            fitViewOptions={{ padding: 0.1 }}
            nodesConnectable={!busy}
            deleteKeyCode={null}
            onNodesChange={onNodes}
            onEdgesChange={onEdges}
            onConnect={connect}
            onNodeClick={(_, n) => A(n.id)}
            onPaneClick={() => A("")}
            onEdgeClick={(_, e) => A(e.id)}
            onEdgeDoubleClick={(_, e) => !busy && remove(e.id)}
            defaultEdgeOptions={{
              animated: busy,
              style: { stroke: "#8698cd", strokeWidth: 2 },
              markerEnd: { type: MarkerType.ArrowClosed, color: "#8698cd" },
            }}
          >
            <Background
              gap={19}
              size={1.2}
              color={dark ? "#455470" : "#c9d2e3"}
            />
            <Controls showInteractive={false} />
          </ReactFlow>
          <div className="studioHint">
            {nodes.length} 个节点 · {edges.length}{" "}
            条连线　从右侧圆点拖到下一节点左侧
          </div>
        </div>
        <div className="studioSide">
          <div className="studioBar">
            <b>{a ? tools[a.kind][0] : active ? "已选连线" : "画布指南"}</b>
            {active && (
              <Button
                disabled={busy}
                danger
                type="text"
                title="删除"
                icon={<Trash2 size={16} />}
                onClick={() => remove(active)}
              />
            )}
          </div>
          <fieldset
            disabled={busy}
            style={{ pointerEvents: busy ? "none" : "auto" }}
          >
            {!a ? (
              <p>
                {active
                  ? "点击删除可断开连线。"
                  : "拖入或点击节点添加。一个输出可分给多路，合并时请连接至少两路。滚轮缩放，拖动空白处平移。"}
              </p>
            ) : (
              <>
                {a.kind === "dataset" &&
                  select(
                    "输入数据集",
                    "dataset",
                    Object.fromEntries(ds.map((v: any) => [v.id, v.name])),
                  )}
                {a.kind === "collect" && (
                  <>
                    <label>
                      采集地址
                      <Input.TextArea
                        autoSize={{ minRows: 2, maxRows: 4 }}
                        value={a.url}
                        onChange={(e) =>
                          edit({ url: e.target.value.trim(), confirmed: false })
                        }
                      />
                    </label>
                    {a.url !== demo && (
                      <Checkbox
                        checked={a.confirmed}
                        onChange={(e) => edit({ confirmed: e.target.checked })}
                      >
                        已核对条款，允许本次采集
                      </Checkbox>
                    )}
                    <p>
                      {a.url === demo
                        ? "内置 168 条逐小时气象记录，含 1 处湿度缺失。替换地址即可采集网页。"
                        : "采集首屏数据，沿用网址安全与授权检查。模板不会保存确认状态。"}
                    </p>
                  </>
                )}
                {a.kind === "clean" && select("处理方式", "action", clean)}
                {a.kind === "filter" && (
                  <>
                    {pick("筛选字段", "field")}
                    <label>
                      包含文字
                      <Input
                        value={a.text}
                        onChange={(e) => edit({ text: e.target.value })}
                      />
                    </label>
                  </>
                )}
                {a.kind === "union" && (
                  <p>
                    按字段名对齐后纵向追加，保留重复行。上游字段集合须一致。
                  </p>
                )}
                {a.kind === "group" && (
                  <>
                    {pick("分组字段", "by", "自动选择")}
                    {select(
                      "日期分组",
                      "grain",
                      { hour: "按小时", day: "按天", month: "按月" },
                      "保留原值",
                    )}
                    {select("统计方式", "op", ops)}
                    {a.op !== "count" && pick("数值指标", "metric")}
                    <label>
                      {a.grain ? "时间正序" : "指标降序"} · 前几组
                      <InputNumber
                        min={1}
                        max={100}
                        precision={0}
                        value={a.limit || 10}
                        onChange={(limit) => edit({ limit })}
                      />
                    </label>
                  </>
                )}
                {a.kind === "plot" && select("图表类型", "chart", charts)}
                {r ? (
                  r.error ? (
                    <p style={{ color: "#ea7653" }}>{r.error}</p>
                  ) : (
                    <>
                      <p>
                        输出 {r.count} 行 · 缺失 {r.missing} 个值
                        {r.excluded > 0 &&
                          " · 排除无效日期 " + r.excluded + " 行"}
                      </p>
                      <Button onClick={() => P(true)}>查看节点数据</Button>
                    </>
                  )
                ) : (
                  <p>运行后可在这里查看节点结果。原始数据保持不变。</p>
                )}
              </>
            )}
          </fieldset>
        </div>
      </div>
      <Modal
        open={preview}
        footer={null}
        onCancel={() => P(false)}
        width={850}
        title="节点输出"
      >
        {r?.rows && (
          <>
            <p>
              共 {r.count} 行，预览 {r.rows.length} 行，最多 30 列
            </p>
            <Grid rows={r.rows} />
          </>
        )}
      </Modal>
      <div className="studioPlots">
        {nodes
          .filter((n) => n.data.kind === "plot" && results[n.id]?.rows)
          .map((n) => {
            const v = results[n.id],
              title = v.dimension + " · " + v.metric,
              props = { rows: v.rows, type: n.data.chart, metric: v.metric };
            return (
              <article key={n.id}>
                <div className="studioBar">
                  <b>{title}</b>
                  {v.dataset && (
                    <SaveFigure
                      dataset={v.dataset}
                      kind="trend"
                      title={title}
                      props={props}
                    />
                  )}
                  <Button
                    size="small"
                    onClick={() =>
                      download(JSON.stringify(v.rows), title + ".json")
                    }
                  >
                    导出 JSON
                  </Button>
                </div>
                <Chart {...props} dark={dark} />
              </article>
            );
          })}
      </div>
    </div>
  );
}
