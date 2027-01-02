import { withAIFeedback } from "./ai-feedback.js?v=2";
const API_BASE = "/api/lessons";

const elements = {
    workspace: document.getElementById("lesson-workspace"),
    status: document.getElementById("page-status"),

    catalog: document.getElementById("catalog-view"),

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

    toggleRecommendations: document.getElementById(
        "toggle-recommendations"
    ),

    topicSearch: document.getElementById("topic-search"),
    groupFilter: document.getElementById("group-filter"),
    levelFilter: document.getElementById("level-filter"),
    savedOnly: document.getElementById("saved-only"),
    filteredCount: document.getElementById("filtered-count"),
    topicList: document.getElementById("topic-list"),

    pagination: document.getElementById("pagination"),
    previousPage: document.getElementById("previous-page"),
    nextPage: document.getElementById("next-page"),
    pageNumber: document.getElementById("page-number"),

    lessonView: document.getElementById("lesson-view"),
    lessonTitle: document.getElementById("lesson-title"),
    lessonSubtitle: document.getElementById("lesson-subtitle"),
    lessonInfo: document.getElementById("lesson-info"),
    lessonVersion: document.getElementById("lesson-version"),

    regenerate: document.getElementById("regenerate-lesson"),
    closeLesson: document.getElementById("close-lesson"),

    lessonContent: document.getElementById("lesson-content"),
    lessonExamples: document.getElementById("lesson-examples"),
    lessonSpeaking: document.getElementById("lesson-speaking"),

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

const PAGE_SIZE = 12;

let topicPage = 1;
let activeTab = "theory";
let catalogScroll = 0;
let showAllRecommendations = false;
let pendingRoute = false;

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

        if (pendingRoute) {
            pendingRoute = false;

            void run(restoreRoute);
        }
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
    const search = elements.topicSearch.value
        .trim()
        .toLowerCase();

    const group = elements.groupFilter.value;
    const level = elements.levelFilter.value;
    const savedOnly = elements.savedOnly.checked;

    const filtered = topics.filter(topic => {
        if (group && topic.group !== group) {
            return false;
        }

        if (level && topic.introduced_level !== level) {
            return false;
        }

        if (savedOnly && !topic.lesson.available) {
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
        ].some(value =>
            typeof value === "string" &&
            value.toLowerCase().includes(search)
        );
    });

    const totalPages = Math.max(
        1,
        Math.ceil(filtered.length / PAGE_SIZE)
    );

    topicPage = Math.max(
        1,
        Math.min(topicPage, totalPages)
    );

    const start = (topicPage - 1) * PAGE_SIZE;

    const end = Math.min(
        start + PAGE_SIZE,
        filtered.length
    );

    elements.topicList.replaceChildren();

    elements.filteredCount.textContent =
        filtered.length
            ? `${start + 1}–${end} di ${filtered.length} argomenti`
            : "Nessun argomento trovato";

    for (const topic of filtered.slice(start, end)) {
        elements.topicList.appendChild(
            createTopicCard(topic)
        );
    }

    elements.pagination.hidden = totalPages <= 1;

    elements.pageNumber.textContent =
        `${topicPage} / ${totalPages}`;

    elements.previousPage.disabled =
        topicPage <= 1;

    elements.nextPage.disabled =
        topicPage >= totalPages;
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

    const priorities = (plan?.priorities ?? [])
        .map(recommendation => ({
            recommendation,
            topic: topics.find(
                item =>
                    item.topic_id === recommendation.topic_id
            ),
        }))
        .filter(item => item.topic);

    const visible = showAllRecommendations
        ? priorities
        : priorities.slice(0, 3);

    for (const item of visible) {
        elements.recommendations.appendChild(
            createTopicCard(
                item.topic,
                item.recommendation
            )
        );
    }

    if (!visible.length) {
        elements.recommendations.appendChild(
            element(
                "p",
                "Nessuna raccomandazione disponibile.",
                "muted"
            )
        );
    }

    elements.toggleRecommendations.hidden =
        priorities.length <= 3;

    elements.toggleRecommendations.textContent =
        showAllRecommendations
            ? "Mostra meno"
            : "Mostra tutte";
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

    const lesson = await withAIFeedback(
        "lesson-generation",
        "Preparazione della lezione...",
        () => post(
            `${topicPath(topicId)}/generate`,
            { force }
        )
    );

    await openLesson(lesson);

    try {
        await refreshCatalog();

    } catch (error) {
        setStatus(
            `Lezione salvata. Catalogo non aggiornato: ${error.message}`,
            "error"
        );

        return;
    }

    setStatus(
        "Lezione disponibile.",
        "success"
    );
}


async function openLesson(
    lesson,
    updateRoute = true
) {
    const fromCatalog = currentLesson === null;

    const path = lessonPath(lesson);

    const [
        attempts,
        progress,
        historyRecords,
    ] = await Promise.all([
        request(`${path}/attempts`),
        request(`${path}/progress`),
        request(
            `${topicPath(lesson.context.topic_id)}/history`
        ),
    ]);

    if (pendingRoute) {
        return;
    }

    if (fromCatalog) {
        catalogScroll = window.scrollY;
    }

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
    renderHistory(historyRecords);
    renderProgress(progress);
    renderExercises();

    // Hide the catalog and display the lesson.
    elements.catalog.hidden = true;
    elements.lessonView.hidden = false;

    setLessonTab(
        fromCatalog ? "theory" : activeTab
    );

    if (updateRoute) {
        const url = new URL(window.location.href);

        url.searchParams.set(
            "topic",
            lesson.context.topic_id
        );

        url.searchParams.set(
            "lesson",
            lesson.lesson_id
        );

        const state = {
            lessonFromCatalog:
                fromCatalog ||
                Boolean(history.state?.lessonFromCatalog),
        };

        if (fromCatalog) {
            history.pushState(state, "", url);
        } else {
            history.replaceState(state, "", url);
        }
    }

    document.title =
        `${lesson.content.title_it} | Italian Tutor`;

    elements.lessonTitle.focus({
        preventScroll: true,
    });

    window.scrollTo({
        top: 0,
        behavior: "auto",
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

function setLessonTab(tab) {
    activeTab = tab;

    for (const button of document.querySelectorAll(
        "[data-lesson-tab]"
    )) {
        button.setAttribute(
            "aria-pressed",
            String(button.dataset.lessonTab === tab)
        );
    }

    for (const panel of document.querySelectorAll(
        "[data-lesson-panel]"
    )) {
        panel.hidden =
            panel.dataset.lessonPanel !== tab;
    }
}


function renderInto(target, callback) {
    const start =
        elements.lessonContent.children.length;

    callback();

    const created = Array.from(
        elements.lessonContent.children
    ).slice(start);

    target.append(...created);
}

function renderLessonSpeaking() {
    elements.lessonSpeaking.replaceChildren();

    const lesson = currentLesson;

    const tasks =
        lesson.content.speaking_tasks_it ?? [];

    if (!tasks.length) {
        elements.lessonSpeaking.appendChild(
            element(
                "p",
                "Nessun esercizio orale disponibile.",
                "muted"
            )
        );

        return;
    }

    tasks.forEach((task, index) => {
        const card = element(
            "article",
            null,
            "example-card"
        );

        card.appendChild(
            element("p", task)
        );

        const start = button(
            "🎙 Rispondi a voce",
            () => {
                const params = new URLSearchParams({
                    mode: "oral_response",
                    topic: lesson.context.topic_id,
                    lesson: lesson.lesson_id,
                    task: String(index),
                });

                window.location.href =
                    `/static/speaking.html?${params}`;
            },
            "primary"
        );

        card.appendChild(start);

        elements.lessonSpeaking.appendChild(card);
    });
}

function renderLesson() {
    const lesson = currentLesson;
    const content = lesson.content;

    elements.lessonTitle.textContent =
        content.title_it;

    elements.lessonSubtitle.textContent =
        content.title_tr;

    const personalized =
        lesson.context.personalized
            ? "Personalizzata"
            : "Lezione generale";

    elements.lessonInfo.textContent =
        `${personalized} · ` +
        `${formatDate(lesson.created_at)} · ` +
        lesson.model;

    elements.lessonContent.replaceChildren();
    elements.lessonExamples.replaceChildren();
    elements.lessonSpeaking.replaceChildren();


    // TEORIA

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

    renderTextBlock(
        "Riepilogo",
        content.summary_tr
    );


    // ESEMPI

    renderInto(
        elements.lessonExamples,
        () => {
            renderPersonalErrors(lesson.context);

            renderCommonMistakes(
                content.common_mistakes
            );

            renderExamples(content.examples);
        }
    );


    // PARLA

    renderLessonSpeaking();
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

    const updated = await withAIFeedback(
        "written-review",
        "Verifica della risposta con IA...",
        () => request(
            path,
            { method: "POST" }
        )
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

function showCatalog() {
    currentLesson = null;

    latestAttempts.clear();
    drafts.clear();

    elements.lessonView.hidden = true;
    elements.catalog.hidden = false;

    document.title = "Lezioni | Italian Tutor";

    window.scrollTo({
        top: catalogScroll,
        behavior: "auto",
    });
}


async function restoreRoute() {
    const params = new URLSearchParams(
        window.location.search
    );

    const topicId = params.get("topic");
    const lessonId = params.get("lesson");

    if (!topicId) {
        showCatalog();
        return;
    }

    if (
        currentLesson?.context.topic_id === topicId &&
        currentLesson.lesson_id === lessonId
    ) {
        return;
    }

    const version = lessonId
        ? encodeURIComponent(lessonId)
        : "latest";

    const lesson = await request(
        `${topicPath(topicId)}/${version}`
    );

    await openLesson(lesson, false);

    if (
        params.get("tab") === "speaking"
    ) {
        setLessonTab("speaking");
    }
}


function resetFilters() {
    topicPage = 1;
    renderTopics();
}


elements.topicSearch.addEventListener(
    "input",
    resetFilters
);

elements.groupFilter.addEventListener(
    "change",
    resetFilters
);

elements.levelFilter.addEventListener(
    "change",
    resetFilters
);

elements.savedOnly.addEventListener(
    "change",
    resetFilters
);


function changeTopicPage(delta) {
    topicPage += delta;

    renderTopics();

    document.getElementById(
        "catalog-panel"
    ).scrollIntoView({
        block: "start",
        behavior: "auto",
    });
}


elements.previousPage.addEventListener(
    "click",
    () => changeTopicPage(-1)
);

elements.nextPage.addEventListener(
    "click",
    () => changeTopicPage(1)
);


elements.toggleRecommendations.addEventListener(
    "click",
    () => {
        showAllRecommendations =
            !showAllRecommendations;

        renderRecommendations();
    }
);


for (const tab of document.querySelectorAll(
    "[data-lesson-tab]"
)) {
    tab.addEventListener(
        "click",
        () => setLessonTab(
            tab.dataset.lessonTab
        )
    );
}


elements.closeLesson.addEventListener(
    "click",
    () => {
        if (busy) {
            return;
        }

        if (history.state?.lessonFromCatalog) {
            history.back();
            return;
        }

        const url = new URL(
            window.location.href
        );

        url.searchParams.delete("topic");
        url.searchParams.delete("lesson");
        url.searchParams.delete("tab");

        history.replaceState(null, "", url);

        showCatalog();
    }
);


window.addEventListener(
    "popstate",
    () => {
        if (busy) {
            pendingRoute = true;
            return;
        }

        void run(restoreRoute);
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
            "Generare una nuova versione? " +
            "Questa operazione utilizza l'API Gemini. " +
            "Le versioni precedenti saranno conservate."
        );

        if (!confirmed) {
            return;
        }

        const topicId =
            currentLesson.context.topic_id;

        void run(
            () => generateLesson(topicId, true)
        );
    }
);


void run(async () => {
    await refreshCatalog();
    await restoreRoute();
});