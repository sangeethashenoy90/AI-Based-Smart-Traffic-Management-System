// ============================================
// TRAFFICVISION AI - SIGNAL STATUS
// SMOOTH COUNTDOWN DISPLAY
// ============================================

let countdownStart = 0;
let countdownTime = 0;
let lastServerRemaining = null;
let lastSignalIdentity = "";
let countdownInitialized = false;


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

        syncCountdown(data.signal || {});

        updateSignalSummary(data);
        updateOverallSignal(data);
        updateApproachDensity(data);

    } catch (error) {

        console.error("Signal status update error:", error);

    }
}


// ============================================
// COUNTDOWN SYNCHRONIZATION
// ============================================

function syncCountdown(signal) {

    const serverRemaining = Number(signal.remaining);

    if (!Number.isFinite(serverRemaining)) {
        return;
    }

    const identity = [
        signal.approach,
        signal.mode,
        signal.duration
    ].join("-");

    const now = Date.now();

    // First load or a new signal phase
    if (
        !countdownInitialized ||
        identity !== lastSignalIdentity
    ) {

        countdownTime = serverRemaining;
        countdownStart = now;

        lastSignalIdentity = identity;
        lastServerRemaining = serverRemaining;

        countdownInitialized = true;

        return;
    }

    // Calculate locally displayed remaining time
    const elapsed = Math.floor(
        (now - countdownStart) / 1000
    );

    const displayedRemaining = Math.max(
        0,
        countdownTime - elapsed
    );

    // Synchronize when the server reports a lower value.
    // Do not reset upward just because an API response
    // repeats an older countdown value.

    if (serverRemaining < displayedRemaining) {

        countdownTime = serverRemaining;
        countdownStart = now;

    }

    lastServerRemaining = serverRemaining;
}


// ============================================
// GET SMOOTH COUNTDOWN VALUE
// ============================================

function getRemainingTime() {

    if (!countdownInitialized) {
        return "--";
    }

    const elapsed = Math.floor(
        (Date.now() - countdownStart) / 1000
    );

    return Math.max(0, countdownTime - elapsed);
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

    setText(
        "signal-road",
        signal.approach || "--"
    );

    setText(
        "signal-mode",
        String(signal.mode || "--").toUpperCase()
    );

    setText(
        "signal-duration",
        signal.duration ?? "--"
    );

    setText(
        "signal-remaining",
        getRemainingTime()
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

        let signalColor = "RED";

        if (signal.approach === road) {
            signalColor = "GREEN";
        }

        if (
            emergency.active &&
            emergency.approach === road
        ) {
            signalColor = "GREEN";
        }

        setText(
            `overall-${roadKey}-signal`,
            signalColor
        );

        setText(
            `overall-${roadKey}-remaining`,
            signal.approach === road
                ? getRemainingTime()
                : "--"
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

    }

}


// ============================================
// SMOOTH COUNTDOWN DISPLAY
// ============================================

function refreshCountdownDisplay() {

    if (!countdownInitialized) {
        return;
    }

    const remaining = getRemainingTime();

    setText("signal-remaining", remaining);

    const activeRoad = lastSignalIdentity.split("-")[0];

    ["North", "South", "East", "West"].forEach(road => {

        const roadKey = road.toLowerCase();

        if (activeRoad === road) {

            setText(
                `overall-${roadKey}-remaining`,
                remaining
            );

        }

    });

}


// ============================================
// START UPDATES
// ============================================

// Fetch actual signal state every second.
updateSignalStatus();

setInterval(updateSignalStatus, 1000);

// Update the displayed countdown smoothly.
setInterval(refreshCountdownDisplay, 100);