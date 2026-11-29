/* One client clock derived from the server's signal snapshot and timestamp. */
(function () {
    const roads = ["North", "South", "East", "West"];
    let signal = null;
    let emergency = null;
    let synchronizedAt = 0;
    let snapshotAgeAtSync = 0;

    function sync(nextSignal, nextEmergency, serverTime, requestStartedAt) {
        signal = nextSignal || null;
        emergency = nextEmergency || null;
        const timestamp = Number(signal?.updated_at);
        const serverSnapshotTime = Number(serverTime);
        const clientNow = performance.now();
        const roundTrip = Number.isFinite(Number(requestStartedAt))
            ? Math.max(0, clientNow - Number(requestStartedAt))
            : 0;
        snapshotAgeAtSync = Number.isFinite(timestamp) && timestamp > 0
            && Number.isFinite(serverSnapshotTime) && serverSnapshotTime > 0
            ? Math.max(0, serverSnapshotTime - timestamp) + roundTrip / 2000
            : 0;
        synchronizedAt = clientNow;
        render();
    }

    function elapsedSeconds() {
        return signal
            ? snapshotAgeAtSync + Math.max(0, (performance.now() - synchronizedAt) / 1000)
            : 0;
    }

    function remainingSeconds() {
        if (!signal || signal.remaining == null || signal.remaining === "") return null;
        const value = Number(signal.remaining);
        return Number.isFinite(value) ? Math.max(0, value - elapsedSeconds()) : null;
    }

    function remainingLabel() {
        if (!signal) return "--";
        if (emergency?.active && signal.phase === "green" && signal.approach === emergency.approach) {
            const elapsed = Math.max(0, Number(emergency.elapsed_seconds) || 0) + elapsedSeconds();
            return `Priority active · ${Math.floor(elapsed)}s elapsed`;
        }
        const remaining = remainingSeconds();
        if (!Number.isFinite(remaining)) return "Calculating";
        if (remaining <= 0) return signal.phase === "green" ? "Transitioning" : "Changing";
        return `${Math.ceil(remaining)}s`;
    }

    function waitLabel(road) {
        if (!signal) return "--";
        if (emergency?.active) {
            if (signal.phase === "green" && signal.approach === emergency.approach && emergency.approach === road) {
                return remainingLabel();
            }
            if (signal.transition_target === road) {
                const priorityWait = Number(signal.waiting_times?.[road]);
                if (!Number.isFinite(priorityWait)) return "Calculating priority";
                const wait = Math.max(0, priorityWait - elapsedSeconds());
                return wait > 0 ? `Emergency green in ${Math.ceil(wait)}s` : "Emergency transition";
            }
            if (signal.phase === "yellow" && signal.approach === road) return `YELLOW · ${remainingLabel()}`;
            return "Pending after priority";
        }
        if (signal.phase === "green" && signal.approach === road) {
            const remaining = remainingLabel();
            return /^\d+s$/.test(remaining) ? `GREEN · ${remaining} remaining` : remaining;
        }
        if (signal.phase === "yellow" && signal.approach === road) {
            const remaining = remainingLabel();
            return remaining.startsWith("YELLOW") ? remaining : `YELLOW · ${remaining}`;
        }
        const wait = Number(signal.waiting_times?.[road]);
        if (!Number.isFinite(wait)) return "Calculating";
        const remaining = Math.max(0, wait - elapsedSeconds());
        return remaining > 0 ? `RED · ${Math.ceil(remaining)}s to green` : "Transitioning";
    }

    function timingWaitLabel(road) {
        if (!signal) return "--";
        if (emergency?.active) return road === emergency.approach ? "Priority" : "After priority";
        if (signal.phase === "green" && signal.approach === road) return "Now";
        const wait = Number(signal.waiting_times?.[road]);
        if (!Number.isFinite(wait)) return "Calculating";
        return `${Math.ceil(Math.max(0, wait - elapsedSeconds()))}s`;
    }

    function render() {
        if (!signal) return;
        const activeLabel = signal.phase === "all_red"
            ? "ALL RED"
            : signal.approach || signal.transition_target || "--";
        ["signal-road", "signal-map-road"].forEach(id => {
            const element = document.getElementById(id);
            if (element) element.textContent = activeLabel;
        });
        const center = document.getElementById("signal-remaining");
        if (center) center.textContent = remainingLabel();
        const duration = document.getElementById("signal-duration");
        const emergencyGreen = emergency?.active && signal.phase === "green" && signal.approach === emergency.approach;
        if (duration) duration.textContent = emergencyGreen ? "Until clear" : signal.duration ?? "--";
        const durationUnit = document.getElementById("signal-duration-unit");
        if (durationUnit) durationUnit.textContent = emergencyGreen ? "" : " sec";
        const durationLabel = emergencyGreen ? "Emergency priority hold"
            : signal.phase === "green" ? "Allocated green duration"
            : signal.phase === "yellow" ? "Yellow clearance duration"
                : signal.phase === "all_red" ? "All-red clearance duration" : "Phase duration";
        ["signal-duration-label", "phase-duration-text"].forEach(id => {
            const element = document.getElementById(id);
            if (element) element.textContent = durationLabel;
        });
        const mode = document.getElementById("signal-mode");
        if (mode) {
            mode.textContent = signal.phase === "all_red" ? "ALL RED"
                : signal.phase === "yellow" ? "CLEARANCE"
                    : String(signal.mode || "--").toUpperCase();
        }
        const next = document.getElementById("signal-next");
        if (next) {
            next.textContent = signal.next_approach
                ? `${emergency?.active ? "AFTER PRIORITY · " : ""}${signal.next_approach} · ${signal.next_density || "measured"} · ${signal.next_priority_score ?? "--"}`
                : (emergency?.active ? "normal turn pending" : "recalculated after round");
        }
        roads.forEach(road => {
            const key = road.toLowerCase();
            const label = waitLabel(road);
            const color = signal.phase === "green" && signal.approach === road ? "GREEN"
                : signal.phase === "yellow" && signal.approach === road ? "YELLOW" : "RED";
            const colorNode = document.getElementById(`timing-${key}-color`);
            if (colorNode) colorNode.textContent = color;
            const lamp = document.getElementById(`timing-${key}-lamp`);
            if (lamp) lamp.className = `timing-lamp ${color.toLowerCase()}`;
            const greenNode = document.getElementById(`timing-${key}-green`);
            if (greenNode) {
                const isGreen = signal.phase === "green" && signal.approach === road;
                greenNode.textContent = emergency?.active && isGreen ? "Until clear"
                    : isGreen && remainingSeconds() != null ? `${Math.ceil(remainingSeconds())}s` : "--";
            }
            const waitNode = document.getElementById(`timing-${key}-wait`);
            if (waitNode) waitNode.textContent = timingWaitLabel(road);
            [`overall-${key}-remaining`, `${key}-remaining`, `ss-${key}-wait`].forEach(id => {
                const element = document.getElementById(id);
                if (element) element.textContent = label;
            });
            const allocation = signal.green_allocations?.[road];
            const allocationLabel = allocation
                ? `${emergency?.active ? "Normal green" : "Green"} allocated ${allocation.duration}s`
                : "Allocated green: Calculating";
            [`overall-${key}-allocation`, `${key}-allocation`, `ss-${key}-allocation`].forEach(id => {
                const element = document.getElementById(id);
                if (element) element.textContent = allocationLabel;
            });
        });
        const emergencySummary = document.getElementById("timing-emergency-summary");
        if (emergencySummary) {
            emergencySummary.textContent = emergency?.active
                ? `${String(emergency.vehicle_type || "Emergency vehicle").toUpperCase()} priority: ${emergency.approach || "Unknown"} approach · ${Math.floor((Number(emergency.elapsed_seconds) || 0) + elapsedSeconds())}s elapsed`
                : "Emergency priority is clear";
        }
    }

    window.TrafficSignalClock = { sync, render, remainingSeconds, remainingLabel, waitLabel };
    window.setInterval(render, 200);
})();
