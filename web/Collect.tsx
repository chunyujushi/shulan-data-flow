import React, { useEffect, useState } from "react";
import { BookOpen } from "lucide-react";
import {
  Alert,
  Button,
  Checkbox,
  Input,
  Modal,
  Space,
  Steps,
  Tag,
  Table,
  Segmented,
  Spin,
  message,
  Empty,
} from "antd";
import {
  Globe2,
  Link2,
  ArrowLeft,
  ArrowRight,
  ShieldCheck,
  Download,
  ChartNoAxesCombined,
  Activity,
  CloudSun,
  Check,
  Database,
} from "lucide-react";
import { CollectionPreview } from "./CollectionPreview";
import { api, fmt } from "./lib";
import { Summary, Pick } from "./actions";
import "./collect.css";

const formats = ["CSV", "JSON", "Parquet"];
function download(id: string, format: string) {
  const a = document.createElement("a");
  a.href = "/api/v1/datasets/" + id + "/export?fmt=" + format.toLowerCase();
  a.click();
}
function Origin({ source: s }: any) {
  if (!s) return null;
  return (
    <div className="origin">
      <div className="row wrap">
        <b>
          <ShieldCheck size={16} /> {s.name}
        </b>
        {s.link && (
          <a href={s.link} target="_blank" rel="noreferrer">
            查看官方说明 ↗
          </a>
        )}
      </div>
      <p>{s.license}</p>
      <div>{s.url}</div>
      {s.newsCount && (
        <p>
          列表已读取 {s.newsPages || 1} 页，共 {s.newsCount} 条，按标题去重 {s.newsDuplicates} 条，隐藏{" "}
          {s.newsHidden} 个不适用的字段值。
          <br />
          {s.newsNote && <div>{s.newsNote}</div>}{s.newsUrl}
        </p>
      )}
      {s.pagination && (
        <div>
          <b>
            已读取 {s.pagination.urls.length} / {s.pagination.requested} 页
          </b>
          {s.pagination.urls.slice(1).map((u: string, i: number) => (
            <div key={u}>
              第 {i + 2} 页 · {u}
            </div>
          ))}
          {s.pagination.note && (
            <Alert type="warning" showIcon message={s.pagination.note} />
          )}
        </div>
      )}
      {s.id === "public" && s.removed !== undefined && (
        <p>
          通用解析 · {s.fmt} · 已排除 {s.removed} 个疑似隐私或不适用字段
          {s.tables?.length > 1 ? " · 表格 " + (s.table + 1) : ""}
        </p>
      )}
      {s.retrieved && (
        <p>
          获取于 {new Date(s.retrieved).toLocaleString()} · 已排除 {s.skipped}{" "}
          条范围外记录
        </p>
      )}
      <small>
        默认本地分析 · 新闻模式可主动选择发送汇总统计，原文留在本地
        {s.review ? " · 规则复核期限 " + s.review : ""}
      </small>
    </div>
  );
}
export function Detail({ d, close, removed }: any) {
  const [result, set] = useState<any>(),
    [query, search] = useState(""),
    [page, to] = useState(1),
    [sort, order] = useState(""),
    [desc, direction] = useState(false),
    [busy, B] = useState(false),
    [error, fail] = useState("");
  useEffect(() => {
    let live = true;
    B(true);
    fail("");
    const params = new URLSearchParams({
      page: String(page),
      search: query,
      sort,
      desc: String(desc),
    });
    const timer = setTimeout(
      () =>
        api("datasets/" + d.id + "/rows?" + params)
          .then((v) => {
            if (live) set(v);
          })
          .catch((e) => {
            if (live) fail(e.message);
          })
          .finally(() => {
            if (live) B(false);
          }),
      160,
    );
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [page, query, sort, desc, d.id]);
  return (
    <Modal
      open
      width="min(1120px,94vw)"
      title={d.name}
      onCancel={close}
      footer={
        d.source ? (
          <Button
            danger
            onClick={() =>
              Modal.confirm({
                title: "删除「" + d.name + "」？",
                content:
                  "将移除当前采集版本、关联任务、聊天及回放记录。下载到本机的文件不会删除。有派生版本或正在运行的任务时将阻止操作。",
                okText: "确认删除",
                cancelText: "取消",
                okButtonProps: { danger: true },
                onOk: async () => {
                  try {
                    await api("datasets/" + d.id, { confirm: d.id }, "DELETE");
                    removed();
                  } catch (e: any) {
                    message.error(e.message);
                    throw e;
                  }
                },
              })
            }
          >
            删除采集版本
          </Button>
        ) : null
      }
    >
      <Summary d={d} text={d.overview} />
      {d.source && (
        <details className="sourceDetails">
          <summary>来源与许可 · {d.source.name} · 处理记录</summary>
          {(d.sources || [d.source]).map((src: any, i: number) => (
            <Origin key={i} source={src} />
          ))}
          <p>
            {d.source.mapping
              .map((f: any) =>
                f.key === f.name ? f.name : f.key + " → " + f.name,
              )
              .join(" · ")}
          </p>
        </details>
      )}
      <div className="row wrap my-4">
        <Input.Search
          placeholder="筛选当前数据集"
          style={{ maxWidth: 280 }}
          allowClear
          onChange={(e) => {
            search(e.target.value);
            to(1);
          }}
        />
        <Space wrap>
          导出含来源说明的 ZIP{" "}
          {formats.map((f) => (
            <Button
              key={f}
              disabled={d.source && !d.source.export}
              onClick={() => download(d.id, f)}
            >
              {f}
            </Button>
          ))}
        </Space>
      </div>
      {error ? (
        <Alert type="error" message={error} />
      ) : (
        <Table
          rowKey={(_, i) => String(i)}
          size="small"
          loading={busy}
          dataSource={result?.rows || []}
          scroll={{ x: "max-content", y: 400 }}
          pagination={{
            current: page,
            pageSize: 25,
            showSizeChanger: false,
            total: result?.total || 0,
            showTotal: (n) => "共 " + fmt(n) + " 行",
          }}
          onChange={(p, _, s: any) => {
            to(p.current || 1);
            order(s.order ? s.columnKey : "");
            direction(s.order === "descend");
          }}
          columns={d.fields.map((f: any) => ({
            title: f.name,
            key: f.name,
            sorter: true,
            render: (_: any, r: any) => (
              <div style={{ maxWidth: 460, wordBreak: "break-word" }}>
                {String(r[f.name] ?? "—")}
              </div>
            ),
          }))}
        />
      )}
    </Modal>
  );
}

export function Collect({ close, done }: any) {
  const [basis, setBasis] = useState("自动识别");
  const [reference, setReference] = useState("");
  const [authorized, authorize] = useState(false);
  const [table, selectTable] = useState(0);
  const [batches, setBatches] = useState(1);
  const [pages, setPages] = useState(1);
  const [sources, list] = useState<any[]>([]),
    [url, U] = useState(""),
    [task, T] = useState<any>(),
    [fields, F] = useState<any[]>([]),
    [view, V] = useState<any>(),
    [busy, B] = useState(false),
    [error, E] = useState(""),
    [name, N] = useState(""),
    [format, formatTo] = useState("CSV"),
    [confirm, C] = useState(false),
    [history, H] = useState<any[]>([]),
    [show, open] = useState(false);
  const source = task?.source,
    blocked = task?.state === "blocked",
    reviewRules = blocked && task.error.code === "ROBOTS_REVIEW",
    waiting = task?.state === "checking";
  useEffect(() => {
    api("sources").then(list);
  }, []);
  function update(t: any) {
    T(t);
    if (t.fields) {
      F(t.fields.map((f: any) => ({ ...f, key: f.name, keep: true })));
      N(t.source.title);
    }
  }
  useEffect(() => {
    if (!waiting) return;
    let live = true,
      timer: any;
    async function poll() {
      try {
        const t = await api("collections/" + task.id);
        if (!live) return;
        if (t.state === "checking") timer = setTimeout(poll, 750);
        else update(t);
      } catch (e: any) {
        if (live) E(e.message);
      }
    }
    timer = setTimeout(poll, 450);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [task?.id, waiting]);
  async function run(fn: () => Promise<void>) {
    if (busy) return;
    B(true);
    E("");
    try {
      await fn();
    } catch (e: any) {
      E([e.message, e.problem?.suggestion].filter(Boolean).join(" "));
    } finally {
      B(false);
    }
  }
  function reset() {
    if (task?.id) api("collections/" + task.id, {}, "DELETE").catch(() => {});
    T(null);
    V(null);
    C(false);
    E("");
    F([]);
  }
  function setUrl(next: string) {
    U(next);
    selectTable(0);
    setPages(1);
    setBatches(1);
    authorize(false);
    setBasis("自动识别");
    setReference("");
    E("");
  }
  const valid =
    basis === "自动识别" ||
    (authorized &&
      (basis === "自有数据" ||
        basis === "已核对条款" ||
        /^https:\/\/[A-Za-z0-9.-]+\.[A-Za-z]{2,}\/[A-Za-z0-9_./-]{1,220}$/.test(
          reference.trim(),
        )));
  function start(chosen = table, news = "") {
    if (!valid) return;
    run(async () => {
      if (task)
        await api("collections/" + task.id, {}, "DELETE").catch(() => {});
      V(null);
      C(false);
      F([]);
      selectTable(chosen);
      update(
        await api("collections", {
          url: url.trim(),
          table: chosen,
          pages: news ? batches : pages,
          news,
          proof:
            basis === "已核对条款"
              ? "terms"
              : basis === "自有数据"
                ? "owner"
                : basis === "已获许可"
                  ? reference.trim()
                  : "",
        }),
      );
    });
  }
  function preview() {
    run(async () => {
      const selected = fields
        .filter((f) => f.keep)
        .map(({ key, name, type }) => ({ key, name, type }));
      V(await api("collections/" + task.id + "/preview", { fields: selected }));
    });
  }
  function save(exportFile: boolean) {
    run(async () => {
      const d = await api("collections/" + task.id + "/confirm", {
        token: view.token,
        name,
      });
      if (exportFile) download(d.id, format);
      done(d);
    });
  }
  function change(i: number, patch: any) {
    F(fields.map((f, n) => (i === n ? { ...f, ...patch } : f)));
    V(null);
    E("");
  }
  const index = confirm ? 3 : task?.fields ? 2 : task ? 1 : 0;
  const stages =
    source?.id === "public"
      ? ["地址安全", "访问规则", "来源授权", "结构校验", "字段过滤"]
      : ["地址安全", "来源授权", "访问规则", "结构校验", "字段过滤"];
  const badAt =
    task?.error?.stage === "来源连接" ? 2 : stages.indexOf(task?.error?.stage);
  return (
    <div className="collect">
      <div className="row wrap">
        <Button
          disabled={busy}
          icon={<ArrowLeft size={16} />}
          onClick={() => {
            reset();
            close();
          }}
        >
          返回数据中心
        </Button>
        <Button
          disabled={!!task || busy}
          onClick={() =>
            run(async () => {
              H(await api("collections"));
              open(true);
            })
          }
        >
          本会话记录
        </Button>
      </div>
      <Steps
        current={index}
        status={blocked && !reviewRules ? "error" : "process"}
        items={["输入网址", "来源检查", "结构预览", "确认保存"].map(
          (title) => ({ title }),
        )}
      />
      {!task ? (
        <>
          <article className="address">
            <div className="row wrap">
              <h3>
                <Globe2 size={22} /> 从公开网址获取数据
              </h3>
              <Tag color="blue">非商业课设 · 本地解析</Tag>
            </div>
            <p>
              直接粘贴公开 HTTPS
              地址，自动识别多层表头、房价与商品卡片、评分榜单、文章列表、JSON、CSV
              和 TSV。下方模板仅作推荐。
            </p>
            <div className="urlBar">
              <Input
                size="large"
                maxLength={1500}
                prefix={<Link2 size={18} />}
                allowClear
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                onPressEnter={() => url.trim() && start()}
                placeholder="粘贴公开网页、数据文件或 API 地址"
              />
              <Button
                type="primary"
                size="large"
                loading={busy}
                disabled={!url.trim() || !valid}
                onClick={() => start()}
              >
                开始检查 <ArrowRight size={16} />
              </Button>
            </div>
            <div className="row wrap my-4">
              <b>采集范围</b>
              <Segmented
                value={pages}
                disabled={busy}
                options={[
                  { label: "当前页", value: 1 },
                  { label: "最多 2 页", value: 2 },
                  { label: "最多 3 页", value: 3 },
                ]}
                onChange={(v) => {
                  setPages(Number(v));
                  authorize(false);
                }}
              />
              <small>
                {pages > 1
                  ? "仅跟随同站下一页，每页重新核验。数据接口与文件只读取一次。"
                  : "仅提取当前链接中的数据"}
              </small>
            </div>
            <div className="row wrap my-4">
              <b>使用依据</b>
              <Segmented
                disabled={busy}
                value={basis}
                options={["自动识别", "已核对条款", "自有数据", "已获许可"]}
                onChange={(v) => {
                  setBasis(v);
                  authorize(false);
                }}
              />
            </div>
            {basis === "自动识别" ? (
              <p>
                自动检查站点访问规则、开放许可与练习声明。若站点条款已明确允许本次使用，可选择「已核对条款」。
              </p>
            ) : (
              <>
                {basis === "已获许可" && (
                  <Input
                    className="mb-3"
                    placeholder="授权或使用条款完整 HTTPS 链接（含路径，无查询参数）"
                    value={reference}
                    onChange={(e) => {
                      setReference(e.target.value);
                      authorize(false);
                    }}
                  />
                )}
                <Checkbox
                  checked={authorized}
                  onChange={(e) => authorize(e.target.checked)}
                >
                  {basis === "自有数据"
                    ? "我拥有这份数据的权利"
                    : basis === "已核对条款"
                      ? "我已阅读该网站条款，确认在所选范围内"
                      : "我已核实授权范围"}
                  ，可自动访问、保存及导出用于本地教学。若栏目仅有动态新闻列表，单页采集会读取页面声明的关联列表，请确认该列表也在许可范围内。此声明会记入来源说明。
                </Checkbox>
              </>
            )}
            <div>
              <small>
                请勿提交含账号、密钥或个人信息的链接。临时预览保留 15 分钟。
              </small>
            </div>
          </article>
          <div className="row">
            <h3>推荐来源</h3>
            <small>选择模板填入地址，检查后再预览</small>
          </div>
          <div className="sourceCards">
            {sources.map((s, i) => {
              const Icon =
                s.id === "books"
                  ? BookOpen
                  : s.id === "demo"
                    ? CloudSun
                    : s.id === "usgs"
                      ? Activity
                      : ChartNoAxesCombined;
              return (
                <article key={s.url} className={url === s.url ? "chosen" : ""}>
                  <div className="row">
                    <Icon
                      size={24}
                      color={
                        [
                          "#9652dd",
                          "#6155ed",
                          "#487cea",
                          "#02aeae",
                          "#009a88",
                          "#e79b23",
                        ][i]
                      }
                    />
                    <Tag>{s.fmt}</Tag>
                  </div>
                  <h3>{s.title}</h3>
                  <p>{s.name}</p>
                  <small>
                    {s.id === "books"
                      ? "每次一页 · 模拟价格与星级"
                      : s.id === "worldbank"
                        ? "CC BY 4.0 · 保留署名"
                        : s.id === "usgs"
                          ? "仅 USGS 地震事件"
                          : "本地生成 · 168 行"}
                  </small>
                  <div className="row">
                    {s.link ? (
                      <a target="_blank" rel="noreferrer" href={s.link}>
                        来源说明 ↗
                      </a>
                    ) : (
                      <small>不联网</small>
                    )}
                    <Button type="link" onClick={() => setUrl(s.url)}>
                      {url === s.url ? "已填入" : "使用模板"}
                    </Button>
                  </div>
                </article>
              );
            })}
          </div>
          <small>
            <Button
              type="link"
              onClick={() => setUrl("https://quotes.toscrape.com/")}
            >
              试试名言练习页
            </Button>
            可提取名言、公开署名与标签。图书模板支持首页、分类列表及分页地址，如
            /catalogue/page-2.html。世界银行模板可调整国家代码和年份范围，如追加
            &amp;date=2010:2023。USGS 只保留 us
            网络的地震事件，移除坐标与自由文本。
          </small>
        </>
      ) : (
        <>
          <article>
            <div className="row wrap">
              <h3>
                {waiting
                  ? "正在核验来源与读取数据…"
                  : blocked
                    ? reviewRules ? "访问规则待核实" : task.error.code === "LICENSE_UNVERIFIED"
                      ? "使用依据待确认"
                      : "暂不能采集"
                    : source?.id === "public"
                      ? "通用解析完成，请核对来源与字段"
                      : "通过当前采集规则"}
              </h3>
              <Button disabled={busy} onClick={reset}>
                {blocked ? "修改网址" : "取消本次采集"}
              </Button>
            </div>
            <div className="checks">
              {stages.map((stage, i) => {
                const pending = source?.id === "public" ? 1 : 2;
                const ok = blocked ? i < badAt : waiting ? i < pending : true;
                return (
                  <span
                    key={i}
                    className={ok ? "yes" : blocked && i === badAt ? "no" : ""}
                  >
                    {ok ? (
                      <Check size={15} />
                    ) : waiting && i === pending ? (
                      <Spin size="small" />
                    ) : null}
                    {stage}{" "}
                    {ok
                      ? ""
                      : blocked && i === badAt
                        ? reviewRules ? "待核实" : task.error.code === "LICENSE_UNVERIFIED"
                          ? "待确认"
                          : "未通过"
                        : "待检查"}
                  </span>
                );
              })}
            </div>
            {blocked ? (
              <Alert
                action={
                  reviewRules || task.error.code === "LICENSE_UNVERIFIED" ? (
                    <Button
                      onClick={() => {
                        reset();
                        if (reviewRules) setPages(1);
                        setBasis("已核对条款");
                        authorize(false);
                      }}
                    >
                      补充依据
                    </Button>
                  ) : undefined
                }
                type="warning"
                showIcon
                message={
                  task.error.code === "LICENSE_UNVERIFIED"
                    ? "网址已通过访问检查，尚未确认采集与导出权限。"
                    : task.error.detail
                }
                description={task.error.suggestion}
              />
            ) : (
              <>
                <Origin source={source} />
                {!confirm && source?.newsUrl && (
                  <Alert
                    type="info"
                    showIcon
                    message="动态新闻列表 · 选择自动加载页数"
                    description={
                      <div style={{ overflowWrap: "anywhere" }}>
                        {source.newsUrl}
                        <p>
                          请确认许可涵盖所选列表页。重新读取并按标题去重，遇到重复页或限制会提前停止，字段选择将重置。
                        </p>
                        <Segmented disabled={busy} options={[1,2,3,4,5].map(value => ({value,label: value+" 页"}))} value={batches} onChange={v=>setBatches(Number(v))}/>
                        {basis === "自动识别" ? (
                          <Button
                            onClick={() => {
                              reset();
                              setBasis("已核对条款");
                              authorize(false);
                            }}
                          >
                            核对使用依据
                          </Button>
                        ) : (
                          <Button
                            disabled={busy}
                            onClick={() => start(source.table, source.newsUrl)}
                          >
                            确认有权读取并合并新闻列表
                          </Button>
                        )}
                      </div>
                    }
                  />
                )}
                {!confirm && source?.tables?.length > 1 && (
                  <div className="row wrap mt-4">
                    在第一页识别出 {source.tables.length} 组数据，切换会重新检查
                    <Pick
                      disabled={busy}
                      value={source.table}
                      items={source.tables.map((n: number, i: number) => ({
                        label: "数据组 " + (i + 1) + " · " + n + " 行",
                        value: i,
                      }))}
                      set={(i: number) => start(i)}
                    />
                  </div>
                )}
              </>
            )}
            {waiting && (
              <p>为控制访问频率，检查规则与请求数据之间至少间隔 5 秒。</p>
            )}
          </article>
          {task.fields && (
            <article>
              <div className="row wrap">
                <h3>{confirm ? "保存设置" : "保留字段与类型"}</h3>
                <small>
                  本次 {fmt(task.count)} 行 · 排除 {task.skipped} 条范围外记录 ·{" "}
                  {new Date(task.expires * 1000).toLocaleTimeString()} 到期
                </small>
              </div>
              {!confirm ? (
                <>
                  <p>
                    仅显示经过全量检查的允许字段。分页预览全部记录，不保存网页原文。
                  </p>
                  {fields.map((f, i) => (
                    <div className="fieldEdit" key={f.key}>
                      <Checkbox
                        disabled={busy}
                        checked={f.keep}
                        onChange={(e) => change(i, { keep: e.target.checked })}
                      >
                        {f.key}
                      </Checkbox>
                      <Input
                        disabled={!f.keep || busy}
                        value={f.name}
                        maxLength={48}
                        onChange={(e) => change(i, { name: e.target.value })}
                      />
                      <Pick
                        disabled={!f.keep || busy}
                        items={["时间", "数值", "类别", "文本", "地域"]}
                        value={f.type}
                        set={(type: string) => change(i, { type })}
                      />
                      <small>缺失 {f.null} 个</small>
                    </div>
                  ))}
                  {!view && (
                    <Button
                      className="mt-4"
                      type="primary"
                      disabled={!fields.some((f) => f.keep)}
                      loading={busy}
                      onClick={preview}
                    >
                      生成预览
                    </Button>
                  )}
                </>
              ) : (
                <div className="my-4">
                  数据集名称
                  <Input
                    value={name}
                    maxLength={80}
                    onChange={(e) => N(e.target.value)}
                  />
                </div>
              )}
              {view && (
                <>
                  <Summary d={view} title="本次响应概述" />
                  <CollectionPreview
                    key={view.token}
                    view={view}
                    id={task.id}
                  />
                  {confirm ? (
                    <>
                      <p>
                        确认使用当前预览创建数据集。导出为含来源与许可信息的 ZIP
                        文件，请保留署名。
                      </p>
                      <Space wrap>
                        <Button disabled={busy} onClick={() => C(false)}>
                          上一步
                        </Button>
                        <Segmented
                          options={formats}
                          value={format}
                          onChange={formatTo}
                        />
                        <Button
                          disabled={!source.export || !name.trim() || busy}
                          icon={<Download size={16} />}
                          onClick={() => save(true)}
                        >
                          保存并导出
                        </Button>
                        <Button
                          type="primary"
                          disabled={!name.trim()}
                          loading={busy}
                          onClick={() => save(false)}
                        >
                          保存到数据中心
                        </Button>
                      </Space>
                    </>
                  ) : (
                    <Button type="primary" onClick={() => C(true)}>
                      下一步 · 确认保存
                    </Button>
                  )}
                </>
              )}
            </article>
          )}
        </>
      )}
      {error && <Alert type="error" showIcon message={error} />}
      <Modal
        title="本会话记录 · 最近 15 分钟"
        open={show}
        footer={null}
        onCancel={() => open(false)}
      >
        {!history.length && (
          <Empty description="没有临时记录，已保存的数据请前往数据中心" />
        )}
        {history.map((t) => (
          <div className="field" key={t.id}>
            <span>
              {t.source?.title || "未审核来源"}
              <small>
                {new Date(t.created).toLocaleString()} ·{" "}
                {t.error?.detail || t.state}
              </small>
            </span>
            {!t.dataset && (
              <Button
                onClick={() => {
                  open(false);
                  update(t);
                }}
              >
                查看
              </Button>
            )}
          </div>
        ))}
      </Modal>
    </div>
  );
}
