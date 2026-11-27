// ============================================
// TRAFFICVISION AI - SIGNAL STATUS
// SMOOTH COUNTDOWN DISPLAY
// ============================================



// ============================================
// FETCH SIGNAL DATA
// ============================================

async function updateSignalStatus() {

    try {

        const response = await fetch("/api/state", {
            cache: "no-store"
        });

        if (!response.ok) {
            throw new Error("Failed to fetch signal data");
        }

        const data = await response.json();

        window.TrafficSignalClock?.sync(data.signal || {}, data.emergency || {});

        updateSignalSummary(data);
        updateOverallSignal(data);
        updateApproachDensity(data);

    } catch (error) {

        console.error("Signal status update error:", error);

    }
}


// ============================================
// UPDATE TEXT
// ============================================

function setText(id, value) {

    const el = document.getElementById(id);

    if (el) {
        el.innerText = value;
    }

}


// ============================================
// CURRENT SIGNAL INFORMATION
// ============================================

function updateSignalSummary(data) {

    const signal = data.signal || {};

    const activeApproach = signal.phase === "all_red"
        ? "ALL RED"
        : signal.approach || signal.transition_target || "--";
    setText("signal-road", activeApproach);
    setText("signal-map-road", activeApproach);

    setText(
        "signal-mode",
        `${String(signal.mode || "--").toUpperCase()}${signal.phase && signal.phase !== "green" ? ` / ${signal.phase.toUpperCase()}` : ""}`
    );

}


// ============================================
// ALL APPROACHES SIGNAL STATUS
// ============================================

function updateOverallSignal(data) {

    const signal = data.signal || {};
    const emergency = data.emergency || {};

    const roads = ["North", "South", "East", "West"];

    roads.forEach(road => {

        const roadKey = road.toLowerCase();

        const card = document.getElementById(
            `overall-${roadKey}`
        );

        if (!card) {
            return;
        }

        const phase = signal.phase || "green";
        const signalColor = signal.approach === road && phase === "green"
            ? "GREEN"
            : signal.approach === road && phase === "yellow" ? "YELLOW" : "RED";

        setText(
            `overall-${roadKey}-signal`,
            signalColor
        );

        const remainingLabel = window.TrafficSignalClock?.waitLabel(road) || "--";

        setText(
            `overall-${roadKey}-remaining`,
            remainingLabel
        );

        const lights = card.querySelectorAll(
            ".overall-light"
        );

        lights.forEach(light => {
            light.classList.remove("active");
        });

        const activeLight = card.querySelector(
            `.overall-light.${signalColor.toLowerCase()}`
        );

        if (activeLight) {
            activeLight.classList.add("active");
        }

        card.classList.toggle(
            "emergency-active",
            emergency.active &&
            emergency.approach === road
        );

        card.classList.toggle(
            "signal-active",
            signal.approach === road
        );

    });

}


// ============================================
// APPROACH TRAFFIC DENSITY
// ============================================

function updateApproachDensity(data) {

    const approaches = data.approaches || {};

    for (const [road, info] of Object.entries(approaches)) {

        const roadKey = road.toLowerCase();

        setText(
            `ss-${roadKey}-count`,
            Number(info.total) || 0
        );

        setText(
            `ss-${roadKey}-density`,
            (info.density || "Low").toUpperCase() + " DENSITY"
        );

        const densityDot = document.getElementById(`ss-${roadKey}-dot`);
        if (densityDot) {
            densityDot.classList.remove("dot-low", "dot-medium", "dot-high");
            densityDot.classList.add(`dot-${String(info.density || "low").toLowerCase()}`);
        }

        setText(`ss-${roadKey}-wait`, window.TrafficSignalClock?.waitLabel(road) || "Pending");

    }

}


// ============================================
// START UPDATES
// ============================================

// Fetch actual signal state every second.
updateSignalStatus();

setInterval(updateSignalStatus, 1000);
