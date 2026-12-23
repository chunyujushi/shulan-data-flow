import React, { useState } from "react";
import { Alert, Button, Checkbox, Input, Modal, Select, Tag } from "antd";
import { api, Grid, fmt } from "./lib";

type Dataset = {
  id: string;
  name: string;
  rows: number;
  fields: { name: string; type: string }[];
};
function conflict(base: Dataset, d: Dataset) {
  const group = (t: string) =>
    ["类别", "地域", "文本"].includes(t) ? "文本" : t;
  const fields = new Map(d.fields.map((f) => [f.name, f.type]));
  const issues: string[] = [];
  for (const f of base.fields) {
    const t = fields.get(f.name);
    if (!t) issues.push("缺少 " + f.name);
    else if (group(t) !== group(f.type))
      issues.push(f.name + " 类型为" + t + "，需要" + f.type);
    fields.delete(f.name);
  }
  for (const k of fields.keys()) issues.push("多出 " + k);
  return issues.join("、");
}
export default function Merge({
  ds,
  initial,
  close,
  done,
}: {
  ds: Dataset[];
  initial: Dataset;
  close: () => void;
  done: (d: Dataset) => void;
}) {
  const [baseId, choose] = useState(initial.id),
    [extra, setExtra] = useState<string[]>([]),
    [dedup, clean] = useState(false),
    [preview, show] = useState<any>(),
    [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [name, rename] = useState(("合并_" + initial.name).slice(0, 80));
  const base = ds.find((d) => d.id === baseId)!;
  const others = ds
    .filter((d) => d.id !== baseId)
    .map((d) => ({ ...d, reason: conflict(base, d) }))
    .sort((a, b) => Number(!!a.reason) - Number(!!b.reason));
  function reset() {
    fail("");
    show(undefined);
  }
  async function run() {
    if (busy) return;
    wait(true);
    fail("");
    try {
      const result = await api("datasets/merge", {
        ids: [baseId, ...extra],
        dedup,
        name,
        confirm: !!preview,
      });
      if (preview) done(result);
      else show(result);
    } catch (e: any) {
      fail(e.message);
    } finally {
      wait(false);
    }
  }
  return (
    <Modal
      open
      width={780}
      title="合并数据集"
      onCancel={() => {
        if (!busy) close();
      }}
      footer={
        <>
          <Button disabled={busy} onClick={close}>
            取消
          </Button>
          <Button
            type="primary"
            loading={busy}
            disabled={!extra.length || (!!preview && !name.trim())}
            onClick={run}
          >
            {preview ? "确认合并" : "预览合并"}
          </Button>
        </>
      }
    >
      <p>
        按选中顺序追加行，按列名对齐，保留所有原表。请确认各表的单位和统计口径一致。
      </p>
      <label>
        基准表
        <Select
          style={{ width: "100%", margin: "6px 0 14px" }}
          disabled={busy}
          showSearch
          optionFilterProp="label"
          value={baseId}
          options={ds.map((d) => ({
            value: d.id,
            label: d.name + " · " + fmt(d.rows) + " 行",
          }))}
          onChange={(id) => {
            choose(id);
            setExtra([]);
            rename(("合并_" + ds.find((d) => d.id === id)!.name).slice(0, 80));
            reset();
          }}
        />
      </label>
      <b>追加数据表</b>　{others.filter((d) => !d.reason).length} 张兼容 · 已选{" "}
      {extra.length} 张
      <div style={{ maxHeight: 205, overflow: "auto", margin: "8px 0 14px" }}>
        {others.map((d) => (
          <div
            key={d.id}
            style={{
              padding: "8px 0",
              borderBottom: "1px solid var(--border)",
            }}
          >
            <Checkbox
              disabled={
                busy ||
                !!d.reason ||
                (extra.length >= 19 && !extra.includes(d.id))
              }
              checked={extra.includes(d.id)}
              onChange={(e) => {
                setExtra(
                  e.target.checked
                    ? [...extra, d.id]
                    : extra.filter((k) => k !== d.id),
                );
                reset();
              }}
            >
              {d.name} · {fmt(d.rows)} 行
            </Checkbox>
            {d.reason ? (
              <div style={{ paddingLeft: 24, color: "var(--muted)" }}>
                {d.reason}
              </div>
            ) : (
              <Tag color="cyan">可合并</Tag>
            )}
          </div>
        ))}
      </div>
      <Checkbox
        checked={dedup}
        disabled={busy}
        onChange={(e) => {
          clean(e.target.checked);
          reset();
        }}
      >
        去除整行完全相同的记录，仅保留首次出现的行
      </Checkbox>
      {preview && (
        <>
          <div className="flowSummary" style={{ marginBlock: 12 }}>
            原始 {fmt(preview.total)} 行 · 重复 {fmt(preview.duplicates)} 行 ·
            合并后 <b>{fmt(preview.rows)} 行</b>，共{" "}
            {Object.keys(preview.fields).length} 列
          </div>
          <label>
            新数据集名称
            <Input
              style={{ margin: "6px 0 10px" }}
              maxLength={80}
              value={name}
              disabled={busy}
              onChange={(e) => rename(e.target.value)}
            />
          </label>
          <small>合并预览 · 前 10 行</small>
          <Grid rows={preview.preview} />
        </>
      )}
      {error && <Alert type="error" message={error} showIcon />}
    </Modal>
  );
}
