(function () {
    const root = document.documentElement;
    const button = document.getElementById("theme-toggle");
    const label = button?.querySelector(".theme-toggle-label");

    function apply(theme, persist = false) {
        const selected = theme === "light" ? "light" : "dark";
        root.dataset.theme = selected;
        if (persist) {
            try { localStorage.setItem("trafficvision-theme", selected); } catch (error) {}
        }
        if (label) label.textContent = selected === "dark" ? "Light appearance" : "Dark appearance";
        if (button) button.setAttribute("aria-label", `Switch to ${selected === "dark" ? "light" : "dark"} appearance`);
        const meta = document.querySelector('meta[name="theme-color"]');
        if (meta) meta.content = selected === "dark" ? "#0a1220" : "#f1f4f8";
        document.dispatchEvent(new CustomEvent("trafficvision:themechange", { detail: { theme: selected } }));
    }

    try { apply(localStorage.getItem("trafficvision-theme") || root.dataset.theme || "dark"); }
    catch (error) { apply(root.dataset.theme || "dark"); }
    button?.addEventListener("click", () => apply(root.dataset.theme === "dark" ? "light" : "dark", true));
}());
