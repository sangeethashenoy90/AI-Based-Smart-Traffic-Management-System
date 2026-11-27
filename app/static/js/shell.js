(function () {
    const shell = document.getElementById("app-shell");
    const desktopToggle = document.getElementById("sidebar-toggle");
    const collapseButton = document.getElementById("sidebar-collapse");
    const mobileToggle = document.getElementById("mobile-menu-toggle");
    const scrim = document.getElementById("mobile-scrim");
    const sidebar = document.getElementById("app-sidebar");
    const clock = document.getElementById("topbar-clock");

    try {
        if (localStorage.getItem("trafficvision-sidebar") === "collapsed") shell.classList.add("sidebar-collapsed");
    } catch (error) {}

    function toggleCollapse() {
        const collapsed = shell.classList.toggle("sidebar-collapsed");
        try { localStorage.setItem("trafficvision-sidebar", collapsed ? "collapsed" : "expanded"); } catch (error) {}
        desktopToggle?.setAttribute("aria-label", collapsed ? "Expand sidebar" : "Collapse sidebar");
    }
    desktopToggle?.addEventListener("click", toggleCollapse);
    collapseButton?.addEventListener("click", toggleCollapse);

    function setMobileOpen(open) {
        shell.classList.toggle("mobile-nav-open", open);
        mobileToggle?.setAttribute("aria-expanded", String(open));
        mobileToggle?.setAttribute("aria-label", open ? "Close navigation" : "Open navigation");
    }
    mobileToggle?.addEventListener("click", () => setMobileOpen(!shell.classList.contains("mobile-nav-open")));
    scrim?.addEventListener("click", () => setMobileOpen(false));
    sidebar?.querySelectorAll("a").forEach(link => link.addEventListener("click", () => setMobileOpen(false)));
    document.addEventListener("keydown", event => { if (event.key === "Escape") setMobileOpen(false); });

    function updateClock() {
        if (clock) clock.textContent = new Intl.DateTimeFormat([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date());
    }
    updateClock();
    setInterval(updateClock, 1000);

    function highlightHash() {
        document.querySelectorAll(".nav-item[data-nav]").forEach(link => link.classList.remove("active"));
        const target = location.hash.slice(1);
        const mapping = {
            monitoring: "monitoring", "emergency-monitoring": "emergency",
            analytics: "analytics", "system-performance": "performance"
        };
        const key = mapping[target] || (location.pathname === "/" ? "dashboard" : null);
        if (key) document.querySelector(`.nav-item[data-nav="${key}"]`)?.classList.add("active");
    }
    highlightHash();
    window.addEventListener("hashchange", highlightHash);

    async function updateNetworkHealth() {
        const badge = document.getElementById("top-system-status");
        const note = document.getElementById("sidebar-network-state");
        if (!badge || document.body.dataset.route === "main.dashboard") return;
        try {
            const response = await fetch("/api/performance", { cache: "no-store" });
            if (!response.ok) throw new Error();
            const data = await response.json();
            const status = data.status || "unknown";
            badge.textContent = status === "online" ? "Network online" : `Network ${status}`;
            badge.dataset.state = status === "online" ? "online" : "degraded";
            if (note) note.textContent = status === "online" ? "Intersection feeds connected" : "Some feeds need attention";
        } catch (error) {
            badge.textContent = "Status unavailable";
            badge.dataset.state = "offline";
            if (note) note.textContent = "Health service unavailable";
        }
    }
    updateNetworkHealth();
    setInterval(updateNetworkHealth, 15000);
}());
