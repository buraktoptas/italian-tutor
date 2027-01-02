// Shared feedback for asynchronous AI requests. No additional API calls.
const STORAGE_PREFIX = "italian-tutor.ai-timing.v1.";
const SAMPLE_LIMIT = 10;
const MIN_SAMPLES = 3;
let active = false;
let hideTimer;

function samples(key) {
    try {
        const values = JSON.parse(localStorage.getItem(STORAGE_PREFIX + key) || "[]");
        return Array.isArray(values)
            ? values.filter(value => Number.isFinite(value) && value >= 1).slice(-SAMPLE_LIMIT)
            : [];
    } catch { return []; }
}

function remember(key, seconds) {
    // Very quick responses (often cached) are not useful estimates.
    if (seconds < 1) return;
    try {
        localStorage.setItem(STORAGE_PREFIX + key,
            JSON.stringify([...samples(key), seconds].slice(-SAMPLE_LIMIT)));
    } catch { /* The indicator still works when storage is disabled. */ }
}

function estimate(key) {
    const values = samples(key).sort((a, b) => a - b);
    if (values.length < MIN_SAMPLES) return null;
    return {
        low: Math.max(1, Math.floor(values[0])),
        high: Math.max(1, Math.ceil(values[values.length - 1])),
    };
}

function getPanel() {
    let panel = document.getElementById("ai-feedback");
    if (panel) return panel;
    panel = document.createElement("aside");
    panel.id = "ai-feedback";
    panel.className = "ai-feedback";
    panel.hidden = true;
    const label = document.createElement("strong");
    label.className = "ai-feedback-label";
    label.setAttribute("role", "status");
    const bar = document.createElement("div");
    bar.className = "ai-feedback-track";
    bar.setAttribute("role", "progressbar");
    bar.setAttribute("aria-label", "Elaborazione in corso");
    const detail = document.createElement("p");
    detail.className = "ai-feedback-detail";
    panel.append(label, bar, detail);
    document.body.appendChild(panel);
    return panel;
}

export async function withAIFeedback(key, title, action) {
    if (active) throw new Error("Un'altra elaborazione è in corso.");
    active = true;
    clearTimeout(hideTimer);
    const panel = getPanel();
    const label = panel.querySelector(".ai-feedback-label");
    const bar = panel.querySelector(".ai-feedback-track");
    const detail = panel.querySelector(".ai-feedback-detail");
    const range = estimate(key);
    const start = performance.now();

    panel.hidden = false;
    panel.dataset.state = "working";
    label.textContent = title;
    bar.hidden = false;

    function tick() {
        const elapsed = Math.floor((performance.now() - start) / 1000);
        const timing = range
            ? elapsed > range.high
                ? "Più tempo del solito; elaborazione in corso."
                : `Durata abituale: ${range.low}–${range.high} s`
            : "Stima disponibile dopo alcune elaborazioni.";
        detail.textContent = `Tempo trascorso: ${elapsed} s · ${timing}`;
    }
    tick();
    const timer = setInterval(tick, 1000);

    try {
        const result = await action();
        const seconds = (performance.now() - start) / 1000;
        remember(key, seconds);
        panel.dataset.state = "success";
        label.textContent = "Elaborazione completata";
        detail.textContent = `Durata: ${Math.round(seconds)} s`;
        return result;
    } catch (error) {
        panel.dataset.state = "error";
        label.textContent = "Elaborazione non riuscita";
        detail.textContent = error?.message || "Riprova più tardi.";
        throw error;
    } finally {
        clearInterval(timer);
        bar.hidden = true;
        active = false;
        hideTimer = setTimeout(() => { panel.hidden = true; },
            panel.dataset.state === "error" ? 6500 : 1700);
    }
}
