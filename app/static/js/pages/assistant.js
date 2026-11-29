document.addEventListener("alpine:init", () => {
  Alpine.data("assistantPage", () => ({
    mode: "offline",
    consent: false,
    llmAvailable: false,
    aiProvider: "OpenAI",
    llmModel: "",
    dataEnd: "",
    settings: { model: "ALL", confidence: 99, capital: 100000000, split: "Test", metric: "MSE", cutoff: "" },
    capitalText: VR.fmt.int(100000000),
    messages: [],
    draft: "",
    busy: false,
    _timer: null,
    examples: [
      "Mô hình nào có MSE tốt nhất trên Test?",
      "Volatility T+1 của GRU-FIAPARCH là bao nhiêu?",
      "VaR 99% của GRU-FIAPARCH với vốn 500 triệu là bao nhiêu?",
      "So sánh backtesting VaR 99% của FIAPARCH và GRU",
      "Residual và Lambda trong Hybrid có ý nghĩa gì?",
      "Kết quả kiểm định Diebold-Mariano và Holm?",
    ],

    async init() {
      const meta = await VR.api.get("/api/meta");
      const cfg = window.VNRISK || {};
      this.llmAvailable = cfg.static ? Boolean(cfg.workerUrl) : meta.llm_available;
      this.aiProvider = cfg.static ? "Cloudflare Workers AI" : "OpenAI";
      this.llmModel = meta.llm_model;
      this.dataEnd = meta.history_end || meta.data_end;   // latest session, incl. appended updates
      this.settings.cutoff = this.dataEnd;
    },

    setMode(m) {
      if (m === "llm" && !this.llmAvailable) return;
      if (m !== this.mode) { this.mode = m; this.settingsChanged(); }
    },

    onCapital(e) {
      this.settings.capital = VR.parseVnd(e.target.value);
      this.capitalText = VR.fmt.int(this.settings.capital);
      e.target.value = this.capitalText;
      clearTimeout(this._timer);
      this._timer = setTimeout(() => this.settingsChanged(), 400);
    },

    settingsChanged() {
      if (this.messages.length) {
        this.messages = [];
        VR.toast("Đã làm mới cuộc trò chuyện theo thiết lập mới.", "ok");
      }
    },

    clear() { this.messages = []; },

    scroll() {
      this.$nextTick(() => {
        const el = document.querySelector(".chat-log");
        if (el) el.scrollTop = el.scrollHeight;
      });
    },

    async ask(question) {
      const q = (question || "").trim();
      if (!q || this.busy) return;
      if (this.mode === "llm" && !this.consent) { VR.toast("Cần đồng ý gửi câu hỏi tới " + this.aiProvider + " trước khi dùng chế độ AI."); return; }
      const history = this.messages.filter((m) => !m.error).slice(-6).map((m) => ({ role: m.role, content: m.content.slice(0, 5000) }));
      this.messages.push({ role: "user", content: q });
      this.draft = "";
      this.busy = true;
      this.scroll();
      try {
        const res = await VR.api.post("/api/assistant", Object.assign({}, this.settings, {
          question: q, mode: this.mode, consent: this.consent, chat_history: history, cutoff: this.settings.cutoff || null,
        }), { silent: true });
        this.messages.push({ role: "assistant", content: res.answer, sources: res.sources, evidence: res.evidence });
      } catch (e) {
        this.messages.push({ role: "assistant", content: e.message, error: true });
      } finally {
        this.busy = false;
        this.scroll();
      }
    },
  }));
});
