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

        const response = await fetch(`/api/alerts/${alertType}`);

        if (!response.ok) {
            throw new Error("Failed to fetch alerts");
        }

        const alerts = await response.json();

        container.innerHTML = "";

        if (alerts.length === 0) {
            container.innerHTML = `<p class="alert-empty">No ${alertType} alerts found.</p>`;
            return;
        }

        alerts.forEach(alert => {

            const card = document.createElement("div");

            card.className = `alert-card ${severityClass(alert.severity)}`;

            card.innerHTML = `
                <h3>${(alert.alert_type || "").toUpperCase()}</h3>
                <p><strong>Severity:</strong> ${alert.severity || "--"}</p>
                <p><strong>Approach:</strong> ${alert.approach || "N/A"}</p>
                <p><strong>Details:</strong> ${alert.details || "--"}</p>
                <p><strong>Time:</strong> ${alert.created_at || "--"}</p>
            `;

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

        emergencySection.style.display = "block";
        congestionSection.style.display = "none";

        emergencyBtn.classList.add("active");
        congestionBtn.classList.remove("active");

    } else {

        emergencySection.style.display = "none";
        congestionSection.style.display = "block";

        congestionBtn.classList.add("active");
        emergencyBtn.classList.remove("active");

    }
}