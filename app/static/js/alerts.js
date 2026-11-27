function severityClass(severity) {

    const normalized = String(severity || "").toLowerCase();

    if (normalized === "critical") {
        return "severity-critical";
    }

    if (normalized === "high") {
        return "severity-high";
    }

    return "severity-medium";
}


async function loadAlerts(alertType, containerId) {

    const container = document.getElementById(containerId);

    try {

        const requestType = alertType === "congestion" ? "all" : alertType;
        const response = await fetch(`/api/alerts/${requestType}`);

        if (!response.ok) {
            throw new Error("Failed to fetch alerts");
        }

        const allAlerts = await response.json();
        const alerts = alertType === "congestion"
            ? allAlerts.filter(alert => ["congestion", "predicted_congestion"].includes(alert.alert_type))
            : allAlerts.filter(alert => alert.alert_type === alertType);

        container.innerHTML = "";

        if (alerts.length === 0) {
            container.innerHTML = `<p class="alert-empty">No ${alertType} alerts found.</p>`;
            return;
        }

        alerts.forEach(alert => {

            const card = document.createElement("div");

            card.className = `alert-card ${severityClass(alert.severity)}`;

            const title = document.createElement("h3");
            title.textContent = String(alert.alert_type || "Alert").toUpperCase();
            card.appendChild(title);

            [
                ["Severity", alert.severity || "--"],
                ["Approach", alert.approach || "N/A"],
                ["Details", alert.details || "--"],
                ["Time", alert.created_at || "--"]
            ].forEach(([label, value]) => {
                const detail = document.createElement("p");
                const strong = document.createElement("strong");
                strong.textContent = `${label}: `;
                detail.append(strong, document.createTextNode(value));
                card.appendChild(detail);
            });

            container.appendChild(card);
        });

    } catch (error) {

        console.error("Alert loading error:", error);
        container.innerHTML = `<p class="alert-empty">Unable to load alerts.</p>`;
    }
}


function updateAlerts() {
    loadAlerts("emergency", "emergency-alerts");
    loadAlerts("congestion", "congestion-alerts");
}


updateAlerts();

setInterval(updateAlerts, 5000);

// =====================================
// ALERT CATEGORY FILTER
// =====================================

function showAlertCategory(category) {

    const emergencySection = document.getElementById("emergency-section");
    const congestionSection = document.getElementById("congestion-section");

    const emergencyBtn = document.getElementById("emergency-btn");
    const congestionBtn = document.getElementById("congestion-btn");

    if (category === "emergency") {

        emergencySection.hidden = false;
        congestionSection.hidden = true;

        emergencyBtn.classList.add("active");
        congestionBtn.classList.remove("active");
        emergencyBtn.setAttribute("aria-selected", "true");
        congestionBtn.setAttribute("aria-selected", "false");

    } else {

        emergencySection.hidden = true;
        congestionSection.hidden = false;

        congestionBtn.classList.add("active");
        emergencyBtn.classList.remove("active");
        emergencyBtn.setAttribute("aria-selected", "false");
        congestionBtn.setAttribute("aria-selected", "true");

    }
}
