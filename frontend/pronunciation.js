import { AudioManager } from "./audio.js";
import { withAIFeedback } from "./ai-feedback.js";

const SAMPLE_RATE = 16000;
const MAX_RECORDING_SECONDS = 15;
const MAX_SAMPLES = SAMPLE_RATE * MAX_RECORDING_SECONDS;
const MAX_BATCH_SIZE = 5;

const DEFAULT_WORDS = [
    "sbagliare",
    "famiglia",
    "aglio",
    "scegliere",
    "figlio",
];


const elements = {
    word: document.getElementById("reference-word"),
    wordDisplay: document.getElementById("word-display"),
    suggestions: document.getElementById("suggested-words"),

    listen: document.getElementById("listen-button"),
    voiceStatus: document.getElementById("voice-status"),

    record: document.getElementById("record-button"),
    stop: document.getElementById("stop-button"),
    timer: document.getElementById("recording-timer"),
    recordingStatus: document.getElementById("recording-status"),
    indicator: document.getElementById("recording-indicator"),

    previewSection: document.getElementById("preview-section"),
    preview: document.getElementById("recording-preview"),
    save: document.getElementById("save-button"),
    discard: document.getElementById("discard-button"),

    memoryTopics: document.getElementById("memory-topics"),

    practiceCount: document.getElementById("practice-count"),
    assessedCount: document.getElementById("assessed-count"),
    pendingCount: document.getElementById("pending-count"),
    topicCount: document.getElementById("topic-count"),

    refresh: document.getElementById("refresh-button"),
    selectionCount: document.getElementById("selection-count"),
    clearSelection: document.getElementById(
        "clear-selection-button"
    ),
    review: document.getElementById("review-button"),
    actionStatus: document.getElementById("action-status"),
    attemptList: document.getElementById("attempt-list"),

    resultsSection: document.getElementById("results-section"),
    reviewUsage: document.getElementById("review-usage"),
    reviewResults: document.getElementById("review-results"),
};


const audio = new AudioManager();

let attempts = [];
let memory = null;

const selectedIds = new Set();
const wordTopics = new Map();

let busy = false;
let recording = false;
let recordingTimer = null;
let recordingStartedAt = 0;

let chunks = [];
let sampleCount = 0;

let recordingBlob = null;
let recordingUrl = null;
let recordingTask = null;

let playback = null;

let guidedTraining = null;

const guidedElements = {
    start: document.getElementById("guided-start"),
    cancel: document.getElementById("guided-cancel"),
    progress: document.getElementById("guided-progress"),
    status: document.getElementById("guided-status"),
    progressBar: document.getElementById(
        "guided-progress-bar"
    ),
    wordList: document.getElementById(
        "guided-word-list"
    ),
};

function createElement(tag, text = null, className = null) {
    const element = document.createElement(tag);

    if (text !== null) {
        element.textContent = text;
    }

    if (className) {
        element.className = className;
    }

    return element;
}


function createButton(text, callback) {
    const button = createElement(
        "button",
        text,
        "button secondary"
    );

    button.addEventListener("click", callback);

    return button;
}


function setActionStatus(message, type = "") {
    elements.actionStatus.textContent = message;
    elements.actionStatus.className = type;
}


function setRecordingStatus(message) {
    elements.recordingStatus.textContent = message;
}


function setBusy(value) {
    busy = value;
    updateControls();
}


function updateControls() {
    const locked = busy || recording;
    const hasPreview = recordingBlob !== null;

    elements.word.disabled = locked || hasPreview;

    elements.record.disabled = locked || hasPreview;

    elements.stop.disabled = !recording || busy;

    elements.save.disabled = locked || !hasPreview;

    elements.discard.disabled = locked || !hasPreview;

    elements.listen.disabled = (
        locked ||
        !getItalianVoice()
    );

    elements.refresh.disabled = locked;

    elements.clearSelection.disabled = (
        locked ||
        selectedIds.size === 0
    );

    elements.review.disabled = (
        locked ||
        selectedIds.size === 0
    );

    elements.selectionCount.textContent =
        `${selectedIds.size} / ${MAX_BATCH_SIZE} selezionate`;

    elements.review.textContent = selectedIds.size > 1
        ? `Valuta ${selectedIds.size} registrazioni`
        : "Valuta";

    document.querySelectorAll(".word-chip").forEach(
        (button) => {
            button.disabled = locked || hasPreview;
        }
    );

    elements.attemptList.querySelectorAll(
        "input[type='checkbox']"
    ).forEach((checkbox) => {
        checkbox.disabled = (
            locked ||
            (
                selectedIds.size >= MAX_BATCH_SIZE &&
                !checkbox.checked
            )
        );
    });

    elements.attemptList.querySelectorAll(
        "button"
    ).forEach((button) => {
        button.disabled = locked;
    });
    updateGuidedControls();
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


function formatDate(value) {
    return new Date(value).toLocaleString("it-IT");
}


async function request(path, options = {}) {
    const response = await fetch(
        `/api/spoken${path}`,
        {
            cache: "no-store",
            ...options,
        }
    );

    const data = await response.json();

    if (!response.ok) {
        const detail = data.detail;

        let message = `Errore HTTP ${response.status}`;

        if (typeof detail === "string") {
            message = detail;

        } else if (detail?.message) {
            message = detail.message;

        } else if (Array.isArray(detail)) {
            message = detail.map(
                (item) => item.msg
            ).join("; ");
        }

        throw new Error(message);
    }

    return data;
}


function post(path, data) {
    return request(path, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify(data),
    });
}


function getItalianVoice() {
    if (!("speechSynthesis" in window)) {
        return null;
    }

    const voices = window.speechSynthesis.getVoices();

    const italianVoices = voices.filter(
        (voice) =>
            voice.lang.toLowerCase().startsWith("it")
    );

    return (
        italianVoices.find(
            (voice) =>
                voice.localService &&
                voice.lang.toLowerCase() === "it-it"
        ) ??
        italianVoices.find(
            (voice) => voice.localService
        ) ??
        italianVoices.find(
            (voice) =>
                voice.lang.toLowerCase() === "it-it"
        ) ??
        italianVoices[0] ??
        null
    );
}


function updateVoiceStatus() {
    const voice = getItalianVoice();

    if (!voice) {
        elements.voiceStatus.textContent =
            "Nessuna voce italiana disponibile.";

    } else {
        const voiceType = voice.localService
            ? "Voce locale"
            : "Voce online";

        elements.voiceStatus.textContent =
            `${voiceType}: ${voice.name} · Nessun token Gemini`;
    }

    updateControls();
}


function stopPlayback() {
    if ("speechSynthesis" in window) {
        window.speechSynthesis.cancel();
    }

    elements.preview.pause();

    if (playback) {
        playback.pause();
        playback = null;
    }
}


function speakWord() {
    const word = elements.word.value.trim();
    const voice = getItalianVoice();

    if (!word || !voice || busy || recording) {
        return;
    }

    stopPlayback();

    const utterance = new SpeechSynthesisUtterance(word);

    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterance.rate = 0.85;
    utterance.pitch = 1;

    utterance.onerror = (event) => {
        if (
            event.error !== "interrupted" &&
            event.error !== "canceled"
        ) {
            elements.voiceStatus.textContent =
                "Impossibile riprodurre la voce italiana.";
        }
    };

    window.speechSynthesis.speak(utterance);
}


// ---------------------------------------------------------
// PRONUNCIATION MEMORY
// ---------------------------------------------------------

function selectWord(word) {
    if (busy || recording || recordingBlob) {
        return;
    }

    elements.word.value = word;
    elements.wordDisplay.textContent = word;
}


function renderSuggestions() {
    elements.suggestions.replaceChildren();
    elements.memoryTopics.replaceChildren();

    wordTopics.clear();

    const topics = memory?.topics ?? [];
    const suggestedWords = new Set();

    for (const topic of topics) {
        const card = createElement(
            "article",
            null,
            "topic-card"
        );

        card.appendChild(
            createElement("h3", topic.topic_name)
        );

        if (topic.target_sounds?.length) {
            card.appendChild(
                createElement(
                    "p",
                    `Suoni: ${topic.target_sounds.join(", ")}`,
                    "muted"
                )
            );
        }

        const findingCount =
            topic.conversation_findings +
            topic.exercise_findings;

        card.appendChild(
            createElement(
                "p",
                `${findingCount} osservazioni precedenti`,
                "small muted"
            )
        );

        const wordList = createElement(
            "div",
            null,
            "word-list"
        );

        for (const word of topic.words ?? []) {
            suggestedWords.add(word);

            const key = word.toLowerCase();

            if (!wordTopics.has(key)) {
                wordTopics.set(key, topic.topic_id);

            } else if (
                wordTopics.get(key) !== topic.topic_id
            ) {
                // A word may belong to multiple topics.
                wordTopics.set(key, null);
            }

            const button = createElement(
                "button",
                word,
                "word-chip"
            );

            button.addEventListener(
                "click",
                () => selectWord(word)
            );

            wordList.appendChild(button);
        }

        card.appendChild(wordList);

        elements.memoryTopics.appendChild(card);
    }

    if (suggestedWords.size === 0) {
        elements.memoryTopics.appendChild(
            createElement(
                "p",
                "Inizia con queste parole.",
                "muted"
            )
        );

        const wordList = createElement(
            "div",
            null,
            "word-list"
        );

        for (const word of DEFAULT_WORDS) {
            suggestedWords.add(word);

            const button = createElement(
                "button",
                word,
                "word-chip"
            );

            button.addEventListener(
                "click",
                () => selectWord(word)
            );

            wordList.appendChild(button);
        }

        elements.memoryTopics.appendChild(wordList);
    }

    for (const word of suggestedWords) {
        const option = document.createElement("option");

        option.value = word;

        elements.suggestions.appendChild(option);
    }

    updateControls();
}


async function loadMemory() {
    memory = await request("/memory");

    elements.practiceCount.textContent =
        memory.practice_attempt_count;

    elements.assessedCount.textContent =
        memory.assessed_practice_count;

    elements.pendingCount.textContent =
        memory.pending_practice_count;

    elements.topicCount.textContent =
        memory.topics.length;

    renderSuggestions();

    if (memory.warnings?.length) {
        console.warn(
            "Pronunciation memory warnings:",
            memory.warnings
        );
    }
}


// ---------------------------------------------------------
// PCM TO WAV
// ---------------------------------------------------------

function createWavBlob(audioChunks, totalSamples) {
    const dataSize = totalSamples * 2;

    const buffer = new ArrayBuffer(
        44 + dataSize
    );

    const view = new DataView(buffer);

    function writeString(offset, value) {
        for (let i = 0; i < value.length; i++) {
            view.setUint8(
                offset + i,
                value.charCodeAt(i)
            );
        }
    }

    writeString(0, "RIFF");
    view.setUint32(4, 36 + dataSize, true);

    writeString(8, "WAVE");
    writeString(12, "fmt ");

    view.setUint32(16, 16, true);

    // PCM format
    view.setUint16(20, 1, true);

    // Mono
    view.setUint16(22, 1, true);

    view.setUint32(24, SAMPLE_RATE, true);

    // Byte rate
    view.setUint32(28, SAMPLE_RATE * 2, true);

    // Block alignment
    view.setUint16(32, 2, true);

    // Bits per sample
    view.setUint16(34, 16, true);

    writeString(36, "data");

    view.setUint32(40, dataSize, true);

    let offset = 44;

    for (const chunk of audioChunks) {
        for (const sample of chunk) {
            view.setInt16(
                offset,
                sample,
                true
            );

            offset += 2;
        }
    }

    return new Blob(
        [buffer],
        {
            type: "audio/wav",
        }
    );
}


async function blobToBase64(blob) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();

        reader.onload = () => {
            const result = String(reader.result);

            resolve(
                result.substring(
                    result.indexOf(",") + 1
                )
            );
        };

        reader.onerror = reject;

        reader.readAsDataURL(blob);
    });
}


// ---------------------------------------------------------
// RECORDING
// ---------------------------------------------------------

function collectAudio(data) {
    if (!recording) {
        return;
    }

    const samples = new Int16Array(data);

    const remaining = MAX_SAMPLES - sampleCount;

    if (remaining <= 0) {
        return;
    }

    const accepted = samples.slice(
        0,
        remaining
    );

    chunks.push(accepted);

    sampleCount += accepted.length;

    if (sampleCount >= MAX_SAMPLES) {
        void stopRecording();
    }
}


function updateRecordingTimer() {
    const elapsed = (
        Date.now() - recordingStartedAt
    ) / 1000;

    elements.timer.textContent = formatDuration(
        Math.min(
            elapsed,
            MAX_RECORDING_SECONDS
        )
    );

    if (elapsed >= MAX_RECORDING_SECONDS) {
        void stopRecording();
    }
}


async function startRecording() {
    if (busy || recording || recordingBlob) {
        return;
    }

    const word = elements.word.value.trim();

    if (!word) {
        setRecordingStatus(
            "Inserisci una parola."
        );

        return;
    }

    stopPlayback();

    setBusy(true);

    chunks = [];
    sampleCount = 0;

    recordingTask = {
        exercise_type: "pronunciation",
        prompt_it: "Ripeti la parola o espressione.",
        instruction_tr: (
            "Kelimeyi veya ifadeyi doğal şekilde "
            + "tekrar et."
        ),
        reference_text_it: word,
        topic_id: (
            wordTopics.get(
                word.toLowerCase()
            ) ?? null
        ),
    };

    elements.timer.textContent = "00:00";

    setRecordingStatus(
        "Accesso al microfono..."
    );

    try {
        await audio.start(collectAudio);

        recording = true;
        recordingStartedAt = Date.now();

        elements.indicator.classList.add("active");

        recordingTimer = setInterval(
            updateRecordingTimer,
            100
        );

        setRecordingStatus(
            "Registrazione in corso..."
        );

    } catch (error) {
        console.error("Recording error:", error);

        recording = false;
        recordingTask = null;

        try {
            await audio.stop();

        } catch (cleanupError) {
            console.error(cleanupError);
        }

        setRecordingStatus(
            "Impossibile accedere al microfono."
        );

    } finally {
        setBusy(false);
    }
}


async function stopRecording() {
    if (!recording) {
        return;
    }

    recording = false;

    setBusy(true);

    clearInterval(recordingTimer);
    recordingTimer = null;

    elements.indicator.classList.remove("active");

    try {
        await audio.stop();

        if (sampleCount === 0) {
            recordingTask = null;

            setRecordingStatus(
                "Nessun audio registrato."
            );

            return;
        }

        recordingBlob = createWavBlob(
            chunks,
            sampleCount
        );

        recordingUrl = URL.createObjectURL(
            recordingBlob
        );

        elements.preview.src = recordingUrl;

        elements.previewSection.hidden = false;

        elements.timer.textContent = formatDuration(
            sampleCount / SAMPLE_RATE
        );

        setRecordingStatus(
            "Registrazione pronta."
        );

    } catch (error) {
        console.error(error);

        recordingTask = null;

        setRecordingStatus(
            "Errore durante la registrazione."
        );

    } finally {
        chunks = [];
        sampleCount = 0;

        setBusy(false);
    }
}


function clearRecording() {
    elements.preview.pause();

    elements.preview.removeAttribute("src");

    elements.preview.load();

    if (recordingUrl) {
        URL.revokeObjectURL(recordingUrl);
    }

    recordingBlob = null;
    recordingUrl = null;
    recordingTask = null;

    elements.previewSection.hidden = true;

    elements.timer.textContent = "00:00";

    setRecordingStatus(
        "Pronto per registrare"
    );

    updateControls();
}


async function saveRecording() {
    if (
        busy ||
        recording ||
        !recordingBlob ||
        !recordingTask
    ) {
        return;
    }

    setBusy(true);

    setRecordingStatus(
        "Salvataggio..."
    );

    try {
        const audioBase64 = await blobToBase64(
            recordingBlob
        );

        const attempt = await post(
            "/attempts",
            {
                task: recordingTask,
                audio_base64: audioBase64,
            }
        );

        if (selectedIds.size < MAX_BATCH_SIZE) {
            selectedIds.add(attempt.attempt_id);
        }

        clearRecording();

        if (guidedTraining) {
            advanceGuidedTraining(attempt);

        } else {
            setRecordingStatus(
                "Registrazione salvata."
            );

            setActionStatus(
                "Registrazione salvata senza valutazione AI.",
                "success"
            );
        }

    } catch (error) {
        setRecordingStatus(
            "Registrazione non salvata."
        );

        setActionStatus(
            error.message,
            "error"
        );

        setBusy(false);

        return;
    }

    try {
        await refreshData();

    } catch (error) {
        setActionStatus(
            `Registrazione salvata. Aggiornamento fallito: ${
                error.message
            }`,
            "error"
        );

    } finally {
        setBusy(false);
    }
}


// ---------------------------------------------------------
// SAVED ATTEMPTS
// ---------------------------------------------------------

function playSavedAttempt(attemptId) {
    if (busy || recording) {
        return;
    }

    stopPlayback();

    playback = new Audio(
        `/api/spoken/attempts/${
            encodeURIComponent(attemptId)
        }/audio`
    );

    playback.play().catch((error) => {
        setActionStatus(
            error.message,
            "error"
        );
    });
}


function renderAttempts() {
    elements.attemptList.replaceChildren();

    if (!attempts.length) {
        elements.attemptList.appendChild(
            createElement(
                "p",
                "Nessuna registrazione disponibile.",
                "muted"
            )
        );

        updateControls();

        return;
    }

    for (const attempt of attempts) {
        const row = createElement(
            "article",
            null,
            "attempt-item"
        );

        const checkbox = document.createElement("input");

        checkbox.type = "checkbox";

        checkbox.checked = selectedIds.has(
            attempt.attempt_id
        );

        checkbox.setAttribute(
            "aria-label",
            `Seleziona ${attempt.task.reference_text_it}`
        );

        checkbox.addEventListener("change", () => {
            if (checkbox.checked) {
                if (selectedIds.size >= MAX_BATCH_SIZE) {
                    checkbox.checked = false;

                    return;
                }

                selectedIds.add(
                    attempt.attempt_id
                );

            } else {
                selectedIds.delete(
                    attempt.attempt_id
                );
            }

            updateControls();
        });

        const info = createElement(
            "div",
            null,
            "attempt-info"
        );

        info.append(
            createElement(
                "strong",
                attempt.task.reference_text_it
            ),
            createElement(
                "small",
                `${formatDate(attempt.created_at)} · ${
                    attempt.recording.duration_seconds.toFixed(1)
                } s`
            )
        );

        const actions = createElement(
            "div",
            null,
            "attempt-actions"
        );

        actions.append(
            createButton(
                "Ascolta",
                () => playSavedAttempt(
                    attempt.attempt_id
                )
            ),
            createButton(
                "Dettagli",
                () => showAttemptDetails(
                    attempt.attempt_id
                )
            )
        );

        row.append(
            checkbox,
            info,
            actions
        );

        elements.attemptList.appendChild(row);
    }

    updateControls();
}


async function loadAttempts() {
    attempts = await request(
        "/attempts?exercise_type=pronunciation"
    );

    const availableIds = new Set(
        attempts.map(
            (attempt) => attempt.attempt_id
        )
    );

    for (const id of selectedIds) {
        if (!availableIds.has(id)) {
            selectedIds.delete(id);
        }
    }

    renderAttempts();
}


async function refreshData() {
    await Promise.all([
        loadMemory(),
        loadAttempts(),
    ]);
}


// ---------------------------------------------------------
// REVIEW RESULTS
// ---------------------------------------------------------

function appendList(container, title, values) {
    if (!values?.length) {
        return;
    }

    container.appendChild(
        createElement("h3", title)
    );

    const list = document.createElement("ul");

    for (const value of values) {
        list.appendChild(
            createElement("li", value)
        );
    }

    container.appendChild(list);
}


function renderReview(record, attempt = null) {
    const result = record.result;

    const savedAttempt = attempt ?? attempts.find(
        (item) => item.attempt_id === record.attempt_id
    );

    const word = (
        savedAttempt?.task.reference_text_it ??
        result.transcription_it ??
        "Registrazione"
    );

    const card = createElement(
        "article",
        null,
        "review-card"
    );

    const heading = createElement(
        "div",
        null,
        "review-heading"
    );

    const score = (
        result.pronunciation_score === null ||
        result.pronunciation_score === undefined
    )
        ? "—"
        : `${Math.round(result.pronunciation_score)}/100`;

    heading.append(
        createElement("h3", word),
        createElement("span", score, "score")
    );

    card.appendChild(heading);

    renderScoreComparison(
        card,   
        record,
        word
    );

    const status = result.status === "assessed"
        ? "Valutazione disponibile"
        : "Evidenza insufficiente";

    card.appendChild(
        createElement(
            "p",
            `${status} · Confidenza del modello: ${
                Math.round(result.confidence * 100)
            }%`,
            "muted small"
        )
    );

    if (result.transcription_it) {
        card.appendChild(
            createElement(
                "p",
                `Trascrizione: ${result.transcription_it}`
            )
        );
    }

    card.appendChild(
        createElement(
            "p",
            result.feedback_tr,
            "feedback"
        )
    );

    appendList(
        card,
        "Güçlü yönler",
        result.strengths_tr
    );

    appendList(
        card,
        "Geliştirilecek noktalar",
        result.improvement_points_tr
    );

    for (
        const finding of
        result.pronunciation_findings ?? []
    ) {
        const item = createElement(
            "div",
            null,
            "finding"
        );

        const targetSound = finding.target_sound
            ? ` · ${finding.target_sound}`
            : "";

        item.append(
            createElement(
                "strong",
                finding.word_it + targetSound
            ),
            createElement(
                "p",
                finding.issue_tr
            ),
            createElement(
                "p",
                `Pratik: ${finding.practice_it}`
            )
        );

        card.appendChild(item);
    }

    appendList(
        card,
        "Değerlendirme sınırları",
        result.limitations_tr
    );

    card.appendChild(
        createElement(
            "p",
            `Modello: ${record.model}`,
            "muted small"
        )
    );

    elements.reviewResults.appendChild(card);
}


function showResults() {
    elements.resultsSection.hidden = false;

    elements.resultsSection.scrollIntoView({
        behavior: "smooth",
        block: "start",
    });
}


async function showAttemptDetails(attemptId) {
    if (busy || recording) {
        return;
    }

    setBusy(true);

    try {
        const data = await request(
            `/attempts/${encodeURIComponent(attemptId)}`
        );

        elements.reviewResults.replaceChildren();

        elements.reviewUsage.textContent = "";

        if (data.review) {
            renderReview(
                data.review,
                data.attempt
            );

        } else {
            elements.reviewResults.appendChild(
                createElement(
                    "p",
                    "Questa registrazione non è ancora valutata."
                )
            );
        }

        showResults();

    } catch (error) {
        setActionStatus(
            error.message,
            "error"
        );

    } finally {
        setBusy(false);
    }
}


async function reviewSelected() {
    if (busy || recording) {
        return;
    }

    const isGuided = guidedTraining !== null;

    if (
        isGuided &&
        guidedTraining.attemptIds.length !==
        guidedTraining.words.length
    ) {
        return;
    }

    const ids = isGuided
        ? [...guidedTraining.attemptIds]
        : [...selectedIds];

    if (!ids.length) {
        return;
    }

    stopPlayback();

    setBusy(true);

    setActionStatus(
        "Valutazione in corso. Attendi..."
    );

    elements.reviewResults.replaceChildren();

    elements.reviewUsage.textContent = "";

    elements.resultsSection.hidden = true;

    try {
        if (ids.length === 1) {
            const record = await withAIFeedback(
                "pronunciation-single",
                "Valutazione della pronuncia...",
                () => request(
                    `/attempts/${
                        encodeURIComponent(ids[0])
                    }/review`,
                    {
                        method: "POST",
                    }
                )
            );

            renderReview(record);

            elements.reviewUsage.textContent =
                "La valutazione può provenire dalla cache.";

        } else {
            const result = await withAIFeedback(
                `pronunciation-batch-${ids.length}`,
                `Valutazione di ${ids.length} registrazioni...`,
                () => post(
                    "/batch",
                    {
                        attempt_ids: ids,
                    }
                )
            );

            for (const record of result.reviews) {
                renderReview(record);
            }

            const tokens = (
                result.usage?.total_token_count ?? 0
            );

            elements.reviewUsage.textContent =
                `Nuove valutazioni: ${
                    result.new_review_count
                } · Cache: ${
                    result.cached_count
                } · Token riportati: ${
                    tokens.toLocaleString("it-IT")
                }`;
        }

        setActionStatus(
            "Valutazione completata.",
            "success"
        );

        if (isGuided) {
            finishGuidedTraining();
        }

        showResults();

    } catch (error) {
        setActionStatus(
            error.message,
            "error"
        );

        setBusy(false);

        return;
    }

    try {
        await refreshData();

    } catch (error) {
        setActionStatus(
            `Valutazione completata. Aggiornamento fallito: ${
                error.message
            }`,
            "error"
        );

    } finally {
        setBusy(false);
    }
}

// ---------------------------------------------------------
// GUIDED PRONUNCIATION TRAINING
// ---------------------------------------------------------

function getGuidedWords() {
    const words = [];
    const seen = new Set();

    const candidates = [
        ...(memory?.topics ?? []).flatMap(
            (topic) => topic.words ?? []
        ),
        ...DEFAULT_WORDS,
    ];

    for (const word of candidates) {
        const cleaned = word.trim();
        const key = cleaned.toLowerCase();

        if (!cleaned || seen.has(key)) {
            continue;
        }

        words.push(cleaned);
        seen.add(key);

        if (words.length >= MAX_BATCH_SIZE) {
            break;
        }
    }

    return words;
}


async function getPreviousReview(word) {
    const key = word.toLowerCase();

    const matchingAttempts = attempts.filter(
        (attempt) =>
            attempt.task.reference_text_it
                ?.trim()
                .toLowerCase() === key
    );

    matchingAttempts.sort(
        (a, b) =>
            Date.parse(b.created_at) -
            Date.parse(a.created_at)
    );

    for (const attempt of matchingAttempts) {
        try {
            const data = await request(
                `/attempts/${
                    encodeURIComponent(attempt.attempt_id)
                }`
            );

            const review = data.review;

            if (
                review?.result.status === "assessed" &&
                Number.isFinite(
                    review.result.pronunciation_score
                )
            ) {
                return {
                    attemptId: attempt.attempt_id,
                    score: review.result.pronunciation_score,
                    confidence: review.result.confidence,
                    createdAt: review.created_at,
                    model: review.model,
                };
            }

        } catch (error) {
            console.warn(
                "Previous review unavailable:",
                attempt.attempt_id,
                error
            );
        }
    }

    return null;
}


function setCurrentGuidedWord() {
    if (!guidedTraining) {
        return;
    }

    const index = guidedTraining.attemptIds.length;

    const word = guidedTraining.words[index];

    if (!word) {
        return;
    }

    elements.word.value = word;

    elements.wordDisplay.textContent = word;
}


function renderGuidedTraining() {
    guidedElements.progress.hidden = !guidedTraining;

    guidedElements.wordList.replaceChildren();

    if (!guidedTraining) {
        return;
    }

    const completed = guidedTraining.attemptIds.length;
    const total = guidedTraining.words.length;

    guidedElements.progressBar.max = total;
    guidedElements.progressBar.value = completed;

    guidedElements.status.textContent =
        completed === total
            ? "Registrazioni completate. Avvia la valutazione."
            : `Parola ${completed + 1} di ${total}`;

    guidedTraining.words.forEach((word, index) => {
        const row = createElement(
            "div",
            null,
            "guided-word-item"
        );

        const previous = guidedTraining.previousReviews.get(
            word.toLowerCase()
        );

        const label = previous
            ? `${word} · Prec. ${Math.round(previous.score)}/100`
            : word;

        row.appendChild(
            createElement("span", label)
        );

        let status = "Da registrare";

        if (index < completed) {
            status = "Registrata";
            row.classList.add("completed");

        } else if (index === completed) {
            status = "In corso";
            row.classList.add("current");
        }

        row.appendChild(
            createElement("span", status)
        );

        guidedElements.wordList.appendChild(row);
    });
}


function updateGuidedControls() {
    const locked = busy || recording;

    const active = guidedTraining !== null;

    guidedElements.start.disabled = (
        locked ||
        active ||
        recordingBlob !== null
    );

    guidedElements.cancel.disabled = (
        locked ||
        !active
    );

    if (!active) {
        return;
    }

    const completed = (
        guidedTraining.attemptIds.length ===
        guidedTraining.words.length
    );

    elements.word.disabled = true;

    elements.clearSelection.disabled = true;

    elements.refresh.disabled = true;

    elements.record.disabled = (
        elements.record.disabled ||
        completed
    );

    elements.review.disabled = (
        locked ||
        !completed
    );

    elements.review.textContent =
        completed
            ? "Valuta allenamento"
            : "Completa allenamento";

    document.querySelectorAll(".word-chip").forEach(
        (button) => {
            button.disabled = true;
        }
    );

    elements.attemptList.querySelectorAll(
        "input[type='checkbox']"
    ).forEach((checkbox) => {
        checkbox.disabled = true;
    });
}


async function startGuidedTraining() {
    if (
        busy ||
        recording ||
        recordingBlob ||
        guidedTraining
    ) {
        return;
    }

    stopPlayback();

    setBusy(true);

    setActionStatus(
        "Preparazione dell'allenamento..."
    );

    try {
        const words = getGuidedWords();

        const previousReviews = new Map();

        for (const word of words) {
            const previous = await getPreviousReview(
                word
            );

            if (previous) {
                previousReviews.set(
                    word.toLowerCase(),
                    previous
                );
            }
        }

        guidedTraining = {
            words,
            attemptIds: [],
            previousReviews,
        };

        selectedIds.clear();

        elements.resultsSection.hidden = true;

        setCurrentGuidedWord();

        renderGuidedTraining();

        renderAttempts();

        setRecordingStatus(
            "Ascolta la parola e registra la tua voce."
        );

        setActionStatus(
            "Allenamento iniziato.",
            "success"
        );

    } catch (error) {
        guidedTraining = null;

        setActionStatus(
            error.message,
            "error"
        );

    } finally {
        setBusy(false);
    }
}


function advanceGuidedTraining(attempt) {
    if (!guidedTraining) {
        return;
    }

    guidedTraining.attemptIds.push(
        attempt.attempt_id
    );

    const completed =
        guidedTraining.attemptIds.length ===
        guidedTraining.words.length;

    if (completed) {
        setRecordingStatus(
            "Allenamento completato."
        );

        setActionStatus(
            "Tutte le registrazioni sono pronte. "
            + "Avvia la valutazione.",
            "success"
        );

    } else {
        setCurrentGuidedWord();

        setRecordingStatus(
            "Ascolta e registra la prossima parola."
        );
    }

    renderGuidedTraining();

    updateControls();
}


function cancelGuidedTraining() {
    if (busy || recording || !guidedTraining) {
        return;
    }

    guidedTraining = null;

    renderGuidedTraining();

    renderAttempts();

    setActionStatus(
        "Allenamento annullato. "
        + "Le registrazioni salvate sono conservate."
    );

    updateControls();
}


function finishGuidedTraining() {
    guidedTraining = null;

    renderGuidedTraining();

    updateControls();
}


function renderScoreComparison(card, record, word) {
    if (
        !guidedTraining ||
        !guidedTraining.attemptIds.includes(
            record.attempt_id
        )
    ) {
        return;
    }

    const previous = guidedTraining.previousReviews.get(
        word.toLowerCase()
    );

    const current = record.result.pronunciation_score;

    const comparison = createElement(
        "div",
        null,
        "score-comparison"
    );

    comparison.appendChild(
        createElement(
            "strong",
            "Confronto con la valutazione precedente"
        )
    );

    if (
        record.result.status !== "assessed" ||
        !Number.isFinite(current)
    ) {
        comparison.appendChild(
            createElement(
                "p",
                "Valutazione insufficiente per un confronto."
            )
        );

    } else if (!previous) {
        comparison.appendChild(
            createElement(
                "p",
                "Prima valutazione disponibile."
            )
        );

    } else {
        const difference = Number(
            (current - previous.score).toFixed(1)
        );

        const differenceClass = difference > 0
            ? "score-improved"
            : difference < 0
                ? "score-declined"
                : "muted";

        const sign = difference > 0 ? "+" : "";

        comparison.append(
            createElement(
                "p",
                `Precedente: ${previous.score}/100`
            ),
            createElement(
                "p",
                `Attuale: ${current}/100`
            ),
            createElement(
                "p",
                `Differenza: ${sign}${difference} punti`,
                differenceClass
            ),
            createElement(
                "p",
                `Valutazione precedente: ${
                    formatDate(previous.createdAt)
                }`,
                "muted small"
            )
        );

        if (previous.model !== record.model) {
            comparison.appendChild(
                createElement(
                    "p",
                    "Le valutazioni utilizzano modelli diversi.",
                    "muted small"
                )
            );
        }

        comparison.appendChild(
            createElement(
                "p",
                "I punteggi sono stime dell'IA "
                + "e possono variare tra registrazioni.",
                "muted small"
            )
        );
    }

    card.appendChild(comparison);
}


// ---------------------------------------------------------
// EVENTS
// ---------------------------------------------------------

elements.word.addEventListener("input", () => {
    elements.wordDisplay.textContent =
        elements.word.value.trim() || "—";
});

elements.listen.addEventListener(
    "click",
    speakWord
);

elements.record.addEventListener(
    "click",
    startRecording
);

elements.stop.addEventListener(
    "click",
    stopRecording
);

elements.save.addEventListener(
    "click",
    saveRecording
);

elements.discard.addEventListener(
    "click",
    clearRecording
);

elements.clearSelection.addEventListener(
    "click",
    () => {
        selectedIds.clear();
        renderAttempts();
    }
);

elements.review.addEventListener(
    "click",
    reviewSelected
);

elements.refresh.addEventListener(
    "click",
    initialize
);

elements.preview.addEventListener(
    "play",
    () => {
        if ("speechSynthesis" in window) {
            window.speechSynthesis.cancel();
        }

        if (playback) {
            playback.pause();
            playback = null;
        }
    }
);

if ("speechSynthesis" in window) {
    window.speechSynthesis.addEventListener(
        "voiceschanged",
        updateVoiceStatus
    );
}

window.addEventListener("pagehide", () => {
    recording = false;

    clearInterval(recordingTimer);

    stopPlayback();

    void audio.stop().catch(console.error);

    if (recordingUrl) {
        URL.revokeObjectURL(recordingUrl);
    }
});


async function initialize() {
    if (busy || recording) {
        return;
    }

    setBusy(true);

    try {
        await refreshData();

        setActionStatus("");

    } catch (error) {
        setActionStatus(
            error.message,
            "error"
        );

    } finally {
        setBusy(false);

        updateVoiceStatus();
    }
}

guidedElements.start.addEventListener(
    "click",
    startGuidedTraining
);

guidedElements.cancel.addEventListener(
    "click",
    cancelGuidedTraining
);

initialize();