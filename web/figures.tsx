import React from "react";
import { Button, message } from "antd";
import { Bookmark } from "lucide-react";
import { create } from "zustand";

type Figure = {
  dataset: string;
  title: string;
  kind:
    | "tree"
    | "churn"
    | "topics"
    | "regions"
    | "timeline"
    | "distribution"
    | "categories"
    | "discovery" | "evaluation"
    | "replay"
    | "trend";
  props: any;
};
const key = "dataflow.figures.v1";
function read(): Figure[] {
  try {
    const rows = JSON.parse(localStorage.getItem(key) || "[]");
    return Array.isArray(rows)
      ? rows.filter((r) => r?.dataset && r.title && r.props)
      : [];
  } catch {
    return [];
  }
}
export const useFigures = create<{ rows: Figure[] }>(() => ({ rows: read() }));
export function figureId(f: Figure) {
  return JSON.stringify([f.dataset, f.kind, f.title, f.props]);
}
export function changeFigure(f: Figure, remove = false) {
  const rows = read().filter((r) => figureId(r) !== figureId(f));
  if (!remove) rows.unshift(f);
  try {
    localStorage.setItem(key, JSON.stringify(rows));
    useFigures.setState({ rows });
    message.success(remove ? "已移除" : "已保存到可视化中心");
  } catch {
    message.error("浏览器存储空间不足或不可用，未能更新图表。");
  }
}
export function SaveFigure(f: Figure) {
  const saved = useFigures((s) =>
    s.rows.some((r) => figureId(r) === figureId(f)),
  );
  return (
    <Button
      size="small"
      title="保存到本浏览器的可视化中心"
      disabled={saved}
      icon={<Bookmark size={14} />}
      onClick={() => changeFigure(f)}
    >
      {saved ? "已保存" : "保存到可视化中心"}
    </Button>
  );
}
