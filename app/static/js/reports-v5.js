let activeReport = null;
let activeReportUrl = null;

const $ = id => document.getElementById(id);
const number = value => Number(value) || 0;
const themeColor = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

function setReportMessage(message, error = false) {
    const root = $("report-summary");
    root.replaceChildren();
    const text = document.createElement("strong");
    text.textContent = message;
    if (error) text.className = "text-danger";
    root.appendChild(text);
}

function chartRows(canvasId, emptyId, rows, labelKey, valueKey, color) {
    const canvas = $(canvasId);
    const empty = $(emptyId);
    const wrapper = canvas.parentElement;
    let chart = wrapper.querySelector(".data-bars");
    canvas.hidden = true;
    if (!chart) {
        chart = document.createElement("div");
        chart.className = "data-bars";
        wrapper.appendChild(chart);
    }
    chart.replaceChildren();
    if (!rows.length) {
        chart.hidden = true;
        empty.classList.add("visible");
        return;
    }
    chart.hidden = false;
    empty.classList.remove("visible");
    const maximum = Math.max(1, ...rows.map(row => number(row[valueKey])));
    rows.forEach(row => {
        const line = document.createElement("div");
        line.className = "data-bar-row";
        const label = document.createElement("span");
        label.textContent = String(row[labelKey] || "Unknown").replaceAll("_", " ");
        const track = document.createElement("div");
        track.className = "data-bar-track";
        const fill = document.createElement("i");
        fill.style.width = `${number(row[valueKey]) / maximum * 100}%`;
        fill.style.backgroundColor = color;
        track.appendChild(fill);
        const value = document.createElement("strong");
        value.textContent = number(row[valueKey]).toLocaleString();
        line.append(label, track, value);
        chart.appendChild(line);
    });
}

function renderVehicleTable(rows) {
    const body = $("vehicle-table-body");
    body.replaceChildren();
    if (!rows.length) {
        const row = body.insertRow();
        const cell = row.insertCell();
        cell.colSpan = 2;
        cell.textContent = "No tracked passages recorded for this period.";
        return;
    }
    rows.forEach(item => {
        const row = body.insertRow();
        row.insertCell().textContent = String(item.vehicle_type || "Unknown").replaceAll("_", " ");
        row.insertCell().textContent = number(item.total).toLocaleString();
    });
}

function renderSummary(data) {
    const root = $("report-summary");
    root.replaceChildren();
    const title = document.createElement("strong");
    title.textContent = `${String(data.report_type).toUpperCase()} REPORT`;
    const period = document.createElement("span");
    period.textContent = `${data.start_date} to ${data.end_date}`;
    const source = document.createElement("span");
    source.className = data.records_available ? "report-availability available" : "report-availability";
    source.textContent = data.records_available ? "Database records available" : "No database records for this range";
    root.append(title, period, source);
}

function renderOperations(data) {
    const root = $("operations-summary");
    root.replaceChildren();
    const density = (data.density_by_approach || []).map(item =>
        `${item.approach} ${item.density_level}: ${number(item.avg_vehicles).toFixed(1)} average vehicles across ${item.samples} samples`);
    const signal = (data.signal_summary || []).map(item =>
        `${item.approach} ${item.mode}: ${item.phases} phases · ${number(item.avg_green_seconds).toFixed(1)}s mean green`);
    const response = data.emergency_response || {};
    const duration = data.emergency_duration || {};
    const replay = data.signal_replay || {};
    const rows = [
        `Busiest recorded approach: ${data.busiest_approach?.approach || "Unavailable"}`,
        `Completed emergency priority events: ${duration.completed_events ?? 0}`,
        `Mean emergency detection-to-priority: ${response.avg_detection_to_priority_seconds ?? "Unavailable"}s (${response.linked_events ?? 0} linked events)`,
        `Signal replay estimate: ${replay.waiting_time_improvement_percent ?? "Unavailable"}% adaptive wait change`,
        ...density, ...signal
    ];
    rows.forEach(text => {
        const item = document.createElement("div");
        item.className = "operation-summary-item";
        const mark = document.createElement("span");
        mark.className = "summary-mark";
        mark.textContent = "•";
        const label = document.createElement("span");
        label.textContent = text;
        item.append(mark, label);
        root.appendChild(item);
    });
}

function renderReport(data) {
    activeReport = data;
    renderSummary(data);
    const vehicles = data.vehicle_totals || [];
    const density = data.density_breakdown || [];
    const approaches = ["North", "South", "East", "West"].map(approach => ({
        approach, total: (data.approach_totals || []).find(item => item.approach === approach)?.total || 0
    }));
    const emergencies = ["ambulance", "fire_truck", "police"].map(vehicle_type => ({
        vehicle_type, total: (data.emergency_by_type || []).find(item => item.vehicle_type === vehicle_type)?.total || 0
    }));
    const total = vehicles.reduce((sum, item) => sum + number(item.total), 0);
    $("kpi-total").textContent = total.toLocaleString();
    $("kpi-emergency").textContent = number(data.emergency_total).toLocaleString();
    $("kpi-congestion").textContent = number(data.congestion_total).toLocaleString();
    $("kpi-top-type").textContent = vehicles.length
        ? String([...vehicles].sort((a, b) => number(b.total) - number(a.total))[0].vehicle_type).replaceAll("_", " ")
        : "Unavailable";
    chartRows("vehicleChart", "vehicle-empty", vehicles, "vehicle_type", "total", themeColor("--accent"));
    chartRows("densityChart", "density-empty", density.map(row => ({ ...row, total: row.occurrences })), "density_level", "total", themeColor("--traffic-warn"));
    chartRows("approachChart", "approach-empty", approaches, "approach", "total", themeColor("--accent-strong"));
    chartRows("emergencyChart", "emergency-empty", emergencies, "vehicle_type", "total", themeColor("--traffic-danger"));
    renderVehicleTable(vehicles);
    renderOperations(data);
    ["export-button", "export-pdf", "export-json"].forEach(id => { $(id).disabled = false; });
}

async function loadReport() {
    const type = $("report-type").value;
    const params = new URLSearchParams({ type });
    if (type === "custom") {
        const start = $("start-date").value;
        const end = $("end-date").value;
        if (!start || !end || start > end) {
            setReportMessage("Choose a valid start and end date.", true);
            return;
        }
        params.set("start", start);
        params.set("end", end);
    }
    activeReportUrl = `/api/report?${params.toString()}`;
    setReportMessage("Loading database report…");
    ["export-button", "export-pdf", "export-json"].forEach(id => { $(id).disabled = true; });
    try {
        const response = await fetch(activeReportUrl, { cache: "no-store" });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "Unable to load the selected report.");
        renderReport(data);
    } catch (error) {
        setReportMessage(error.message, true);
    }
}

function downloadReport(format) {
    if (!activeReport) return;
    if (format === "csv" || format === "pdf") {
        window.location.assign(`${activeReportUrl}&format=${format}`);
        return;
    }
    const blob = new Blob([JSON.stringify(activeReport, null, 2)], { type: "application/json" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `traffic-report-${activeReport.start_date}-${activeReport.end_date}.json`;
    link.click();
    URL.revokeObjectURL(link.href);
}

$("report-type").addEventListener("change", event => {
    $("custom-date-controls").hidden = event.target.value !== "custom";
});
$("trend-period")?.addEventListener("change", loadReport);
document.addEventListener("trafficvision:themechange", () => { if (activeReport) renderReport(activeReport); });
loadReport();
