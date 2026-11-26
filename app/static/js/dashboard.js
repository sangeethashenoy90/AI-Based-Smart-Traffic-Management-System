/* =========================================================
   TRAFFICVISION AI - DASHBOARD
   ========================================================= */

let previousEmergencyActive = false;

let previousEmergencyEventId = null;

let emergencyAudioContext = null;

// Live signal countdown
let liveCountdownApproach = null;
let liveCountdownValue = null;
let liveEmergencyHold = false;


/* =========================================================
   EMERGENCY SIREN
   ========================================================= */
function playEmergencyNotification() {

    try {

        if (!emergencyAudioContext) {

            emergencyAudioContext = new (
                window.AudioContext ||
                window.webkitAudioContext
            )();
        }

        const ctx = emergencyAudioContext;

        if (ctx.state === "suspended") {
            ctx.resume();
        }

        const oscillator =
            ctx.createOscillator();

        const gain =
            ctx.createGain();

        oscillator.type = "sine";

        const now =
            ctx.currentTime;

        // Short notification tone
        oscillator.frequency.setValueAtTime(
            880,
            now
        );

        oscillator.frequency.setValueAtTime(
            660,
            now + 0.12
        );

        gain.gain.setValueAtTime(
            0,
            now
        );

        gain.gain.linearRampToValueAtTime(
            1.0,
            now + 0.02
        );

        gain.gain.linearRampToValueAtTime(
            0,
            now + 0.25
        );

        oscillator.connect(gain);
        gain.connect(ctx.destination);

        oscillator.start(now);

        oscillator.stop(
            now + 0.25
        );

    } catch (error) {

        console.error(
            "Unable to play notification sound:",
            error
        );
    }
}

/* =========================================================
   SHOW EMERGENCY POPUP
   ========================================================= */

function showEmergencyPopup(emergency) {

    const popup = document.getElementById(
        "emergency-popup"
    );

    const text = document.getElementById(
        "emergency-popup-text"
    );

    if (!popup || !text) {
        return;
    }

    const vehicleType =
        emergency.vehicle_type || "Emergency vehicle";

    const approach =
        emergency.approach || "Unknown";

    text.innerText =
        `${vehicleType.toUpperCase()} detected on ${approach}. Emergency priority activated.`;

    popup.classList.remove("hidden");

    console.log("EMERGENCY POPUP DISPLAYED");
}


/* =========================================================
   DISMISS EMERGENCY
   ========================================================= */

function dismissEmergencyPopup() {

    const popup = document.getElementById(
        "emergency-popup"
    );

    if (popup) {
        popup.classList.add("hidden");
    }


    if (emergencyAudioContext) {

        try {
            emergencyAudioContext.close();
        } catch (error) {
            // Audio context may already be closed.
        }

        emergencyAudioContext = null;
    }
}


/* =========================================================
   EMERGENCY TRANSITION
   ========================================================= */
function checkEmergencyTransition(data) {
    const emergency = data.emergency || {};
    const isActive = Boolean(emergency.active);
    console.log("[POPUP DEBUG]", emergency);


    if (!isActive) {
        if (previousEmergencyActive) {
            dismissEmergencyPopup();
        }

        previousEmergencyActive = false;
        previousEmergencyEventId = null;
        return;
    }

    const eventKey = emergency.event_id
        ? String(emergency.event_id)
        : `${emergency.vehicle_type}-${emergency.approach}`;

    if (eventKey !== previousEmergencyEventId) {
        showEmergencyPopup(emergency);
        playEmergencyNotification();
        previousEmergencyEventId = eventKey;
    }

    previousEmergencyActive = true;
}
/* =========================================================
   TOP STATISTICS
   ========================================================= */

function updateTopStats(data) {

    const approaches =
        data.approaches || {};

    const signal =
        data.signal || {};

    const emergency =
        data.emergency || {};

    let totalVehicles = 0;
    let highDensityCount = 0;

    for (
        const info of Object.values(approaches)
    ) {

        const vehicleTotal =
            Number(info.total) || 0;

        totalVehicles += vehicleTotal;

        if (
            String(info.density || "").toLowerCase()
            === "high"
        ) {
            highDensityCount++;
        }
    }


    const totalElement =
        document.getElementById(
            "total-vehicles"
        );

    if (totalElement) {
        totalElement.innerText =
            totalVehicles;
    }


    const highDensityElement =
        document.getElementById(
            "high-density-roads"
        );

    if (highDensityElement) {
        highDensityElement.innerText =
            highDensityCount;
    }


    const signalElement =
        document.getElementById(
            "active-signal"
        );

    if (signalElement) {

        signalElement.innerText =
            signal.approach || "--";
    }


    const emergencyElement =
        document.getElementById(
            "emergency-status"
        );

    if (emergencyElement) {

        emergencyElement.innerText =
            emergency.active
                ? `ACTIVE (${emergency.vehicle_type || "Emergency"})`
                : "None";
    }
}


/* =========================================================
   ROAD CARD UPDATE
   ========================================================= */

function getGreenDuration(density) {
    const durations = {
        "Low": 15,
        "Medium": 25,
        "High": 40
    };

    return durations[density] || 15;
}

function updateRoadCards(data) {

    const approaches =
        data.approaches || {};

    const signal =
        data.signal || {};

    const emergency =
        data.emergency || {};


    const roads = [
        "North",
        "South",
        "East",
        "West"
    ];


    roads.forEach(road => {

        const info =
            approaches[road];

        if (!info) {
            return;
        }


        const roadKey =
            road.toLowerCase();


        /* -----------------------------------------
           VEHICLE COUNT
           ----------------------------------------- */

        const countElement =
            document.getElementById(
                `${roadKey}-count`
            );

        if (countElement) {

            countElement.innerText =
                Number(info.total) || 0;
        }


        /* -----------------------------------------
           DENSITY
           ----------------------------------------- */

        const densityElement =
            document.getElementById(
                `${roadKey}-density`
            );

        if (densityElement) {

            densityElement.innerText =
                info.density || "Low";
        }


        /* -----------------------------------------
           TRAFFIC STATUS
           ----------------------------------------- */

        updateTrafficStatus(
            roadKey,
            info.density
        );


        /* -----------------------------------------
           INDIVIDUAL ROAD SIGNAL
           ----------------------------------------- */

        updateRoadSignal(
            road,
            signal,
            emergency,
            info.density
        );


        /* -----------------------------------------
           OVERALL SIGNAL SUMMARY
           ----------------------------------------- */

        updateOverallSignal(
            road,
            signal,
            emergency,
            info.density
        );

    });
}

function updateOverallSignal(
    road,
    signal,
    emergency,
    density
) {

    const roadKey =
        road.toLowerCase();


    const card =
        document.getElementById(
            `overall-${roadKey}`
        );

    if (!card) {
        return;
    }


    /*
     * Default signal mode.
     */
    let signalMode =
        "RED";


    /*
     * Default remaining time.
     */
    let remaining = "--";

    if (emergency.active && emergency.approach === road) {
        remaining = "HOLD";
    }
    else if (signal.approach === road) {
        remaining = (Number(signal.remaining) || 0) + "s";
    }
    else {
        remaining = getGreenDuration(density) + "s";
    }


    /*
     * If this is the active approach,
     * use the current API signal mode
     * and countdown.
     */
        if (
        signal.approach === road
    ) {

        signalMode =
            "GREEN";

        remaining =
        emergency.active && emergency.approach === road
            ? "HOLD"
            : (Number(signal.remaining) || 0);
    }


    /*
     * Emergency priority.
     */
    if (
        emergency.active &&
        emergency.approach === road
    ) {

        signalMode =
            "GREEN";
    }


    /*
     * Update signal text.
     */
    const signalElement =
        document.getElementById(
            `overall-${roadKey}-signal`
        );

    if (signalElement) {

        signalElement.innerText =
            signalMode;
    }


    /*
     * Update remaining time.
     */
    const remainingElement =
        document.getElementById(
            `overall-${roadKey}-remaining`
        );

    if (remainingElement) {

        remainingElement.innerText =
            remaining;
    }


    /*
     * Update overall traffic lights.
     */
    const lights =
        card.querySelectorAll(
            ".overall-light"
        );


    lights.forEach(light => {

        light.classList.remove(
            "active"
        );

    });


    const activeLight =
        card.querySelector(
            `.overall-light.${signalMode.toLowerCase()}`
        );


    if (activeLight) {

        activeLight.classList.add(
            "active"
        );
    }


    /*
     * Emergency visual state.
     */
    card.classList.toggle(
        "emergency-active",
        emergency.active &&
        emergency.approach === road
    );


    /*
     * Active signal visual state.
     */
    card.classList.toggle(
        "signal-active",
        signal.approach === road
    );
}



/* =========================================================
   TRAFFIC STATUS / COLOR
   ========================================================= */

function updateTrafficStatus(
    roadKey,
    density
) {

    const status =
        document.getElementById(
            `${roadKey}-traffic-status`
        );

    const panel =
        document.getElementById(
            `${roadKey}-camera-panel`
        );

    if (!status) {
        return;
    }


    const normalized =
        String(density || "Low")
            .toLowerCase();


    let label = "LOW TRAFFIC";
    let trafficClass = "traffic-low";


    if (normalized === "high") {

        label = "HIGH TRAFFIC";
        trafficClass = "traffic-high";

    } else if (
        normalized === "medium"
    ) {

        label = "MEDIUM TRAFFIC";
        trafficClass = "traffic-medium";
    }


    /* -----------------------------------------
       Update text
       ----------------------------------------- */

    const textElement =
        status.querySelector("span:last-child");

    if (textElement) {

        textElement.innerText =
            label;
    }


    /* -----------------------------------------
       Remove previous status classes
       ----------------------------------------- */

    status.classList.remove(
        "traffic-low",
        "traffic-medium",
        "traffic-high"
    );


    if (panel) {

        panel.classList.remove(
            "traffic-low",
            "traffic-medium",
            "traffic-high"
        );
    }


    /* -----------------------------------------
       Add current status
       ----------------------------------------- */

    status.classList.add(
        trafficClass
    );


    if (panel) {

        panel.classList.add(
            trafficClass
        );
    }
}


/* =========================================================
   ROAD SIGNAL
   ========================================================= */

function updateRoadSignal(
    road,
    signal,
    emergency,
    density
) {

    const roadKey =
        road.toLowerCase();


    const signalElement =
        document.getElementById(
            `${roadKey}-signal`
        );

    const remainingElement =
        document.getElementById(
            `${roadKey}-remaining`
        );


    /*
     * Default signal information.
     */
        let signalMode =
        "RED";


    /*
     * The active approach always shows GREEN.
     * signal.mode ("auto"/"manual") describes HOW
     * the decision was made, not the light color,
     * so it must not be used here.
     */
    if (
        signal.approach === road
    ) {

        signalMode =
            "GREEN";
    }


    /*
     * Emergency priority.
     */
    if (
        emergency.active &&
        emergency.approach === road
    ) {

        signalMode = "GREEN";
    }


    /*
     * Update text.
     */
    if (signalElement) {

        signalElement.innerText =
            signalMode;
    }


    /*
     * Remaining time.
     *
     * Only the active approach normally
     * has a meaningful countdown.
     */
    if (remainingElement) {
        if (emergency.active && emergency.approach === road) {
            remainingElement.innerText = "HOLD";
        }
        else if (signal.approach === road) {
            remainingElement.innerText =
                Math.max(0, Math.ceil(Number(signal.remaining) || 0)) + "s";
        }
        else {
            remainingElement.innerText =
                getGreenDuration(density) + "s";
        }
    }


    /*
     * Update mini traffic lights.
     */
    const panel =
        document.getElementById(
            `${roadKey}-camera-panel`
        );

    if (!panel) {
        return;
    }


    const lights =
        panel.querySelectorAll(
            ".mini-light"
        );


    lights.forEach(light => {

        light.classList.remove(
            "active"
        );

    });


    const activeLight =
        panel.querySelector(
            `.mini-light.${signalMode.toLowerCase()}`
        );


    if (activeLight) {

        activeLight.classList.add(
            "active"
        );
    }


    /*
     * Emergency visual state.
     */
    panel.classList.toggle(
        "emergency-active",
        emergency.active &&
        emergency.approach === road
    );


    /*
     * Active signal visual state.
     */
    panel.classList.toggle(
        "signal-active",
        signal.approach === road
    );
}


/* =========================================================
   TRAFFIC OVERVIEW
   ========================================================= */

function updateTrafficOverview(data) {

    const approaches =
        data.approaches || {};

    let high = [];
    let medium = [];
    let low = [];


    for (
        const [road, info]
        of Object.entries(approaches)
    ) {

        const density =
            String(info.density || "Low")
                .toLowerCase();


        if (density === "high") {

            high.push(road);

        } else if (
            density === "medium"
        ) {

            medium.push(road);

        } else {

            low.push(road);
        }
    }


    /* -----------------------------------------
       Counts
       ----------------------------------------- */

    setText(
        "high-traffic-roads",
        high.length
    );

    setText(
        "medium-traffic-roads",
        medium.length
    );

    setText(
        "low-traffic-roads",
        low.length
    );


    /* -----------------------------------------
       Road names
       ----------------------------------------- */

    setText(
        "high-traffic-names",
        high.length
            ? high.join(" • ")
            : "No congested roads"
    );

    setText(
        "medium-traffic-names",
        medium.length
            ? medium.join(" • ")
            : "No medium traffic"
    );

    setText(
        "low-traffic-names",
        low.length
            ? low.join(" • ")
            : "No low traffic roads"
    );


    /* -----------------------------------------
       Active signal
       ----------------------------------------- */

    const signal =
        data.signal || {};

    setText(
        "overview-active-signal",
        signal.approach || "--"
    );

    // Emergency Status
    const emergency = data.emergency || {};

    const emergencyStatus = emergency.active
        ? `ACTIVE (${(emergency.vehicle_type || "Emergency Vehicle").toUpperCase()}) - ${(emergency.approach || "UNKNOWN").toUpperCase()} LANE`
        : "NO EMERGENCY";

    setText("emergency-status", emergencyStatus);
}


/* =========================================================
   EMERGENCY PANEL
   ========================================================= */

function updateEmergencyPanel(data) {

    const panel =
        document.getElementById(
            "emergency-priority-panel"
        );

    if (!panel) {
        return;
    }


    const emergency =
        data.emergency || {};


    if (emergency.active) {

        const vehicle =
            emergency.vehicle_type ||
            "Emergency Vehicle";

        const approach =
            emergency.approach ||
            "Unknown";


        panel.classList.add(
            "active"
        );


        panel.innerHTML = `
            <div class="emergency-active-icon">
                🚨
            </div>

            <div>
                <strong>
                    EMERGENCY VEHICLE DETECTED
                </strong>

                <p>
                    ${vehicle.toUpperCase()}
                    detected on
                    ${approach.toUpperCase()} approach.
                    Emergency signal priority is active.
                </p>
            </div>
        `;

    } else {

        panel.classList.remove(
            "active"
        );


        panel.innerHTML = `
            <div class="emergency-idle-icon">
                🛡️
            </div>

            <div>
                <strong>
                    NO ACTIVE EMERGENCY
                </strong>

                <p>
                    Ambulances, fire trucks and police
                    vehicles are continuously monitored
                    by the AI detection system.
                </p>
            </div>
        `;
    }
}


/* =========================================================
   SIGNAL CONTROL SUMMARY
   ========================================================= */

function updateSignalSummary(data) {

    const signal =
        data.signal || {};


    setText(
        "signal-road",
        signal.approach || "--"
    );


    setText(
        "signal-mode",
        String(
            signal.mode || "--"
        ).toUpperCase()
    );


    setText(
        "signal-duration",
        signal.duration ?? "--"
    );


    setText(
        "signal-remaining",
        signal.remaining ?? "--"
    );
}


/* =========================================================
   DEMO CAMERA BADGES
   ========================================================= */
function updateCameraBadges(data) {

    const badgeIds = {

        North: "north-feed-status",
        South: "south-feed-status",
        East: "east-feed-status",
        West: "west-feed-status"

    };


    for (
        const [approach, elementId]
        of Object.entries(badgeIds)
    ) {

        const badge =
            document.getElementById(
                elementId
            );

        if (!badge) {
            continue;
        }


        const info =
            data.approaches?.[approach];

        const isDemo =
            Boolean(info && info.is_demo_feed);


        badge.style.display =
            "inline-flex";

        badge.classList.toggle(
            "is-demo",
            isDemo
        );

        badge.innerText =
            isDemo
                ? "● DEMO"
                : "● LIVE";
    }
}


/* =========================================================
   OLD DATA CONTAINER
   ========================================================= */

function updateTrafficContainer(data) {

    const container =
        document.getElementById(
            "traffic-container"
        );

    if (!container) {
        return;
    }


    const approaches =
        data.approaches || {};

    const signal =
        data.signal || {};


    let html = "";


    for (
        const [approach, details]
        of Object.entries(approaches)
    ) {

        html += `
            <div class="card">
                <h3>${approach}</h3>

                <p>
                    <strong>Total Vehicles:</strong>
                    ${details.total ?? 0}
                </p>

                <p>
                    <strong>Density:</strong>
                    ${details.density ?? "Low"}
                </p>

                <p>
                    <strong>Vehicle Types:</strong>
                    ${formatVehicleCounts(details.counts)}
                </p>
            </div>
        `;
    }


    html += `
        <div class="card">
            <h3>Current Signal</h3>

            <p>
                <strong>Approach:</strong>
                ${signal.approach ?? "--"}
            </p>

            <p>
                <strong>Green Duration:</strong>
                ${signal.duration ?? "--"} seconds
            </p>

            <p>
                <strong>Remaining:</strong>
                ${signal.remaining ?? "--"} seconds
            </p>

            <p>
                <strong>Mode:</strong>
                ${signal.mode ?? "--"}
            </p>
        </div>
    `;


    container.innerHTML =
        html;
}


/* =========================================================
   VEHICLE COUNT FORMATTER
   ========================================================= */

function formatVehicleCounts(counts) {

    if (
        !counts ||
        Object.keys(counts).length === 0
    ) {

        return "No vehicles detected";
    }


    return Object.entries(counts)
        .map(
            ([type, count]) =>
                `${type}: ${count}`
        )
        .join(", ");
}


/* =========================================================
   EMERGENCY DATA CONTAINER
   ========================================================= */

function updateEmergencyContainer(data) {

    const container =
        document.getElementById(
            "emergency-container"
        );

    if (!container) {
        return;
    }


    const emergency =
        data.emergency || {};


    if (emergency.active) {

        container.innerHTML = `
            <div class="card">
                <h3>
                    Emergency Vehicle Detected
                </h3>

                <p>
                    <strong>Vehicle:</strong>
                    ${emergency.vehicle_type || "--"}
                </p>

                <p>
                    <strong>Approach:</strong>
                    ${emergency.approach || "--"}
                </p>

                <p>
                    Signal priority is active.
                </p>
            </div>
        `;

    } else {

        container.innerHTML = `
            <div class="card">
                <h3>
                    No Emergency Vehicle
                </h3>

                <p>
                    No emergency vehicle is currently detected.
                </p>
            </div>
        `;
    }
}


/* =========================================================
   HELPER
   ========================================================= */

function setText(
    elementId,
    value
) {

    const element =
        document.getElementById(
            elementId
        );

    if (element) {

        element.innerText =
            value;
    }
}

function syncLiveSignalCountdown(data) {
    const signal = data.signal || {};
    const emergency = data.emergency || {};

    liveCountdownApproach = signal.approach || null;

    liveEmergencyHold =
        Boolean(
            emergency.active &&
            emergency.approach === liveCountdownApproach
        );

    const remaining = Number(signal.remaining);

    liveCountdownValue = Number.isFinite(remaining)
        ? Math.max(0, Math.ceil(remaining))
        : null;
}


// Decrease the active signal timer every second
function tickLiveSignalCountdown() {

    if (liveEmergencyHold) {
        if (liveCountdownApproach) {
            const key = liveCountdownApproach.toLowerCase();

            setText(`${key}-remaining`, "HOLD");
            setText(`overall-${key}-remaining`, "HOLD");
        }

        setText("signal-remaining", "HOLD");
        return;
    }

    if (!liveCountdownApproach || liveCountdownValue === null) {
        return;
    }

    if (liveCountdownValue > 0) {
        liveCountdownValue--;
    }

    const key = liveCountdownApproach.toLowerCase();

    setText(`${key}-remaining`, liveCountdownValue + "s");
    setText(`overall-${key}-remaining`, liveCountdownValue + "s");
    setText("signal-remaining", liveCountdownValue);
}

/* =========================================================
   MAIN DASHBOARD UPDATE
   ========================================================= */

async function updateDashboard() {

    try {

        const response =
            await fetch(
                "/api/state",
                {
                    cache: "no-store"
                }
            );


        if (!response.ok) {

            throw new Error(
                "Failed to fetch traffic data"
            );
        }


        const data =
            await response.json();


        /*
         * Update every dashboard component.
         */

        updateRoadCards(data);

        updateTopStats(data);

        updateTrafficOverview(data);

        updateEmergencyPanel(data);

        updateSignalSummary(data);

        updateCameraBadges(data);

        updateTrafficContainer(data);

        updateEmergencyContainer(data);

        checkEmergencyTransition(data);

        syncLiveSignalCountdown(data);


    } catch (error) {

        console.error(
            "Dashboard update error:",
            error
        );
    }
}


/* =========================================================
   START DASHBOARD
   ========================================================= */

updateDashboard();


setInterval(
    updateDashboard,
    2000
);

setInterval(
    tickLiveSignalCountdown,
    1000
);