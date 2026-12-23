import React, { useEffect, useRef, useState } from "react";
import { Button, Space, Table, message } from "antd";
import { LocateFixed, ChevronLeft, ChevronRight } from "lucide-react";
import { api, fmt } from "./lib";

type Target = { row: number; field: string; index: number };
type Slice = { rows: Record<string, unknown>[]; page: number; target?: Target };
const pageSize = 8;
export function CollectionPreview({ view, id }: { view: any; id: string }) {
  const [slice, show] = useState<Slice>({
    page: 1,
    rows: view.sample.slice(0, pageSize),
  });
  const [loading, wait] = useState(false);
  const [cursor, move] = useState(-1);
  const container = useRef<HTMLDivElement>(null);
  const { rows, page, target } = slice;
  const count = view.missing;
  async function load(params: { page?: number; missingIndex?: number }) {
    if (loading) return;
    wait(true);
    try {
      const result: Slice = await api("collections/" + id + "/preview/page", {
        token: view.token,
        ...params,
      });
      if (result.target) move(result.target.index);
      show(result);
    } catch (e: any) {
      message.error(e.message);
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    if (!target) return;
    const frame = requestAnimationFrame(() => {
      const cell =
        container.current?.querySelector<HTMLElement>(".missingMarker");
      cell?.scrollIntoView({
        block: "center",
        inline: "center",
        behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
          ? "instant"
          : "smooth",
      });
    });
    const timer = setTimeout(
      () =>
        show((old) =>
          old.target === target ? { ...old, target: undefined } : old,
        ),
      3200,
    );
    return () => {
      cancelAnimationFrame(frame);
      clearTimeout(timer);
    };
  }, [target]);
  function locate(i: number) {
    load({ missingIndex: (i + count) % count });
  }
  return (
    <div ref={container}>
      {count > 0 && (
        <div className="row wrap missingNav">
          <Space wrap>
            <Button
              icon={<LocateFixed size={16} />}
              disabled={loading}
              onClick={() => locate(Math.max(0, cursor))}
            >
              定位缺失值
            </Button>
            {count > 1 && (
              <>
                <Button
                  aria-label="上一个缺失值"
                  icon={<ChevronLeft size={16} />}
                  disabled={loading}
                  onClick={() => locate(cursor < 0 ? count - 1 : cursor - 1)}
                />
                <span>
                  {cursor < 0
                    ? "共 " + fmt(count) + " 处"
                    : cursor + 1 + " / " + fmt(count)}
                </span>
                <Button
                  aria-label="下一个缺失值"
                  icon={<ChevronRight size={16} />}
                  disabled={loading}
                  onClick={() => locate(cursor + 1)}
                />
              </>
            )}
          </Space>
          {target && (
            <span key={target.index} className="missingNotice" role="status">
              第 {target.row} 行 · 「{target.field}」缺失
            </span>
          )}
        </div>
      )}
      <Table
        size="small"
        rowKey="pos"
        loading={loading}
        scroll={{ x: "max-content" }}
        pagination={{
          current: page,
          total: view.rows,
          pageSize,
          showSizeChanger: false,
          disabled: loading,
          showQuickJumper: view.rows > 80,
          onChange: (p) => load({ page: p }),
        }}
        dataSource={rows.map((data, i) => ({
          data,
          pos: (page - 1) * pageSize + i + 1,
        }))}
        columns={[
          {
            title: "行号",
            key: "pos",
            dataIndex: "pos",
            width: 64,
            fixed: "left" as const,
          },
          ...view.fields.map(({ name }: { name: string }) => ({
            title: name,
            key: "field:" + name,
            render: (
              _: unknown,
              r: { data: Record<string, unknown>; pos: number },
            ) => {
              const active = target?.row === r.pos && target?.field === name;
              return active ? (
                <span className="missingMarker">缺失 · 第 {r.pos} 行</span>
              ) : (
                <div
                  style={{
                    maxWidth: 460,
                    whiteSpace: "normal",
                    overflowWrap: "anywhere",
                  }}
                >
                  {String(r.data[name] ?? "—").slice(0, 250)}
                </div>
              );
            },
          })),
        ]}
      />
    </div>
  );
}
