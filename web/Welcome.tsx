import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ArrowRight, RefreshCw } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import "./welcome.css";

function Tide() {
  const ref = useRef<HTMLCanvasElement>(null);
  const second = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    // Rasterize only when the viewport changes. CSS moves each layer independently.
    const render = () => {
      for (const [band, canvas] of [ref.current, second.current].entries()) {
        if (!canvas?.isConnected) continue;
        const ctx = canvas.getContext("2d")!;
        const w = canvas.clientWidth,
          h = canvas.clientHeight,
          ratio = Math.min(devicePixelRatio, 1.35);
        canvas.width = w * ratio;
        canvas.height = h * ratio;
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
        const t = 1.82;
        const stars = Array.from({ length: 165 }, () => [
          Math.random(),
          Math.random(),
          Math.random(),
        ]);
        ctx.globalCompositeOperation = "lighter";
        for (const [x, y, z] of stars) {
          ctx.fillStyle =
            "rgba(150,204,255," +
            (0.12 + 0.55 * z * (0.6 + 0.4 * Math.sin(t * 3 + x * 300))) +
            ")";
          ctx.fillRect(x * w, y * h, 1.7 * z + 0.3, 1.7 * z + 0.3);
        }
        const g = ctx.createLinearGradient(0, 0, w, 0);
        ["#00caff", "#2460ff", "#6d44ff", "#ae39ff", "#427bff"].forEach(
          (c, i) => g.addColorStop(i / 4, c),
        );
        ctx.strokeStyle = g;
        ctx.fillStyle = g;

        const y = (x: number, k: number) =>
          h *
          (0.736 +
            0.065 * Math.sin(x * 5.6 + t * 0.7 + band * 2 + k * 2) +
            0.062 * k +
            Math.pow(Math.abs(2 * x - 1), 1.45) *
              (0.19 * Math.sin(x * 9 - t * 0.6 + k * 1.8 + band * 3) - 0.148));
        for (let j = 0; j < 66; j++) {
          const k = j / 65;
          ctx.globalAlpha = (band ? 0.22 : 0.42) * (0.16 + 0.84 * (1 - k) ** 3);
          ctx.lineWidth = j === 0 ? 1.6 : 0.72;
          ctx.beginPath();
          for (let i = 0; i <= 180; i++)
            ctx.lineTo((w * i) / 180, y(i / 180, k));
          ctx.stroke();
        }
        ctx.globalAlpha = 0.78;
        for (let n = 0; n < 410; n++) {
          const x = (n * 0.61803 + t * 0.035) % 1,
            k = (n * 0.427) % 1;
          const size = n % 17 === 0 ? 2.4 : 1.2;
          ctx.fillRect(
            w * x,
            y(x, k) + Math.sin(n * 447) * k * h * 0.046,
            size,
            size,
          );
        }
      }
    };
    const observer = new ResizeObserver(render);
    observer.observe(ref.current!.parentElement!);
    return () => observer.disconnect();
  }, []);
  return (
    <>
      <canvas aria-hidden ref={ref} />
      <canvas aria-hidden ref={second} />
    </>
  );
}

export default function Welcome({
  phase,
  health,
  datasets,
  enter,
  retry,
}: any) {
  const ready = phase === "ready",
    error = phase === "error",
    still = useReducedMotion();
  const [leaving, leave] = useState(false);
  const origin = useRef<HTMLImageElement>(null);
  const dock = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    const mark = dock.current;
    const whale = origin.current;
    if (!ready || still || !whale || !mark?.animate) return;
    // Animate the header mark from the outgoing scene before the first ready paint.
    const a = whale.getBoundingClientRect();
    const b = mark.getBoundingClientRect();
    if (!a.width || !b.width) return;
    const x = a.left + a.width / 2 - b.left - b.width / 2;
    const y = a.top + a.height / 2 - b.top - b.height / 2;
    const scale = a.width / b.width;
    const lift = Math.max(0, Math.min(104, y * 0.36));
    const frames = Array.from({ length: 33 }, (_, i) => {
      const t = i / 32,
        remaining = 1 - t;
      const dx = x * remaining;
      const dy = y * remaining - 4 * t * remaining * lift;
      const angle = Math.sin(t * Math.PI) * 9;
      const factor = 1 + (scale - 1) * remaining;
      return {
        transform:
          "translate3d(" +
          dx +
          "px," +
          dy +
          "px,0) rotate(" +
          angle +
          "deg) scale(" +
          factor +
          ")",
      };
    });
    const flight = mark.animate(frames, {
      duration: 880,
      easing: "cubic-bezier(.36,.04,.18,1)",
    });
    return () => flight.cancel();
  }, [ready, still]);
  const online = Object.values(health.services).every(Boolean);
  return (
    <motion.div
      className={ready ? "welcome docked" : "welcome"}
      animate={{ opacity: leaving ? 0 : 1 }}
      transition={{ duration: still ? 0 : 0.32, ease: [0.4, 0, 0.2, 1] }}
      onAnimationComplete={() => {
        if (leaving) enter();
      }}
    >
      <Tide />
      <div className="welcomeTop">
        <div>
          <span ref={dock} className="tideMark" aria-hidden="true">
            <span className="whaleTail" />
            <img
              src="/tide-192.png"
              width="48"
              height="48"
              alt=""
              draggable={false}
            />
          </span>
          <strong className="dockName">
            数澜 <span>DataFlow</span>
          </strong>
        </div>
        <small
          className={error || (ready && !online) ? "warn" : ready ? "ok" : ""}
        >
          <i />
          {error
            ? "连接失败"
            : ready
              ? online
                ? "服务在线"
                : "部分组件离线"
              : "正在连接"}
        </small>
      </div>
      <AnimatePresence mode="sync">
        {ready ? (
          <motion.div
            className="welcomeMain"
            key="home"
            initial={{ opacity: 0, y: still ? 0 : 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{
              duration: still ? 0 : 0.42,
              ease: "easeOut",
              delay: still ? 0 : 0.28,
            }}
          >
            <div className="eyebrow">INTELLIGENT DATA PLATFORM</div>
            <h1>
              数澜 <span>DataFlow</span>
            </h1>
            <p>多源数据接入、流批计算与 AI 智能分析</p>
            <button disabled={leaving} onClick={() => leave(true)}>
              进入工作台 <ArrowRight size={20} />
            </button>
          </motion.div>
        ) : (
          <motion.div
            key="boot"
            className="welcomeMain boot"
            exit={{
              opacity: 0,
              scale: still ? 1 : 0.97,
              transition: { duration: still ? 0 : 0.18 },
            }}
          >
            <div
              className={error ? "whaleScene paused" : "whaleScene"}
              aria-hidden="true"
            >
              <div className="seaLight" />
              <div className="seaSurface">
                <i />
                <i />
                <i />
              </div>
              {[-1, 1].map((side) => (
                <div
                  className="spray"
                  key={side}
                  style={{ transform: "scaleX(" + side + ")" }}
                >
                  {[0, 1, 2, 3, 4, 5].map((i) => (
                    <i
                      key={i}
                      style={{
                        left: 18 + i * 5 + "%",
                        bottom: 9 + ((i * 17 + (side + 1) * 7) % 36) + "%",
                        animationDelay: 0.12 + i * 0.061 + "s",
                      }}
                    />
                  ))}
                </div>
              ))}
              <div className="whaleRise">
                <div className="whaleFloat">
                  <img
                    ref={origin}
                    src="/tide-192.png"
                    alt=""
                    draggable={false}
                  />
                  <i />
                </div>
              </div>
            </div>
            <h2 role="status">
              {error ? "暂时无法连接数据服务" : "正在连接数澜数据服务"}
            </h2>
            {error && (
              <button onClick={retry}>
                <RefreshCw size={17} />
                重新连接
              </button>
            )}
          </motion.div>
        )}
      </AnimatePresence>
      {ready && (
        <motion.div
          className="welcomeFoot"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.25 }}
        >
          <span>
            <b>{datasets.length}</b> 个数据集
          </span>
          <span>
            <b>
              {datasets
                .reduce((n: number, d: any) => n + d.rows, 0)
                .toLocaleString()}
            </b>{" "}
            条记录
          </span>
          <span>{health.cluster ? "分布式计算" : "本地计算"}</span>
        </motion.div>
      )}
    </motion.div>
  );
}
