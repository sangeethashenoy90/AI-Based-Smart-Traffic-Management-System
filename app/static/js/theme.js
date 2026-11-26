// TrafficVision AI - Light/Dark Theme Toggle

document.addEventListener("DOMContentLoaded", function () {
    const savedTheme = localStorage.getItem("trafficvision-theme") || "dark";

    document.body.setAttribute("data-theme", savedTheme);

    const themeButton = document.getElementById("theme-toggle");

    if (themeButton) {
        updateButton();

        themeButton.addEventListener("click", function () {
            const currentTheme = document.body.getAttribute("data-theme");
            const newTheme = currentTheme === "dark" ? "light" : "dark";

            document.body.setAttribute("data-theme", newTheme);
            localStorage.setItem("trafficvision-theme", newTheme);

            updateButton();
        });
    }

    function updateButton() {
        const currentTheme = document.body.getAttribute("data-theme");

        themeButton.textContent =
            currentTheme === "dark" ? "☀️ Light Mode" : "🌙 Dark Mode";
    }
});