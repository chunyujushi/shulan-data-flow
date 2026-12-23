import React, { useState, useRef, useEffect } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { motion, useDragControls } from "motion/react";
import { Input } from "antd";
import {
  ArrowUp,
  ChevronRight,
  Copy,
  Download,
  FileChartColumn,
  GripHorizontal,
  Minus,
  Maximize2,
  Minimize2,
  ShieldCheck,
  ChartSpline,
  Radio,
  Sparkles,
  Database,
} from "lucide-react";
import { download } from "./lib";
import { Result } from "./actions";
import "./lan.css";

export function Pearl() {
  return <img className="pearl" src="/lan.svg?v=2" alt="" draggable={false} />;
}
export function Waves({ color }: { color: string }) {
  return (
    <svg
      aria-hidden
      className="waves"
      viewBox="0 0 150 68"
      preserveAspectRatio="none"
    >
      {Array.from({ length: 17 }, (_, i) => (
        <path
          key={i}
          d={`M-5 ${38 + i * 2} C50 ${-32 + i * 5} 66 ${108 - i * 4} 154 ${i * 3}`}
          stroke={color}
          opacity={0.33 - i * 0.012}
          strokeWidth=".85"
          fill="none"
        />
      ))}
    </svg>
  );
}
const Answer = React.memo(function Answer({ text }: { text: string }) {
  const wrapped = text.trim().match(/^```(?:md|markdown)[ \t]*\r?\n([\s\S]*?)\r?\n```$/i);
  return (
    <div className="lanMarkdown">
      <Markdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        components={{
          table: ({ children }) => <div className="lanTable"><table>{children}</table></div>,
          img: ({ alt }) => <span>{alt || "图片"}</span>,
          a: ({ href, children }) => href && /^https?:\/\//i.test(href)
            ? <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>
            : <>{children}</>,
        }}
      >{wrapped?.[1] ?? text}</Markdown>
    </div>
  );
});

export function Lan({
  floating,
  d,
  model,
  history,
  jobs,
  busy,
  question,
  Q,
  ask,
  close,
  pending,
}: any) {
  const drag = useDragControls(),
    body = useRef<HTMLDivElement>(null),
    panel = useRef<HTMLDivElement>(null);
  const [large, expand] = useState(false),
    [size, resize] = useState(0);
  const chats = history.filter((m: any) => m.dataset === d.id).reverse();
  const latest = jobs.find((j: any) => j.id === chats.at(-1)?.task);
  useEffect(() => {
    const reset = () => resize((v) => v + 1);
    window.addEventListener("resize", reset);
    return () => window.removeEventListener("resize", reset);
  }, []);
  useEffect(() => {
    const el = body.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [busy, chats.length, latest?.status, d.id, size, large]);
  return (
    <motion.div
      key={String(large) + size}
      ref={panel}
      role={floating ? "dialog" : "region"}
      aria-label="小澜对话"
      className={
        "lanPanel " +
        (floating ? "floating " : "fullChat ") +
        (large ? "large" : "")
      }
      initial={{ opacity: 0, y: 14, scale: 0.965 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: 12, scale: 0.96 }}
      transition={{ duration: 0.19 }}
      drag={floating && window.innerWidth > 630}
      dragListener={false}
      dragControls={drag}
      dragMomentum={false}
      dragElastic={0}
      dragConstraints={{
        left: -Math.max(0, innerWidth - (large ? 598 : 426) - 36),
        right: 16,
        top: -Math.max(0, innerHeight - (large ? 780 : 632) - 36),
        bottom: 16,
      }}
      onKeyDown={(e) => {
        if (floating && e.key === "Escape") close();
      }}
    >
      <div
        className="lanHead"
        onPointerDown={(e) => {
          if (floating && !(e.target as HTMLElement).closest("button"))
            drag.start(e);
        }}
      >
        <Pearl />
        <div>
          <b>
            小澜 <em>Lan AI</em>
          </b>
          <small>
            <i />
            {model || "本地规则模式"}
          </small>
        </div>
        {floating && (
          <>
            <GripHorizontal className="grip" size={18} />
            <button
              title={large ? "缩小" : "放大"}
              onClick={() => expand(!large)}
            >
              {large ? <Minimize2 size={17} /> : <Maximize2 size={17} />}
            </button>
            <button title="收起小澜" onClick={close}>
              <Minus size={19} />
            </button>
          </>
        )}
      </div>
      <div className="lanDataset">
        <Database size={14} />
        <span>{d.name}</span>
        <small>{d.rows.toLocaleString()} 行</small>
      </div>
      <div className="lanBody" ref={body} aria-live="polite">
        {!chats.length && !busy && (
          <div className="intro">
            <Pearl />
            <h3>你好，我是小澜</h3>
            <p>想从这份数据里了解什么？</p>
            <div className="ideas">
              {[ShieldCheck, ChartSpline, Radio, FileChartColumn].map(
                (Icon, i) => {
                  const t = [
                    "检查数据质量",
                    "推荐图表",
                    "实时状态",
                    "生成报告",
                  ][i];
                  return (
                    <button key={i} onClick={() => ask(t)}>
                      <Icon size={17} />
                      {t}
                      <ChevronRight size={14} />
                    </button>
                  );
                },
              )}
            </div>
          </div>
        )}
        {chats.map((a: any) => (
          <div key={a.id}>
            <div className="mine">{a.question}</div>
            <div className="reply">
              <b>
                <Sparkles size={15} /> 小澜
              </b>
              <Answer text={a.answer} />
              {a.task && (
                <Result d={d} job={jobs.find((j: any) => j.id === a.task)} />
              )}
              <button
                title="复制回答"
                onClick={async () => {
                  await navigator.clipboard.writeText(a.answer);
                  const { message } = await import("antd");
                  message.success("已复制");
                }}
              >
                <Copy size={14} />
              </button>
              <button
                title="导出 Markdown"
                onClick={() => download(a.answer, "数澜分析.md")}
              >
                <Download size={14} />
              </button>
            </div>
          </div>
        ))}
        {busy && pending?.id === d.id && (
          <>
            <div className="mine">{pending.text}</div>
            <div className="thinking">
              小澜正在分析 <i />
              <i />
              <i />
            </div>
          </>
        )}
      </div>
      <div className="compose">
        {!!chats.length && (
          <div className="prompts">
            {["检查数据质量", "推荐图表", "生成报告"].map((t) => (
              <button key={t} disabled={busy} onClick={() => ask(t)}>
                {t}
              </button>
            ))}
          </div>
        )}
        <div className="editor">
          <Input.TextArea
            autoFocus={floating && window.innerWidth > 630}
            variant="borderless"
            autoSize={{ minRows: 1, maxRows: 4 }}
            maxLength={1500}
            value={question}
            onChange={(e) => Q(e.target.value)}
            placeholder="向小澜提问…"
            onPressEnter={(e) => {
              if (!e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                ask(question);
              }
            }}
          />
          <button
            title="发送"
            disabled={busy || !question.trim()}
            onClick={() => ask(question)}
          >
            <ArrowUp size={19} />
          </button>
        </div>
        <small>Enter 发送　·　Shift + Enter 换行</small>
      </div>
    </motion.div>
  );
}

