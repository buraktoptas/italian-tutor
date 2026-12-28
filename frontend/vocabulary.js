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
    wordList: byId("word-list"),

    detailSection: byId("detail-section"),
    detailTitle: byId("detail-title"),
    detailContent: byId("detail-content"),
    closeDetails: byId("close-details"),
};


const STATUS_NAMES = {
    new: "Nuova",
    due: "Da ripassare",
    scheduled: "Programmata",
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


function button(text, callback) {
    const node = element(
        "button",
        text,
        "button secondary"
    );

    node.type = "button";

    node.addEventListener(
        "click",
        callback
    );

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

    elements.revealAnswer.hidden = revealed;

    elements.ratingButtons.hidden = !revealed;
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

        setStatus(
            error.message,
            "error"
        );

        if (reviewing) {
            elements.reviewFeedback.textContent =
                error.message;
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
        throw new Error(
            typeof data.detail === "string"
                ? data.detail
                : `Errore HTTP ${response.status}`
        );
    }

    return data;
}


function post(path, payload) {
    return request(path, {
        method: "POST",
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


// ---------------------------------------------------------
// ITALIAN SPEECH
// ---------------------------------------------------------

function getItalianVoice() {
    if (!("speechSynthesis" in window)) {
        return null;
    }

    const voices = speechSynthesis.getVoices()
        .filter(
            (voice) =>
                voice.lang.toLowerCase().startsWith("it")
        );

    return (
        voices.find(
            (voice) => voice.localService
        ) ??
        voices.find(
            (voice) =>
                voice.lang.toLowerCase() === "it-it"
        ) ??
        voices[0] ??
        null
    );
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

    speechSynthesis.cancel();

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

    const search = (
        elements.search.value
            .trim()
            .toLowerCase()
    );

    const filter = elements.filter.value;

    const filtered = cards.filter((card) => {
        if (
            filter &&
            card.status !== filter
        ) {
            return false;
        }

        return [
            card.expression,
            ...card.meanings_tr,
        ].some((value) =>
            value.toLowerCase().includes(search)
        );
    });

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

        if (card.study) {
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

        actions.append(
            button(
                "Ascolta",
                () => speak(card.expression)
            ),
            button(
                "Dettagli",
                () => run(
                    () => showDetails(card.card_id)
                )
            )
        );

        row.append(
            info,
            actions
        );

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
        request("/cards"),
    ]);

    renderSummary();

    renderCards();

    updateControls();
}


// ---------------------------------------------------------
// FLASHCARD TRAINING
// ---------------------------------------------------------

function renderFlashcard() {
    const card = queue[0];

    if (!card) {
        finishReview();
        return;
    }

    revealed = false;

    pendingReview = null;

    elements.reviewPosition.textContent =
        `Espressione ${completed + 1} di ${total}`;

    elements.reviewProgress.max = total;

    elements.reviewProgress.value = completed;

    elements.flashcardWord.textContent =
        card.expression;

    elements.flashcardStatus.textContent =
        STATUS_NAMES[card.status];

    elements.flashcardMeanings.replaceChildren();

    for (const meaning of card.meanings_tr) {
        elements.flashcardMeanings.appendChild(
            element("p", meaning)
        );
    }

    elements.flashcardExamples.replaceChildren();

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
    reviewing = false;

    revealed = false;

    pendingReview = null;

    queue = [];

    elements.reviewArea.hidden = true;

    setStatus(
        `Ripasso terminato: ${
            completed
        } / ${total} espressioni.`,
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
                "Riprova con la stessa valutazione "
                + "per evitare duplicati."
            );
        }

    } else {
        pendingReview = {
            review_id: crypto.randomUUID(),
            rating,
        };
    }

    const state = await post(
        `/cards/${card.card_id}/review`,
        pendingReview
    );

    const feedback =
        `${card.expression}: ${
            RATING_NAMES[rating]
        }. Prossimo ripasso: ${
            formatDate(state.due_at)
        }.`;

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
            `Ripasso salvato. Aggiornamento fallito: ${
                error.message
            }`,
            "error"
        );
    }
}


// ---------------------------------------------------------
// CARD DETAILS
// ---------------------------------------------------------

async function showDetails(cardId) {
    const card = await request(
        `/cards/${encodeURIComponent(cardId)}`
    );

    elements.detailTitle.textContent =
        card.expression;

    elements.detailContent.replaceChildren();

    appendList(
        elements.detailContent,
        "Significati",
        card.meanings_tr
    );

    appendList(
        elements.detailContent,
        "Esempi",
        card.examples_it
    );

    appendList(
        elements.detailContent,
        "Espressioni correlate",
        card.related_expressions
    );

    elements.detailContent.appendChild(
        element(
            "p",
            `Conversazioni di origine: ${card.session_count}`,
            "muted"
        )
    );

    for (const observation of card.observations) {
        const source = observation.suggestion;

        elements.detailContent.append(
            element(
                "p",
                source.explanation_tr
            ),
            element(
                "p",
                source.reason_tr,
                "small muted"
            )
        );
    }

    elements.detailContent.appendChild(
        element(
            "h3",
            "Storico dei ripassi"
        )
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
                    `Prossimo ripasso: ${
                        formatDate(review.due_at)
                    }`,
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


// ---------------------------------------------------------
// EVENTS
// ---------------------------------------------------------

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
        if (queue.length) {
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
    () => run(refreshData)
);

elements.search.addEventListener(
    "input",
    renderCards
);

elements.filter.addEventListener(
    "change",
    renderCards
);

elements.closeDetails.addEventListener(
    "click",
    () => {
        elements.detailSection.hidden = true;
    }
);

if ("speechSynthesis" in window) {
    speechSynthesis.getVoices();
}

window.addEventListener(
    "pagehide",
    () => {
        if ("speechSynthesis" in window) {
            speechSynthesis.cancel();
        }
    }
);

run(refreshData);