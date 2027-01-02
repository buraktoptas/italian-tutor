import { AudioManager } from "./audio.js";
import { withAIFeedback } from "./ai-feedback.js?v=2";

const API = "/api/spoken";
const SAMPLE_RATE = 16000;

const TASKS = {
    shadowing: [
        "Nel tempo libero mi piace fare una passeggiata all'aria aperta.",

        "Quando ascolto la musica, riesco a concentrarmi meglio.",

        "Cerco di imparare qualcosa di nuovo ogni giorno.",

        "Mi piace viaggiare e conoscere culture diverse.",

        "Vorrei riuscire a esprimere le mie idee in modo più naturale.",

        "Quando sono stanco, cerco di staccare la spina.",

        "Nonostante le difficoltà, continuo a impegnarmi.",

        "Secondo me, il modo migliore per imparare è mettere in pratica quello che si studia.",
    ],

    oral_response: [
        "Cosa fai di solito nel tempo libero?",

        "Che tipo di musica ascolti e perché?",

        "Raccontami un viaggio che ti è piaciuto particolarmente.",

        "Come organizzi una giornata di lavoro o di studio?",

        "Quali sono i tuoi obiettivi per il futuro?",

        "Che cosa ti piace della vita in Italia?",

        "Preferisci vivere in una grande città o in un piccolo paese? Perché?",

        "Qual è una difficoltà che hai affrontato e come l'hai superata?",
    ],
};

const LIMITS = {
    shadowing: 30,
    oral_response: 60,
};

const audio = new AudioManager();

const elements = {
    title: document.getElementById("exercise-title"),
    instruction: document.getElementById("instruction"),
    taskText: document.getElementById("task-text"),

    timer: document.getElementById("timer"),
    status: document.getElementById("status"),
    limit: document.getElementById("duration-limit"),

    next: document.getElementById("next-task"),
    listen: document.getElementById("listen-task"),

    record: document.getElementById("record-button"),
    stop: document.getElementById("stop-button"),

    save: document.getElementById("save-button"),
    discard: document.getElementById("discard-button"),
    review: document.getElementById("review-button"),

    preview: document.getElementById("audio-preview"),

    resultPanel: document.getElementById("result-panel"),
    result: document.getElementById("review-result"),

    history: document.getElementById("history-list"),
    refresh: document.getElementById("refresh-history"),
    source: document.getElementById("practice-source"),

    refreshSuggestions: document.getElementById(
        "refresh-suggestions"
    ),

    suggestionInfo: document.getElementById(
        "suggestion-info"
    ),
};

const modeButtons = [
    ...document.querySelectorAll("[data-mode]")
];

const requestedMode = new URLSearchParams(
    window.location.search
).get("mode");

let mode = requestedMode === "oral_response"
    ? "oral_response"
    : "shadowing";

let taskIndexes = {
    shadowing: 0,
    oral_response: 0,
};

let practiceSource = "personal";

const lessonParams = new URLSearchParams(
    window.location.search
);

const requestedLessonId =
    lessonParams.get("lesson");

const requestedTopicId =
    lessonParams.get("topic");

const requestedTaskIndex = Number(
    lessonParams.get("task") ?? 0
);

const returnToLesson = document.getElementById(
    "return-to-lesson"
);

let lessonTasks = [];
let lessonTitle = "";

let personalSuggestions = {
    shadowing: [],
    oral_response: [],
};

let suggestionError = null;

const SOURCE_LABELS = {
    conversation_error: "Dalle tue conversazioni",
    lesson: "Dalle tue lezioni",
    vocabulary: "Dal tuo vocabolario",
};

let state = "idle";

let chunks = [];
let sampleCount = 0;
let recordingBlob = null;
let previewUrl = null;
let recordingTimer = null;

let currentAttempt = null;
let currentReview = null;


function setStatus(message) {
    elements.status.textContent = message;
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


function getPersonalSuggestion() {
    if (practiceSource !== "personal") {
        return null;
    }

    return personalSuggestions[mode][
        taskIndexes[mode]
    ] ?? null;
}


function getTaskCount() {
    if (
        practiceSource === "lesson" &&
        lessonTasks.length
    ) {
        return lessonTasks.length;
    }

    if (
        practiceSource === "personal" &&
        personalSuggestions[mode].length
    ) {
        return personalSuggestions[mode].length;
    }

    return TASKS[mode].length;
}


function getTask() {
    if (
        practiceSource === "lesson" &&
        lessonTasks.length
    ) {
        return {
            ...lessonTasks[
                taskIndexes[mode]
            ].task,
        };
    }

    const suggestion = getPersonalSuggestion();

    if (suggestion) {
        return {
            ...suggestion.task,
        };
    }

    const text = TASKS[mode][taskIndexes[mode]];

    if (mode === "shadowing") {
        return {
            exercise_type: mode,

            prompt_it: "Ascolta e ripeti la frase.",

            instruction_tr:
                "Cümleyi dinle ve doğal bir şekilde tekrar et.",

            reference_text_it: text,

            topic_id: null,
        };
    }

    return {
        exercise_type: mode,

        prompt_it: text,

        instruction_tr:
            "Soruyu doğal şekilde İtalyanca cevapla.",

        reference_text_it: null,

        topic_id: null,
    };
}


function getTaskText() {
    const task = getTask();

    return task.reference_text_it || task.prompt_it;
}


async function request(path, options = {}) {
    const response = await fetch(
        `${API}${path}`,
        {
            cache: "no-store",
            ...options,
        }
    );

    const data = await response.json();

    if (!response.ok) {
        const detail = data.detail;

        if (typeof detail === "string") {
            throw new Error(detail);
        }

        if (Array.isArray(detail)) {
            throw new Error(
                detail.map(
                    item => item.msg
                ).join("; ")
            );
        }

        throw new Error(
            `Errore HTTP ${response.status}`
        );
    }

    return data;
}


function updateControls() {
    const busy = state !== "idle";
    const unsaved = recordingBlob !== null;

    elements.source.disabled = busy || unsaved;

    elements.refreshSuggestions.disabled = (
        busy ||
        unsaved ||
        practiceSource !== "personal"
    );

    for (const button of modeButtons) {
        button.disabled = (
            busy ||
            unsaved ||
            (
                practiceSource === "lesson" &&
                button.dataset.mode !== "oral_response"
            )
        );

        button.classList.toggle(
            "active",
            button.dataset.mode === mode
        );
    }

    elements.next.disabled = busy || unsaved;
    elements.listen.disabled = busy;

    elements.record.disabled = busy || unsaved;
    elements.stop.disabled = state !== "recording";

    elements.save.disabled = busy || !unsaved;
    elements.discard.disabled = busy || !unsaved;

    elements.review.disabled = (
        busy ||
        unsaved ||
        !currentAttempt ||
        currentReview !== null
    );

    elements.refresh.disabled = busy || unsaved;

    for (const button of elements.history.querySelectorAll("button")) {
        button.disabled = busy || unsaved;
    }
    const lessonOption = elements.source.querySelector(
        'option[value="lesson"]'
    );

    if (lessonOption) {
        lessonOption.disabled =
            mode !== "oral_response";
    }

    if (returnToLesson) {
        const unavailable = busy || unsaved;

        returnToLesson.setAttribute(
            "aria-disabled",
            String(unavailable)
        );

        returnToLesson.tabIndex =
            unavailable ? -1 : 0;
    }
}


function clearPreview() {
    elements.preview.pause();
    elements.preview.removeAttribute("src");
    elements.preview.load();
    elements.preview.hidden = true;

    if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
        previewUrl = null;
    }
}


function clearResult() {
    currentAttempt = null;
    currentReview = null;

    elements.result.replaceChildren();
    elements.resultPanel.hidden = true;
}


function renderTask() {
    const shadowing = mode === "shadowing";

    const fromLesson =
        practiceSource === "lesson";

    elements.title.textContent = fromLesson
        ? "Pratica della lezione"
        : shadowing
            ? "Shadowing"
            : "Risposta libera";

    elements.instruction.textContent = shadowing
        ? "Ascolta la frase e ripetila cercando di mantenere il ritmo e l'intonazione."
        : "Rispondi alla domanda usando frasi complete e naturali.";

    elements.taskText.textContent = getTaskText();

    const suggestion = getPersonalSuggestion();

    const position =
        `${taskIndexes[mode] + 1} / ${getTaskCount()}`;

    if (fromLesson) {
        elements.suggestionInfo.textContent =
            `${lessonTitle} · ${position}`;

    } else if (suggestion) {
        const source = (
            SOURCE_LABELS[suggestion.source]
            ?? "Personalizzato"
        );

        elements.suggestionInfo.textContent =
            `${source} · ${position} — ${suggestion.reason_tr}`;

    } else if (practiceSource === "personal") {
        elements.suggestionInfo.textContent =
            suggestionError
            ?? "Nessun suggerimento personalizzato. Esercizio generale.";

    } else {
        elements.suggestionInfo.textContent =
            `Esercizio generale · ${position}`;
    }

    elements.limit.textContent =
        `Durata massima: ${LIMITS[mode]} secondi`;

    elements.timer.textContent = "00:00";

    setStatus("Pronto per registrare");

    updateControls();
}


function listenTask() {
    if (!("speechSynthesis" in window)) {
        setStatus("Sintesi vocale non disponibile");
        return;
    }

    const voices = speechSynthesis.getVoices();

    const italianVoices = voices.filter(
        voice => voice.lang.toLowerCase().startsWith("it")
    );

    const voice = italianVoices.find(
        item => item.localService
    ) || italianVoices[0];

    if (!voice) {
        setStatus("Nessuna voce italiana disponibile");
        return;
    }

    elements.preview.pause();

    speechSynthesis.cancel();

    const utterance = new SpeechSynthesisUtterance(
        getTaskText()
    );

    utterance.lang = "it-IT";
    utterance.voice = voice;
    utterance.rate = 0.95;

    speechSynthesis.speak(utterance);
}


function createWav() {
    const dataBytes = sampleCount * 2;

    const buffer = new ArrayBuffer(
        44 + dataBytes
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
    view.setUint32(4, 36 + dataBytes, true);

    writeString(8, "WAVE");
    writeString(12, "fmt ");

    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);

    view.setUint32(24, SAMPLE_RATE, true);
    view.setUint32(28, SAMPLE_RATE * 2, true);

    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);

    writeString(36, "data");
    view.setUint32(40, dataBytes, true);

    let offset = 44;

    for (const chunk of chunks) {
        for (const sample of chunk) {
            view.setInt16(offset, sample, true);
            offset += 2;
        }
    }

    return new Blob(
        [buffer],
        { type: "audio/wav" }
    );
}


function toBase64(blob) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();

        reader.onload = () => {
            resolve(
                reader.result.split(",")[1]
            );
        };

        reader.onerror = reject;

        reader.readAsDataURL(blob);
    });
}


async function startRecording() {
    if (state !== "idle" || recordingBlob) {
        return;
    }

    state = "starting";

    elements.preview.pause();

    window.speechSynthesis?.cancel();

    clearPreview();
    clearResult();

    chunks = [];
    sampleCount = 0;

    elements.timer.textContent = "00:00";

    setStatus("Accesso al microfono...");
    updateControls();

    const maxSamples = LIMITS[mode] * SAMPLE_RATE;

    try {
        await audio.start(data => {
            if (state !== "recording") {
                return;
            }

            const samples = new Int16Array(data);

            const remaining = maxSamples - sampleCount;

            const chunk = samples.slice(
                0,
                remaining
            );

            chunks.push(chunk);
            sampleCount += chunk.length;

            elements.timer.textContent = formatDuration(
                sampleCount / SAMPLE_RATE
            );

            if (sampleCount >= maxSamples) {
                void stopRecording();
            }
        });

        state = "recording";

        setStatus("Registrazione in corso...");

        recordingTimer = setTimeout(
            () => {
                void stopRecording();
            },
            LIMITS[mode] * 1000
        );

    } catch (error) {
        console.error(error);

        try {
            await audio.stop();
        } catch (cleanupError) {
            console.error(cleanupError);
        }

        state = "idle";

        setStatus("Impossibile accedere al microfono");
    }

    updateControls();
}


async function stopRecording() {
    if (state !== "recording") {
        return;
    }

    state = "stopping";

    clearTimeout(recordingTimer);
    recordingTimer = null;

    updateControls();

    try {
        await audio.stop();

        if (sampleCount === 0) {
            setStatus("Nessun audio registrato");
            return;
        }

        recordingBlob = createWav();

        previewUrl = URL.createObjectURL(
            recordingBlob
        );

        elements.preview.src = previewUrl;
        elements.preview.hidden = false;

        setStatus(
            "Registrazione completata. Ascoltala e salvala."
        );

    } catch (error) {
        console.error(error);
        setStatus("Errore durante la registrazione");

    } finally {
        chunks = [];
        state = "idle";
        updateControls();
    }
}


function discardRecording() {
    if (state !== "idle" || !recordingBlob) {
        return;
    }

    recordingBlob = null;
    sampleCount = 0;

    clearPreview();

    elements.timer.textContent = "00:00";

    setStatus("Registrazione eliminata");

    updateControls();
}


function playSavedAttempt(attempt) {
    clearPreview();

    elements.preview.src =
        `${API}/attempts/${attempt.attempt_id}/audio`;

    elements.preview.hidden = false;

    elements.timer.textContent = formatDuration(
        attempt.recording.duration_seconds
    );
}


async function saveRecording() {
    if (state !== "idle" || !recordingBlob) {
        return;
    }

    state = "saving";

    setStatus("Salvataggio in corso...");
    updateControls();

    try {
        const audioBase64 = await toBase64(
            recordingBlob
        );

        const data = await request(
            "/attempts",
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({
                    task: getTask(),
                    audio_base64: audioBase64,
                }),
            }
        );

        currentAttempt = data.attempt ?? data;
        currentReview = null;

        recordingBlob = null;

        playSavedAttempt(currentAttempt);

        setStatus("Registrazione salvata");

        await loadHistory();

    } catch (error) {
        console.error(error);

        setStatus(
            `Registrazione non salvata: ${error.message}`
        );

    } finally {
        state = "idle";
        updateControls();
    }
}


function createElement(tag, text, className = "") {
    const element = document.createElement(tag);

    element.textContent = text;

    if (className) {
        element.className = className;
    }

    return element;
}


function appendBlock(title, values) {
    if (!values) {
        return;
    }

    const items = Array.isArray(values)
        ? values
        : [values];

    if (!items.length) {
        return;
    }

    const block = document.createElement("div");

    block.className = "result-block";

    block.append(
        createElement("h3", title)
    );

    for (const item of items) {
        block.append(
            createElement("p", item)
        );
    }

    elements.result.append(block);
}


function renderReview(record) {
    elements.result.replaceChildren();
    elements.resultPanel.hidden = false;

    const result = record.result;

    elements.result.append(
        createElement(
            "p",
            result.status === "assessed"
                ? "Valutazione disponibile"
                : "Evidenza insufficiente"
        )
    );

    elements.result.append(
        createElement(
            "p",
            `Confidenza del modello: ${
                Math.round(result.confidence * 100)
            }%`,
            "muted"
        )
    );

    const scores = [
        ["Pronuncia", result.pronunciation_score],
        ["Ritmo", result.rhythm_score],
        ["Fluidità", result.fluency_score],
        ["Grammatica", result.grammar_score],
        ["Vocabolario", result.vocabulary_score],
    ];

    const grid = document.createElement("div");

    grid.className = "score-grid";

    for (const [label, score] of scores) {
        if (score === null || score === undefined) {
            continue;
        }

        const card = document.createElement("div");

        card.className = "score-card";

        card.append(
            createElement("span", label),
            createElement("strong", `${score}/100`)
        );

        grid.append(card);
    }

    if (grid.childElementCount > 0) {
        elements.result.append(grid);
    }

    appendBlock(
        "Trascrizione",
        result.transcription_it
    );

    appendBlock(
        "Değerlendirme",
        result.feedback_tr
    );

    appendBlock(
        "Güçlü yönler",
        result.strengths_tr
    );

    appendBlock(
        "Geliştirilecek noktalar",
        result.improvement_points_tr
    );

    appendBlock(
        "Correzione",
        result.corrected_answer_it
    );

    appendBlock(
        "Alternativa naturale",
        result.natural_alternative_it
    );

    for (const finding of result.pronunciation_findings || []) {
        const title = finding.target_sound
            ? `${finding.word_it} · ${finding.target_sound}`
            : finding.word_it;

        appendBlock(
            title,
            [
                finding.issue_tr,
                `Pratik: ${finding.practice_it}`,
            ]
        );
    }

    appendBlock(
        "Limitazioni",
        result.limitations_tr
    );

    elements.result.append(
        createElement(
            "p",
            `Modello: ${record.model}`,
            "muted"
        )
    );

    if (record.usage?.total_token_count != null) {
        elements.result.append(
            createElement(
                "p",
                `Token riportati: ${
                    record.usage.total_token_count
                        .toLocaleString("it-IT")
                }`,
                "muted"
            )
        );
    }

    elements.result.append(
        createElement(
            "p",
            "I punteggi sono stime dell'IA, non una certificazione linguistica.",
            "muted"
        )
    );
}


async function reviewAttempt() {
    if (
        state !== "idle" ||
        !currentAttempt ||
        currentReview
    ) {
        return;
    }

    state = "reviewing";

    setStatus("Valutazione IA in corso...");
    updateControls();

    try {
        const record = await withAIFeedback(
            "spoken-review",
            "Valutazione della risposta orale...",
            () => request(
                `/attempts/${currentAttempt.attempt_id}/review`,
                {
                    method: "POST",
                }
            )
        );

        currentReview = record;

        renderReview(record);

        setStatus("Valutazione completata");

    } catch (error) {
        console.error(error);

        setStatus(
            `Valutazione non disponibile: ${error.message}`
        );

    } finally {
        state = "idle";
        updateControls();
    }
}


async function openAttempt(attemptId) {
    if (state !== "idle" || recordingBlob) {
        return;
    }

    state = "loading";

    updateControls();

    try {
        const data = await request(
            `/attempts/${attemptId}`
        );

        clearResult();

        currentAttempt = data.attempt;
        currentReview = data.review ?? null;

        elements.taskText.textContent = (
            currentAttempt.task.reference_text_it ||
            currentAttempt.task.prompt_it
        );

        elements.suggestionInfo.textContent =
            "Registrazione precedente";

        playSavedAttempt(currentAttempt);

        if (currentReview) {
            renderReview(currentReview);
            setStatus("Valutazione salvata disponibile");
        } else {
            setStatus("Registrazione da valutare");
        }

    } catch (error) {
        console.error(error);

        setStatus(
            `Errore: ${error.message}`
        );

    } finally {
        state = "idle";

        updateControls();
    }
}


async function loadHistory() {
    try {
        const attempts = await request(
            `/attempts?exercise_type=${mode}`
        );

        elements.history.replaceChildren();

        if (!attempts.length) {
            elements.history.append(
                createElement(
                    "p",
                    "Nessuna registrazione disponibile.",
                    "muted"
                )
            );

            return;
        }

        for (const attempt of attempts) {
            const row = document.createElement("div");
            row.className = "history-item";

            const info = document.createElement("div");

            const title = (
                attempt.task.reference_text_it ||
                attempt.task.prompt_it
            );

            const date = new Date(
                attempt.created_at
            ).toLocaleString("it-IT");

            const duration = attempt.recording
                .duration_seconds.toFixed(1);

            info.append(
                createElement("strong", title),
                createElement(
                    "p",
                    `${date} · ${duration} s`,
                    "muted"
                )
            );

            const button = createElement(
                "button",
                "Apri",
                "secondary"
            );

            button.addEventListener(
                "click",
                () => openAttempt(attempt.attempt_id)
            );

            row.append(info, button);

            elements.history.append(row);
        }

    } catch (error) {
        console.error(error);

        elements.history.replaceChildren(
            createElement(
                "p",
                "Cronologia non disponibile."
            )
        );

    } finally {
        updateControls();
    }
}

async function loadLessonTasks() {
    if (
        !requestedLessonId ||
        !requestedTopicId
    ) {
        return false;
    }

    state = "loading";

    setStatus(
        "Caricamento della lezione..."
    );

    updateControls();

    try {
        const topic = encodeURIComponent(
            requestedTopicId
        );

        const lesson = encodeURIComponent(
            requestedLessonId
        );

        const response = await fetch(
            `/api/lessons/topics/${topic}/${lesson}`,
            {
                cache: "no-store",
            }
        );

        if (!response.ok) {
            throw new Error(
                "Lezione non disponibile"
            );
        }

        const data = await response.json();

        if (
            data.lesson_id !== requestedLessonId ||
            data.context.topic_id !== requestedTopicId
        ) {
            throw new Error(
                "Lezione non valida"
            );
        }

        const tasks =
            data.content.speaking_tasks_it ?? [];

        lessonTasks = tasks
            .map((prompt, index) => ({
                prompt,
                index,
            }))
            .filter(item =>
                typeof item.prompt === "string" &&
                item.prompt.trim().length > 0 &&
                item.prompt.trim().length <= 500
            )
            .map(item => ({
                index: item.index,
                task: {
                    exercise_type: "oral_response",

                    prompt_it: item.prompt.trim(),

                    instruction_tr:
                        "Ders konusuna uygun şekilde İtalyanca cevapla.",

                    reference_text_it: null,

                    topic_id: requestedTopicId,
                },
            }));

        const selectedIndex = lessonTasks.findIndex(
            item =>
                item.index === requestedTaskIndex
        );

        if (selectedIndex === -1) {
            throw new Error(
                "Esercizio orale non disponibile"
            );
        }

        lessonTitle = data.content.title_it;

        mode = "oral_response";
        practiceSource = "lesson";

        taskIndexes.oral_response = selectedIndex;

        const option = new Option(
            "Dalla lezione",
            "lesson"
        );

        elements.source.appendChild(option);
        elements.source.value = "lesson";

        return true;

    } catch (error) {
        console.error(error);

        lessonTasks = [];

        practiceSource = "personal";

        return false;

    } finally {
        state = "idle";
        updateControls();
    }
}

async function refreshSuggestions() {
    if (
        state !== "idle" ||
        recordingBlob ||
        practiceSource !== "personal"
    ) {
        return;
    }

    state = "loading";

    clearPreview();
    clearResult();

    setStatus("Caricamento dei suggerimenti...");
    updateControls();

    suggestionError = null;

    try {
        const suggestions = await request(
            `/suggestions?exercise_type=${mode}&limit=8`
        );

        if (!Array.isArray(suggestions)) {
            throw new Error("Risposta non valida");
        }

        personalSuggestions[mode] = suggestions;

    } catch (error) {
        console.error(error);

        personalSuggestions[mode] = [];

        suggestionError =
            "Suggerimenti non disponibili. Esercizio generale.";

    } finally {
        taskIndexes[mode] = 0;

        state = "idle";

        renderTask();
    }
}


async function changePracticeSource() {
    if (state !== "idle" || recordingBlob) {
        return;
    }

    practiceSource = elements.source.value;

    taskIndexes[mode] = 0;
    suggestionError = null;

    clearPreview();
    clearResult();

    if (practiceSource === "personal") {
        await refreshSuggestions();
    } else {
        renderTask();
    }
}

async function changeMode(newMode) {
    if (state !== "idle" || recordingBlob) {
        return;
    }

    if (mode === newMode) {
        return;
    }

    mode = newMode;

    taskIndexes[mode] = 0;

    clearPreview();
    clearResult();

    if (practiceSource === "personal") {
        await refreshSuggestions();
    } else {
        renderTask();
    }

    await loadHistory();
}


function nextTask() {
    if (state !== "idle" || recordingBlob) {
        return;
    }

    taskIndexes[mode] = (
        taskIndexes[mode] + 1
    ) % getTaskCount();

    window.speechSynthesis?.cancel();

    clearPreview();
    clearResult();

    renderTask();
}


for (const button of modeButtons) {
    button.addEventListener(
        "click",
        () => changeMode(button.dataset.mode)
    );
}

elements.source.addEventListener(
    "change",
    changePracticeSource
);

elements.refreshSuggestions.addEventListener(
    "click",
    refreshSuggestions
);

elements.next.addEventListener(
    "click",
    nextTask
);

elements.listen.addEventListener(
    "click",
    () => {
        if (currentAttempt && !recordingBlob) {
            const task = currentAttempt.task;

            const text = task.reference_text_it
                || task.prompt_it;

            if (text !== getTaskText()) {
                clearPreview();
                clearResult();
                renderTask();
            }
        }

        listenTask();
    }
);

elements.record.addEventListener(
    "click",
    () => {
        renderTask();
        void startRecording();
    }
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
    discardRecording
);

elements.review.addEventListener(
    "click",
    reviewAttempt
);

elements.refresh.addEventListener(
    "click",
    loadHistory
);

window.addEventListener(
    "pagehide",
    () => {
        clearTimeout(recordingTimer);

        window.speechSynthesis?.cancel();

        audio.stream?.getTracks().forEach(
            track => track.stop()
        );

        if (previewUrl) {
            URL.revokeObjectURL(previewUrl);
        }
    }
);

async function initialize() {
    const fromLesson = Boolean(
        requestedTopicId &&
        requestedLessonId
    );

    if (fromLesson) {
        const params = new URLSearchParams({
            topic: requestedTopicId,
            lesson: requestedLessonId,
            tab: "speaking",
        });

        if (returnToLesson) {
            returnToLesson.href =
                `/static/lessons.html?${params}`;

            returnToLesson.hidden = false;

            returnToLesson.addEventListener(
                "click",
                event => {
                    if (
                        state !== "idle" ||
                        recordingBlob
                    ) {
                        event.preventDefault();
                    }
                }
            );
        }

        const loaded = await loadLessonTasks();

        if (loaded) {
            renderTask();

        } else {
            await refreshSuggestions();

            setStatus(
                "Esercizio della lezione non disponibile. Sono mostrati altri suggerimenti."
            );
        }

    } else {
        await refreshSuggestions();
    }

    await loadHistory();
}

void initialize();