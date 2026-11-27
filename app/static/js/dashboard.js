let previousEmergencyEventId = null;
let emergencyAudioContext = null;

function setText(id, value) {
    const element = document.getElementById(id);
    if (element) element.textContent = value;
}

function playEmergencyNotification() {
    try {
        emergencyAudioContext ||= new (window.AudioContext || window.webkitAudioContext)();
        const context = emergencyAudioContext;
        if (context.state === "suspended") context.resume();
        const oscillator = context.createOscillator();
        const gain = context.createGain();
        const now = context.currentTime;
        oscillator.frequency.setValueAtTime(880, now);
        oscillator.frequency.setValueAtTime(660, now + 0.12);
        gain.gain.setValueAtTime(0, now);
        gain.gain.linearRampToValueAtTime(0.7, now + 0.02);
        gain.gain.linearRampToValueAtTime(0, now + 0.25);
        oscillator.connect(gain);
        gain.connect(context.destination);
        oscillator.start(now);
        oscillator.stop(now + 0.25);
    } catch (error) {
        console.error("Unable to play emergency notification:", error);
    }
}

function dismissEmergencyPopup() {
    document.getElementById("emergency-popup")?.classList.add("hidden");
}

function checkEmergencyTransition(data) {
    const emergency = data.emergency || {};
    const popup = document.getElementById("emergency-popup");
    if (!emergency.active) {
        previousEmergencyEventId = null;
        popup?.classList.add("hidden");
        return;
    }
    const key = emergency.event_id ? String(emergency.event_id) : `${emergency.vehicle_type}-${emergency.approach}`;
    if (key !== previousEmergencyEventId) {
        setText("emergency-popup-text", `${String(emergency.vehicle_type || "Emergency vehicle").toUpperCase()} detected on ${emergency.approach || "an unknown"} approach. Signal priority is active.`);
        popup?.classList.remove("hidden");
        playEmergencyNotification();
        previousEmergencyEventId = key;
    }
}

function updateTopStats(data) {
    const approaches = data.approaches || {};
    const signal = data.signal || {};
    const emergency = data.emergency || {};
    const values = Object.values(approaches);
    const total = values.reduce((sum, info) => sum + (Number(info.total) || 0), 0);
    const high = values.filter(info => String(info.density).toLowerCase() === "high").length;
    setText("total-vehicles", total);
    setText("high-density-roads", high);
    setText("high-traffic-summary", high);
    setText("active-signal", signal.phase === "green"
        ? signal.approach || "--"
        : signal.transition_target ? `Transition to ${signal.transition_target}` : "All red");
    setText("emergency-status", emergency.active ? `${String(emergency.vehicle_type || "Emergency").toUpperCase()} / ${emergency.approach || "--"}` : "Clear");
    setText("signal-decision", signal.decision_reason || "Live adaptive decision");
}

function updateVehicleClasses(approaches) {
    const root = document.getElementById("vehicle-type-summary");
    if (!root) return;
    const counts = {};
    Object.values(approaches || {}).forEach(info => {
        Object.entries(info.counts || {}).forEach(([kind, count]) => {
            counts[kind] = (counts[kind] || 0) + (Number(count) || 0);
        });
    });
    root.replaceChildren();
    const entries = Object.entries(counts).sort((a, b) => b[1] - a[1]);
    if (!entries.length) {
        const empty = document.createElement("span");
        empty.className = "empty-inline";
        empty.textContent = "No vehicles currently detected";
        root.appendChild(empty);
        return;
    }
    entries.forEach(([type, total]) => {
        const item = document.createElement("span");
        item.className = "classification-value";
        const label = document.createElement("span");
        label.textContent = type.replaceAll("_", " ");
        const value = document.createElement("strong");
        value.textContent = total;
        item.append(label, value);
        root.appendChild(item);
    });
}

function updateSignalCard(road, signal, emergency) {
    const key = road.toLowerCase();
    const card = document.getElementById(`overall-${key}`);
    const phase = signal.phase || "green";
    const active = signal.approach === road && phase === "green";
    const yellow = signal.approach === road && phase === "yellow";
    const mode = active ? "GREEN" : yellow ? "YELLOW" : "RED";
    const waiting = getWaitingLabel(road, signal, emergency);
    setText(`overall-${key}-signal`, mode);
    setText(`overall-${key}-remaining`, waiting);
    if (!card) return;
    card.querySelectorAll(".overall-light").forEach(light => light.classList.remove("active"));
    card.querySelector(`.overall-light.${mode.toLowerCase()}`)?.classList.add("active");
    card.classList.toggle("signal-active", active);
    card.classList.toggle("emergency-active", emergency.active && emergency.approach === road);
}

function updateCameraCard(road, info, signal, emergency) {
    const key = road.toLowerCase();
    const panel = document.getElementById(`${key}-camera-panel`);
    const phase = signal.phase || "green";
    const active = signal.approach === road && phase === "green";
    const yellow = signal.approach === road && phase === "yellow";
    const emergencyActive = emergency.active && emergency.approach === road;
    setText(`${key}-count`, Number(info.total) || 0);
    setText(`${key}-density`, info.density || "Low");
    setText(`${key}-signal`, active ? "GREEN" : yellow ? "YELLOW" : "RED");
    setText(`${key}-remaining`, getWaitingLabel(road, signal, emergency));
    const status = document.getElementById(`${key}-traffic-status`);
    const density = String(info.density || "Low").toLowerCase();
    if (status) {
        status.classList.remove("traffic-low", "traffic-medium", "traffic-high");
        status.classList.add(`traffic-${density}`);
        const label = status.querySelector("span");
        if (label) label.textContent = `${density} traffic`;
    }
    const badge = document.getElementById(`${key}-feed-status`);
    const feedType = document.getElementById(`${key}-feed-type`);
    if (badge) {
        const demo = Boolean(info.is_demo_feed);
        const ageSeconds = info.last_updated
            ? Math.max(0, (Date.now() - Date.parse(info.last_updated)) / 1000)
            : Infinity;
        const stale = ageSeconds > 10;
        badge.classList.toggle("is-demo", demo && !stale);
        badge.classList.toggle("is-stale", stale);
        badge.textContent = stale
            ? (Number.isFinite(ageSeconds) ? "Detection stale" : "Waiting for detections")
            : demo ? "Demo feed" : "Live feed";
        if (feedType) feedType.textContent = `${demo ? "DEMO" : "CAMERA"} · ${info.source_label || "source unavailable"}`;
    }
    const lanes = info.lane_counts;
    setText(`${key}-lanes`, lanes
        ? Object.entries(lanes).map(([name, count]) => `${name}: ${count} (${info.lane_density?.[name] || "--"})`).join(" / ") || "No vehicles in calibrated lanes"
        : "Lane regions not calibrated; control demand uses a five-sample average of visible vehicles");
    const flow = info.flow_counts || {};
    const passageTotal = Object.values(flow).reduce((sum, count) => sum + (Number(count) || 0), 0);
    setText(`${key}-flow`, `Passages since start: ${passageTotal}`);
    if (!panel) return;
    panel.querySelectorAll(".mini-light").forEach(light => light.classList.remove("active"));
    panel.querySelector(`.mini-light.${active ? "green" : yellow ? "yellow" : "red"}`)?.classList.add("active");
    panel.classList.toggle("signal-active", active);
    panel.classList.toggle("emergency-active", emergencyActive);
}

function getWaitingLabel(road, signal, emergency) {
    return window.TrafficSignalClock?.waitLabel(road) || "--";
}

function updateRoadCards(data) {
    const approaches = data.approaches || {};
    const signal = data.signal || {};
    const emergency = data.emergency || {};
    ["North", "South", "East", "West"].forEach(road => {
        const info = approaches[road];
        if (!info) return;
        updateSignalCard(road, signal, emergency);
        updateCameraCard(road, info, signal, emergency);
    });
}

function updateLiveTrafficBars(data) {
    const container = document.getElementById("live-traffic-bars");
    if (!container) return;
    const roads = ["North", "South", "East", "West"];
    const counts = roads.map(road => Number(data.approaches?.[road]?.total) || 0);
    const maximum = Math.max(...counts, 1);
    container.replaceChildren();
    roads.forEach((road, index) => {
        const row = document.createElement("div");
        row.className = "traffic-bar-row";
        const label = document.createElement("span");
        label.textContent = road;
        const track = document.createElement("div");
        track.className = "traffic-bar-track";
        const fill = document.createElement("i");
        fill.className = "traffic-bar-fill";
        fill.style.width = `${(counts[index] / maximum) * 100}%`;
        track.appendChild(fill);
        const value = document.createElement("b");
        value.textContent = counts[index];
        row.append(label, track, value);
        container.appendChild(row);
    });
}

function updateTrafficOverview(data) {
    const values = Object.values(data.approaches || {});
    ["high", "medium", "low"].forEach(level => {
        const count = values.filter(info => String(info.density).toLowerCase() === level).length;
        setText(`${level}-traffic-roads`, count);
    });
}

function updateEmergencyPanel(data) {
    const panel = document.getElementById("emergency-priority-panel");
    if (!panel) return;
    const emergency = data.emergency || {};
    panel.classList.toggle("active", Boolean(emergency.active));
    const stateTag = panel.querySelector(".emergency-state-tag");
    if (stateTag) stateTag.textContent = emergency.active ? "PRIORITY ACTIVE" : "CLEAR";
    setText("emergency-confidence", emergency.active && emergency.confidence != null && Number.isFinite(Number(emergency.confidence))
        ? `Confidence ${(Number(emergency.confidence) * 100).toFixed(0)}%`
        : "Confidence --");
    const navCount = document.getElementById("nav-emergency-count");
    if (navCount) {
        navCount.textContent = emergency.active ? "1" : "";
        navCount.classList.toggle("is-active", Boolean(emergency.active));
    }
    const title = panel.querySelector("strong");
    const message = panel.querySelector("p:not(.eyebrow)");
    if (emergency.active) {
        title.textContent = `${String(emergency.vehicle_type || "Emergency vehicle").toUpperCase()} priority active`;
        const confidence = Number(emergency.confidence);
        const confidenceText = Number.isFinite(confidence) ? ` Detection confidence: ${(confidence * 100).toFixed(0)}%.` : "";
        message.textContent = `${emergency.approach || "Unknown"} approach has an active emergency signal priority.${confidenceText}`;
    } else {
        title.textContent = "No active emergency";
        message.textContent = "Emergency approaches are continuously monitored by the AI detection system.";
    }
}

function renderForecasts(data) {
    const root = document.getElementById("forecast-grid");
    root.replaceChildren();
    const predictions = data.predictions || [];
    const hours = [...new Set(predictions.map(item => item.target_at))];
    if (!hours.length) {
        const empty = document.createElement("p");
        empty.className = "alert-empty";
        empty.textContent = "No historical prediction data available yet.";
        root.appendChild(empty);
        return;
    }
    hours.forEach(target => {
        const column = document.createElement("div");
        column.className = "forecast-hour";
        const heading = document.createElement("strong");
        heading.textContent = new Date(target).toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" });
        column.appendChild(heading);
        ["North", "South", "East", "West"].forEach(road => {
            const item = predictions.find(row => row.target_at === target && row.approach === road);
            const line = document.createElement("div");
            line.className = `forecast-road density-${String(item?.predicted_density || "unknown").toLowerCase()}`;
            line.textContent = item?.status === "predicted"
                ? `${road}: ${item.predicted_density} · ${item.predicted_vehicle_count} avg · ${item.sample_days} days`
                : `${road}: Insufficient history (${item?.sample_days || 0} days)`;
            column.appendChild(line);
        });
        root.appendChild(column);
    });
}

function renderTrend(data, period) {
    const root = document.getElementById("trend-chart");
    root.replaceChildren();
    const rows = data.trends?.[period] || [];
    const periods = [...new Set(rows.map(row => row.period))].slice(-10);
    if (!periods.length) {
        const empty = document.createElement("p");
        empty.className = "alert-empty";
        empty.textContent = "No passage history is available for this range.";
        root.appendChild(empty);
        return;
    }
    const maximum = Math.max(1, ...rows.filter(row => periods.includes(row.period)).map(row => Number(row.total) || 0));
    periods.forEach(label => {
        const bucket = rows.filter(row => row.period === label);
        const line = document.createElement("div");
        line.className = "trend-row";
        const title = document.createElement("span");
        title.textContent = label;
        const bars = document.createElement("div");
        bars.className = "trend-bars";
        ["North", "South", "East", "West"].forEach((road, index) => {
            const value = Number(bucket.find(row => row.approach === road)?.total) || 0;
            const bar = document.createElement("i");
            bar.title = `${road}: ${value}`;
            bar.style.width = `${Math.max(value > 0 ? 2 : 0, value / maximum * 100)}%`;
            bar.className = `trend-road-${index}`;
            bars.appendChild(bar);
        });
        const total = document.createElement("b");
        total.textContent = bucket.reduce((sum, row) => sum + (Number(row.total) || 0), 0).toLocaleString();
        line.append(title, bars, total);
        root.appendChild(line);
    });
}

async function updateAnalytics() {
    try {
        const response = await fetch("/api/analytics", { cache: "no-store" });
        if (!response.ok) throw new Error("Analytics database query failed.");
        const data = await response.json();
        const leader = data.busiest_approach;
        setText("busiest-approach", leader
            ? `Current busiest: ${leader.approach} (${leader.visible_vehicles} visible vehicles, live camera)`
            : "Current busiest approach: --");
        setText("analytics-updated", `Updated ${new Date(data.generated_at).toLocaleTimeString()}`);
        renderForecasts(data);
        renderTrend(data, document.getElementById("trend-period").value);
        const peakRoot = document.getElementById("peak-hours");
        peakRoot.replaceChildren();
        (data.peak_hours || []).forEach(item => {
            const row = document.createElement("div");
            row.className = "analytics-list-row";
            row.textContent = `${item.label} · ${item.avg_passages_per_day}/day · busiest ${item.busiest_approach} · ${item.observed_days} days`;
            peakRoot.appendChild(row);
        });
        if (!data.peak_hours?.length) peakRoot.textContent = "Peak hours appear after tracked vehicle passages are stored.";
    } catch (error) {
        setText("analytics-updated", "Analytics unavailable");
        document.getElementById("forecast-grid").textContent = error.message;
    }
}

async function updatePerformance() {
    try {
        const response = await fetch("/api/performance", { cache: "no-store" });
        if (!response.ok) throw new Error("Performance endpoint unavailable.");
        const data = await response.json();
        const health = document.getElementById("system-health");
        health.textContent = String(data.status || "unknown").toUpperCase();
        health.classList.toggle("health-degraded", data.status !== "online");
        setText("top-system-status", `System ${data.status || "unknown"}`);
        document.getElementById("top-system-status")?.setAttribute(
            "data-state", data.status === "online" ? "online" : "degraded"
        );
        setText("sidebar-network-state", data.status === "online"
            ? "Intersection feeds connected" : "Some feeds need attention");
        const onlineCameras = Object.values(data.cameras || {}).filter(camera => camera.status === "online").length;
        setText("camera-feed-summary", `${onlineCameras}/4 camera feeds online`);
        const root = document.getElementById("performance-grid");
        root.replaceChildren();
        Object.entries(data.cameras || {}).forEach(([road, camera]) => {
            const card = document.createElement("article");
            card.className = "performance-card";
            const title = document.createElement("strong");
            title.textContent = `${road} · ${camera.status}`;
            const details = document.createElement("p");
            details.textContent = `${camera.is_demo_feed ? "Demo feed" : "Configured feed"} · ` +
                `feed age ${camera.feed_freshness_seconds ?? "--"}s · ` +
                `detections ${camera.detection_fps ?? 0}/s · ` +
                `model ${camera.inference_latency_ms ?? "--"}ms · ` +
                `processing ${camera.processing_latency_ms ?? "--"}ms · ` +
                `${camera.error_count} errors`;
            card.append(title, details);
            if (camera.last_error) {
                const error = document.createElement("small");
                error.textContent = camera.last_error;
                card.appendChild(error);
            }
            root.appendChild(card);
        });
        const db = data.database || {};
        const memory = data.memory || {};
        const telemetry = document.createElement("article");
        telemetry.className = "performance-card";
        const telemetryTitle = document.createElement("strong");
        telemetryTitle.textContent = "Process and database";
        const dbMean = db.calls ? (1000 * db.total_seconds / db.calls).toFixed(1) : "--";
        const telemetryDetails = document.createElement("p");
        telemetryDetails.textContent = `Memory RSS ${memory.process_rss_mb ?? "--"} MB Â· ` +
            `DB calls ${db.calls ?? 0} Â· mean ${dbMean}ms Â· max ${db.max_seconds == null ? "--" : (db.max_seconds * 1000).toFixed(1) + "ms"} Â· ` +
            `${db.errors ?? 0} query errors`;
        telemetry.append(telemetryTitle, telemetryDetails);
        root.appendChild(telemetry);
        const errors = document.getElementById("system-errors");
        errors.replaceChildren();
        (data.recent_errors || []).slice(0, 5).forEach(event => {
            const row = document.createElement("p");
            row.textContent = `${event.created_at} · ${event.severity} · ${event.source} · ${event.approach || "System"}: ${event.details}`;
            errors.appendChild(row);
        });
        if (!data.recent_errors?.length) errors.textContent = "No system errors have been recorded.";
    } catch (error) {
        setText("system-health", error.message);
    }
}

async function updateDashboard() {
    try {
        const response = await fetch("/api/state", { cache: "no-store" });
        if (!response.ok) throw new Error("Failed to fetch traffic data");
        const data = await response.json();
        window.TrafficSignalClock?.sync(data.signal, data.emergency);
        updateTopStats(data);
        updateRoadCards(data);
        updateLiveTrafficBars(data);
        updateTrafficOverview(data);
        updateVehicleClasses(data.approaches || {});
        updateEmergencyPanel(data);
        checkEmergencyTransition(data);
        setText("refresh-status", "Live monitoring");
        const date = document.getElementById("dashboard-date");
        if (date) date.textContent = new Date().toLocaleDateString([], {
            weekday: "long", month: "long", day: "numeric"
        });
    } catch (error) {
        console.error("Dashboard update error:", error);
        setText("refresh-status", "Data unavailable");
    }
}

updateDashboard();
setInterval(updateDashboard, 2000);
document.getElementById("trend-period")?.addEventListener("change", updateAnalytics);
updateAnalytics();
updatePerformance();
updateLatestEmergencyTimestamp();
setInterval(updateAnalytics, 60000);
setInterval(updatePerformance, 5000);
setInterval(updateLatestEmergencyTimestamp, 15000);

async function updateLatestEmergencyTimestamp() {
    const target = document.getElementById("emergency-timestamp");
    if (!target) return;
    try {
        const response = await fetch("/api/alerts/emergency", { cache: "no-store" });
        if (!response.ok) return;
        const rows = await response.json();
        target.textContent = rows.length && rows[0].created_at
            ? `Latest priority alert ${rows[0].created_at}`
            : "No recorded priority alerts";
    } catch (error) {
        target.textContent = "Priority event history unavailable";
    }
}
