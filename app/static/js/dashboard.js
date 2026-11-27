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

function updateSignalTimingFacts(data) {
    const emergency = data.emergency || {};
    ["North", "South", "East", "West"].forEach(road => {
        const key = road.toLowerCase();
        const approach = data.approaches?.[road] || {};
        setText(`timing-${key}-count`, Number(approach.total ?? approach.vehicle_count ?? approach.count ?? 0));
        setText(`timing-${key}-density`, String(approach.density || "Unknown").toUpperCase());
        const allocation = data.signal?.green_allocations?.[road];
        setText(`timing-${key}-allocation`, allocation ? `${allocation.duration}s` : "--");
        const prioritized = Boolean(emergency.active && emergency.approach === road);
        setText(`timing-${key}-priority`, prioritized ? "Emergency priority" : "Normal priority");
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
    const coverage = data.forecast_coverage || {};
    const byApproach = coverage.by_approach || {};
    const source = document.getElementById("forecast-source");
    if (source) {
        source.textContent = `${coverage.lookback_days || 0}-day lookback · ${coverage.required_matching_days || 0} matching days required · ` +
            ["North", "South", "East", "West"].map(road => {
                const item = byApproach[road] || {};
                return `${road}: ${item.available_days || 0} days / ${(item.available_records || 0).toLocaleString()} records`;
            }).join(" · ");
    }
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
            if (item?.status === "predicted") {
                const methodNames = {
                    matching_weekday_hour: "matching weekday/hour",
                    same_hour_other_weekdays: "same hour, other weekdays",
                    recent_approach_baseline: "recent approach pattern"
                };
                line.textContent = `${road}: ${item.predicted_density} · ${item.predicted_vehicle_count} expected vehicles · ${methodNames[item.forecast_method] || "historical pattern"} · ${item.confidence || "unknown"} confidence`;
                if (item.limited_history_warning) {
                    line.title = item.limited_history_warning;
                    line.setAttribute("aria-label", `${line.textContent}. ${item.limited_history_warning}`);
                    line.classList.add("forecast-limited");
                    line.textContent += " · LIMITED HISTORY";
                }
            } else {
                line.textContent = `${road}: Insufficient history (${item?.sample_days || 0}/${item?.required_sample_days || coverage.required_matching_days || 0} matching days); need ${item?.additional_sample_days || 0} more matching weekday/hour day(s). ${item?.available_history_days || 0} available across the lookback, ${item?.available_history_records || 0} records.`;
            }
            column.appendChild(line);
        });
        root.appendChild(column);
    });

    const peakRoot = document.getElementById("upcoming-peaks");
    if (peakRoot) {
        peakRoot.replaceChildren();
        const peaks = data.upcoming_peak_periods || [];
        if (!peaks.length) {
            peakRoot.textContent = "No upcoming peak estimate: no forecast slot met the matching-history requirement.";
        } else {
            peaks.forEach(item => {
                const row = document.createElement("div");
                row.className = "analytics-list-row";
                const time = new Date(item.target_at).toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" });
                const method = item.forecast_method === "matching_weekday_hour" ? "weekday/hour pattern"
                    : item.forecast_method === "same_hour_other_weekdays" ? "same-hour pattern"
                        : "recent pattern";
                row.textContent = `${time} · ${item.approach} · ${item.predicted_density} · ${item.predicted_vehicle_count} expected vehicles (${method}, ${item.confidence || "unknown"} confidence)`;
                peakRoot.appendChild(row);
            });
        }
    }
}

let trendChartData = null;
let trendChartPeriod = "daily";
let trendChartResizeObserver = null;
const trendRoads = ["North", "South", "East", "West"];
const trendColors = ["#42b7e8", "#42c58a", "#edae4b", "#9c83f5"];
const svgNamespace = "http://www.w3.org/2000/svg";

function svgNode(tag, attributes = {}) {
    const node = document.createElementNS(svgNamespace, tag);
    Object.entries(attributes).forEach(([key, value]) => node.setAttribute(key, value));
    return node;
}

function trendPeriodLabel(value, period, long = false) {
    if (period === "daily") {
        const date = new Date(value.replace(" ", "T"));
        return long ? date.toLocaleString([], { weekday: "short", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })
            : value.slice(11, 16);
    }
    const [year, month, day] = value.split("-").map(Number);
    const date = new Date(year, month - 1, day);
    return long ? date.toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" })
        : date.toLocaleDateString([], { month: "short", day: "numeric" });
}

function trendCalendarKey(date) {
    const pad = value => String(value).padStart(2, "0");
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function trendTimeAxis(rows, period, generatedAt) {
    const reference = new Date(generatedAt || Date.now());
    if (!Number.isFinite(reference.getTime())) return [...new Set(rows.map(row => row.period))].sort();
    const labels = [];
    if (period === "daily") {
        const hour = new Date(reference);
        hour.setMinutes(0, 0, 0);
        hour.setHours(hour.getHours() - 23);
        for (let index = 0; index < 24; index += 1) {
            const value = new Date(hour);
            value.setHours(hour.getHours() + index);
            labels.push(`${trendCalendarKey(value)} ${String(value.getHours()).padStart(2, "0")}:00`);
        }
    } else {
        const day = new Date(reference.getFullYear(), reference.getMonth(), period === "monthly" ? 1 : reference.getDate() - 6);
        const finalDay = new Date(reference.getFullYear(), reference.getMonth(), reference.getDate());
        while (day <= finalDay) {
            labels.push(trendCalendarKey(day));
            day.setDate(day.getDate() + 1);
        }
    }
    return [...new Set([...labels, ...rows.map(row => row.period)])].sort();
}

function renderTrend(data, period) {
    const root = document.getElementById("trend-chart");
    if (!root) return;
    trendChartData = data;
    trendChartPeriod = period;
    const rows = data.trends?.[period] || [];
    const periods = trendTimeAxis(rows, period, data.generated_at);
    root.replaceChildren();
    if (trendChartResizeObserver) trendChartResizeObserver.disconnect();
    const shell = document.createElement("div");
    shell.className = "trend-chart-shell";
    const tooltip = document.createElement("div");
    tooltip.className = "trend-tooltip";
    tooltip.setAttribute("role", "status");
    tooltip.hidden = true;
    const width = Math.max(300, Math.round(root.clientWidth || root.getBoundingClientRect().width || 640));
    const height = width < 480 ? 340 : 390;
    const margin = { top: 42, right: 22, bottom: 70, left: 76 };
    const plotWidth = width - margin.left - margin.right;
    const plotHeight = height - margin.top - margin.bottom;
    const groupWidth = plotWidth / Math.max(1, periods.length);
    const xFor = index => margin.left + (index + 0.5) * groupWidth;
    const values = rows.map(row => Number(row.total)).filter(value => Number.isFinite(value) && value >= 0);
    const maxValue = Math.max(1, ...values);
    const step = Math.max(1, Math.ceil(maxValue / 4));
    const yMaximum = step * 4;
    const yFor = value => margin.top + plotHeight - (value / yMaximum) * plotHeight;
    const svg = svgNode("svg", {
        class: "traffic-trend-svg", viewBox: `0 0 ${width} ${height}`, role: "group",
        "aria-label": `${period} grouped vehicle passage counts for North, South, East and West approaches`
    });
    const defs = svgNode("defs");
    trendRoads.forEach((road, index) => {
        const gradient = svgNode("linearGradient", { id: `trend-fill-${index}`, x1: "0", x2: "0", y1: "0", y2: "1" });
        gradient.append(svgNode("stop", { offset: "0%", "stop-color": trendColors[index], "stop-opacity": "0.98" }));
        gradient.append(svgNode("stop", { offset: "100%", "stop-color": trendColors[index], "stop-opacity": "0.78" }));
        defs.appendChild(gradient);
    });
    svg.appendChild(defs);

    for (let tick = 0; tick <= 4; tick += 1) {
        const value = yMaximum - step * tick;
        const y = yFor(value);
        svg.appendChild(svgNode("line", { x1: margin.left, x2: width - margin.right, y1: y, y2: y, class: "trend-gridline" }));
        const label = svgNode("text", { x: margin.left - 8, y: y + 3, "text-anchor": "end", class: "trend-axis-label" });
        label.textContent = value.toLocaleString();
        svg.appendChild(label);
    }
    const axisTitle = svgNode("text", {
        x: margin.left, y: 22, "text-anchor": "start", class: "trend-axis-title"
    });
    axisTitle.textContent = "Vehicles";
    svg.appendChild(axisTitle);

    const minimumLabelSpacing = period === "daily" ? 92 : 84;
    const labelCount = Math.min(periods.length, Math.max(2, Math.floor(plotWidth / minimumLabelSpacing)));
    const labelIndexes = new Set(labelCount <= 1
        ? [0]
        : Array.from({ length: labelCount }, (_, index) =>
            Math.round(index * (periods.length - 1) / (labelCount - 1))));
    periods.forEach((value, index) => {
        if (!labelIndexes.has(index)) return;
        const anchor = index === 0 ? "start" : index === periods.length - 1 ? "end" : "middle";
        const label = svgNode("text", { x: xFor(index), y: height - 24, "text-anchor": anchor, class: "trend-axis-label" });
        label.textContent = trendPeriodLabel(value, period);
        svg.appendChild(label);
    });

    const showTooltip = (event, road, value, periodLabel) => {
        tooltip.textContent = `${road} · ${Number(value).toLocaleString()} vehicles · ${trendPeriodLabel(periodLabel, period, true)}`;
        tooltip.hidden = false;
        const bounds = shell.getBoundingClientRect();
        const targetBounds = event.currentTarget.getBoundingClientRect();
        const clientX = event.clientX || targetBounds.left + targetBounds.width / 2;
        const clientY = event.clientY || targetBounds.top;
        tooltip.style.left = `${Math.max(8, Math.min(bounds.width - tooltip.offsetWidth - 8, clientX - bounds.left + 10))}px`;
        tooltip.style.top = `${Math.max(4, clientY - bounds.top - 38)}px`;
    };
    trendRoads.forEach((road, roadIndex) => {
        const approachRows = rows.filter(row => row.approach === road);
        const legend = document.getElementById(`trend-legend-${road.toLowerCase()}`);
        const legendNote = legend?.querySelector("small");
        if (legendNote) {
            legendNote.hidden = approachRows.length > 0;
            legendNote.textContent = approachRows.length > 0 ? "" : "no observations";
        }
        if (legend) legend.setAttribute("aria-label", `${road}${approachRows.length ? " observations available" : " has no observations in this period"}`);
        const byPeriod = new Map(approachRows.map(row => [row.period, Number(row.total)]));
        periods.forEach((periodValue, periodIndex) => {
            const count = byPeriod.get(periodValue);
            if (!Number.isFinite(count) || count < 0) return;
            const barSlot = groupWidth * 0.98 / trendRoads.length;
            const barWidth = barSlot * 0.96;
            const groupStart = margin.left + periodIndex * groupWidth + (groupWidth - barSlot * trendRoads.length) / 2;
            const barX = groupStart + roadIndex * barSlot + (barSlot - barWidth) / 2;
            const barY = yFor(count);
            const barHeight = margin.top + plotHeight - barY;
            const bar = svgNode("rect", {
                x: barX, y: barY, width: barWidth, height: Math.max(0, barHeight), rx: Math.min(6, barWidth * 0.24),
                fill: `url(#trend-fill-${roadIndex})`, class: `trend-bar trend-series-${roadIndex}`,
                tabindex: "0", role: "button",
                "aria-label": `${road}, ${count.toLocaleString()} vehicles, ${trendPeriodLabel(periodValue, period, true)}`
            });
            bar.addEventListener("pointerenter", event => showTooltip(event, road, count, periodValue));
            bar.addEventListener("pointermove", event => showTooltip(event, road, count, periodValue));
            bar.addEventListener("click", event => showTooltip(event, road, count, periodValue));
            bar.addEventListener("pointerleave", () => { tooltip.hidden = true; });
            bar.addEventListener("focus", event => showTooltip(event, road, count, periodValue));
            bar.addEventListener("blur", () => { tooltip.hidden = true; });
            svg.appendChild(bar);
        });
    });
    shell.append(svg, tooltip);
    const viewport = document.createElement("div");
    viewport.className = "trend-chart-viewport";
    viewport.appendChild(shell);
    root.appendChild(viewport);
    if (typeof ResizeObserver !== "undefined") {
        trendChartResizeObserver = new ResizeObserver(() => {
            if (trendChartData && root.isConnected) renderTrend(trendChartData, trendChartPeriod);
        });
        trendChartResizeObserver.observe(root);
    }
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
        updateSignalTimingFacts(data);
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
