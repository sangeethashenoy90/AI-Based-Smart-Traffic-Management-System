/* One client clock derived from the server's signal snapshot and timestamp. */
(function () {
    const roads = ["North", "South", "East", "West"];
    let signal = null;
    let emergency = null;
    let synchronizedAt = 0;

    function sync(nextSignal, nextEmergency) {
        signal = nextSignal || null;
        emergency = nextEmergency || null;
        const timestamp = Number(signal?.updated_at);
        synchronizedAt = Number.isFinite(timestamp) && timestamp > 0
            ? timestamp * 1000
            : Date.now();
        render();
    }

    function elapsedSeconds() {
        return signal ? Math.max(0, (Date.now() - synchronizedAt) / 1000) : 0;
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
            return "Calculating after priority";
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
    }

    window.TrafficSignalClock = { sync, render, remainingSeconds, remainingLabel, waitLabel };
    window.setInterval(render, 200);
})();
