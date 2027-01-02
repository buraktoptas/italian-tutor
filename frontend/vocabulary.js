import { withAIFeedback } from "./ai-feedback.js";

const API_BASE = "/api/vocabulary";

const byId = (id) => document.getElementById(id);

const elements = {
    workspace: byId("vocabulary-workspace"),
    status: byId("page-status"),

    totalCards: byId("total-cards"),
    newCards: byId("new-cards"),
    dueCards: byId("due-cards"),
    scheduledCards: byId("scheduled-cards"),
    availableCount: byId("available-count"),

    reviewTab: byId("review-tab"),
    dictionaryTab: byId("dictionary-tab"),
    reviewPanel: byId("review-panel"),
    dictionaryPanel: byId("dictionary-panel"),

    reviewMode: byId("review-mode"),
    startReview: byId("start-review"),
    stopReview: byId("stop-review"),
    reviewArea: byId("review-area"),
    reviewPosition: byId("review-position"),
    reviewProgress: byId("review-progress"),
    reviewFeedback: byId("review-feedback"),

    flashcardWord: byId("flashcard-word"),
    flashcardStatus: byId("flashcard-status"),
    flashcardAnswer: byId("flashcard-answer"),
    flashcardMeanings: byId("flashcard-meanings"),
    flashcardExamples: byId("flashcard-examples"),

    listenWord: byId("listen-word"),
    revealAnswer: byId("reveal-answer"),
    ratingButtons: byId("rating-buttons"),

    refresh: byId("refresh-button"),
    search: byId("word-search"),
    filter: byId("status-filter"),
    filteredCount: byId("filtered-count"),
    wordList: byId("word-list"),

    addWord: byId("add-word"),
    editorSection: byId("editor-section"),
    editorTitle: byId("editor-title"),
    wordForm: byId("word-form"),
    editorExpression: byId("editor-expression"),
    editorMeanings: byId("editor-meanings"),
    editorExamples: byId("editor-examples"),
    editorNotes: byId("editor-notes"),
    editorFavorite: byId("editor-favorite"),

    autoMeanings: byId("auto-meanings"),
    autoExamples: byId("auto-examples"),
    autoMeaningsLabel: byId("auto-meanings-label"),
    autoExamplesLabel: byId("auto-examples-label"),

    cancelEditor: byId("cancel-editor"),

    detailSection: byId("detail-section"),
    detailTitle: byId("detail-title"),
    detailContent: byId("detail-content"),
    closeDetails: byId("close-details"),
    editorFields: byId("editor-fields"),
    editorManualToggle: byId("editor-manual-toggle"),
    editorSubmit: byId("editor-submit"),
};


const STATUS_NAMES = {
    new: "Nuova",
    due: "Da ripassare",
    scheduled: "Programmata",
    archived: "Archiviata",
};

const RATING_NAMES = {
    again: "Non ricordavo",
    hard: "Difficile",
    good: "Bene",
    easy: "Facile",
};


let cards = [];
let summary = null;

let queue = [];
let total = 0;
let completed = 0;

let reviewing = false;
let revealed = false;
let busy = false;

let pendingReview = null;

let reviewMode = "it_tr";
let currentDirection = "it_tr";

let editingCard = null;
let automaticCreate = true;

// ---------------------------------------------------------
// COMMON HELPERS
// ---------------------------------------------------------

function element(tag, text = null, className = null) {
    const node = document.createElement(tag);

    if (text !== null) {
        node.textContent = text;
    }

    if (className) {
        node.className = className;
    }

    return node;
}


function button(text, callback) {
    const node = element(
        "button",
        text,
        "button secondary"
    );

    node.type = "button";
    node.addEventListener("click", callback);

    return node;
}


function setStatus(message, type = "") {
    elements.status.textContent = message;
    elements.status.className = type;
}


function updateControls() {
    elements.workspace.disabled = busy;

    elements.startReview.disabled = (
        reviewing ||
        busy ||
        !summary?.available_cards
    );

    elements.dictionaryTab.disabled = reviewing;
    elements.reviewMode.disabled = reviewing;

    elements.revealAnswer.hidden = revealed;
    elements.ratingButtons.hidden = !revealed;

    elements.listenWord.hidden = (
        currentDirection === "tr_it" &&
        !revealed
    );

    for (const item of elements.ratingButtons
        .querySelectorAll("[data-rating]")) {

        item.disabled = (
            busy ||
            (
                pendingReview !== null &&
                pendingReview.rating !== item.dataset.rating
            )
        );
    }
}


async function run(action) {
    if (busy) {
        return;
    }

    busy = true;

    updateControls();
    setStatus("");

    try {
        await action();

    } catch (error) {
        console.error(error);

        setStatus(error.message, "error");

        if (reviewing) {
            elements.reviewFeedback.textContent =
                error.message;
        } else {
            elements.status.scrollIntoView({
                behavior: "smooth",
                block: "nearest",
            });
        }

    } finally {
        busy = false;

        updateControls();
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

    let data;

    try {
        data = await response.json();

    } catch {
        throw new Error(
            `Errore HTTP ${response.status}`
        );
    }

    if (!response.ok) {
        let detail = `Errore HTTP ${response.status}`;

        if (typeof data.detail === "string") {
            detail = data.detail;

        } else if (Array.isArray(data.detail)) {
            detail = data.detail
                .map((item) => item.msg)
                .filter(Boolean)
                .join("; ") || detail;
        }

        throw new Error(detail);
    }

    return data;
}


function send(path, method, payload) {
    return request(path, {
        method,
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
    });
}


function formatDate(value) {
    if (!value) {
        return "—";
    }

    return new Date(value).toLocaleString("it-IT");
}


function appendList(container, title, values) {
    if (!values?.length) {
        return;
    }

    container.appendChild(
        element("h3", title)
    );

    const list = element("ul");

    for (const value of values) {
        list.appendChild(
            element("li", value)
        );
    }

    container.appendChild(list);
}


function splitLines(value) {
    return [
        ...new Set(
            value
                .split(/\r?\n/)
                .map((item) => item.trim())
                .filter(Boolean)
        )
    ];
}


function showView(view) {
    if (view === "dictionary" && reviewing) {
        return;
    }

    const isReview = view === "review";

    elements.reviewPanel.hidden = !isReview;
    elements.dictionaryPanel.hidden = isReview;

    elements.reviewTab.className =
        `button ${isReview ? "primary" : "secondary"}`;

    elements.dictionaryTab.className =
        `button ${isReview ? "secondary" : "primary"}`;

    elements.reviewTab.setAttribute(
        "aria-pressed",
        String(isReview)
    );

    elements.dictionaryTab.setAttribute(
        "aria-pressed",
        String(!isReview)
    );
}


// ---------------------------------------------------------
// ITALIAN SPEECH
// ---------------------------------------------------------

function getItalianVoice() {
    if (!("speechSynthesis" in window)) {
        return null;
    }

    const voices = speechSynthesis.getVoices()
        .filter((voice) =>
            voice.lang.toLowerCase().startsWith("it")
        );

    return (
        voices.find((voice) => voice.localService) ??
        voices.find((voice) =>
            voice.lang.toLowerCase() === "it-it"
        ) ??
        voices[0] ??
        null
    );
}


function stopSpeech() {
    if ("speechSynthesis" in window) {
        speechSynthesis.cancel();
    }
}


function speak(text) {
    const voice = getItalianVoice();

    if (!voice) {
        setStatus(
            "Nessuna voce italiana disponibile.",
            "error"
        );

        return;
    }

    stopSpeech();

    const utterance = new SpeechSynthesisUtterance(
        text
    );

    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterance.rate = 0.9;

    utterance.onerror = (event) => {
        if (
            event.error !== "interrupted" &&
            event.error !== "canceled"
        ) {
            setStatus(
                "Impossibile riprodurre la voce.",
                "error"
            );
        }
    };

    speechSynthesis.speak(utterance);
}


// ---------------------------------------------------------
// VOCABULARY CATALOG
// ---------------------------------------------------------

function renderSummary() {
    elements.totalCards.textContent =
        summary.total_cards;

    elements.newCards.textContent =
        summary.new_cards;

    elements.dueCards.textContent =
        summary.due_cards;

    elements.scheduledCards.textContent =
        summary.scheduled_cards;

    elements.availableCount.textContent =
        `${summary.available_cards} espressioni disponibili`;
}


function renderCards() {
    elements.wordList.replaceChildren();

    const search = elements.search.value
        .trim()
        .normalize("NFC")
        .toLowerCase();

    const filter = elements.filter.value;

    const filtered = cards.filter((card) => {
        if (filter === "archived") {
            if (!card.archived) {
                return false;
            }
        } else {
            if (card.archived) {
                return false;
            }

            if (
                filter === "favorite" &&
                !card.favorite
            ) {
                return false;
            }

            if (
                filter &&
                filter !== "favorite" &&
                card.status !== filter
            ) {
                return false;
            }
        }

        return [
            card.expression,
            ...card.meanings_tr,
        ].some((value) =>
            value
                .normalize("NFC")
                .toLowerCase()
                .includes(search)
        );
    });

    filtered.sort((first, second) =>
        Number(second.favorite) -
        Number(first.favorite) ||
        first.expression.localeCompare(
            second.expression,
            "it"
        )
    );

    elements.filteredCount.textContent =
        `${filtered.length} espressioni`;

    for (const card of filtered) {
        const row = element(
            "article",
            null,
            "vocabulary-item"
        );

        const info = element(
            "div",
            null,
            "vocabulary-info"
        );

        info.append(
            element(
                "h3",
                card.expression
            ),
            element(
                "p",
                card.meanings_tr.join(" / ")
            ),
            element(
                "span",
                STATUS_NAMES[card.status],
                `vocabulary-status ${card.status}`
            )
        );

        if (card.manually_added) {
            info.appendChild(
                element(
                    "p",
                    card.enrichment
                    ? "Aggiunta con IA"
                    : "Aggiunta manualmente",
                    "small muted"
                )
            );
        }

        if (card.study && !card.archived) {
            info.appendChild(
                element(
                    "p",
                    `Prossimo ripasso: ${
                        formatDate(card.study.due_at)
                    }`,
                    "small muted"
                )
            );
        }

        const actions = element(
            "div",
            null,
            "vocabulary-actions"
        );

        const favoriteButton = button(
            card.favorite ? "★" : "☆",
            () => run(() => changeCard(
                card,
                { favorite: !card.favorite },
                card.favorite
                    ? "Rimossa dai preferiti."
                    : "Aggiunta ai preferiti."
            ))
        );

        favoriteButton.classList.add(
            "favorite-button"
        );

        favoriteButton.setAttribute(
            "aria-label",
            card.favorite
                ? "Rimuovi dai preferiti"
                : "Aggiungi ai preferiti"
        );

        favoriteButton.setAttribute(
            "aria-pressed",
            String(card.favorite)
        );

        actions.append(
            favoriteButton,

            button(
                "Ascolta",
                () => speak(card.expression)
            ),

            button(
                "Dettagli",
                () => run(
                    () => showDetails(card.card_id)
                )
            ),

            button(
                "Modifica",
                () => openEditor(card)
            ),

            button(
                card.archived
                    ? "Ripristina"
                    : "Archivia",
                () => run(
                    () => toggleArchive(card)
                )
            )
        );

        row.append(info, actions);

        elements.wordList.appendChild(row);
    }

    if (!filtered.length) {
        elements.wordList.appendChild(
            element(
                "p",
                "Nessuna espressione trovata.",
                "muted"
            )
        );
    }
}


async function refreshData() {
    [summary, cards] = await Promise.all([
        request("/summary"),
        request("/cards?include_archived=true"),
    ]);

    renderSummary();
    renderCards();
    updateControls();
}


async function refreshAfterSave(message) {
    try {
        await refreshData();

        setStatus(message, "success");

    } catch (error) {
        setStatus(
            `${message} Aggiornamento fallito: ${error.message}`,
            "error"
        );
    }
}


async function changeCard(card, changes, message) {
    await send(
        `/cards/${card.card_id}`,
        "PATCH",
        changes
    );

    closeDetails();

    await refreshAfterSave(message);
}


async function toggleArchive(card) {
    if (
        !card.archived &&
        !window.confirm(
            `Archiviare "${card.expression}"? ` +
            "Lo storico dei ripassi sarà conservato."
        )
    ) {
        return;
    }

    await changeCard(
        card,
        { archived: !card.archived },
        card.archived
            ? "Espressione ripristinata."
            : "Espressione archiviata."
    );
}


// ---------------------------------------------------------
// PERSONAL DICTIONARY EDITOR
// ---------------------------------------------------------

function setEditorMode(automatic) {
    automaticCreate = (
        automatic &&
        editingCard === null
    );

    elements.editorFields.hidden =
        automaticCreate;

    elements.editorManualToggle.hidden =
        editingCard !== null;

    elements.editorManualToggle.textContent =
        automaticCreate
            ? "Inserisci manualmente"
            : "Usa l'intelligenza artificiale";

    elements.editorSubmit.textContent =
        automaticCreate
            ? "Aggiungi con IA"
            : "Salva";

    updateEditorFields();
}

function updateEditorFields() {
    elements.editorMeanings.disabled = (
        automaticCreate ||
        elements.autoMeanings.checked
    );

    elements.editorMeanings.required = (
        !automaticCreate &&
        !elements.autoMeanings.checked
    );

    elements.editorExamples.disabled = (
        automaticCreate ||
        elements.autoExamples.checked
    );
}


function openEditor(card = null) {
    if (busy || reviewing) {
        return;
    }

    closeDetails();

    editingCard = card;

    const hasSource = (
        card !== null &&
        (
            card.observation_count > 0 ||
            card.enrichment != null
        )
    );

    elements.editorTitle.textContent = card
        ? "Modifica espressione"
        : "Nuova espressione";

    elements.editorExpression.value =
        card?.expression ?? "";

    elements.editorExpression.readOnly =
        card !== null;

    elements.editorMeanings.value =
        card?.meanings_tr.join("\n") ?? "";

    elements.editorExamples.value =
        card?.examples_it.join("\n") ?? "";

    elements.editorNotes.value =
        card?.notes ?? "";

    elements.editorFavorite.checked =
        card?.favorite ?? false;

    elements.autoMeaningsLabel.hidden = !hasSource;
    elements.autoExamplesLabel.hidden = !hasSource;

    elements.autoMeanings.checked = (
        hasSource &&
        card.manual_meanings_tr === null
    );

    elements.autoExamples.checked = (
        hasSource &&
        card.manual_examples_it === null
    );

    setEditorMode(card === null);

    elements.editorSection.hidden = false;

    elements.editorSection.scrollIntoView({
        behavior: "smooth",
        block: "start",
    });

    if (card) {
        if (!elements.editorMeanings.disabled) {
            elements.editorMeanings.focus();
        }
    } else {
        elements.editorExpression.focus();
    }
}


function closeEditor() {
    editingCard = null;

    elements.editorSection.hidden = true;

    elements.wordForm.reset();

    elements.editorExpression.readOnly = false;
}

async function saveAutomaticWord() {
    const expression =
        elements.editorExpression.value.trim();

    if (!expression) {
        throw new Error(
            "Inserisci un'espressione italiana."
        );
    }

    elements.editorSubmit.textContent =
        "Generazione in corso...";

    setStatus(
        "Preparazione dell'espressione..."
    );

    let result;

    try {
        result = await withAIFeedback(
            "vocabulary-enrichment",
            `Preparazione di «${expression}»...`,
            () => send(
                "/enrich",
                "POST",
                { expression }
            )
        );

    } finally {
        elements.editorSubmit.textContent =
            "Aggiungi con IA";
    }

    const card = result.card;

    elements.search.value = "";

    elements.filter.value = (
        card.archived
            ? "archived"
            : ""
    );

    closeEditor();

    let message;

    if (result.created) {
        message =
            "Espressione generata e salvata.";

    } else if (card.archived) {
        message =
            "Espressione già presente nell'archivio.";

    } else {
        message =
            "Espressione già presente nel dizionario.";
    }

    await refreshAfterSave(message);

    try {
        await showDetails(card.card_id);

    } catch (error) {
        setStatus(
            `${message} Dettagli non disponibili.`,
            "error"
        );
    }
}

async function saveEditor() {
    const meanings = splitLines(
        elements.editorMeanings.value
    );

    if (
        editingCard === null &&
        automaticCreate
    ) {
        await saveAutomaticWord();

        return;
    }

    const examples = splitLines(
        elements.editorExamples.value
    );

    if (
        !elements.autoMeanings.checked &&
        !meanings.length
    ) {
        throw new Error(
            "Inserisci almeno un significato."
        );
    }

    const notes = elements.editorNotes.value.trim();

    const favorite = elements.editorFavorite.checked;

    if (editingCard) {
        await send(
            `/cards/${editingCard.card_id}`,
            "PATCH",
            {
                manual_meanings_tr:
                    elements.autoMeanings.checked
                        ? null
                        : meanings,

                manual_examples_it:
                    elements.autoExamples.checked
                        ? null
                        : examples,

                notes,
                favorite,
            }
        );

        closeEditor();

        await refreshAfterSave(
            "Espressione aggiornata."
        );

    } else {
        const expression =
            elements.editorExpression.value.trim();

        if (!expression) {
            throw new Error(
                "Inserisci un'espressione italiana."
            );
        }

        await send(
            "/cards",
            "POST",
            {
                expression,
                meanings_tr: meanings,
                examples_it: examples,
                notes,
                favorite,
            }
        );

        elements.filter.value = "";
        elements.search.value = "";

        closeEditor();

        await refreshAfterSave(
            "Espressione aggiunta al dizionario."
        );
    }
}


// ---------------------------------------------------------
// FLASHCARD TRAINING
// ---------------------------------------------------------

function getDirection() {
    if (reviewMode === "mixed") {
        return completed % 2 === 0
            ? "it_tr"
            : "tr_it";
    }

    return reviewMode;
}


function renderFlashcard() {
    const card = queue[0];

    if (!card) {
        finishReview();
        return;
    }

    stopSpeech();

    revealed = false;
    pendingReview = null;

    currentDirection = getDirection();

    elements.reviewPosition.textContent =
        `Espressione ${completed + 1} di ${total}`;

    elements.reviewProgress.max = total;
    elements.reviewProgress.value = completed;

    const directionLabel =
        currentDirection === "it_tr"
            ? "Italiano → Turco"
            : "Turco → Italiano";

    elements.flashcardStatus.textContent =
        `${STATUS_NAMES[card.status]} · ${directionLabel}`;

    elements.flashcardMeanings.replaceChildren();
    elements.flashcardExamples.replaceChildren();

    if (currentDirection === "it_tr") {
        elements.flashcardWord.textContent =
            card.expression;

        for (const meaning of card.meanings_tr) {
            elements.flashcardMeanings.appendChild(
                element("p", meaning)
            );
        }

    } else {
        elements.flashcardWord.textContent =
            card.meanings_tr.join(" / ");

        elements.flashcardMeanings.appendChild(
            element("p", card.expression)
        );
    }

    for (const example of card.examples_it) {
        elements.flashcardExamples.appendChild(
            element("p", example)
        );
    }

    elements.flashcardAnswer.hidden = true;
    elements.reviewArea.hidden = false;

    updateControls();
}


async function startReview() {
    queue = await request(
        "/queue?limit=20&new_limit=10"
    );

    if (!queue.length) {
        setStatus(
            "Nessun ripasso disponibile."
        );

        return;
    }

    reviewMode = elements.reviewMode.value;

    reviewing = true;

    total = queue.length;
    completed = 0;

    elements.reviewFeedback.textContent = "";

    renderFlashcard();
}


function revealAnswer() {
    if (
        busy ||
        !reviewing ||
        !queue.length
    ) {
        return;
    }

    revealed = true;

    elements.flashcardAnswer.hidden = false;

    updateControls();
}


function finishReview() {
    stopSpeech();

    reviewing = false;
    revealed = false;

    pendingReview = null;
    queue = [];

    elements.reviewArea.hidden = true;

    setStatus(
        `Ripasso terminato: ${completed} / ${total} espressioni.`,
        "success"
    );

    updateControls();
}


async function rateCard(rating) {
    if (
        !reviewing ||
        !revealed ||
        !queue.length
    ) {
        return;
    }

    const card = queue[0];

    if (pendingReview) {
        if (pendingReview.rating !== rating) {
            throw new Error(
                "Riprova con la stessa valutazione " +
                "per evitare duplicati."
            );
        }

    } else {
        pendingReview = {
            review_id: crypto.randomUUID(),
            rating,
        };
    }

    const state = await send(
        `/cards/${card.card_id}/review`,
        "POST",
        pendingReview
    );

    const feedback =
        `${card.expression}: ${RATING_NAMES[rating]}. ` +
        `Prossimo ripasso: ${formatDate(state.due_at)}.`;

    completed++;

    queue.shift();

    pendingReview = null;

    if (queue.length) {
        renderFlashcard();

        elements.reviewFeedback.textContent =
            feedback;

    } else {
        finishReview();
    }

    try {
        await refreshData();

    } catch (error) {
        setStatus(
            `Ripasso salvato. Aggiornamento fallito: ${error.message}`,
            "error"
        );
    }
}


// ---------------------------------------------------------
// CARD DETAILS
// ---------------------------------------------------------

function closeDetails() {
    elements.detailSection.hidden = true;
}


async function showDetails(cardId) {
    const card = await request(
        `/cards/${encodeURIComponent(cardId)}`
    );

    closeEditor();

    elements.detailTitle.textContent =
        card.expression;

    elements.detailContent.replaceChildren();

    appendList(
        elements.detailContent,
        "Significati",
        card.meanings_tr
    );

    appendEnrichmentDetails(
        elements.detailContent,
        card
    );

    appendVocabularyExamples(
        elements.detailContent,
        card
    );

    appendList(
        elements.detailContent,
        "Espressioni correlate",
        card.related_expressions
    );

    if (card.notes) {
        elements.detailContent.append(
            element("h3", "Note personali"),
            element("p", card.notes, "personal-note")
        );
    }

    const info = element(
        "p",
        [
            card.enrichment
                ? "Aggiunta con IA"
                : card.manually_added
                    ? "Aggiunta manualmente"
                    : "Dalle conversazioni",
            `${card.session_count} conversazioni di origine`,
            STATUS_NAMES[card.status],
        ].join(" · "),
        "muted"
    );

    elements.detailContent.appendChild(info);

    if (card.observations?.length) {
        elements.detailContent.appendChild(
            element("h3", "Osservazioni originali")
        );
    }

    for (const observation of card.observations ?? []) {
        const source = observation.suggestion;

        const detail = element("details");

        detail.className = "source-observation";

        detail.append(
            element(
                "summary",
                formatDate(observation.observed_at)
            ),
            element("p", source.meaning_tr),
            element("p", source.explanation_tr),
            element("p", source.reason_tr, "small muted")
        );

        elements.detailContent.appendChild(detail);
    }

    elements.detailContent.appendChild(
        element("h3", "Storico dei ripassi")
    );

    if (!card.study?.reviews?.length) {
        elements.detailContent.appendChild(
            element(
                "p",
                "Nessun ripasso effettuato.",
                "muted"
            )
        );

    } else {
        const reviews = [
            ...card.study.reviews
        ].reverse();

        for (const review of reviews) {
            const row = element(
                "div",
                null,
                "review-history-item"
            );

            row.append(
                element(
                    "strong",
                    RATING_NAMES[review.rating]
                ),
                element(
                    "p",
                    formatDate(review.reviewed_at)
                ),
                element(
                    "p",
                    `Prossimo ripasso: ${formatDate(review.due_at)}`,
                    "muted small"
                )
            );

            elements.detailContent.appendChild(row);
        }
    }

    elements.detailSection.hidden = false;

    elements.detailSection.scrollIntoView({
        behavior: "smooth",
        block: "start",
    });
}

function appendVocabularyExamples(container, card) {
    if (!card.examples_it?.length) {
        return;
    }

    container.appendChild(
        element("h3", "Esempi")
    );

    const translations = new Map(
        (
            card.enrichment?.content.examples ?? []
        ).map((example) => [
            example.italian,
            example.translation_tr,
        ])
    );

    for (const example of card.examples_it) {
        const row = element(
            "div",
            null,
            "vocabulary-example"
        );

        row.appendChild(
            element("strong", example)
        );

        const translation = translations.get(
            example
        );

        if (translation) {
            row.appendChild(
                element(
                    "p",
                    translation,
                    "muted"
                )
            );
        }

        container.appendChild(row);
    }
}


function appendEnrichmentDetails(container, card) {
    const content = card.enrichment?.content;

    if (!content) {
        return;
    }

    const metadata = [
        content.part_of_speech_it,
        content.estimated_level
            ? `Livello stimato: ${content.estimated_level}`
            : null,
    ].filter(Boolean);

    if (metadata.length) {
        container.appendChild(
            element(
                "p",
                metadata.join(" · "),
                "muted"
            )
        );
    }

    if (content.explanation_tr) {
        container.append(
            element("h3", "Kullanım açıklaması"),
            element("p", content.explanation_tr)
        );
    }
}

// ---------------------------------------------------------
// EVENTS
// ---------------------------------------------------------

elements.reviewTab.addEventListener(
    "click",
    () => showView("review")
);

elements.dictionaryTab.addEventListener(
    "click",
    () => showView("dictionary")
);

elements.startReview.addEventListener(
    "click",
    () => run(startReview)
);

elements.stopReview.addEventListener(
    "click",
    finishReview
);

elements.revealAnswer.addEventListener(
    "click",
    revealAnswer
);

elements.listenWord.addEventListener(
    "click",
    () => {
        if (
            queue.length &&
            (
                currentDirection === "it_tr" ||
                revealed
            )
        ) {
            speak(queue[0].expression);
        }
    }
);

elements.ratingButtons.querySelectorAll(
    "[data-rating]"
).forEach((item) => {
    item.addEventListener(
        "click",
        () => run(
            () => rateCard(item.dataset.rating)
        )
    );
});

elements.refresh.addEventListener(
    "click",
    () => run(async () => {
        closeDetails();
        await refreshData();
    })
);

elements.search.addEventListener(
    "input",
    renderCards
);

elements.filter.addEventListener(
    "change",
    renderCards
);

elements.addWord.addEventListener(
    "click",
    () => openEditor()
);

elements.cancelEditor.addEventListener(
    "click",
    closeEditor
);

elements.autoMeanings.addEventListener(
    "change",
    updateEditorFields
);

elements.autoExamples.addEventListener(
    "change",
    updateEditorFields
);

elements.wordForm.addEventListener(
    "submit",
    (event) => {
        event.preventDefault();

        run(saveEditor);
    }
);

elements.editorManualToggle.addEventListener(
    "click",
    () => setEditorMode(
        !automaticCreate
    )
);

elements.closeDetails.addEventListener(
    "click",
    closeDetails
);

if ("speechSynthesis" in window) {
    speechSynthesis.getVoices();
}

window.addEventListener(
    "pagehide",
    stopSpeech
);

showView("review");

run(refreshData);