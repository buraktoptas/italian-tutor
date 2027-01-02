import {
    getAnalysisStatus,
    renderAnalysisPanel,
    setAnalysisView,
} from "./history-analysis.js?v=3";

const sessionList = document.getElementById("session-list");
const historyStatus = document.getElementById("history-status");
const refreshButton = document.getElementById("refresh-button");

const historyListView = document.getElementById(
    "history-list-view"
);

const historyDetailView = document.getElementById(
    "history-detail-view"
);

const historyDetailContent = document.getElementById(
    "history-detail-content"
);

const backToHistory = document.getElementById(
    "back-to-history"
);

let activeHistoryCard = null;

const statusLabels = {
    completed: "Completata",
    interrupted: "Interrotta",
    failed: "Errore",
    in_progress: "In corso",
};

const analysisLabels = {
    pending: "Analisi in attesa",
    processing: "Analisi in corso",
    completed: "Analisi completata",
    failed: "Analisi non riuscita",
};

const modeLabels = {
    free_conversation: "Conversazione libera",
};

const messageStatusLabels = {
    interrupted: "Interrotto",
    incomplete: "Incompleto",
    in_progress: "In corso",
};


function createElement(tag, className, text) {
    const element = document.createElement(tag);

    if (className) {
        element.className = className;
    }

    if (text !== undefined) {
        element.textContent = text;
    }

    return element;
}


function formatDuration(seconds) {
    const total = Math.max(
        0,
        Math.floor(Number(seconds) || 0)
    );

    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const remaining = total % 60;

    const mm = String(minutes).padStart(2, "0");
    const ss = String(remaining).padStart(2, "0");

    if (hours > 0) {
        return `${hours}:${mm}:${ss}`;
    }

    return `${mm}:${ss}`;
}


function formatDate(value) {
    if (!value) {
        return "Data non disponibile";
    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return "Data non disponibile";
    }

    return new Intl.DateTimeFormat("it-IT", {
        day: "numeric",
        month: "long",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
    }).format(date);
}


async function fetchJSON(url) {
    const response = await fetch(url, {
        cache: "no-store",
    });

    if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
    }

    return response.json();
}


function updateStatistics(sessions) {
    const finishedSessions = sessions.filter(
        (session) =>
            session.status !== "in_progress" &&
            Number.isFinite(session.duration_seconds)
    );

    const totalDuration = finishedSessions.reduce(
        (total, session) =>
            total + session.duration_seconds,
        0
    );

    const averageDuration = finishedSessions.length
        ? totalDuration / finishedSessions.length
        : 0;

    document.getElementById(
        "total-sessions"
    ).textContent = sessions.length;

    document.getElementById(
        "total-duration"
    ).textContent = formatDuration(totalDuration);

    document.getElementById(
        "average-duration"
    ).textContent = formatDuration(averageDuration);
}


function createAudioPlayer(session, speaker, label) {
    const container = createElement(
        "div",
        "recording-item"
    );

    const title = createElement(
        "h4",
        null,
        label
    );

    const audio = document.createElement("audio");

    audio.controls = true;
    audio.preload = "none";

    audio.src =
        `/api/sessions/${session.session_id}/audio/${speaker}`;

    const duration = speaker === "user"
        ? session.audio?.user_audio_seconds
        : session.audio?.tutor_audio_seconds;

    const durationLabel = createElement(
        "p",
        "history-muted",
        duration === undefined
            ? "Durata non disponibile"
            : `Durata: ${formatDuration(duration)}`
    );

    const errorLabel = createElement(
        "p",
        "history-error"
    );

    errorLabel.hidden = true;

    audio.addEventListener("error", () => {
        errorLabel.textContent =
            "Registrazione non disponibile.";

        errorLabel.hidden = false;
    });

    audio.addEventListener("play", () => {
        document.querySelectorAll("audio").forEach(
            (otherAudio) => {
                if (otherAudio !== audio) {
                    otherAudio.pause();
                }
            }
        );
    });

    container.append(
        title,
        durationLabel,
        audio,
        errorLabel
    );

    return container;
}


function createTranscriptMessage(message) {
    const isUser = message.speaker === "user";

    const container = createElement(
        "div",
        `message ${isUser ? "user" : "assistant"}`
    );

    const speaker = createElement(
        "span",
        "speaker",
        isUser ? "Tu" : "Tutor"
    );

    const timestamp = createElement(
        "span",
        "message-time",
        formatDuration(message.start_seconds)
    );

    const heading = createElement(
        "div",
        "message-heading"
    );

    heading.append(speaker, timestamp);

    const text = createElement(
        "p",
        null,
        message.text || ""
    );

    container.append(heading, text);

    const status = messageStatusLabels[message.status];

    if (status) {
        container.append(
            createElement(
                "small",
                "history-muted",
                status
            )
        );
    }

    return container;
}


async function loadSessionDetails(sessionId, container) {
    container.replaceChildren(
        createElement(
            "p",
            "history-muted",
            "Caricamento..."
        )
    );

    try {
        const [session, transcript] = await Promise.all([
            fetchJSON(`/api/sessions/${sessionId}`),

            fetchJSON(
                `/api/sessions/${sessionId}/transcript`
            ),
        ]);

        container.replaceChildren();

        const recordingSection = createElement(
            "section",
            "recordings-section"
        );

        recordingSection.append(
            createElement("h3", null, "Registrazioni")
        );

        if (session.status === "in_progress") {
            recordingSection.append(
                createElement(
                    "p",
                    "history-muted",
                    "La registrazione è ancora in corso."
                )
            );
        } else {
            recordingSection.append(
                createAudioPlayer(
                    session,
                    "user",
                    "La tua voce"
                ),

                createAudioPlayer(
                    session,
                    "tutor",
                    "Voce del tutor"
                )
            );
        }

        const transcriptSection = createElement(
            "section",
            "saved-transcript"
        );

        transcriptSection.append(
            createElement("h3", null, "Trascrizione")
        );

        transcriptSection.append(
            createElement(
                "p",
                "history-muted",
                "Trascrizione originale generata durante la conversazione. I tempi sono indicativi."
            )
        );

        if (!transcript.messages.length) {
            transcriptSection.append(
                createElement(
                    "p",
                    "history-muted",
                    "Nessuna trascrizione disponibile."
                )
            );
        } else {
            for (const message of transcript.messages) {
                transcriptSection.append(
                    createTranscriptMessage(message)
                );
            }
        }

        container.append(
            recordingSection,
            transcriptSection
        );

        return true;

    } catch (error) {
        console.error(error);

        container.replaceChildren(
            createElement(
                "p",
                "history-error",
                "Impossibile caricare la conversazione."
            )
        );

        return false;
    }
}


function createSessionCard(session) {
    let currentSession = session;
    let selectedTab = "overview";
    let analysisKey = null;
    let recordingKey = null;

    const card = createElement(
        "article",
        "session-card"
    );

    const heading = createElement(
        "div",
        "session-heading"
    );

    const date = createElement("h3");

    const status = createElement(
        "span",
        "session-status"
    );

    heading.append(date, status);

    const description = createElement(
        "p",
        "history-muted"
    );

    const analysis = createElement(
        "p",
        "analysis-status"
    );

    const detailsButton = createElement(
        "button",
        "details-button",
        "Apri conversazione →"
    );

    detailsButton.type = "button";

    const details = createElement(
        "div",
        "session-details"
    );

    details.hidden = true;

    const detailHeading = createElement(
        "div",
        "history-detail-heading"
    );

    const detailDate = createElement("h2");

    detailDate.tabIndex = -1;

    const detailDescription = createElement(
        "p",
        "history-muted"
    );

    const detailStatus = createElement(
        "p",
        "analysis-status"
    );

    detailStatus.setAttribute(
        "aria-live",
        "polite"
    );

    detailHeading.append(
        detailDate,
        detailDescription,
        detailStatus
    );

    const tabs = createElement(
        "div",
        "history-tabs"
    );

    tabs.setAttribute("role", "group");

    tabs.setAttribute(
        "aria-label",
        "Sezioni della conversazione"
    );

    const tabNames = {
        overview: "Sintesi",
        skills: "Competenze",
        corrections: "Correzioni",
        vocabulary: "Vocabolario",
        goals: "Obiettivi",
        recordings: "Trascrizione",
    };

    const analysisPanel = createElement(
        "div",
        "history-analysis-panel"
    );

    const recordingsPanel = createElement(
        "div",
        "history-recordings-panel"
    );

    recordingsPanel.hidden = true;

    for (const [key, label] of Object.entries(tabNames)) {
        const tab = createElement(
            "button",
            null,
            label
        );

        tab.type = "button";

        tab.dataset.tab = key;

        tab.addEventListener("click", () => {
            selectedTab = key;

            void renderSelectedTab();
        });

        tabs.append(tab);
    }

    details.append(
        detailHeading,
        tabs,
        analysisPanel,
        recordingsPanel
    );

    function pauseAudio() {
        recordingsPanel.querySelectorAll(
            "audio"
        ).forEach(audio => audio.pause());
    }

    async function renderSelectedTab() {
        if (details.hidden) {
            return;
        }

        const showingRecordings = (
            selectedTab === "recordings"
        );

        analysisPanel.hidden = showingRecordings;
        recordingsPanel.hidden = !showingRecordings;

        tabs.querySelectorAll("button").forEach(tab => {
            const active = tab.dataset.tab === selectedTab;

            tab.classList.toggle("active", active);

            tab.setAttribute(
                "aria-pressed",
                String(active)
            );
        });

        if (!showingRecordings) {
            pauseAudio();

            const key = JSON.stringify([
                currentSession.status,
                currentSession.analysis_status,
                currentSession.analysis_version,
                currentSession.analysis_error,
                currentSession.recording_finalized,
                currentSession.duration_seconds,
                currentSession.user_message_count,
            ]);

            if (analysisKey === key) {
                setAnalysisView(
                    analysisPanel.firstElementChild,
                    selectedTab
                );

                return;
            }

            analysisKey = key;

            const content = createElement("div");

            content.dataset.analysisView = selectedTab;

            analysisPanel.replaceChildren(content);

            await renderAnalysisPanel(
                currentSession,
                content,
                loadSessions
            );

            if (
                analysisPanel.firstElementChild === content &&
                selectedTab !== "recordings"
            ) {
                setAnalysisView(
                    content,
                    selectedTab
                );
            }

        } else {
            const key = currentSession.status;

            if (recordingKey === key) {
                return;
            }

            recordingKey = key;

            const content = createElement("div");

            recordingsPanel.replaceChildren(content);

            const loaded = await loadSessionDetails(
                currentSession.session_id,
                content
            );

            if (
                !loaded &&
                recordingKey === key
            ) {
                recordingKey = null;
            }
        }
    }

    function update(newSession) {
        currentSession = newSession;

        const dateLabel = formatDate(
            currentSession.started_at
        );

        date.textContent = dateLabel;

        status.textContent =
            statusLabels[currentSession.status]
            ?? "Stato sconosciuto";

        status.dataset.status =
            currentSession.status;

        const mode =
            modeLabels[currentSession.mode]
            ?? "Conversazione";

        const duration =
            currentSession.duration_seconds == null
                ? "—"
                : formatDuration(
                    currentSession.duration_seconds
                );

        description.textContent =
            `${mode} · ${duration}`;

        const analysisLabel = getAnalysisStatus(
            currentSession
        );

        analysis.textContent = analysisLabel;

        analysis.dataset.status =
            currentSession.analysis_status;

        detailDate.textContent = dateLabel;

        detailDescription.textContent =
            description.textContent;

        detailStatus.textContent = analysisLabel;

        detailStatus.dataset.status =
            currentSession.analysis_status;

        if (
            currentSession.analysis_status === "processing"
        ) {
            detailStatus.textContent +=
                " · Aggiornamento automatico";
        }

        void renderSelectedTab();
    }

    function open() {
        selectedTab = "overview";

        details.hidden = false;

        historyDetailContent.replaceChildren(details);

        detailDate.focus({
            preventScroll: true,
        });

        void renderSelectedTab();
    }

    function close() {
        details.hidden = true;

        pauseAudio();

        details.remove();
    }

    detailsButton.addEventListener("click", () => {
        const url = new URL(window.location.href);

        url.searchParams.set(
            "session",
            currentSession.session_id
        );

        window.history.pushState(
            {
                ...window.history.state,
                italianTutorHistoryDetail: true,
            },
            "",
            url
        );

        syncHistoryRoute();
    });

    card.append(
        heading,
        description,
        analysis,
        detailsButton
    );

    update(session);

    return {
        element: card,
        update,
        open,
        close,
    };
}


const sessionCards = new Map();

function syncHistoryRoute() {
    const sessionId = new URLSearchParams(
        window.location.search
    ).get("session");

    const target = sessionId
        ? sessionCards.get(sessionId)
        : null;

    if (!target) {
        const wasOpen = activeHistoryCard !== null;

        if (activeHistoryCard) {
            activeHistoryCard.close();
            activeHistoryCard = null;
        }

        historyDetailView.hidden = true;
        historyListView.hidden = false;

        historyDetailContent.replaceChildren();

        if (sessionId) {
            historyStatus.hidden = false;

            historyStatus.textContent =
                "Conversazione non trovata.";
        }

        if (wasOpen) {
            window.scrollTo(0, 0);
        }

        return;
    }

    if (activeHistoryCard === target) {
        return;
    }

    if (activeHistoryCard) {
        activeHistoryCard.close();
    }

    activeHistoryCard = target;

    historyListView.hidden = true;
    historyDetailView.hidden = false;

    target.open();

    window.scrollTo(0, 0);
}


function returnToHistory() {
    if (
        window.history.state?.italianTutorHistoryDetail
    ) {
        window.history.back();

        return;
    }

    const url = new URL(window.location.href);

    url.searchParams.delete("session");

    window.history.replaceState(
        window.history.state,
        "",
        url
    );

    syncHistoryRoute();
}

let loadingSessions = false;


async function loadSessions() {
    if (loadingSessions) {
        return;
    }

    loadingSessions = true;

    refreshButton.disabled = true;

    if (!sessionCards.size) {
        historyStatus.hidden = false;

        historyStatus.textContent =
            "Caricamento...";
    }

    try {
        const data = await fetchJSON(
            "/api/sessions"
        );

        updateStatistics(data.sessions);

        if (!data.sessions.length) {
            sessionList.replaceChildren();
            sessionCards.clear();

            historyStatus.hidden = false;

            historyStatus.textContent =
                "Non hai ancora conversazioni salvate.";

            syncHistoryRoute();

            return;
        }

        historyStatus.hidden = true;

        const existingIds = new Set(
            data.sessions.map(
                session => session.session_id
            )
        );

        for (const [id, card] of sessionCards) {
            if (!existingIds.has(id)) {
                card.element.remove();
                sessionCards.delete(id);
            }
        }

        data.sessions.forEach((session, index) => {
            const id = session.session_id;

            let card = sessionCards.get(id);

            if (!card) {
                card = createSessionCard(
                    session
                );

                sessionCards.set(id, card);

            } else {
                card.update(session);
            }

            const currentElement = (
                sessionList.children[index]
            );

            if (currentElement !== card.element) {
                sessionList.insertBefore(
                    card.element,
                    currentElement ?? null
                );
            }
        });
        syncHistoryRoute();
    } catch (error) {
        console.error(error);

        historyStatus.hidden = false;

        historyStatus.textContent =
            "Impossibile aggiornare la cronologia.";

    } finally {
        loadingSessions = false;

        refreshButton.disabled = false;
    }
}


refreshButton.addEventListener(
    "click",
    loadSessions
);

backToHistory.addEventListener(
    "click",
    returnToHistory
);

window.addEventListener(
    "popstate",
    syncHistoryRoute
);

window.addEventListener(
    "pageshow",
    loadSessions
);

document.addEventListener(
    "visibilitychange",
    () => {
        if (!document.hidden) {
            loadSessions();
        }
    }
);

setInterval(
    () => {
        if (!document.hidden) {
            loadSessions();
        }
    },
    10000
);

void loadSessions();