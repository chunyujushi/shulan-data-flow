import React, { useState, useEffect } from "react";
import {
  Button,
  Select,
  Slider,
  Alert,
  Table,
  InputNumber,
  Space,
  Tag,
  Segmented,
} from "antd";
import { Chart, api, download } from "./lib";

export default function Power({ d, ds, dark, children }: any) {
  const match = (s: string) =>
    [d, ...ds.filter((v: any) => v.id !== d.id)].filter((v) =>
      s.split(",").every((k) => v.fields.some((f: any) => f.name === k)),
    );
  const ms = match("电表编号,小区编号,小区名称"),
    es = match("电表编号,时段开始时间,时段结束时间,用电量_Wh");
  const [open, O] = useState(false),
    [meters, M] = useState(ms[0]?.id),
    [events, E] = useState(es[0]?.id),
    [mode, L] = useState("历史回放"),
    live = mode === "实时接入",
    stream = mode === "流式监测";
  if (!ms.length || !es.length || ![...ms, ...es].some((x) => x.id === d.id))
    return children;
  const picker = (arr: any[], v: string, set: any) => (
    <Select
      style={{ width: 220 }}
      value={v}
      onChange={set}
      options={arr.map((x) => ({ value: x.id, label: x.name }))}
    />
  );
  return (
    <>
      <Space wrap style={{ marginBottom: 16 }}>
        <Segmented
          options={["常规探索", "用电负荷监测"]}
          value={open ? "用电负荷监测" : "常规探索"}
          onChange={(v) => O(v === "用电负荷监测")}
        />
        <Tag color="cyan">已匹配电表档案与分时读数</Tag>
      </Space>
      {!open ? (
        children
      ) : (
        <>
          <article>
            <Space wrap className="powerTop">
              电表档案 {picker(ms, meters, M)}
              <Segmented
                options={["历史回放", "流式监测", "实时接入"]}
                value={mode}
                onChange={(v) => L(v)}
              />
              {!live && picker(es, events, E)}
            </Space>
          </article>
          <Panel
            key={meters + events + mode}
            {...{ meters, events, live, stream, dark }}
          />
        </>
      )}
    </>
  );
}
function Panel({ meters, events, live, stream, dark }: any) {
  const [res, R] = useState<any>(),
    [err, F] = useState(""),
    [pos, P] = useState(-1),
    [play, B] = useState(false),
    [zone, Z] = useState(""),
    [high, H] = useState(20),
    [jump, J] = useState(50),
    [speed, S] = useState(4);
  useEffect(() => {
    let stop = false,
      t: any;
    async function load() {
      try {
        const data = await api(stream ? "power/stream" : "power/monitor", {
          meters,
          events,
          live,
        });
        if (!stop) {
          R(data);
          F("");
        }
      } catch (e: any) {
        if (!stop) F(e.message);
      } finally {
        if (!stop && (live || stream))
          t = setTimeout(load, stream ? 2000 : 5000);
      }
    }
    load();
    return () => {
      stop = true;
      clearTimeout(t);
    };
  }, []);
  const last = (res?.times?.length || 1) - 1,
    i = pos < 0 ? last : pos;
  useEffect(() => {
    if (!play) return;
    if (i >= last) {
      B(false);
      return;
    }
    const t = setTimeout(() => P(i + 1), 1000 / speed);
    return () => clearTimeout(t);
  }, [play, i, speed]);
  const [kind, K] = useState("");
  const running = ["准备中", "运行中"].includes(res?.state);
  const note = stream ? (
    <Alert
      type="info"
      showIcon
      message={
        <Space wrap className="powerTop">
          <b>Kafka → PyFlink → MySQL</b>
          <Tag color="cyan">{res?.state || "连接中"}</Tag>历史数据加速发送 · 每
          2 秒更新
          <Button
            type="primary"
            disabled={running}
            onClick={async () => {
              try {
                R(await api("power/stream", { meters, events, launch: true }));
                P(-1);
                B(false);
                F("");
              } catch (e: any) {
                F(e.message);
              }
            }}
          >
            {running ? "监测中" : res?.rid ? "重新运行" : "启动监测"}
          </Button>
        </Space>
      }
      description={
        <>
          <div>
            已发送 {res?.sent || 0} / {res?.valid || 0} 条　MySQL 汇总{" "}
            {res?.processed || 0} 条　
            {res?.verified
              ? "逐项核验通过 " + res.verified + " 个小区时段"
              : "运行中末时段可能尚未收齐，告警以核验后为准"}
          </div>
          <progress
            style={{ width: "100%", accentColor: "#14887f" }}
            max={res?.valid || 1}
            value={res?.processed || 0}
          />
        </>
      }
    />
  ) : live ? (
    <Alert
      type="info"
      showIcon
      message="每 5 秒检查新读数 · 以最近上报时段为准，数据暂存内存，服务重启后清空"
      description={
        <code>
          POST /api/v1/power/feed/{meters}　
          {JSON.stringify([
            { meter: "M001", start: "YYYY-MM-DD HH:mm:00", wh: 53 },
          ])}
        </code>
      }
    />
  ) : null;
  if (!res?.zones || err)
    return (
      <article>
        {note}
        {err ||
          (stream
            ? ""
            : res?.waiting
              ? "等待电表上报…"
              : "正在关联电表并核对读数…")}
      </article>
    );
  const { times, zones } = res;
  function row(z: any, t: number) {
    const kw = (j: number) => (z.energy[j] == null ? null : z.energy[j] / 250);
    const full = (j: number) => z.counts[j] === z.meters;
    const value = kw(t),
      prev = kw(t - 1),
      diff =
        full(t) && full(t - 1) && prev ? (100 * (value - prev)) / prev : null;
    const alerts = [];
    if (!full(t)) alerts.push("缺报");
    else {
      if (diff != null && diff >= jump) alerts.push("负荷突增");
      if ([0, 1, 2, 3].every((n) => full(t - n) && kw(t - n) >= high))
        alerts.push("持续高负荷");
    }
    return {
      id: z.id,
      name: z.name,
      t,
      time: times[t],
      value,
      energy: z.energy[t] == null ? null : z.energy[t] / 1000,
      diff,
      coverage: z.counts[t] + "/" + z.meters,
      status: alerts.join(" · ") || "—",
    };
  }
  const current = zones
    .map((z: any) => row(z, i))
    .sort((a: any, b: any) => b.value - a.value);
  const selected = zones.find((z: any) => z.id === zone);
  const list = selected ? [selected] : zones;
  const sum = (t: number) =>
    list.reduce((s: number, z: any) => s + (z.energy[t] || 0), 0) / 250;
  const count = (t: number) =>
    list.reduce((s: number, z: any) => s + z.counts[t], 0);
  const total = list.reduce((s: number, z: any) => s + z.meters, 0);
  const alerts = [];
  for (let t = i; t >= 0; t--)
    for (const z of list) {
      const item = row(z, t);
      if (item.status !== "—") alerts.push(item);
    }
  const rows = times
    .slice(Math.max(0, i - 95), i + 1)
    .map((label: string, n: number) => {
      const t = Math.max(0, i - 95) + n;
      return { label: label.slice(5), value: count(t) ? sum(t) : null };
    });
  const filtered = alerts.filter((a) => a.status.includes(kind));
  const cols = Object.entries({
    time: "时段开始",
    name: "小区",
    coverage: "实报 / 应报",
    energy: "电量 (kWh)",
    value: "平均负荷 (kW)",
    diff: "环比 (%)",
    status: "提示",
  }).map(([dataIndex, title]) => ({
    dataIndex,
    title,
    render: (v: any) =>
      v == null ? (
        "—"
      ) : typeof v === "number" ? (
        +v.toFixed(3)
      ) : dataIndex === "status" && v !== "—" ? (
        <Tag color={v === "缺报" ? "orange" : "red"}>{v}</Tag>
      ) : (
        v
      ),
  }));
  return (
    <div style={{ display: "grid", gap: 14, minWidth: 0, marginTop: 14 }}>
      {note}
      <article>
        <Space wrap size="middle">
          <b>城市居民用电负荷</b>
          <Tag color="cyan">{times[i]} 北京时间</Tag>
          <Select
            style={{ width: 150 }}
            value={zone}
            onChange={Z}
            options={[
              { label: "全部小区", value: "" },
              ...zones.map((z: any) => ({ label: z.name, value: z.id })),
            ]}
          />
          {!live && !running && (
            <>
              <Button
                type="primary"
                onClick={() => {
                  if (i === last) P(0);
                  B(!play);
                }}
              >
                {play ? "暂停" : "播放"}
              </Button>
              <Select
                value={speed}
                onChange={S}
                options={[1, 4, 12].map((value) => ({
                  value,
                  label: value + " 时段/秒",
                }))}
              />
              <Button
                onClick={() => {
                  B(false);
                  P(-1);
                }}
              >
                末时段
              </Button>
            </>
          )}
        </Space>
        {!live && !running && (
          <Slider
            min={0}
            max={last}
            value={i}
            onChange={(v) => {
              P(v);
              B(false);
            }}
            tooltip={{ formatter: (v) => times[v!] }}
          />
        )}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit,minmax(160px,1fr))",
            gap: 12,
            marginBlock: 16,
          }}
        >
          {[
            ["已报平均负荷", count(i) ? sum(i).toFixed(3) + " kW" : "—"],
            ["本时段电量", count(i) ? (sum(i) / 4).toFixed(3) + " kWh" : "—"],
            ["实报电表", count(i) + " / " + total],
            ["本时段提示", alerts.filter((a) => a.t === i).length + " 个小区"],
          ].map(([k, v], n) => (
            <div
              key={k}
              style={{
                background: n ? "#7697ab12" : "#124854",
                color: n ? undefined : "white",
                borderRadius: 14,
                padding: 18,
              }}
            >
              {k}
              <div style={{ fontSize: 23, fontWeight: 700 }}>{v}</div>
            </div>
          ))}
        </div>
        <b>{selected?.name || "全部小区"} · 最近 24 小时内平均负荷（kW）</b>
        <Chart
          rows={rows}
          type="line"
          dark={dark}
          color="#16968c"
          metric="平均负荷 (kW)"
        />
        <Space wrap className="powerTop">
          连续 4 个时段 ≥{" "}
          <InputNumber min={0.1} value={high} onChange={(v) => v && H(v)} />{" "}
          kW　环比增幅 ≥{" "}
          <InputNumber min={1} value={jump} onChange={(v) => v && J(v)} /> %
        </Space>
        <p>
          按小区判断，阈值可调。负荷 = 时段电量 ÷ 0.25
          小时。缺报时仅汇总已报读数，可能低估负荷。比较窗口内缺报则不判对应异常，前值为零不算环比。
        </p>
        <Alert
          type="info"
          message={
            <>
              全量核验 · {res.total} 条中有效 {res.valid} 条，排除无效或未匹配{" "}
              {res.invalid} 条、重复 {res.duplicates} 条、同表同时段冲突{" "}
              {res.conflicts} 条。
            </>
          }
        />
      </article>
      <article>
        <b>小区负荷排行 · 点击切换小区</b>
        <Table<any>
          size="small"
          scroll={{ x: 780 }}
          rowKey="id"
          pagination={false}
          columns={cols}
          dataSource={current}
          onRow={(v) => ({
            style: { cursor: "pointer" },
            onClick: () => Z(v.id),
          })}
        />
      </article>
      <article>
        <Space wrap className="powerTop">
          <b>截至当前的异常与缺报 · {filtered.length} 个小区时段</b>
          <Segmented
            value={kind}
            onChange={K}
            options={["", "负荷突增", "持续高负荷", "缺报"].map((value) => ({
              value,
              label:
                (value || "全部") +
                " " +
                alerts.filter((a) => a.status.includes(value)).length,
            }))}
          />
          <Button
            onClick={() => download(JSON.stringify(filtered), "用电监测.json")}
          >
            导出 JSON
          </Button>
          {!live && "点击记录回到对应时段"}
        </Space>
        <Table<any>
          size="small"
          scroll={{ x: 780 }}
          rowKey={(v) => v.id + "-" + v.t}
          columns={cols}
          dataSource={filtered}
          key={kind}
          onRow={(v) => ({
            onClick: () => {
              if (!live && !running) {
                B(false);
                P(v.t);
                Z(v.id);
                document
                  .querySelector(".powerTop")
                  ?.scrollIntoView({ behavior: "smooth" });
              }
            },
          })}
        />
      </article>
    </div>
  );
}
