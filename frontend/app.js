import { AudioManager } from "./audio.js";


const startButton = document.getElementById("start-button");
const stopButton = document.getElementById("stop-button");
const statusText = document.getElementById("status");
const timerText = document.getElementById("timer");
const transcript = document.getElementById("transcript");
const usageText = document.getElementById("usage");
const voiceIndicator = document.getElementById("voice-indicator");
const connectionFeedback = document.getElementById(
    "connection-feedback"
);

const connectionDetail = document.getElementById(
    "connection-detail"
);

const audio = new AudioManager();

let socket = null;
let connected = false;
let timer = null;
let startTime = null;
let stopping = false;
let maxSessionSeconds = 1800;
let connectionTimer = null;
let connectionStartedAt = null;
const currentMessages = {
    user: null,
    assistant: null,
};


function setStatus(text, active = false) {
    statusText.textContent = text;
    voiceIndicator.classList.toggle("active", active);
}

function hideConnectionFeedback() {
    clearInterval(connectionTimer);

    connectionTimer = null;
    connectionStartedAt = null;

    connectionFeedback.hidden = true;
    connectionDetail.textContent = "";
}


function showConnectionFeedback(stage = "connection") {
    hideConnectionFeedback();

    connectionStartedAt = performance.now();

    connectionFeedback.hidden = false;

    function updateConnectionFeedback() {
        const elapsed = Math.floor(
            (performance.now() - connectionStartedAt)
            / 1000
        );

        let message;

        if (stage === "microphone") {
            message =
                "In attesa dell'accesso al microfono.";

        } else if (elapsed < 10) {
            message =
                "Preparazione della conversazione...";

        } else if (elapsed < 30) {
            message =
                "Connessione al tutor in corso...";

        } else {
            message =
                "La connessione richiede più tempo del previsto.";
        }

        connectionDetail.textContent =
            `${message} · ${elapsed} s`;
    }

    updateConnectionFeedback();

    connectionTimer = setInterval(
        updateConnectionFeedback,
        1000
    );
}


function formatDuration(seconds) {
    seconds = Math.max(0, Math.floor(seconds));

    const minutes = Math.floor(seconds / 60);
    const remaining = seconds % 60;

    return (
        `${String(minutes).padStart(2, "0")}:` +
        `${String(remaining).padStart(2, "0")}`
    );
}


function updateTimer() {
    const elapsed = Math.floor(
        (Date.now() - startTime) / 1000
    );

    timerText.textContent = formatDuration(elapsed);

    if (elapsed >= maxSessionSeconds) {
        stopConversation("Durata massima raggiunta");
    }
}


function updateQuota(data) {
    const setText = (id, value) => {
        document.getElementById(id).textContent = value;
    };

    maxSessionSeconds =
        data.session_seconds +
        data.remaining_session_seconds;

    setText(
        "remaining-session",
        formatDuration(data.remaining_session_seconds)
    );

    setText(
        "remaining-requests",
        `${data.remaining_requests} / ${data.limits.rpd}`
    );

    setText(
        "audio-tpm",
        data.estimated_audio_tpm.toLocaleString("it-IT")
    );

    setText(
        "daily-conversation",
        formatDuration(data.daily_conversation_seconds)
    );

    const tpmPercent = data.tpm_ratio * 100;
    const rpdPercent = data.rpd_ratio * 100;

    document.getElementById("tpm-progress").value =
        Math.min(tpmPercent, 100);

    document.getElementById("rpd-progress").value =
        Math.min(rpdPercent, 100);

    setText(
        "tpm-label",
        `Token audio stimati: ${
            data.estimated_audio_tpm.toLocaleString("it-IT")
        } / ${
            data.limits.tpm.toLocaleString("it-IT")
        } (${tpmPercent.toFixed(1)}%)`
    );

    setText(
        "rpd-label",
        `Richieste giornaliere: ${
            data.requests_today
        } / ${
            data.limits.rpd
        } (${rpdPercent.toFixed(1)}%)`
    );

    const goalSeconds = data.daily_goal_minutes * 60;

    const goalPercent =
        data.daily_conversation_seconds /
        goalSeconds * 100;

    document.getElementById("goal-progress").value =
        Math.min(goalPercent, 100);

    setText(
        "goal-label",
        `Obiettivo giornaliero: ${
            formatDuration(data.daily_conversation_seconds)
        } / ${
            formatDuration(goalSeconds)
        } (${Math.round(goalPercent)}%)`
    );

    setText(
        "daily-capacity",
        `Capacità teorica residua: fino a ${
            data.estimated_daily_minutes.toLocaleString("it-IT")
        } min, non garantiti.`
    );

    const statuses = {
        normal: "Utilizzo nella norma",
        warning: "Attenzione: utilizzo elevato",
        critical: "Utilizzo vicino al limite",
        protection: "Limite quasi raggiunto",
    };

    const status = document.getElementById("quota-status");

    status.textContent =
        statuses[data.status] ?? "Stato non disponibile";

    status.dataset.level = data.status;
}


async function loadQuota() {
    try {
        const response = await fetch("/api/usage", {
            cache: "no-store",
        });

        if (!response.ok) {
            throw new Error("Quota request failed");
        }

        const data = await response.json();

        updateQuota(data);

    } catch (error) {
        console.error("Quota error:", error);

        document.getElementById(
            "quota-status"
        ).textContent = "Dati non disponibili";
    }
}


function addTranscription(speaker, text) {
    if (!text || !(speaker in currentMessages)) {
        return;
    }

    if (!currentMessages[speaker]) {
        const message = document.createElement("div");
        message.className = `message ${speaker}`;

        const label = document.createElement("span");
        label.className = "speaker";
        label.textContent = speaker === "user" ? "Tu" : "Tutor";

        const content = document.createElement("p");

        message.append(label, content);
        transcript.appendChild(message);

        currentMessages[speaker] = content;
    }

    currentMessages[speaker].textContent += text;

    transcript.scrollTop = transcript.scrollHeight;
}


function finishTurn() {
    currentMessages.user = null;
    currentMessages.assistant = null;
}


function handleMessage(event) {
    if (event.data instanceof ArrayBuffer) {
        audio.play(event.data);
        setStatus("Il tutor sta parlando...", true);
        return;
    }

    const message = JSON.parse(event.data);

    switch (message.type) {
        case "connected":
            hideConnectionFeedback();

            if (connected) {
                break;
            }

            connected = true;

            startTime = Date.now();

            timer = setInterval(updateTimer, 1000);

            setStatus("Conversazione in corso", true);

            stopButton.disabled = false;
            break;

        case "transcription":
            addTranscription(
                message.speaker,
                message.text
            );
            break;

        case "interrupted":
            audio.interrupt();
            finishTurn();
            setStatus("Ti ascolto...", true);
            break;

        case "turn_complete":
            finishTurn();
            setStatus("Tocca a te", true);
            break;

        case "usage":
            usageText.textContent =
                `Ultimi token riportati: ${
                    message.data.total_token_count
                        ?.toLocaleString("it-IT") ?? "—"
                }`;

            console.log("Gemini usage:", message.data);
            break;

        case "quota":
            updateQuota(message.data);
            break;

        case "error":
            stopConversation(message.message);
            break;
    }
}


async function startConversation() {
    startButton.disabled = true;
    stopButton.disabled = true;

    transcript.replaceChildren();
    finishTurn();

    timerText.textContent = "00:00";
    usageText.textContent = "";

    setStatus("Accesso al microfono...");

    showConnectionFeedback("microphone");

    try {
        await audio.start((data) => {
            if (
                connected &&
                socket?.readyState === WebSocket.OPEN
            ) {
                socket.send(data);
            }
        });

        const protocol = location.protocol === "https:"
            ? "wss:"
            : "ws:";

        const connection = new WebSocket(
            `${protocol}//${location.host}/ws/conversation`
        );

        socket = connection;
        connection.binaryType = "arraybuffer";

        setStatus("Connessione al tutor...");

        showConnectionFeedback("connection");

        connection.onmessage = (event) => {
            if (socket === connection) {
                handleMessage(event);
            }
        };

        connection.onerror = () => {
            if (socket === connection) {
                stopConversation("Errore di connessione");
            }
        };

        connection.onclose = () => {
            if (socket === connection) {
                stopConversation("Connessione terminata");
            }
        };

    } catch (error) {
        console.error(error);

        await stopConversation(
            "Impossibile avviare la conversazione"
        );
    }
}


async function stopConversation(
    message = "Conversazione terminata"
) {
    if (stopping) {
        return;
    }

    stopping = true;
    connected = false;
    hideConnectionFeedback();
    
    startButton.disabled = true;
    stopButton.disabled = true;

    clearInterval(timer);
    timer = null;

    const connection = socket;
    socket = null;

    try {
        if (connection?.readyState === WebSocket.OPEN) {
            connection.send("stop");
        }

        connection?.close();

        await audio.stop();

    } finally {
        finishTurn();
        setStatus(message);

        stopping = false;
        startButton.disabled = false;

        setTimeout(loadQuota, 1000);
    }
}


startButton.addEventListener(
    "click",
    startConversation
);

stopButton.addEventListener(
    "click",
    () => stopConversation()
);


loadQuota();