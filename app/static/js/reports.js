// ============================================
// TRAFFICVISION AI - REPORTS
// COMPLETE CHART AND REPORT MANAGEMENT
// ============================================

Chart.register(ChartDataLabels);

// --------------------------------------------
// CHART VARIABLES
// --------------------------------------------

let vehicleChart = null;
let densityChart = null;
let approachChart = null;
let emergencyChart = null;

let lastReport = null;


// --------------------------------------------
// CHART COLOURS
// --------------------------------------------

const VEHICLE_COLORS = [
    "#2196F3",
    "#8B5CF6",
    "#F59E0B",
    "#10B981",
    "#EC4899",
    "#EF4444"
];

const DENSITY_COLORS = {
    Low: "#10B981",
    Medium: "#F59E0B",
    High: "#EF4444"
};

const APPROACH_COLORS = [
    "#2196F3",
    "#8B5CF6",
    "#F59E0B",
    "#10B981"
];

const EMERGENCY_COLORS = [
    "#EF4444",
    "#F97316",
    "#8B5CF6"
];


// --------------------------------------------
// THEME DETECTION
// --------------------------------------------

function isLightTheme() {

    const body = document.body;
    const html = document.documentElement;

    const theme =
        body.getAttribute("data-theme") ||
        html.getAttribute("data-theme") ||
        "";

    if (theme.toLowerCase() === "light") {
        return true;
    }

    if (theme.toLowerCase() === "dark") {
        return false;
    }

    const background =
        getComputedStyle(body).backgroundColor;

    const match = background.match(/\d+/g);

    if (match && match.length >= 3) {

        const brightness =
            (Number(match[0]) * 299 +
             Number(match[1]) * 587 +
             Number(match[2]) * 114) / 1000;

        return brightness > 160;
    }

    return false;
}


// --------------------------------------------
// THEME COLOURS
// --------------------------------------------

function getChartTheme() {

    const light = isLightTheme();

    return {

        text: light ? "#263449" : "#DCE6F3",

        muted: light ? "#53657D" : "#AAB8CC",

        grid: light
            ? "rgba(71, 85, 105, 0.16)"
            : "rgba(148, 163, 184, 0.16)",

        border: light ? "#FFFFFF" : "#17243A",

        tooltipBackground: light ? "#17243A" : "#FFFFFF",

        tooltipText: light ? "#FFFFFF" : "#17243A"

    };
}


// --------------------------------------------
// GLOBAL CHART SETTINGS
// --------------------------------------------

function updateChartDefaults() {

    const theme = getChartTheme();

    Chart.defaults.color = theme.text;

    Chart.defaults.font.family =
        "'Segoe UI', Arial, sans-serif";

    Chart.defaults.font.size = 12;

    Chart.defaults.plugins.legend.labels.color =
        theme.text;

    Chart.defaults.plugins.legend.labels.usePointStyle =
        true;

    Chart.defaults.plugins.legend.labels.padding = 18;

    Chart.defaults.plugins.tooltip.backgroundColor =
        theme.tooltipBackground;

    Chart.defaults.plugins.tooltip.titleColor =
        theme.tooltipText;

    Chart.defaults.plugins.tooltip.bodyColor =
        theme.tooltipText;

    Chart.defaults.plugins.tooltip.padding = 12;

    Chart.defaults.plugins.tooltip.cornerRadius = 7;

    Chart.defaults.plugins.tooltip.displayColors = true;

}


// --------------------------------------------
// HELPER FUNCTIONS
// --------------------------------------------

function setText(id, value) {

    const element = document.getElementById(id);

    if (element) {
        element.innerText = value;
    }

}


function toggleEmpty(id, isEmpty) {

    const element = document.getElementById(id);

    if (element) {
        element.classList.toggle("visible", isEmpty);
    }

}


function getNumber(value) {

    return Number(value) || 0;

}


function destroyCharts() {

    [
        vehicleChart,
        densityChart,
        approachChart,
        emergencyChart
    ].forEach(chart => {

        if (chart) {
            chart.destroy();
        }

    });

    vehicleChart = null;
    densityChart = null;
    approachChart = null;
    emergencyChart = null;

}


// ============================================
// CUSTOM DATE FILTER
// ============================================

const reportTypeElement =
    document.getElementById("report-type");

if (reportTypeElement) {

    reportTypeElement.addEventListener("change", function () {

        const customControls =
            document.getElementById("custom-date-controls");

        if (customControls) {

            customControls.style.display =
                this.value === "custom" ? "flex" : "none";

        }

    });

}


// ============================================
// LOAD REPORT
// ============================================

async function loadReport() {

    const type =
        document.getElementById("report-type").value;

    const summary =
        document.getElementById("report-summary");

    let url = `/api/report?type=${type}`;

    if (type === "custom") {

        const start =
            document.getElementById("start-date").value;

        const end =
            document.getElementById("end-date").value;

        if (!start || !end) {

            summary.innerHTML =
                "<strong>Please select both dates.</strong>";

            return;

        }

        if (start > end) {

            summary.innerHTML =
                "<strong>Start date cannot be after end date.</strong>";

            return;

        }

        url += `&start=${start}&end=${end}`;

    }

    summary.innerHTML =
        "<strong>Loading report...</strong>";

    const exportButton =
        document.getElementById("export-button");

    exportButton.disabled = true;

    try {

        const response = await fetch(url);

        if (!response.ok) {

            const errorData = await response.json();

            throw new Error(
                errorData.error || "Unable to load report."
            );

        }

        const data = await response.json();

        const vehicles = (data.vehicle_totals || []).map(item => ({
            label: item.vehicle_type,
            value: getNumber(item.total)
        }));

        const densities = (data.density_breakdown || []).map(item => ({
            label: item.density_level,
            value: getNumber(item.occurrences)
        }));

        const approaches = (data.approach_totals || []).map(item => ({
            label: item.approach,
            value: getNumber(item.total)
        }));

        const emergencies = (data.emergency_by_type || []).map(item => ({
            label: item.vehicle_type,
            value: getNumber(item.total)
        }));

        const emergencyTotal =
            getNumber(data.emergency_total);

        const congestionTotal =
            getNumber(data.congestion_total);

        lastReport = {

            report_type: data.report_type,
            start_date: data.start_date,
            end_date: data.end_date,

            vehicles,
            densities,
            approaches,
            emergencies,

            emergencyTotal,
            congestionTotal,
            densityByApproach: data.density_by_approach || [],
            signalSummary: data.signal_summary || [],
            emergencyDuration: data.emergency_duration || {}

        };

        summary.innerHTML = `
            <strong>${data.report_type.toUpperCase()} REPORT</strong>
            <span>
                Period: ${data.start_date} to ${data.end_date}
            </span>
        `;

        updateKpis(
            vehicles,
            emergencyTotal,
            congestionTotal
        );

        updateChartDefaults();

        drawVehicleChart(vehicles);

        drawDensityChart(densities);

        drawApproachChart(approaches);

        drawEmergencyChart(emergencies);

        updateVehicleTable(vehicles);
        renderOperationsSummary(data);

        exportButton.disabled = false;

    }

    catch (error) {

        console.error("Report loading error:", error);

        summary.innerHTML =
            `<strong>${error.message}</strong>`;

    }

}

function renderOperationsSummary(data) {
    const summary = document.getElementById("report-summary");
    let section = document.getElementById("operations-summary");
    if (!section) {
        section = document.createElement("div");
        section.id = "operations-summary";
        section.className = "report-period";
        summary.insertAdjacentElement("afterend", section);
    }
    section.replaceChildren();
    const title = document.createElement("strong");
    title.textContent = "Operations summary";
    section.appendChild(title);
    const rows = [];
    (data.density_by_approach || []).forEach(item => rows.push(
        `${item.approach} density ${item.density_level}: ${Number(item.avg_vehicles || 0).toFixed(1)} vehicles on average across ${item.samples} samples`
    ));
    (data.signal_summary || []).forEach(item => rows.push(
        `${item.approach} ${item.mode}: ${item.phases} phases, ${Number(item.avg_green_seconds || 0).toFixed(1)}s average green`
    ));
    const emergency = data.emergency_duration || {};
    rows.push(`Completed emergency priorities: ${emergency.completed_events || 0}; average duration: ${Number(emergency.avg_duration_seconds || 0).toFixed(1)}s`);
    if (rows.length === 1 && !Number(emergency.completed_events)) rows.push("No operational records for this period.");
    rows.forEach(text => {
        const line = document.createElement("span");
        line.textContent = text;
        section.appendChild(line);
    });
}


// ============================================
// UPDATE KPI CARDS
// ============================================

function updateKpis(
    vehicles,
    emergencyTotal,
    congestionTotal
) {

    const total = vehicles.reduce(
        (sum, item) => sum + item.value,
        0
    );

    setText("kpi-total", total);

    setText("kpi-emergency", emergencyTotal);

    setText("kpi-congestion", congestionTotal);

    if (vehicles.length > 0) {

        const top = vehicles.reduce(
            (a, b) => b.value > a.value ? b : a
        );

        setText(
            "kpi-top-type",
            top.label.toUpperCase()
        );

    }

    else {

        setText("kpi-top-type", "--");

    }

}


// ============================================
// COMMON CHART OPTIONS
// ============================================

function getAxisOptions() {

    const theme = getChartTheme();

    return {

        x: {

            beginAtZero: true,

            grid: {
                color: theme.grid,
                drawTicks: false
            },

            border: {
                display: false
            },

            ticks: {
                color: theme.muted,
                precision: 0,
                padding: 8
            }

        },

        y: {

            grid: {
                display: false
            },

            border: {
                display: false
            },

            ticks: {
                color: theme.text,
                padding: 8,
                font: {
                    size: 12,
                    weight: "500"
                }
            }

        }

    };

}


// ============================================
// COMMON BAR CHART OPTIONS
// ============================================

function getBarOptions() {

    const theme = getChartTheme();

    return {

        indexAxis: "y",

        responsive: true,

        maintainAspectRatio: false,

        layout: {

            padding: {
                right: 35,
                left: 5
            }

        },

        plugins: {

            legend: {
                display: false
            },

            tooltip: {

                callbacks: {

                    label: function (context) {

                        return " " +
                            context.dataset.label +
                            ": " +
                            context.parsed.x.toLocaleString();

                    }

                }

            },

            datalabels: {

                anchor: "end",

                align: "end",

                color: theme.text,

                clamp: true,

                font: {
                    weight: "bold",
                    size: 11
                },

                formatter: function (value) {

                    return value.toLocaleString();

                }

            }

        },

        scales: getAxisOptions()

    };

}


// ============================================
// VEHICLE CLASSIFICATION CHART
// ============================================

function drawVehicleChart(vehicles) {

    if (vehicleChart) {
        vehicleChart.destroy();
    }

    const isEmpty = vehicles.length === 0;

    toggleEmpty("vehicle-empty", isEmpty);

    if (isEmpty) {
        vehicleChart = null;
        return;
    }

    vehicleChart = new Chart(

        document.getElementById("vehicleChart"),

        {

            type: "bar",

            data: {

                labels: vehicles.map(v => v.label),

                datasets: [{

                    label: "Vehicles detected",

                    data: vehicles.map(v => v.value),

                    backgroundColor: vehicles.map(
                        (_, index) =>
                            VEHICLE_COLORS[
                                index % VEHICLE_COLORS.length
                            ]
                    ),

                    borderRadius: 6,

                    borderSkipped: false,

                    barThickness: 24

                }]

            },

            options: getBarOptions()

        }

    );

}


// ============================================
// TRAFFIC DENSITY DOUGHNUT CHART
// ============================================

function drawDensityChart(densities) {

    if (densityChart) {
        densityChart.destroy();
    }

    const validDensities = densities.filter(
        item => item.value > 0
    );

    const isEmpty = validDensities.length === 0;

    toggleEmpty("density-empty", isEmpty);

    if (isEmpty) {
        densityChart = null;
        return;
    }

    const theme = getChartTheme();

    densityChart = new Chart(

        document.getElementById("densityChart"),

        {

            type: "doughnut",

            data: {

                labels: validDensities.map(d => d.label),

                datasets: [{

                    data: validDensities.map(d => d.value),

                    backgroundColor: validDensities.map(
                        d => DENSITY_COLORS[d.label] || "#64748B"
                    ),

                    borderColor: theme.border,

                    borderWidth: 3,

                    hoverOffset: 8,

                    spacing: 3

                }]

            },

            options: {

                responsive: true,

                maintainAspectRatio: false,

                cutout: "62%",

                radius: "90%",

                layout: {

                    padding: 12

                },

                plugins: {

                    legend: {

                        display: true,

                        position: "bottom",

                        labels: {

                            color: theme.text,

                            usePointStyle: true,

                            pointStyle: "circle",

                            padding: 22,

                            font: {
                                size: 12,
                                weight: "600"
                            }

                        }

                    },

                    tooltip: {

                        callbacks: {

                            label: function (context) {

                                const value = context.parsed;

                                return ` ${context.label}: ${value.toLocaleString()}`;

                            }

                        }

                    },

                    // No labels drawn on top of the doughnut.
                    // Values remain available through tooltips.

                    datalabels: {
                        display: false
                    }

                }

            }

        }

    );

}


// ============================================
// APPROACH COMPARISON CHART
// ============================================

function drawApproachChart(approaches) {

    if (approachChart) {
        approachChart.destroy();
    }

    const order = [
        "North",
        "South",
        "East",
        "West"
    ];

    const sorted = order.map(name => {

        const found = approaches.find(
            item =>
                String(item.label).toLowerCase() ===
                name.toLowerCase()
        );

        return {

            label: name,

            value: found ? found.value : 0

        };

    });

    const isEmpty = approaches.length === 0;

    toggleEmpty("approach-empty", isEmpty);

    if (isEmpty) {
        approachChart = null;
        return;
    }

    approachChart = new Chart(

        document.getElementById("approachChart"),

        {

            type: "bar",

            data: {

                labels: sorted.map(item => item.label),

                datasets: [{

                    label: "Vehicles",

                    data: sorted.map(item => item.value),

                    backgroundColor: APPROACH_COLORS,

                    borderRadius: 6,

                    borderSkipped: false,

                    barThickness: 22

                }]

            },

            options: getBarOptions()

        }

    );

}


// ============================================
// EMERGENCY VEHICLE CHART
// ============================================

function drawEmergencyChart(emergencies) {

    if (emergencyChart) {
        emergencyChart.destroy();
    }

    const isEmpty = emergencies.length === 0;

    toggleEmpty("emergency-empty", isEmpty);

    if (isEmpty) {
        emergencyChart = null;
        return;
    }

    emergencyChart = new Chart(

        document.getElementById("emergencyChart"),

        {

            type: "bar",

            data: {

                labels: emergencies.map(item => item.label),

                datasets: [{

                    label: "Emergency Detections",

                    data: emergencies.map(item => item.value),

                    backgroundColor: emergencies.map(
                        (_, index) =>
                            EMERGENCY_COLORS[
                                index % EMERGENCY_COLORS.length
                            ]
                    ),

                    borderRadius: 6,

                    borderSkipped: false,

                    barThickness: 22

                }]

            },

            options: getBarOptions()

        }

    );

}


// ============================================
// UPDATE VEHICLE TABLE
// ============================================

function updateVehicleTable(vehicles) {

    const tbody =
        document.getElementById("vehicle-table-body");

    tbody.innerHTML = "";

    if (vehicles.length === 0) {

        tbody.innerHTML = `
            <tr>
                <td colspan="2">
                    No vehicle data available.
                </td>
            </tr>
        `;

        return;

    }

    vehicles.forEach(item => {

        const row = document.createElement("tr");

        const nameCell = document.createElement("td");

        const countCell = document.createElement("td");

        nameCell.textContent = item.label;

        countCell.textContent =
            item.value.toLocaleString();

        row.appendChild(nameCell);

        row.appendChild(countCell);

        tbody.appendChild(row);

    });

}


// ============================================
// CSV EXPORT
// ============================================

function exportReportCsv() {

    if (!lastReport) {
        return;
    }

    const rows = [

        ["TRAFFICVISION AI - TRAFFIC REPORT"],

        ["Report Type", lastReport.report_type],

        ["Start Date", lastReport.start_date],

        ["End Date", lastReport.end_date],

        [],

        ["VEHICLE STATISTICS"],

        ["Vehicle Type", "Total"]

    ];

    lastReport.vehicles.forEach(item => {

        rows.push([item.label, item.value]);

    });

    rows.push([]);

    rows.push(["APPROACH STATISTICS"]);

    rows.push(["Approach", "Total"]);

    lastReport.approaches.forEach(item => {

        rows.push([item.label, item.value]);

    });

    rows.push([]);

    rows.push(["TRAFFIC DENSITY"]);

    rows.push(["Density", "Occurrences"]);

    lastReport.densities.forEach(item => {

        rows.push([item.label, item.value]);

    });

    rows.push([]);

    rows.push(["EMERGENCY VEHICLES"]);

    rows.push(["Vehicle Type", "Total"]);

    lastReport.emergencies.forEach(item => {

        rows.push([item.label, item.value]);

    });

    rows.push([]);

    rows.push([
        "Total Emergency Events",
        lastReport.emergencyTotal
    ]);

    rows.push([
        "Total Congestion Alerts",
        lastReport.congestionTotal
    ]);

    rows.push([]);
    rows.push(["DENSITY BY APPROACH"]);
    rows.push(["Approach", "Density", "Average vehicles", "Samples"]);
    lastReport.densityByApproach.forEach(item => rows.push([
        item.approach, item.density_level, item.avg_vehicles, item.samples
    ]));
    rows.push([]);
    rows.push(["SIGNAL TIMING"]);
    rows.push(["Approach", "Mode", "Phases", "Average green seconds"]);
    lastReport.signalSummary.forEach(item => rows.push([
        item.approach, item.mode, item.phases, item.avg_green_seconds
    ]));
    rows.push([]);
    rows.push(["Completed emergency priorities", lastReport.emergencyDuration.completed_events || 0]);
    rows.push(["Average emergency priority seconds", lastReport.emergencyDuration.avg_duration_seconds || 0]);

    const csv = rows.map(row =>

        row.map(value =>

            `"${String(value ?? "").replace(/"/g, '""')}"`

        ).join(",")

    ).join("\r\n");

    const blob = new Blob(

        ["\uFEFF" + csv],

        {
            type: "text/csv;charset=utf-8;"
        }

    );

    const link = document.createElement("a");

    const url = URL.createObjectURL(blob);

    link.href = url;

    link.download =
        `traffic_report_${lastReport.report_type}_${lastReport.end_date}.csv`;

    document.body.appendChild(link);

    link.click();

    document.body.removeChild(link);

    URL.revokeObjectURL(url);

}


// ============================================
// AUTOMATIC THEME UPDATE
// ============================================

function refreshChartTheme() {

    if (!lastReport) {
        return;
    }

    updateChartDefaults();

    drawVehicleChart(lastReport.vehicles);

    drawDensityChart(lastReport.densities);

    drawApproachChart(lastReport.approaches);

    drawEmergencyChart(lastReport.emergencies);

}


// Watch for theme changes on body or html.

const themeObserver = new MutationObserver(() => {

    refreshChartTheme();

});

themeObserver.observe(document.body, {

    attributes: true,

    attributeFilter: ["class", "data-theme"]

});

themeObserver.observe(document.documentElement, {

    attributes: true,

    attributeFilter: ["class", "data-theme"]

});


// ============================================
// INITIAL LOAD
// ============================================

updateChartDefaults();

loadReport();
