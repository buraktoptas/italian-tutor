const API_BASE = "/api/lessons";

const elements = {
    workspace: document.getElementById("lesson-workspace"),
    status: document.getElementById("page-status"),

    topicCount: document.getElementById("topic-count"),
    savedCount: document.getElementById("saved-count"),
    conversationLevel: document.getElementById(
        "conversation-level"
    ),
    recommendedCount: document.getElementById(
        "recommended-count"
    ),

    recommendations: document.getElementById(
        "recommended-topics"
    ),

    topicSearch: document.getElementById("topic-search"),
    groupFilter: document.getElementById("group-filter"),
    levelFilter: document.getElementById("level-filter"),
    savedOnly: document.getElementById("saved-only"),
    filteredCount: document.getElementById("filtered-count"),
    topicList: document.getElementById("topic-list"),

    lessonView: document.getElementById("lesson-view"),
    lessonTitle: document.getElementById("lesson-title"),
    lessonSubtitle: document.getElementById("lesson-subtitle"),
    lessonInfo: document.getElementById("lesson-info"),
    lessonVersion: document.getElementById("lesson-version"),
    regenerate: document.getElementById("regenerate-lesson"),
    closeLesson: document.getElementById("close-lesson"),
    lessonContent: document.getElementById("lesson-content"),

    progress: document.getElementById("exercise-progress"),
    exerciseList: document.getElementById("exercise-list"),
};


const GROUP_NAMES = {
    articles: "Articoli",
    nouns_adjectives: "Nomi e aggettivi",
    verb_tenses: "Tempi verbali",
    verb_moods: "Modi verbali",
    verb_structures: "Strutture verbali",
    pronouns: "Pronomi",
    prepositions: "Preposizioni",
    syntax: "Sintassi",
    vocabulary: "Lessico",
    naturalness: "Naturalezza",
    pronunciation: "Pronuncia",
    fluency: "Fluidità",
    register: "Registro",
    communication: "Comunicazione",
};


const EXERCISE_NAMES = {
    multiple_choice: "Scelta multipla",
    fill_in_the_blank: "Completa la frase",
    sentence_production: "Produzione scritta",
};


const RESULT_NAMES = {
    correct: "Risposta corretta",
    incorrect: "Risposta non corretta",
    needs_review: "Risposta da verificare",
};


let topics = [];
let plan = null;

let currentLesson = null;

let busy = false;

const latestAttempts = new Map();

const drafts = new Map();


// ---------------------------------------------------------
// COMMON HELPERS
// ---------------------------------------------------------

function element(
    tag,
    text = null,
    className = null
) {
    const node = document.createElement(tag);

    if (text !== null) {
        node.textContent = text;
    }

    if (className) {
        node.className = className;
    }

    return node;
}


function button(
    text,
    callback,
    type = "secondary"
) {
    const node = element(
        "button",
        text,
        `button ${type}`
    );

    node.type = "button";

    node.addEventListener(
        "click",
        callback
    );

    return node;
}


function badge(text, available = false) {
    return element(
        "span",
        text,
        available
            ? "lesson-badge available"
            : "lesson-badge"
    );
}


function setStatus(message, type = "") {
    elements.status.textContent = message;
    elements.status.className = type;
}


async function run(action) {
    if (busy) {
        return;
    }

    busy = true;

    elements.workspace.disabled = true;

    setStatus("");

    try {
        await action();

    } catch (error) {
        console.error(error);

        setStatus(
            error.message,
            "error"
        );

        if (currentLesson) {
            elements.lessonVersion.value =
                currentLesson.lesson_id;
        }

    } finally {
        busy = false;

        elements.workspace.disabled = false;
    }
}


async function request(path, options = {}) {
    const response = await fetch(
        `${API_BASE}${path}`,
        {
            cache: "no-store",
            ...options,
        }
    );

    let data = null;

    try {
        data = await response.json();

    } catch {
        throw new Error(
            `Risposta non valida: HTTP ${response.status}`
        );
    }

    if (!response.ok) {
        const detail = data.detail;

        let message = `Errore HTTP ${response.status}`;

        if (typeof detail === "string") {
            message = detail;

        } else if (detail?.message) {
            message = detail.message;

        } else if (Array.isArray(detail)) {
            message = detail.map(
                (entry) => entry.msg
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


function topicPath(topicId) {
    return `/topics/${encodeURIComponent(topicId)}`;
}


function lessonPath(lesson) {
    return (
        `${topicPath(lesson.context.topic_id)}/`
        + encodeURIComponent(lesson.lesson_id)
    );
}


function formatDate(value) {
    return new Date(value).toLocaleString("it-IT");
}


function appendList(container, values) {
    if (!values?.length) {
        return;
    }

    const list = element("ul");

    for (const value of values) {
        list.appendChild(
            element("li", value)
        );
    }

    container.appendChild(list);
}


function createBlock(title) {
    const block = element(
        "section",
        null,
        "lesson-block"
    );

    block.appendChild(
        element("h3", title)
    );

    return block;
}


// ---------------------------------------------------------
// TOPIC CATALOG
// ---------------------------------------------------------

function createTopicCard(
    topic,
    recommendation = null
) {
    const card = element(
        "article",
        null,
        "topic-card"
    );

    const details = element(
        "div",
        null,
        "topic-details"
    );

    details.append(
        element("h3", topic.name_it),
        element(
            "p",
            topic.name_tr,
            "muted"
        )
    );

    const badges = element(
        "div",
        null,
        "topic-badges"
    );

    badges.append(
        badge(topic.introduced_level),
        badge(
            GROUP_NAMES[topic.group] ??
            topic.group
        )
    );

    if (topic.lesson.available) {
        badges.appendChild(
            badge("Disponibile", true)
        );
    }

    if (topic.lesson.personalized) {
        badges.appendChild(
            badge("Personalizzata")
        );
    }

    details.appendChild(badges);

    if (recommendation?.reasons_tr?.length) {
        appendList(
            details,
            recommendation.reasons_tr
        );
    }

    const action = topic.lesson.available
        ? button(
            "Apri lezione",
            () => run(
                () => openLatestLesson(topic.topic_id)
            ),
            "primary"
        )
        : button(
            "Genera lezione (IA)",
            () => run(
                () => generateLesson(topic.topic_id)
            )
        );

    card.append(
        details,
        action
    );

    return card;
}


function renderTopics() {
    const search = (
        elements.topicSearch.value
            .trim()
            .toLowerCase()
    );

    const group = elements.groupFilter.value;

    const level = elements.levelFilter.value;

    const savedOnly = elements.savedOnly.checked;

    const filtered = topics.filter((topic) => {
        if (group && topic.group !== group) {
            return false;
        }

        if (
            level &&
            topic.introduced_level !== level
        ) {
            return false;
        }

        if (
            savedOnly &&
            !topic.lesson.available
        ) {
            return false;
        }

        if (!search) {
            return true;
        }

        return [
            topic.name_it,
            topic.name_tr,
            topic.description,
            topic.topic_id,
        ].some((value) =>
            value?.toLowerCase().includes(search)
        );
    });

    elements.topicList.replaceChildren();

    elements.filteredCount.textContent =
        `${filtered.length} / ${topics.length} argomenti`;

    for (const topic of filtered) {
        elements.topicList.appendChild(
            createTopicCard(topic)
        );
    }

    if (!filtered.length) {
        elements.topicList.appendChild(
            element(
                "p",
                "Nessun argomento trovato.",
                "muted"
            )
        );
    }
}


function renderGroupFilter() {
    const selected = elements.groupFilter.value;

    const groups = [
        ...new Set(
            topics.map((topic) => topic.group)
        )
    ];

    elements.groupFilter.replaceChildren();

    const all = element(
        "option",
        "Tutte le categorie"
    );

    all.value = "";

    elements.groupFilter.appendChild(all);

    for (const group of groups) {
        const option = element(
            "option",
            GROUP_NAMES[group] ?? group
        );

        option.value = group;

        elements.groupFilter.appendChild(option);
    }

    elements.groupFilter.value =
        groups.includes(selected) ? selected : "";
}


function renderRecommendations() {
    elements.recommendations.replaceChildren();

    const priorities = plan?.priorities ?? [];

    for (const recommendation of priorities) {
        const topic = topics.find(
            (item) =>
                item.topic_id === recommendation.topic_id
        );

        if (!topic) {
            continue;
        }

        elements.recommendations.appendChild(
            createTopicCard(
                topic,
                recommendation
            )
        );
    }

    if (!elements.recommendations.children.length) {
        elements.recommendations.appendChild(
            element(
                "p",
                "Nessuna raccomandazione disponibile.",
                "muted"
            )
        );
    }
}


function renderStatistics() {
    elements.topicCount.textContent =
        topics.length;

    elements.savedCount.textContent =
        topics.filter(
            (topic) => topic.lesson.available
        ).length;

    elements.conversationLevel.textContent =
        plan?.conversation_level ?? "—";

    elements.recommendedCount.textContent =
        plan?.priorities?.length ?? 0;
}


async function refreshCatalog() {
    [topics, plan] = await Promise.all([
        request("/topics"),
        request("/recommendations"),
    ]);

    renderStatistics();

    renderGroupFilter();

    renderRecommendations();

    renderTopics();
}


// ---------------------------------------------------------
// LESSON LOADING
// ---------------------------------------------------------

async function openLatestLesson(topicId) {
    setStatus("Caricamento della lezione...");

    const lesson = await request(
        `${topicPath(topicId)}/latest`
    );

    await openLesson(lesson);

    setStatus("");
}


async function generateLesson(
    topicId,
    force = false
) {
    setStatus(
        "Generazione della lezione. Attendi..."
    );

    const lesson = await post(
        `${topicPath(topicId)}/generate`,
        {
            force,
        }
    );

    await openLesson(lesson);

    await refreshCatalog();

    setStatus(
        "Lezione disponibile.",
        "success"
    );
}


async function openLesson(lesson) {
    const path = lessonPath(lesson);

    const [
        attempts,
        progress,
        history,
    ] = await Promise.all([
        request(`${path}/attempts`),
        request(`${path}/progress`),
        request(
            `${topicPath(lesson.context.topic_id)}/history`
        ),
    ]);

    currentLesson = lesson;

    latestAttempts.clear();
    drafts.clear();

    for (const attempt of attempts) {
        latestAttempts.set(
            attempt.exercise_index,
            attempt
        );
    }

    renderLesson();

    renderHistory(history);

    renderProgress(progress);

    renderExercises();

    elements.lessonView.hidden = false;

    elements.lessonView.scrollIntoView({
        behavior: "smooth",
        block: "start",
    });
}


function renderHistory(history) {
    elements.lessonVersion.replaceChildren();

    for (const record of history) {
        const option = element(
            "option",
            formatDate(record.created_at)
        );

        option.value = record.lesson_id;

        elements.lessonVersion.appendChild(option);
    }

    elements.lessonVersion.value =
        currentLesson.lesson_id;
}


// ---------------------------------------------------------
// LESSON CONTENT
// ---------------------------------------------------------

function renderPersonalErrors(context) {
    if (!context.source_errors?.length) {
        return;
    }

    const block = createBlock(
        "Dalle tue conversazioni"
    );

    for (const error of context.source_errors) {
        const card = element(
            "article",
            null,
            "personal-error"
        );

        card.append(
            element(
                "p",
                error.original,
                "incorrect-expression"
            ),
            element(
                "p",
                error.corrected,
                "correct-expression"
            )
        );

        if (error.natural_alternative) {
            card.appendChild(
                element(
                    "p",
                    `Alternativa: ${error.natural_alternative}`
                )
            );
        }

        card.appendChild(
            element(
                "p",
                error.explanation_tr
            )
        );

        block.appendChild(card);
    }

    elements.lessonContent.appendChild(block);
}


function renderTextBlock(title, text) {
    if (!text) {
        return;
    }

    const block = createBlock(title);

    block.appendChild(
        element("p", text)
    );

    elements.lessonContent.appendChild(block);
}


function renderListBlock(title, values) {
    if (!values?.length) {
        return;
    }

    const block = createBlock(title);

    appendList(block, values);

    elements.lessonContent.appendChild(block);
}


function renderExamples(examples) {
    const block = createBlock("Esempi");

    for (const example of examples) {
        const card = element(
            "article",
            null,
            "example-card"
        );

        card.append(
            element(
                "strong",
                example.italian
            ),
            element(
                "p",
                example.translation_tr
            ),
            element(
                "p",
                example.explanation_tr,
                "muted small"
            )
        );

        block.appendChild(card);
    }

    elements.lessonContent.appendChild(block);
}


function renderCommonMistakes(mistakes) {
    if (!mistakes?.length) {
        return;
    }

    const block = createBlock("Errori comuni");

    for (const mistake of mistakes) {
        const card = element(
            "article",
            null,
            "example-card"
        );

        card.append(
            element(
                "p",
                mistake.incorrect,
                "incorrect-expression"
            ),
            element(
                "p",
                mistake.corrected,
                "correct-expression"
            ),
            element(
                "p",
                mistake.explanation_tr
            )
        );

        block.appendChild(card);
    }

    elements.lessonContent.appendChild(block);
}


function renderLesson() {
    const lesson = currentLesson;

    const content = lesson.content;

    elements.lessonTitle.textContent =
        content.title_it;

    elements.lessonSubtitle.textContent =
        content.title_tr;

    const personalized = lesson.context.personalized
        ? "Personalizzata"
        : "Lezione generale";

    elements.lessonInfo.textContent =
        `${personalized} · `
        + `${formatDate(lesson.created_at)} · `
        + lesson.model;

    elements.lessonContent.replaceChildren();

    renderPersonalErrors(
        lesson.context
    );

    renderTextBlock(
        "Introduzione",
        content.introduction_tr
    );

    renderTextBlock(
        "Spiegazione",
        content.explanation_tr
    );

    renderListBlock(
        "Regole",
        content.rules_tr
    );

    renderListBlock(
        "Eccezioni",
        content.exceptions_tr
    );

    renderTextBlock(
        "Uso quotidiano",
        content.daily_usage_tr
    );

    renderCommonMistakes(
        content.common_mistakes
    );

    renderExamples(
        content.examples
    );

    renderListBlock(
        "Pratica orale",
        content.speaking_tasks_it
    );

    renderTextBlock(
        "Riepilogo",
        content.summary_tr
    );
}


// ---------------------------------------------------------
// EXERCISE PROGRESS
// ---------------------------------------------------------

function renderProgress(progress) {
    elements.progress.replaceChildren();

    const card = element(
        "div",
        null,
        "exercise-progress-card"
    );

    const completed = progress.attempted_exercises;

    const total = progress.total_exercises;

    card.appendChild(
        element(
            "strong",
            `${completed} / ${total} esercizi svolti`
        )
    );

    const bar = element("progress");

    bar.max = total || 1;

    bar.value = completed;

    card.appendChild(bar);

    const details = element(
        "div",
        null,
        "progress-details"
    );

    const accuracy = progress.accuracy === null
        ? "—"
        : `${progress.accuracy}%`;

    details.append(
        element(
            "span",
            `Corrette: ${progress.correct_exercises}`,
            "success"
        ),
        element(
            "span",
            `Errate: ${progress.incorrect_exercises}`,
            "error"
        ),
        element(
            "span",
            `Da verificare: ${progress.needs_review}`
        ),
        element(
            "span",
            `Precisione: ${accuracy}`
        ),
        element(
            "span",
            `Tentativi: ${progress.total_attempts}`
        )
    );

    card.appendChild(details);

    if (progress.all_evaluated) {
        card.appendChild(
            element(
                "p",
                "Hai completato tutti gli esercizi.",
                "success"
            )
        );
    }

    elements.progress.appendChild(card);
}


async function refreshProgress() {
    const progress = await request(
        `${lessonPath(currentLesson)}/progress`
    );

    renderProgress(progress);
}


// ---------------------------------------------------------
// EXERCISE RENDERING
// ---------------------------------------------------------

function renderFeedback(attempt) {
    const feedback = element(
        "div",
        null,
        `exercise-feedback ${attempt.status}`
    );

    feedback.appendChild(
        element(
            "strong",
            RESULT_NAMES[attempt.status] ??
            attempt.status
        )
    );

    feedback.appendChild(
        element(
            "p",
            `Ultima risposta: ${attempt.answer}`
        )
    );

    if (
        attempt.status === "needs_review"
    ) {
        feedback.appendChild(
            element(
                "p",
                "Cevabın mevcut cevap anahtarında bulunmadı. "
                + "Bu durum cevabın kesin olarak yanlış "
                + "olduğu anlamına gelmez."
            )
        );
    }

    if (attempt.expected_answers?.length) {
        feedback.appendChild(
            element(
                "p",
                `Risposte di riferimento: ${
                    attempt.expected_answers.join(" / ")
                }`
            )
        );
    }

    if (attempt.explanation_tr) {
        feedback.appendChild(
            element(
                "p",
                attempt.explanation_tr
            )
        );
    }

    if (attempt.review) {
        const review = attempt.review.result;

        if (review.feedback_tr) {
            feedback.appendChild(
                element(
                    "p",
                    review.feedback_tr
                )
            );
        }

        if (review.corrected_answer) {
            feedback.appendChild(
                element(
                    "p",
                    `Correzione: ${review.corrected_answer}`
                )
            );
        }

        if (review.natural_alternative) {
            feedback.appendChild(
                element(
                    "p",
                    `Alternativa naturale: ${
                        review.natural_alternative
                    }`
                )
            );
        }

        feedback.appendChild(
            element(
                "p",
                `Confidenza IA: ${
                    Math.round(review.confidence * 100)
                }%`,
                "muted small"
            )
        );

        const tokens =
            attempt.review.usage?.total_token_count;

        if (Number.isFinite(tokens)) {
            feedback.appendChild(
                element(
                    "p",
                    `Token della valutazione: ${tokens}`,
                    "muted small"
                )
            );
        }

    } else if (
        attempt.status === "needs_review"
    ) {
        feedback.appendChild(
            button(
                "Verifica con IA",
                () => run(
                    () => reviewAnswer(attempt)
                ),
                "primary"
            )
        );
    }

    return feedback;
}


function renderExercise(exercise, index) {
    const card = element(
        "article",
        null,
        "exercise-card"
    );

    const previous = latestAttempts.get(index);

    const savedAnswer = (
        drafts.get(index) ??
        previous?.answer ??
        ""
    );

    card.append(
        badge(
            EXERCISE_NAMES[exercise.exercise_type]
            ?? exercise.exercise_type
        ),
        element(
            "p",
            `Esercizio ${index + 1}`,
            "muted small"
        ),
        element(
            "p",
            exercise.instruction_tr
        ),
        element(
            "p",
            exercise.question,
            "exercise-question"
        )
    );

    let getAnswer;

    if (
        exercise.exercise_type === "multiple_choice"
    ) {
        const options = [];

        for (const option of exercise.options) {
            const label = element(
                "label",
                null,
                "exercise-option"
            );

            const radio = element("input");

            radio.type = "radio";
            radio.name = `exercise-${index}`;
            radio.value = option;

            radio.checked = option === savedAnswer;

            radio.addEventListener("change", () => {
                if (radio.checked) {
                    drafts.set(index, option);
                }
            });

            label.append(
                radio,
                element("span", option)
            );

            options.push(radio);

            card.appendChild(label);
        }

        getAnswer = () => (
            options.find(
                (option) => option.checked
            )?.value ?? ""
        );

    } else {
        const input = element("textarea");

        input.placeholder =
            "Scrivi la tua risposta...";

        input.maxLength = 2000;

        input.value = savedAnswer;

        input.addEventListener("input", () => {
            drafts.set(
                index,
                input.value
            );
        });

        card.appendChild(input);

        getAnswer = () => input.value;
    }

    const submit = button(
        previous ? "Rispondi di nuovo" : "Controlla",
        () => run(
            () => submitAnswer(
                index,
                getAnswer()
            )
        ),
        "primary"
    );

    submit.classList.add("exercise-submit");

    card.appendChild(submit);

    if (previous) {
        card.appendChild(
            renderFeedback(previous)
        );
    }

    return card;
}


function renderExercises() {
    elements.exerciseList.replaceChildren();

    currentLesson.content.exercises.forEach(
        (exercise, index) => {
            elements.exerciseList.appendChild(
                renderExercise(
                    exercise,
                    index
                )
            );
        }
    );
}


// ---------------------------------------------------------
// EXERCISE EVALUATION
// ---------------------------------------------------------

async function submitAnswer(index, answer) {
    answer = answer.trim();

    if (!answer) {
        setStatus(
            "Inserisci una risposta.",
            "error"
        );

        return;
    }

    const attempt = await post(
        `${lessonPath(currentLesson)}/attempts`,
        {
            exercise_index: index,
            answer,
        }
    );

    latestAttempts.set(
        index,
        attempt
    );

    drafts.delete(index);

    renderExercises();

    try {
        await refreshProgress();

    } catch (error) {
        setStatus(
            `Risposta salvata. Progresso non aggiornato: ${
                error.message
            }`,
            "error"
        );

        return;
    }

    setStatus(
        "Risposta salvata.",
        "success"
    );
}


async function reviewAnswer(attempt) {
    setStatus(
        "Verifica della risposta con IA..."
    );

    const path = (
        `${lessonPath(currentLesson)}/attempts/`
        + `${encodeURIComponent(attempt.attempt_id)}/review`
    );

    const updated = await request(
        path,
        {
            method: "POST",
        }
    );

    latestAttempts.set(
        updated.exercise_index,
        updated
    );

    renderExercises();

    try {
        await refreshProgress();

    } catch (error) {
        setStatus(
            `Valutazione salvata. Progresso non aggiornato: ${
                error.message
            }`,
            "error"
        );

        return;
    }

    setStatus(
        "Verifica completata.",
        "success"
    );
}


// ---------------------------------------------------------
// EVENTS
// ---------------------------------------------------------

elements.topicSearch.addEventListener(
    "input",
    renderTopics
);

elements.groupFilter.addEventListener(
    "change",
    renderTopics
);

elements.levelFilter.addEventListener(
    "change",
    renderTopics
);

elements.savedOnly.addEventListener(
    "change",
    renderTopics
);


elements.closeLesson.addEventListener(
    "click",
    () => {
        currentLesson = null;

        latestAttempts.clear();

        drafts.clear();

        elements.lessonView.hidden = true;
    }
);


elements.lessonVersion.addEventListener(
    "change",
    () => run(async () => {
        if (!currentLesson) {
            return;
        }

        const topicId =
            currentLesson.context.topic_id;

        const lessonId =
            elements.lessonVersion.value;

        const lesson = await request(
            `${topicPath(topicId)}/${
                encodeURIComponent(lessonId)
            }`
        );

        await openLesson(lesson);
    })
);


elements.regenerate.addEventListener(
    "click",
    () => {
        if (!currentLesson || busy) {
            return;
        }

        const confirmed = window.confirm(
            "Generare una nuova versione? "
            + "Questa operazione utilizza l'API Gemini. "
            + "Le versioni precedenti saranno conservate."
        );

        if (!confirmed) {
            return;
        }

        const topicId =
            currentLesson.context.topic_id;

        void run(
            () => generateLesson(
                topicId,
                true
            )
        );
    }
);


run(refreshCatalog);