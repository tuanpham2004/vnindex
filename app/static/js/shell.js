/* Global shell: presentation mode, keyboard shortcuts, model readiness. */
document.addEventListener("alpine:init", () => {
  Alpine.data("shell", () => ({
    present: document.documentElement.classList.contains("present"),
    health: { ready: false, loading: true, error: null },

    init() {
      this.poll();
    },

    async poll() {
      try {
        const h = await VR.api.get("/api/health", { silent: true });
        this.health = h;
        window.VNRISK_READY = h.ready;
        if (h.ready) window.dispatchEvent(new CustomEvent("vnrisk:ready"));
        if (h.loading) setTimeout(() => this.poll(), 1200);
      } catch (e) {
        setTimeout(() => this.poll(), 2500);
      }
    },

    togglePresent() {
      this.present = !this.present;
      document.documentElement.classList.toggle("present", this.present);
      VR.storageSet("vnrisk.present", this.present ? "1" : "0");
      window.dispatchEvent(new CustomEvent("vnrisk:present", { detail: this.present }));
    },

    onKey(e) {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const t = e.target;
      if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
      if (e.key === "p" || e.key === "P") { e.preventDefault(); this.togglePresent(); return; }
      const n = parseInt(e.key, 10);
      const pages = window.VNRISK_PAGES || [];
      const clean = (u) => u.replace(/\/+$/, "") || "/";
      if (n >= 1 && n <= pages.length && clean(location.pathname) !== clean(pages[n - 1])) window.location.href = pages[n - 1];
    },
  }));
});
