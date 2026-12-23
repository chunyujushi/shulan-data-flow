import React, { useState, useRef, useEffect } from "react";
import { Button, Modal, Space, message } from "antd";
import { GripHorizontal } from "lucide-react";
import { api, Grid } from "./lib";
import "./board.css";
export const BoardContext = React.createContext<any>(null);
const key = "dataflow.board.v1";
function code(s: string) {
  let n = 0;
  for (const c of s) n = (Math.imul(n, 31) + c.charCodeAt(0)) | 0;
  return String(n);
}
export default function Board({ children }: any) {
  const [layout, set] = useState<any>(() => {
    try {
      return JSON.parse(localStorage.getItem(key) || "{}");
    } catch {
      return {};
    }
  });
  const [selected, S] = useState<any>(),
    [detail, D] = useState<any>();
  const ref = useRef<HTMLDivElement>(null);
  const [full, F] = useState(false);
  useEffect(() => {
    function sync() {
      F(document.fullscreenElement === ref.current);
    }
    document.addEventListener("fullscreenchange", sync);
    return () => document.removeEventListener("fullscreenchange", sync);
  }, []);
  const cards = React.Children.toArray(children)
    .filter(React.isValidElement)
    .map((item: any) => ({ item, id: code(String(item.key)) }));
  const order: string[] = layout.order || [];
  const rank = (id: string) =>
    order.includes(id) ? order.indexOf(id) : Infinity;
  cards.sort((a, b) => rank(a.id) - rank(b.id));
  function change(l: any) {
    set(l);
    try {
      localStorage.setItem(key, JSON.stringify(l));
    } catch {
      message.warning("布局只在本次页面有效");
    }
  }
  async function pick(dataset: string, field: string, label: string) {
    try {
      const result = await api("datasets/" + dataset + "/drill", {
        field,
        label,
      });
      S({ dataset, field, label });
      D(result);
    } catch (e: any) {
      message.error(e.message);
    }
  }
  return (
    <BoardContext.Provider value={{ pick, selected }}>
      <div className="analysisBoard" ref={ref}>
        <div className="specialTools noPrint">
          <b>我的看板</b>
          <Button
            onClick={() =>
              full
                ? document.exitFullscreen()
                : ref.current?.requestFullscreen()
            }
          >
            {full ? "退出全屏" : "全屏展示"}
          </Button>
          <Button onClick={() => change({})}>重置布局</Button>
          <Button onClick={() => window.print()}>打印 / 保存 PDF</Button>
          {selected && (
            <Button onClick={() => S(undefined)}>
              清除联动 · {selected.field} = {selected.label}
            </Button>
          )}
          <small>
            拖动卡片顶部调整顺序。点击自由分析分组，查看明细并高亮同表同维度的图表。
          </small>
        </div>
        <div className="cards">
          {cards.map(({ item, id }) => {
            const wide =
              layout[id] ?? item.props.style?.gridColumn === "1 / -1";
            return (
              <div
                className="boardTile"
                key={id}
                style={{ gridColumn: wide ? "1 / -1" : "auto" }}
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  const from = e.dataTransfer.getData("text/plain");
                  const ids = cards.map((c) => c.id);
                  if (!ids.includes(from) || from === id) return;
                  const i = ids.indexOf(id);
                  ids.splice(ids.indexOf(from), 1);
                  ids.splice(i, 0, from);
                  change({ ...layout, order: ids });
                }}
              >
                <div
                  className="boardHandle noPrint"
                  draggable
                  onDragStart={(e) => e.dataTransfer.setData("text/plain", id)}
                >
                  <GripHorizontal size={18} />
                  <Space>
                    <Button
                      size="small"
                      type="text"
                      onClick={() => change({ ...layout, [id]: !wide })}
                    >
                      {wide ? "半宽" : "整行"}
                    </Button>
                  </Space>
                </div>
                {item}
              </div>
            );
          })}
        </div>
        <Modal
          getContainer={() => ref.current || document.body}
          open={!!detail}
          onCancel={() => D(undefined)}
          width={920}
          footer={null}
          title={selected?.field + " · " + selected?.label}
        >
          {detail && (
            <>
              <p>数据集中匹配 {detail.count} 行，展示前 50 行。</p>
              <Grid rows={detail.rows} />
            </>
          )}
        </Modal>
      </div>
    </BoardContext.Provider>
  );
}
