let csrfToken = "";
let effectiveCameras = {};

const byName = name => document.querySelector(`[name="${name}"]`);
const numeric = name => Number(byName(name).value);

function setMessage(message, kind = "") {
    const element = document.getElementById("admin-message");
    element.textContent = message;
    element.className = `admin-message ${kind}`;
}

function renderCameraSettings(config) {
    const root = document.getElementById("camera-settings");
    root.replaceChildren();
    ["North", "South", "East", "West"].forEach(approach => {
        const camera = config.cameras?.[approach] || effectiveCameras[approach] || {};
        const card = document.createElement("article");
        card.className = "camera-setting-card";
        const heading = document.createElement("h3");
        heading.textContent = approach;
        const sourceLabel = document.createElement("label");
        sourceLabel.textContent = "Local video path or camera index";
        const source = document.createElement("input");
        source.type = "text";
        source.maxLength = 300;
        source.dataset.field = "source";
        source.value = camera.source || effectiveCameras[approach]?.source || "";
        sourceLabel.appendChild(source);
        const lineLabel = document.createElement("label");
        lineLabel.textContent = "Count line (0–1 image height)";
        const line = document.createElement("input");
        line.type = "number";
        line.min = "0.05";
        line.max = "0.95";
        line.step = "0.01";
        line.dataset.field = "count_line_y";
        line.value = camera.count_line_y ?? effectiveCameras[approach]?.count_line_y ?? 0.72;
        lineLabel.appendChild(line);
        const lanesLabel = document.createElement("label");
        lanesLabel.textContent = "Lane polygons (JSON object)";
        const lanes = document.createElement("textarea");
        lanes.rows = 5;
        lanes.dataset.field = "lanes";
        lanes.value = JSON.stringify(camera.lanes || effectiveCameras[approach]?.lanes || {}, null, 2);
        lanesLabel.appendChild(lanes);
        card.append(heading, sourceLabel, lineLabel, lanesLabel);
        root.appendChild(card);
    });
}

function populate(config) {
    byName("low_max").value = config.density_thresholds.low_max;
    byName("medium_max").value = config.density_thresholds.medium_max;
    byName("min_green_seconds").value = config.signal.min_green_seconds;
    byName("max_green_seconds").value = config.signal.max_green_seconds;
    byName("yellow_seconds").value = config.signal.yellow_seconds;
    byName("all_red_seconds").value = config.signal.all_red_seconds;
    byName("green_low").value = config.signal.green_seconds.Low;
    byName("green_medium").value = config.signal.green_seconds.Medium;
    byName("green_high").value = config.signal.green_seconds.High;
    byName("queue_bonus").value = config.signal.queue_bonus_seconds_per_vehicle;
    byName("max_wait").value = config.signal.max_wait_seconds;
    byName("history_days").value = config.prediction.history_days;
    byName("min_sample_days").value = config.prediction.min_sample_days;
    byName("horizon_hours").value = config.prediction.horizon_hours;
    renderCameraSettings(config);
}

function readConfig() {
    const cameras = {};
    document.querySelectorAll(".camera-setting-card").forEach(card => {
        const approach = card.querySelector("h3").textContent;
        const get = field => card.querySelector(`[data-field="${field}"]`);
        let lanes;
        try {
            lanes = JSON.parse(get("lanes").value);
        } catch {
            throw new Error(`${approach}: lane polygons must be valid JSON.`);
        }
        cameras[approach] = {
            source: get("source").value.trim(),
            count_line_y: Number(get("count_line_y").value),
            lanes
        };
    });
    return {
        density_thresholds: { low_max: numeric("low_max"), medium_max: numeric("medium_max") },
        signal: {
            min_green_seconds: numeric("min_green_seconds"),
            max_green_seconds: numeric("max_green_seconds"),
            yellow_seconds: numeric("yellow_seconds"),
            all_red_seconds: numeric("all_red_seconds"),
            green_seconds: { Low: numeric("green_low"), Medium: numeric("green_medium"), High: numeric("green_high") },
            queue_bonus_seconds_per_vehicle: numeric("queue_bonus"),
            max_wait_seconds: numeric("max_wait")
        },
        prediction: {
            history_days: numeric("history_days"),
            min_sample_days: numeric("min_sample_days"),
            horizon_hours: numeric("horizon_hours")
        },
        cameras
    };
}

async function loadConfig() {
    const response = await fetch("/api/admin/config", { cache: "no-store" });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Unable to load settings.");
    csrfToken = data.csrf_token;
    effectiveCameras = data.effective_cameras;
    populate(data.config);
}

document.getElementById("config-form").addEventListener("submit", async event => {
    event.preventDefault();
    try {
        setMessage("Validating and saving settings…");
        const response = await fetch("/api/admin/config", {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
            body: JSON.stringify(readConfig())
        });
        const data = await response.json();
        if (!response.ok) throw new Error((data.errors || [data.error || "Settings were rejected."]).join(" "));
        effectiveCameras = data.effective_cameras || effectiveCameras;
        populate(data.config);
        setMessage(data.message, "success");
        document.getElementById("restart-note").textContent = data.source_changed
            ? "Camera feeds are switching to the saved sources."
            : "Camera and timing settings are active.";
    } catch (error) {
        setMessage(error.message, "error");
    }
});

loadConfig().catch(error => setMessage(error.message, "error"));
