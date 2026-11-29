/* Global shell: presentation mode, keyboard shortcuts, model readiness. */
document.addEventListener("alpine:init", () => {
  Alpine.data("shell", () => ({
    present: document.documentElement.classList.contains("present"),
    navCollapsed: document.documentElement.classList.contains("nav-collapsed"),
    showNotice: window.innerWidth < 900 && VR.storageGet("vnrisk.notice", "") !== "dismissed",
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

    toggleMenu() { document.documentElement.classList.toggle("nav-open"); },
    closeMenu() { document.documentElement.classList.remove("nav-open"); },
    dismissNotice() { this.showNotice = false; VR.storageSet("vnrisk.notice", "dismissed"); },

    toggleNav() {
      this.navCollapsed = !this.navCollapsed;
      document.documentElement.classList.toggle("nav-collapsed", this.navCollapsed);
      VR.storageSet("vnrisk.nav", this.navCollapsed ? "collapsed" : "expanded");
      // Charts re-measure after the sidebar transition.
      setTimeout(() => window.dispatchEvent(new Event("resize")), 200);
    },

    onKey(e) {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const t = e.target;
      if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
      if (e.key === "p" || e.key === "P") { e.preventDefault(); this.togglePresent(); return; }
      if (e.key === "[") { e.preventDefault(); this.toggleNav(); return; }
      const n = parseInt(e.key, 10);
      const pages = window.VNRISK_PAGES || [];
      const clean = (u) => u.replace(/\/+$/, "") || "/";
      if (n >= 1 && n <= pages.length && clean(location.pathname) !== clean(pages[n - 1])) window.location.href = pages[n - 1];
    },
  }));
});
