import Power from "./Power";
import Workflow from "./Workflow";
import Board from "./Board";
import Join from "./Join";
import Discovery, { DiscoveryPlot, Evaluation } from "./Discovery";
import Merge from "./Merge";
import { remember } from "./views";
import { useFigures, changeFigure, figureId } from "./figures";
import { TreeFigure } from "./ChurnTree";
import { ChurnFigure } from "./Churn";
import { TopicsFigure, RegionsFigure, TimelineFigure } from "./News";
import { DistributionFigure } from "./Insights";
import Trend from "./Trend";
import Insights, { Suggest } from "./Insights";
import React, { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Button,
  ConfigProvider,
  Empty,
  Input,
  Modal,
  Space,
  Tag,
  theme,
  message,
  Segmented,
  Spin,
} from "antd";
import {
  LayoutDashboard,
  Database,
  ShieldCheck,
  ChartNoAxesCombined,
  Radio,
  PanelsTopLeft,
  Monitor,
  MessagesSquare,
  ListChecks,
  Settings2,
  PanelLeft,
  Search,
  Sun,
  Moon,
  Plus,
  ArrowUpRight,
  Layers3,
  Activity,
  FileSpreadsheet,
  ChevronRight,
  Sparkles,
  Send,
  Download,
  Box,
  CheckCircle2,
  ArrowRight,
  Expand,
} from "lucide-react";
import { Lan, Pearl, Waves } from "./Lan";
import { motion, AnimatePresence } from "motion/react";
import { api, Chart, colors, fmt, Grid, store, download } from "./lib";
import {
  Importer,
  Govern,
  Explore,
  Live,
  ReplayFigure,
  Result,
  Pick,
  Summary,
} from "./actions";
import "./style.css";
import Welcome from "./Welcome";
import { Collect, Detail } from "./Collect";
import { Globe2 } from "lucide-react";

const titles = [
  "工作台",
  "数据中心",
  "数据治理",
  "探索分析",
  "实时计算",
  "可视化中心",
  "实时大屏",
  "AI 分析",
  "任务中心",
  "系统管理",
];
const icons = [
  LayoutDashboard,
  Database,
  ShieldCheck,
  ChartNoAxesCombined,
  Radio,
  PanelsTopLeft,
  Monitor,
  MessagesSquare,
  ListChecks,
  Settings2,
];
function App() {
  const [collecting, collect] = useState(false),
    [filter, filterBy] = useState("全部");
  const [joining, join] = useState(false);
  const [merging, merge] = useState(false);
  const [editing, edit] = useState<{ id: string; name: string } | null>(null);
  const [saving, setSaving] = useState(false);
  async function renameDataset() {
    if (!editing || saving || !editing.name.trim()) return;
    setSaving(true);
    try {
      const updated = await api(
        "datasets/" + editing.id + "/name",
        { name: editing.name.trim() },
        "PATCH",
      );
      D((old) => old.map((x) => (x.id === updated.id ? updated : x)));
      filterName("");
      edit(null);
      message.success("数据集已重命名");
    } catch (e: any) {
      message.error(e.problem?.message || e.message);
    } finally {
      setSaving(false);
    }
  }
  const [searchName, filterName] = useState("");
  const { page, go } = store();
  const [ds, D] = useState<any[]>([]),
    [id, I] = useState(""),
    [jobs, J] = useState<any[]>([]),
    [health, H] = useState<any>({ services: {} }),
    [s, U] = useState<any>({});
  const [mini, M] = useState(false),
    [night, N] = useState(false),
    [upload, A] = useState(false),
    [chat, C] = useState(false),
    [search, S] = useState(""),
    [find, F] = useState(false),
    [preview, P] = useState<any>(),
    [detail, B] = useState<any>();
  const figures = useFigures((s) => s.rows).filter((f) =>
    ds.some((a) => a.id === f.dataset),
  );
  const [pins, K] = useState<string[]>(JSON.parse(localStorage.pins || "[]")),
    [history, L] = useState<any[]>([]),
    [question, Q] = useState(""),
    [busy, W] = useState(false);
  const [pending, setPending] = useState<any>();

  const d = ds.find((x) => x.id === id) || ds[0],
    dark = night || page === 6;
  const refresh = async () => {
    D(await api("datasets"));
    J(await api("jobs"));
    H(await api("system/health"));
    U(await api("streams"));
    L(await api("ai/history"));
  };
  const [entered, enter] = useState(false);
  const [phase, setPhase] = useState<"connecting" | "ready" | "error">(
    "connecting",
  );
  async function connect() {
    setPhase("connecting");
    try {
      const minimumBoot = new Promise((r) => setTimeout(r, 1150));
      const [datasets, status] = await Promise.all([
        api("datasets"),
        api("system/health"),
      ]);
      if (!datasets.length) throw Error();
      D(datasets);
      H(status);
      api("jobs").then(J);
      api("streams").then(U);
      api("ai/history").then(L);
      await minimumBoot;
      setPhase("ready");
    } catch {
      setPhase("error");
    }
  }
  useEffect(() => {
    connect();
  }, []);
  useEffect(() => {
    if (!entered) return;
    const timer = setInterval(() => {
      api("jobs").then(J);
      api("system/health").then(H);
      api("streams").then(U);
    }, 12000);
    const hot = (e: KeyboardEvent) => {
      if (e.key === "k" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        F(true);
      }
    };
    window.addEventListener("keydown", hot);
    return () => {
      clearInterval(timer);
      window.removeEventListener("keydown", hot);
    };
  }, [entered]);
  function listen(path: string, fn: any) {
    const ws = new WebSocket(
      (location.protocol === "https:" ? "wss" : "ws") +
        "://" +
        location.host +
        "/ws/" +
        path,
    );
    ws.onmessage = (e) => fn(JSON.parse(e.data));
    return ws;
  }
  useEffect(() => {
    if (!s.id) return;
    const ws = listen("streams/" + s.id, U);
    return () => ws.close();
  }, [s.id]);
  function watch(key: string) {
    const ws = listen("jobs/" + key, (j: any) => {
      J((old) => [j, ...old.filter((x) => x.id !== key)]);
      B((prev: any) => (prev?.id === key ? j : prev));
      if (["失败", "已完成"].includes(j.status)) {
        ws.close();
        if (j.error) message.error(j.error.slice(0, 100));
        else if (j.kind === "清洗") {
          I(j.result);
          refresh();
          message.success("已生成清洗版本");
        }
      }
    });
  }
  async function submit(path: string, q: any) {
    const j = await api(path + "/jobs", q);
    J((old) => [j, ...old.filter((x) => x.id !== j.id)]);
    watch(j.id);
    if (path === "cleaning") go(8);
    return j.id;
  }
  function done(a: any) {
    collect(false);
    filterBy("全部");
    filterName("");
    A(false);
    I(a.id);
    refresh();
    go(1);
    message.success("已保存 " + a.name);
  }
  function pin(key: string) {
    const next = pins.includes(key)
      ? pins.filter((k) => k !== key)
      : [key, ...pins];
    localStorage.pins = JSON.stringify(next);
    K(next);
    message.success(next.includes(key) ? "已保存到可视化中心" : "已移除");
  }
  async function ask(question: string, extra: any = {}) {
    if (!question.trim() || busy) return;
    setPending({ id: d.id, text: question });
    W(true);
    Q("");
    try {
      const r = await api("ai/chat", { dataset: d.id, question, ...extra });
      L((old) => [r, ...old]);
      if (r.task) watch(r.task);
    } catch (e: any) {
      Q(question);
      message.error(e.message || "请求失败，请重试");
    } finally {
      W(false);
    }
  }
  const welcome = !entered && (
    <Welcome
      phase={phase}
      retry={connect}
      enter={() => enter(true)}
      health={health}
      datasets={ds}
    />
  );
  if (!d) return <>{welcome}</>;
  const total = ds.reduce((n, a) => n + a.rows, 0);
  const today = jobs.filter(
    (j) => j.created.slice(0, 10) === new Date().toLocaleDateString("sv-SE"),
  );
  const distribution = Array.from(new Set(ds.map((a) => a.format))).map(
    (label) => ({ label, value: ds.filter((a) => a.format === label).length }),
  );
  const ok = Object.values(health.services).every(Boolean);
  const selector = (
    <Pick
      showSearch
      optionFilterProp="label"
      style={{ maxWidth: 240 }}
      items={ds.map((a) => ({
        label: a.name + (a.parent ? " · " + a.id.slice(0, 4) : ""),
        value: a.id,
      }))}
      value={d.id}
      set={I}
    />
  );
  const services = (
    <article>
      <div className="row">
        <h3>组件状态</h3>
        <Tag color="cyan">{health.cluster ? "分布式模式" : "本地模式"}</Tag>
      </div>
      {Object.entries(health.services).map(([k, v]) => (
        <div key={k} className="field">
          <span>{k}</span>
          <span className={v ? "online" : "err"}>
            ●　{v ? "可连接" : "离线"}
          </span>
        </div>
      ))}
      <p>小澜 · {health.model || "本地规则模式"}</p>
    </article>
  );
  const datasetList = (
    <article>
      <div className="row">
        <h3>{page ? "全部数据集" : "最近导入"}</h3>
        {!page && (
          <button onClick={() => go(1)}>
            查看全部 <ChevronRight size={15} />
          </button>
        )}
      </div>
      {page === 1 && (
        <div className="row wrap my-4">
          <Segmented
            options={["全部", "网址", "文件", "派生版本", "模拟"]}
            value={filter}
            onChange={filterBy}
          />
          <Input.Search
            placeholder="搜索数据集名称"
            style={{ width: 210 }}
            allowClear
            value={searchName}
            onChange={(e) => filterName(e.target.value)}
          />
        </div>
      )}
      {(page
        ? ds.filter(
            (a) =>
              (filter === "全部" ||
                filter ===
                  (a.parent
                    ? "派生版本"
                    : a.source
                      ? "网址"
                      : a.sample
                        ? "模拟"
                        : "文件")) &&
              a.name.toLowerCase().includes(searchName.toLowerCase()),
          )
        : ds.slice(0, 4)
      ).map((a, i) => (
        <div className="dataRow" key={a.id}>
          <span
            className="fileIcon"
            style={{
              color: colors[(i + 1) % 6],
              background: colors[(i + 1) % 6] + "16",
            }}
          >
            {a.source ? <Globe2 size={19} /> : <FileSpreadsheet size={19} />}
          </span>
          <button
            className="filename"
            onClick={async () => {
              I(a.id);
              P(a);
            }}
          >
            {a.name}
            <small>
              {a.sample
                ? "模拟数据"
                : a.joined
                  ? "关联自两张表 · 匹配 " + a.joined.hit + " 行"
                  : a.parents
                    ? "合并自 " +
                      a.parents.length +
                      " 张表 · 去重 " +
                      a.mergeRemoved +
                      " 行"
                    : a.parent
                      ? "派生版本 " + a.id.slice(0, 4)
                      : a.source
                        ? "网址采集 · " + a.source.name
                        : "上传文件"}{" "}
              · {a.fields.length} 个字段
            </small>
            {page === 1 && a.source && (
              <small style={{ whiteSpace: "normal", maxWidth: 500 }}>
                {a.overview || a.summary}
              </small>
            )}
          </button>
          <span>{fmt(a.rows)} 行</span>
          {page === 1 && (
            <>
              <small>{a.created.replace("T", " ")}</small>
              <Button
                type="link"
                size="small"
                onClick={() => edit({ id: a.id, name: a.name })}
              >
                重命名
              </Button>
              <a
                title={a.source ? "下载 Parquet 与来源说明" : "下载 Parquet"}
                href={"/api/v1/datasets/" + a.id + "/download"}
              >
                <Download size={17} />
              </a>
            </>
          )}
          <button
            onClick={() => {
              I(a.id);
              go(3);
            }}
          >
            分析 <ArrowUpRight size={15} />
          </button>
        </div>
      ))}
    </article>
  );
  const tasks = (
    <article>
      <div className="row">
        <h3>最近任务</h3>
        {!page && (
          <button onClick={() => go(8)}>
            全部任务 <ChevronRight size={15} />
          </button>
        )}
      </div>
      {jobs.length ? (
        (page ? jobs : jobs.slice(0, 4)).map((j) => (
          <div className="field" key={j.id} onClick={() => B(j)}>
            <span>
              {ds.find((a) => a.id === j.query?.dataset)?.name || j.name} ·{" "}
              {j.kind}{" "}
              {page === 8 && j.summary && (
                <div className="jobSummary">{j.summary}</div>
              )}
              <small>
                {j.engine}　{j.created.replace("T", " ")}
              </small>
            </span>
            <Tag color={j.error ? "red" : j.result ? "green" : "blue"}>
              {j.status}
            </Tag>
          </div>
        ))
      ) : (
        <Empty description="暂无计算任务" />
      )}
    </article>
  );
  const home = (
    <>
      <div className="stats">
        {[
          ds.length,
          total,
          today.length,
          s.state === "运行" ? s.history?.at(-1) || 0 : 0,
        ].map((n, i) => {
          const Icon = [Database, Layers3, ListChecks, Activity][i],
            c = [colors[0], colors[1], colors[2], "#f49835"][i];
          return (
            <article key={i} onClick={() => go([1, 1, 8, 4][i])}>
              <div className="row">
                <span
                  className="statIcon"
                  style={{ color: c, background: c + "15" }}
                >
                  <Icon size={21} />
                </span>
                {
                  ["数据集总数", "累计数据量", "今日计算任务", "实时发送速率"][
                    i
                  ]
                }
                <ArrowUpRight size={16} />
              </div>
              <Waves color={c} />
              <strong>{fmt(n)}</strong>{" "}
              <small>{["个", "条", "次", "条/s"][i]}</small>
            </article>
          );
        })}
      </div>
      <div className="split">
        <Trend key={d.id} d={d} jobs={jobs} dark={dark} />
        <article>
          <h3>数据集格式分布</h3>
          <Chart
            dark={dark}
            rows={distribution}
            height={198}
            type="pie"
            center={String(ds.length)}
          />
          {distribution.map((v, i) => (
            <div key={v.label} className="legend">
              <i style={{ background: colors[i % 6] }} />
              {v.label}
              <b>{v.value} 个</b>
              <small>{((100 * v.value) / ds.length).toFixed(1)}%</small>
            </div>
          ))}
        </article>
      </div>
      <div className="split">
        {datasetList}
        {services}
      </div>
      <div className="split">
        {tasks}
        <article>
          <h3>数据质量</h3>
          <strong>
            {(100 * (1 - d.missing / (d.rows * d.fields.length))).toFixed(1)}%
          </strong>{" "}
          字段完整率
          <p>
            {d.duplicates} 行重复，{d.missing} 个缺失值
          </p>
          <Button onClick={() => go(2)}>前往治理</Button>
        </article>
      </div>
    </>
  );
  const assistant = (
    <Lan
      floating={page !== 7}
      {...{
        d,
        model: d.source ? "网址数据 · 默认本地分析" : health.model,
        history,
        jobs,
        busy,
        question,
        Q,
        ask,
        close: () => C(false),
        pending,
      }}
    />
  );
  return (
    <>
      {welcome}
      <ConfigProvider
        theme={{
          algorithm: dark ? theme.darkAlgorithm : theme.defaultAlgorithm,
          token: {
            colorPrimary: "#554be8",
            borderRadius: 9,
            controlHeight: 36,
          },
        }}
      >
        <div
          inert={!entered}
          className={
            "shell " +
            (mini ? "mini " : "") +
            (dark ? "dark " : "") +
            (page === 6 ? "screen" : "")
          }
        >
          <aside>
            <div className="brand">
              <span className="tideMark" aria-hidden="true">
                <span className="whaleTail" />
                <img
                  src="/tide-192.png"
                  width="44"
                  height="44"
                  alt=""
                  draggable={false}
                />
              </span>
              <b>
                数澜 <em>DataFlow</em>
              </b>
            </div>
            {icons.map((Icon, i) => (
              <React.Fragment key={i}>
                {[0, 3, 7].includes(i) && (
                  <small>
                    {i === 0
                      ? "工作空间"
                      : i === 3
                        ? "分析与可视化"
                        : "平台管理"}
                  </small>
                )}
                <button
                  title={titles[i]}
                  aria-current={page === i ? "page" : undefined}
                  onClick={() => go(i)}
                  className={page === i ? "active" : ""}
                >
                  <Icon size={19} strokeWidth={1.75} />
                  <span>{titles[i]}</span>
                </button>
              </React.Fragment>
            ))}
            <div className="profile">
              <img src="/fox.svg" width="36" height="36" alt="" />
              <div>
                本地用户<small>个人工作空间</small>
              </div>
            </div>
          </aside>
          <main>
            <header>
              <button onClick={() => (page === 6 ? go(4) : M(!mini))}>
                <PanelLeft size={19} />
              </button>
              <span>数澜平台</span>
              <ChevronRight size={14} />
              <b>{titles[page]}</b>
              <button className="search" onClick={() => F(true)}>
                <Search size={16} />
                <span>搜索页面、数据集</span>
                <kbd>Ctrl K</kbd>
              </button>
              <button onClick={() => go(9)} className={ok ? "online" : "err"}>
                ● {ok ? "服务在线" : "组件异常"}
              </button>
              <button onClick={() => N(!night)}>
                {dark ? <Sun size={19} /> : <Moon size={19} />}
              </button>
            </header>
            <motion.section
              key={page}
              initial={entered ? { opacity: 0.72, y: 4 } : false}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.16, ease: "easeOut" }}
            >
              <div className="row wrap heading">
                <div>
                  <h1>
                    {page === 1 && collecting ? "网址采集" : titles[page]}
                  </h1>
                  {page === 0 && (
                    <div className="subline">
                      {new Date().toLocaleDateString("zh-CN", {
                        month: "long",
                        day: "numeric",
                        weekday: "long",
                      })}
                      　·　数据概览
                    </div>
                  )}
                </div>
                <Space wrap>
                  {![1, 5, 9].includes(page) && selector}
                  {[0, 1].includes(page) && !(page === 1 && collecting) && (
                    <Button
                      icon={<Globe2 size={16} />}
                      onClick={() => {
                        go(1);
                        collect(true);
                      }}
                    >
                      从网址采集
                    </Button>
                  )}
                  {[0, 1].includes(page) && !(page === 1 && collecting) && (
                    <Button
                      type="primary"
                      icon={<Plus size={17} />}
                      onClick={() => A(true)}
                    >
                      导入数据
                    </Button>
                  )}
                  {page === 1 && !collecting && (
                    <Button
                      disabled={ds.length < 2}
                      onClick={() => merge(true)}
                    >
                      合并数据集
                    </Button>
                  )}
                  {page === 1 && !collecting && (
                    <Button disabled={ds.length < 2} onClick={() => join(true)}>
                      关联数据表
                    </Button>
                  )}
                  {page === 4 && (
                    <Button onClick={() => go(6)}>实时大屏</Button>
                  )}
                  {page === 6 && (
                    <>
                      <Button
                        onClick={() =>
                          document.fullscreenElement
                            ? document.exitFullscreen()
                            : document.documentElement.requestFullscreen()
                        }
                      >
                        <Expand size={16} />
                      </Button>
                      <Button onClick={() => go(4)}>返回</Button>
                    </>
                  )}
                </Space>
              </div>
              {page === 0 ? (
                home
              ) : page === 1 ? (
                collecting ? (
                  <Collect close={() => collect(false)} done={done} />
                ) : (
                  <>
                    <Summary
                      d={d}
                      text={d.overview}
                      title={d.name + " · 数据摘要"}
                    />
                    <Suggest
                      key={d.id}
                      d={d}
                      open={(mode: string) => {
                        remember(d.id, { mode });
                        go(3);
                      }}
                    />
                    {datasetList}
                  </>
                )
              ) : page === 2 ? (
                <>
                  <Discovery key={d.id} d={d} />
                  <Govern key={d.id} {...{ d, done, submit }} />
                </>
              ) : page === 3 ? (
                <Power {...{d,ds,dark}}><Insights
                  onNews={(news: any, shareNewsStats: boolean) => {
                    C(true);
                    ask("请比较主要新闻热点和国内外趋势，并说明数据局限。", {
                      news,
                      shareNewsStats,
                    });
                  }}
                  model={health.model}
                  busy={busy}
                  key={d.id}
                  d={d}
                  jobs={jobs}
                  dark={dark}
                >
                  <Explore key={d.id} {...{ d, jobs, submit, pin }} />
                </Insights></Power>
              ) : page === 4 || page === 6 ? (
                <Live
                  runningName={ds.find((item) => item.id === s.dataset)?.name}
                  key={d.id}
                  {...{ d, s, update: U, dark, health }}
                />
              ) : page === 5 ? (
                figures.length > 0 ||
                pins.some((k) => jobs.find((j) => j.id === k)) ? (
                  <Board>
                    {figures.map((f) => {
                      const Plot = {
                        tree: TreeFigure,
                        churn: ChurnFigure,
                        topics: TopicsFigure,
                        regions: RegionsFigure,
                        timeline: TimelineFigure,
                        trend: Chart,
                        replay: ReplayFigure,
                        discovery: DiscoveryPlot,
                        evaluation: Evaluation,
                        distribution: DistributionFigure,
                        categories: DistributionFigure,
                      }[f.kind];
                      if (!Plot) return null;
                      const wide = [
                        "tree",
                        "churn",
                        "timeline",
                        "replay",
                      ].includes(f.kind);
                      return (
                        <article
                          key={figureId(f)}
                          className={
                            f.kind === "tree" || f.kind === "churn"
                              ? "churn"
                              : ""
                          }
                          style={{
                            minWidth: 0,
                            gridColumn: wide ? "1 / -1" : undefined,
                          }}
                        >
                          <div
                            className="row wrap"
                            style={{ marginBottom: 16 }}
                          >
                            <div style={{ overflowWrap: "anywhere" }}>
                              <small>
                                {ds.find((a) => a.id === f.dataset)?.name}
                              </small>
                              <h3>{f.title}</h3>
                            </div>
                            <Button onClick={() => changeFigure(f, true)}>
                              移除
                            </Button>
                          </div>
                          <Plot {...f.props} dark={dark} />
                        </article>
                      );
                    })}
                    {jobs
                      .filter((j) => pins.includes(j.id))
                      .map((j) => (
                        <article key={j.id}>
                          <div className="row">
                            <b>
                              {ds.find((a) => a.id === j.query?.dataset)
                                ?.name || j.name}{" "}
                              · {j.query.x}
                            </b>
                            <Button onClick={() => pin(j.id)}>移除</Button>
                          </div>
                          <Result
                            job={j}
                            d={ds.find((a) => a.id === j.query.dataset)}
                          />
                        </article>
                      ))}
                  </Board>
                ) : (
                  <article>
                    <Empty description="还没有保存的图表">
                      <Button onClick={() => go(3)}>前往探索分析</Button>
                    </Empty>
                  </article>
                )
              ) : page === 7 ? (
                assistant
              ) : page === 8 ? (
                <>
                  <Workflow key={d.id} {...{ d, ds, done,dark }} />
                  {tasks}
                </>
              ) : (
                <div className="split">
                  {services}
                  <article>
                    <h3>系统信息</h3>
                    <p>共享存储 · Apache Parquet</p>
                    <p>模型通过服务端环境变量配置</p>
                    {health.cluster && (
                      <Space wrap>
                        <a href="http://127.0.0.1:8080" target="_blank">
                          Spark UI ↗
                        </a>
                        <a href="http://127.0.0.1:8081" target="_blank">
                          Flink UI ↗
                        </a>
                      </Space>
                    )}
                  </article>
                </div>
              )}
            </motion.section>
          </main>
          <AnimatePresence>
            {page !== 7 &&
              (chat ? (
                assistant
              ) : (
                <motion.button
                  key="launcher"
                  aria-label="打开小澜"
                  aria-haspopup="dialog"
                  className="lan"
                  whileHover={{ scale: 1.055 }}
                  whileTap={{ scale: 0.94 }}
                  onClick={() => C(true)}
                >
                  <Pearl />
                  <span className="lanHint">问问小澜</span>
                </motion.button>
              ))}
          </AnimatePresence>
          {joining && (
            <Join
              ds={ds}
              d={d}
              close={() => join(false)}
              done={(item: any) => {
                join(false);
                done(item);
              }}
            />
          )}
          {merging && (
            <Merge
              ds={ds}
              initial={d}
              close={() => merge(false)}
              done={(result) => {
                merge(false);
                done(result);
              }}
            />
          )}
          {upload && <Importer close={() => A(false)} done={done} />}
          <Modal
            title="全局搜索"
            footer={null}
            open={find}
            onCancel={() => F(false)}
          >
            <Input
              autoFocus
              placeholder="输入页面或文件名"
              onChange={(e) => S(e.target.value)}
            />
            {[...titles, ...ds.map((a) => a.name)].map(
              (t, i) =>
                t.toLowerCase().includes(search.toLowerCase()) && (
                  <div
                    className="field"
                    key={i}
                    onClick={() => {
                      F(false);
                      if (i < 10) go(i);
                      else {
                        I(ds[i - 10].id);
                        go(3);
                      }
                    }}
                  >
                    {t}
                    <ArrowRight size={16} />
                  </div>
                ),
            )}
          </Modal>
          <Modal
            title="重命名数据集"
            open={!!editing}
            onCancel={() => {
              if (!saving) edit(null);
            }}
            onOk={renameDataset}
            confirmLoading={saving}
            okText="保存"
            cancelText="取消"
            okButtonProps={{ disabled: !editing?.name.trim() }}
            destroyOnClose
          >
            <p>仅修改显示名称，原始文件、数据格式和关联分析保持不变。</p>
            <Input
              autoFocus
              aria-label="数据集名称"
              showCount
              maxLength={100}
              value={editing?.name || ""}
              disabled={saving}
              onChange={(e) =>
                editing && edit({ ...editing, name: e.target.value })
              }
              onPressEnter={renameDataset}
            />
          </Modal>
          {preview && (
            <Detail
              d={preview}
              close={() => P(null)}
              removed={() => {
                P(null);
                I("");
                refresh();
                message.success("已删除采集版本");
              }}
            />
          )}
          <Modal
            title="任务详情"
            open={!!detail}
            onCancel={() => B(null)}
            footer={null}
          >
            {detail?.kind === "分析" && (
              <Result
                job={detail}
                d={ds.find((a) => a.id === detail.query.dataset)}
              />
            )}
            {detail?.kind === "清洗" && (
              <Summary text={detail.summary} title="清洗摘要" />
            )}
            <details>
              <summary>查看任务参数和原始结果</summary>
              <pre>{JSON.stringify(detail, null, 2)}</pre>
            </details>
          </Modal>
        </div>
      </ConfigProvider>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);

