import React, { useState } from "react";
import { Alert, Modal, Input, Select, Space } from "antd";
import { api, Grid } from "./lib";
export default function Join({ ds, d, close, done }: any) {
  const others = ds.filter((a: any) => a.id !== d.id);
  const [right, R] = useState(others[0].id),
    [x, X] = useState(d.fields[0].name),
    [y, Y] = useState(others[0].fields[0].name),
    [how, H] = useState("left"),
    [name, N] = useState("关联_" + d.name),
    [preview, P] = useState<any>(),
    [err, E] = useState(""),
    [busy, B] = useState(false);
  const target = others.find((a: any) => a.id === right);
  const opts = (table: any) =>
    table.fields.map((f: any) => ({
      label: f.name + " · " + f.type,
      value: f.name,
    }));
  async function run() {
    B(true);
    E("");
    try {
      const r = await api("datasets/join", {
        left: d.id,
        right,
        x,
        y,
        how,
        name,
        confirm: !!preview,
      });
      if (preview) done(r);
      else P(r);
    } catch (e: any) {
      E(e.message);
    } finally {
      B(false);
    }
  }
  return (
    <Modal
      open
      width={780}
      title="按字段关联两张表"
      onCancel={() => !busy && close()}
      confirmLoading={busy}
      onOk={run}
      okText={preview ? "另存为新表" : "预览匹配"}
    >
      <div className="flowSummary">
        左表为当前数据集。右表关联键必须唯一，空值不匹配。同名字段自动加「右表_」前缀。
      </div>
      <Space direction="vertical" style={{ width: "100%" }}>
        <Space wrap>
          左表 · {d.name}
          <Select
            disabled={busy}
            style={{ minWidth: 160 }}
            value={x}
            options={opts(d)}
            onChange={(v) => {
              P(null);
              X(v);
            }}
          />
        </Space>
        <Space wrap>
          右表
          <Select
            disabled={busy}
            style={{ width: 260 }}
            value={right}
            options={others.map((t: any) => ({ label: t.name, value: t.id }))}
            onChange={(v) => {
              P(null);
              R(v);
              const f = others.find((a: any) => a.id === v).fields;
              Y(f.find((a: any) => a.name === x)?.name || f[0].name);
            }}
          />
          <Select
            disabled={busy}
            value={y}
            options={opts(target)}
            onChange={(v) => {
              P(null);
              Y(v);
            }}
          />
        </Space>
        <Select
          disabled={busy}
          value={how}
          onChange={(v) => {
            P(null);
            H(v);
          }}
          options={[
            { label: "左连接 · 保留左表全部记录", value: "left" },
            { label: "内连接 · 仅保留匹配记录", value: "inner" },
          ]}
        />
        <Input
          disabled={busy}
          value={name}
          onChange={(e) => N(e.target.value)}
          placeholder="新表名称"
        />
        {err && <Alert type="warning" message={err} />}
        {preview && (
          <>
            <b>
              匹配 {preview.hit} 行 · 未匹配 {preview.miss} 行 · 输出{" "}
              {preview.rows} 行
            </b>
            <Grid rows={preview.preview} />
          </>
        )}
      </Space>
    </Modal>
  );
}
