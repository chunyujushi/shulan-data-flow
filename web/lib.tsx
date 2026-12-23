import React, { useEffect, useRef } from "react";
import { message, Empty, Table } from "antd";
import * as ec from "echarts";
import { create } from "zustand";
export const store = create<{ page: number; go: (page: number) => void }>(
  (set) => ({ page: 0, go: (page) => set({ page }) }),
);
export async function api(url: string, data?: any, method = "POST") {
  const r = await fetch(
    "/api/v1/" + url,
    data
      ? {
          method,
          headers:
            data instanceof FormData
              ? {}
              : { "Content-Type": "application/json", ...sessionHeaders(url) },
          body: data instanceof FormData ? data : JSON.stringify(data),
        }
      : { headers: sessionHeaders(url) },
  );
  if (!r.ok) {
    const problem = await r.json().catch(() => ({}));
    const detail =
      r.status === 413
        ? "文件过大，请拆分为每个不超过 128 MB 的文件。"
        : typeof problem.detail === "string"
          ? problem.detail
          : "请求失败，请核对上传参数和服务状态。";
    throw Object.assign(Error(detail), { problem });
  }
  return r.json();
}
function sessionHeaders(url: string): Record<string, string> {
  if (!url.startsWith("collections")) return {};
  const key = (sessionStorage.flowCollection ||= Array.from(
    crypto.getRandomValues(new Uint8Array(16)),
    (x) => x.toString(16).padStart(2, "0"),
  ).join(""));
  return { "X-Flow-Session": key };
}
window.addEventListener("unhandledrejection", (e) =>
  message.error(e.reason?.message || "请求失败"),
);
export const colors = [
  "#5954ed",
  "#18bfd1",
  "#9973fa",
  "#ffb350",
  "#25b487",
  "#fa7594",
];
export const fmt = (n: number) => n.toLocaleString("zh-CN");
export function Chart({
  rows,
  type = "bar",
  height = 280,
  dark = false,
  color = colors[0],
  center = "",
  metric = "",
  onPoint,
  highlight,
  replay = false,
  histogram = false,
  unit = "",
}: any) {
  const ref = useRef<HTMLDivElement>(null);
  const signature = JSON.stringify([
    highlight,
    rows,
    type,
    height,
    dark,
    color,
    center,
    metric,
    replay,
    unit,
  ]);
  useEffect(() => {
    if (!ref.current || !rows?.length) return;
    const chart = ec.init(ref.current);
    const resize = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      if (
        Math.abs(chart.getWidth() - width) >= 1 ||
        Math.abs(chart.getHeight() - height) >= 1
      )
        chart.resize();
    });
    resize.observe(ref.current);
    return () => {
      resize.disconnect();
      chart.dispose();
    };
  }, [!!rows?.length]);
  useEffect(() => {
    if (!ref.current || !rows?.length) return;
    const chart = ec.getInstanceByDom(ref.current);
    if (!chart) return;
    chart.off("click");
    if (onPoint)
      chart.on("click", (params: any) =>
        onPoint(rows[params.dataIndex]?.label),
      );
    const pie = type === "pie",
      line = type === "line" || type === "area";
    const label = dark ? "#b4c5e2" : "#77859c";
    chart.setOption(
      {
        animation: !replay,
        animationDuration: 350,
        color: colors,
        tooltip: {
          trigger: pie ? "item" : "axis",
          confine: true,
          renderMode: "richText",
          ...(metric
            ? {
                valueFormatter: (v: any) =>
                  v == null ? "无有效值" : String(v) + unit,
              }
            : {}),
        },
        grid: { top: 18, left: 10, bottom: 10, right: 22, containLabel: true },
        ...(pie
          ? {
              title: {
                text: center,
                subtext: metric || "数据集",
                top: "34%",
                left: "center",
                textStyle: { fontSize: 30, color: dark ? "white" : "#17223c" },
                subtextStyle: { color: label },
              },
            }
          : {
              xAxis: {
                type: "category",
                data: rows.map((v: any) => v.label),
                boundaryGap: !line,
                axisTick: { show: false },
                axisLine: { show: false },
                axisLabel: { color: label, margin: 14, hideOverlap: true },
              },
              yAxis: {
                type: "value",
                scale: line && !replay,
                minInterval: replay ? 1 : undefined,
                splitNumber: 4,
                axisLabel: {
                  color: label,
                  formatter: (v: number) =>
                    String(v) + (unit.length <= 5 ? unit : ""),
                },
                splitLine: {
                  lineStyle: {
                    type: "dashed",
                    color: dark ? "#263550" : "#e6ebf4",
                  },
                },
              },
            }),
        series: [
          pie
            ? {
                type: "pie",
                name: metric,
                radius: ["63%", "85%"],
                padAngle: 2,
                label: { show: false },
                itemStyle: { borderRadius: 5 },
                data: rows.map((v: any) => ({ name: v.label, value: v.value })),
              }
            : {
                type: line ? "line" : type,
                name: metric,
                data: rows.map((v: any) => v.value),
                smooth: replay ? false : 0.34,
                symbolSize: 7,
                showSymbol: rows.length < 16,
                ...(histogram ? { barCategoryGap: "1%" } : { barMaxWidth: 44 }),
                lineStyle: { width: 3 },
                itemStyle: { color, borderRadius: [6, 6, 0, 0] },
                areaStyle:
                  type === "area"
                    ? {
                        color: new ec.graphic.LinearGradient(0, 0, 0, 1, [
                          { offset: 0, color: color + "55" },
                          { offset: 1, color: color + "01" },
                        ]),
                      }
                    : undefined,
              },
        ],
      },
      { notMerge: true },
    );
    if (highlight !== undefined) {
      const index = rows.findIndex((r: any) => r.label === highlight);
      if (index >= 0)
        chart.dispatchAction({
          type: "highlight",
          seriesIndex: 0,
          dataIndex: index,
        });
    }
  }, [signature, onPoint]);
  return rows?.length ? (
    <div ref={ref} style={{ height, minWidth: 0 }} />
  ) : (
    <Empty description="暂无可绘制的数据" />
  );
}
export function Grid({ rows }: any) {
  return (
    <Table
      size="small"
      rowKey={(_, i) => String(i)}
      scroll={{ x: "max-content" }}
      pagination={{ pageSize: 8, showSizeChanger: false }}
      columns={Object.keys(rows?.[0] || {}).map((k) => ({
        title: k,
        key: k,
        render: (_: any, r: any) => String(r[k] ?? "—").slice(0, 250),
      }))}
      dataSource={rows}
    />
  );
}
export function download(text: string, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob(["\ufeff" + text], { type: "text/plain;charset=utf-8" }),
  );
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
