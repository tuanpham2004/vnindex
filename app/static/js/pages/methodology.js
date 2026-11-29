/* Methodology page: animated pipeline + "journey of one session" player (Motion).
   All numbers in the player come from /api/journey (saved data and models); the training stage
   is a labelled schematic because the training history is not part of the saved artifacts. */
const MOTION = window.Motion;
const REDUCED_MOTION = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const EASE = [0.2, 0.7, 0.2, 1];
let jrActive = []; // running Motion animations (outside Alpine state)
let jrToken = 0;

function anim(el, keyframes, opts) {
  if (el === null || el === undefined || (typeof el === "object" && "length" in el && el.length === 0)) return Promise.resolve();
  const c = MOTION.animate(el, keyframes, Object.assign({ duration: 0.5, ease: EASE }, opts));
  jrActive.push(c);
  return c;
}

/** Animate an inline style on SVG (or any) elements through a numeric tween, so the inline
    style written at reset time is always the one that changes. `stagger` is seconds per element. */
function animStyle(els, fn, opts) {
  const list = Array.from(els.length !== undefined ? els : [els]);
  const o = Object.assign({ duration: 0.5, stagger: 0, ease: EASE }, opts);
  return Promise.all(list.map((el, i) => anim(0, 1, { duration: o.duration, delay: i * o.stagger, ease: o.ease, onUpdate: (v) => fn(el, v) })));
}

document.addEventListener("alpine:init", () => {
  Alpine.data("methodPage", () => ({
    step: 0,
    init() {
      const steps = [...this.$refs.pipe.querySelectorAll(".pipe-step")];
      const links = [...this.$refs.pipe.querySelectorAll(".pipe-link")];
      if (REDUCED_MOTION || !MOTION) return;
      steps.forEach((s) => { s.style.opacity = 0; });
      links.forEach((l) => { l.style.opacity = 0; });
      MOTION.inView(this.$refs.pipe, () => {
        MOTION.animate(steps, { opacity: [0, 1], transform: ["translateY(14px)", "translateY(0px)"] }, { duration: 0.5, delay: MOTION.stagger(0.12), ease: EASE });
        MOTION.animate(links, { opacity: [0, 1] }, { duration: 0.3, delay: MOTION.stagger(0.12, { startDelay: 0.25 }) });
        links.forEach((l, i) => {
          const ln = l.querySelector(".ln");
          MOTION.animate(ln, { strokeDashoffset: [24, 0] }, { duration: 0.45, delay: 0.3 + i * 0.12, ease: EASE });
        });
      }, { amount: 0.4 });
    },
    openStep(i) {
      this.step = i;
      if (REDUCED_MOTION || !MOTION) return;
      this.$nextTick(() => {
        const body = this.$refs.detail.querySelectorAll(".pipe-body")[i];
        MOTION.animate(body, { opacity: [0, 1], transform: ["translateY(6px)", "translateY(0px)"] }, { duration: 0.3, ease: EASE });
      });
    },
  }));

  Alpine.data("journeyPlayer", () => ({
    dates: [],
    date: "",
    j: null,
    idx: 0,
    progress: 0,
    playing: false,
    speed: 1,
    started: false,
    varModel: "GRU-FIAPARCH",
    stages: [
      { key: "candle", title: "1 · Dữ liệu phiên", dur: 5,
        caption: "Từ nến OHLC của phiên và giá đóng cửa phiên trước, tính phương sai Garman–Klass mở rộng; nhân hệ số Fiszeder được Sigma_Target, biến mục tiêu của nghiên cứu." },
      { key: "window", title: "2 · Cửa sổ đặc trưng", dur: 5,
        caption: "Mô hình học sâu nhìn 60 phiên ngay trước phiên mục tiêu, mỗi phiên 8 đặc trưng, đã chuẩn hoá bằng scaler fit trên Train (màu: lệch so với trung bình Train)." },
      { key: "train", title: "3 · Huấn luyện (minh hoạ)", dur: 5,
        caption: "Sơ đồ minh hoạ thứ tự chia dữ liệu: học trên Train, chọn λ trên Validation, khoá mọi thứ trước Test. Ứng dụng chỉ nạp mô hình đã lưu, không huấn luyện lại." },
      { key: "infer", title: "4 · Suy luận 8 mô hình", dur: 5,
        caption: "Ba nhóm cùng dự báo sigma cho phiên này. Hybrid lấy dự báo của mô hình kinh tế lượng cộng λ nhân phần dư do GRU dự báo." },
      { key: "compare", title: "5 · So với thực tế", dur: 4.5,
        caption: "Đặt 8 dự báo cạnh Sigma_Target thực tế của phiên. Đánh giá chính thức dùng MSE/MAE và kiểm định DM trên toàn bộ 390 phiên Test." },
      { key: "var", title: "6 · VaR và backtest", dur: 4.5,
        caption: "Từ sigma dự báo và trung bình 60 lợi suất, tính ngưỡng VaR 95% và 99%. Lợi suất thực tế thấp hơn ngưỡng là một vi phạm; đếm vi phạm trên cả tập Test cho kiểm định Kupiec." },
    ],

    async init() {
      const idx = await VR.api.get("/api/journey/dates");
      this.dates = idx.dates;
      this.date = idx.dates[0].date;
      await this.loadJourney(true);
      if (MOTION && !REDUCED_MOTION) {
        MOTION.inView(this.$el, () => { if (!this.started) this.play(); }, { amount: 0.45 });
      } else {
        this.goTo(0);
      }
    },

    async loadJourney(initial) {
      this.pause();
      this.j = await VR.api.get(`/api/journey?date=${this.date}`);
      this.buildHeat();
      if (!initial) { this.idx = 0; this.play(); }
    },

    // ---------- scales ----------
    cy(price) {
      const c = this.j.candle;
      const lo = Math.min(c.low, c.prev_close), hi = Math.max(c.high, c.prev_close), pad = (hi - lo) * 0.12 || 1;
      return 24 + (1 - (price - (lo - pad)) / (hi - lo + 2 * pad)) * 212;
    },
    sci(v) { return Math.abs(v) < 1e-15 ? "0" : VR.fmt.sci(v, 3); },
    get sDomain() {
      if (!this.j) return [0, 1];
      const v = Object.values(this.j.models).concat([this.j.sigma_target]);
      const lo = Math.min(...v), hi = Math.max(...v), pad = (hi - lo) * 0.15 || hi * 0.1;
      return [lo - pad, hi + pad];
    },
    sx(v) { const [a, b] = this.sDomain; return 4 + (92 * (v - a)) / (b - a); },
    get closest() {
      const out = { m: "", e: Infinity };
      if (!this.j) return out;
      Object.entries(this.j.models).forEach(([m, v]) => { const e = Math.abs(v - this.j.sigma_target); if (e < out.e) { out.m = m; out.e = e; } });
      return out;
    },
    get rDomain() {
      if (!this.j) return [-0.05, 0.02];
      const v = [0, this.j.actual_return, this.j.var["95"][this.varModel].threshold, this.j.var["99"][this.varModel].threshold];
      const lo = Math.min(...v), hi = Math.max(...v), pad = (hi - lo) * 0.25 || 0.01;
      return [lo - pad, hi + pad];
    },
    rx(v) { const [a, b] = this.rDomain; return 4 + (92 * (v - a)) / (b - a); },

    buildHeat() {
      const svg = this.$refs.heat;
      if (!svg || !this.j) return;
      const rows = this.j.window.scaled; // 60 x 8
      const nC = rows.length, nR = rows[0].length;
      svg.setAttribute("viewBox", `0 0 ${nC * 10} ${nR * 10}`);
      const color = (z) => {
        const t = Math.max(-1, Math.min(1, z / 2.2));
        const base = t < 0 ? [61, 90, 128] : [192, 102, 43];
        const a = Math.abs(t) * 0.85 + 0.06;
        return `rgba(${base[0]},${base[1]},${base[2]},${a.toFixed(3)})`;
      };
      let html = "";
      for (let c = 0; c < nC; c++) {
        html += `<g class="col">`;
        for (let r = 0; r < nR; r++) html += `<rect x="${c * 10 + 0.6}" y="${r * 10 + 0.6}" width="8.8" height="8.8" rx="1.2" fill="${color(rows[c][r])}"><title>${this.j.window.features[r]}: ${rows[c][r].toFixed(2)}</title></rect>`;
        html += `</g>`;
      }
      svg.innerHTML = html;
    },

    // ---------- player ----------
    setSpeed(s) { this.speed = s; jrActive.forEach((a) => { try { a.speed = s; } catch (e) { /* finished */ } }); },
    stopAll() { jrActive.forEach((a) => { try { a.stop(); } catch (e) { /* noop */ } }); jrActive = []; },
    pause() { this.playing = false; jrActive.forEach((a) => { try { a.pause(); } catch (e) { /* noop */ } }); },
    async play() {
      if (this.playing) return;
      this.started = true;
      this.playing = true;
      if (this._paused && jrActive.length) {   // resume the current stage
        this._paused = false;
        jrActive.forEach((a) => { try { a.play(); } catch (e) { /* noop */ } });
      }
      while (this.playing) {
        const done = await this.runStage(this.idx, this.progress > 0 && this.progress < 1);
        if (!done || !this.playing) break;
        if (this.idx >= this.stages.length - 1) { this.playing = false; break; }
        const hold = anim(0, 1, { duration: 1.4, ease: "linear" });
        hold.speed = this.speed;
        await hold;
        if (!this.playing) break;
        this.idx += 1;
        this.progress = 0;
      }
    },
    next() { this.pause(); if (this.idx < this.stages.length - 1) { this.idx += 1; this.runStage(this.idx, false, true); } },
    goTo(i) { this.pause(); this.idx = i; this.runStage(i, false, true); },
    restart() { this.pause(); this.idx = 0; this.progress = 0; this.play(); },

    /** Animate one stage; resolves true when it finished, false if interrupted. */
    async runStage(i, resume, instant) {
      if (resume && this._stagePromise) return this._stagePromise;
      const my = ++jrToken;
      this.stopAll();
      this.progress = 0;
      await this.$nextTick();
      const st = this.stages[i];
      const pane = this.$refs.stage.querySelector(`[data-k="${st.key}"]`);
      const fast = instant || REDUCED_MOTION || !MOTION;
      const p = (async () => {
        if (fast) { this.finalState(pane, st.key); this.progress = 1; return true; }
        const bar = MOTION.animate(0, 1, { duration: st.dur, ease: "linear", onUpdate: (v) => { if (my === jrToken) this.progress = v; } });
        jrActive.push(bar);
        jrActive.forEach((a) => { a.speed = this.speed; });
        await Promise.all([this.animators[st.key].call(this, pane), bar]);
        return my === jrToken;
      })();
      this._stagePromise = p;
      const ok = await p;
      if (my === jrToken) this._stagePromise = null;
      return ok;
    },

    finalState(pane) {
      pane.querySelectorAll("[data-a], .wick, .body, .col, .sweep, .jr-chip, .jr-dot, .ret i").forEach((el) => { el.style.opacity = 1; el.style.transform = "none"; });
      const sweep = pane.querySelector(".sweep");
      if (sweep) sweep.style.width = "100%";
      const count = pane.querySelector(".count");
      if (count && this.j) count.textContent = VR.fmt.pct(this.j.sigma_target, 3);
    },

    animators: {
      async candle(pane) {
        const items = pane.querySelectorAll("[data-a]");
        items.forEach((el) => { el.style.opacity = 0; });
        const count = pane.querySelector(".count");
        count.textContent = VR.fmt.pct(0, 3);
        const wick = pane.querySelector(".wick"), body = pane.querySelector(".body");
        wick.style.transform = "scaleY(0)"; body.style.transform = "scaleY(0)";
        await animStyle(wick, (el, v) => { el.style.transform = `scaleY(${v})`; }, { duration: 0.6 });
        await animStyle(body, (el, v) => { el.style.transform = `scaleY(${v})`; }, { duration: 0.5 });
        await anim(items, { opacity: [0, 1], transform: ["translateX(-8px)", "translateX(0px)"] }, { duration: 0.4, delay: MOTION.stagger(0.35) });
        const target = this.j.sigma_target;
        await anim(0, target, { duration: 0.9, onUpdate: (v) => { count.textContent = VR.fmt.pct(v, 3); } });
      },
      async window(pane) {
        const cols = pane.querySelectorAll(".col");
        cols.forEach((c) => { c.style.opacity = 0; });
        const brace = pane.querySelector(".brace");
        brace.style.opacity = 0;
        await animStyle(cols, (el, v) => { el.style.opacity = v; }, { duration: 0.25, stagger: 0.045, ease: "linear" });
        await anim(brace, { opacity: [0, 1], transform: ["translateY(6px)", "translateY(0px)"] }, { duration: 0.4 });
      },
      async train(pane) {
        const boxes = pane.querySelectorAll("[data-a]");
        boxes.forEach((b) => { b.style.opacity = 0; });
        const sweep = pane.querySelector(".sweep");
        sweep.style.width = "0%";
        const lam = pane.querySelectorAll(".jr-lambda > div");
        lam.forEach((l) => { l.style.opacity = 0; });
        await anim(boxes, { opacity: [0, 1], transform: ["translateY(10px)", "translateY(0px)"] }, { duration: 0.45, delay: MOTION.stagger(0.5) });
        await anim(sweep, { width: ["0%", "100%"] }, { duration: 1.2, ease: "linear" });
        await anim(lam, { opacity: [0, 1] }, { duration: 0.3, delay: MOTION.stagger(0.15) });
      },
      async infer(pane) {
        const lanes = pane.querySelectorAll("[data-a]");
        const chips = pane.querySelectorAll(".jr-chip");
        lanes.forEach((l) => { l.style.opacity = 0; });
        chips.forEach((c) => { c.style.opacity = 0; });
        await anim(lanes, { opacity: [0, 1] }, { duration: 0.35, delay: MOTION.stagger(0.25) });
        await anim(chips, { opacity: [0, 1], transform: ["translateX(-10px)", "translateX(0px)"] }, { duration: 0.35, delay: MOTION.stagger(0.22) });
      },
      async compare(pane) {
        const dots = pane.querySelectorAll(".jr-dot");
        dots.forEach((d) => { d.style.opacity = 0; });
        await anim(dots, { opacity: [0, 1], transform: ["translate(-50%, -14px)", "translate(-50%, 0px)"] }, { duration: 0.45, delay: MOTION.stagger(0.2) });
      },
      async var(pane) {
        const dot = pane.querySelector(".ret i");
        const items = pane.querySelectorAll("[data-a]");
        items.forEach((el) => { el.style.opacity = 0; });
        await anim(pane.querySelector(".ret"), { opacity: [0, 1] }, { duration: 0.2 });
        await anim(dot, { transform: ["translateY(-70px)", "translateY(0px)"] }, { duration: 0.8, ease: [0.3, 1.4, 0.5, 1] });
        await anim(pane.querySelector(".jr-verdict"), { opacity: [0, 1], transform: ["translateY(6px)", "translateY(0px)"] }, { duration: 0.4 });
      },
    },

    replayVar() { if (this.idx === 5) this.runStage(5, false, false); },
  }));
});
