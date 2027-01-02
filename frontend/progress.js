const $ = id => document.getElementById(id);

let dashboard = null;
let period = "7";
let loading = false;

const MAP_PAGE_SIZE = 12;

let mapPage = 1;

const PROGRESS_TABS = [
    "overview",
    "skills",
    "map",
    "pronunciation",
    "practice",
];

const requestedProgressTab = new URLSearchParams(
    window.location.search
).get("view");

let activeProgressTab = PROGRESS_TABS.includes(
    requestedProgressTab
)
    ? requestedProgressTab
    : "overview";

const labels = {
    grammar: "Grammatica",
    vocabulary: "Vocabolario",
    naturalness: "Naturalezza",
    pronunciation: "Pronuncia",
    fluency: "Fluidità",
    comprehension: "Comprensione",

    consistent: "Stima consistente",
    provisional: "Stima provvisoria",
    inconsistent: "Stima non coerente",
    unavailable: "Non disponibile",

    not_observed: "Non osservato",
    unconfirmed: "Non confermato",
    insufficient_evidence: "Evidenza insufficiente",
    needs_practice: "Da esercitare",
    developing: "In sviluppo",
    strong: "Solido",

    improving: "In miglioramento",
    stable: "Stabile",
    declining: "In calo",
};

const groupLabels = {
    articles: "Articoli",
    nouns_adjectives: "Nomi e aggettivi",
    verb_tenses: "Tempi verbali",
    verb_moods: "Modi verbali",
    verb_structures: "Strutture verbali",
    pronouns: "Pronomi",
    prepositions: "Preposizioni",
    syntax: "Sintassi",
    vocabulary: "Vocabolario",
    naturalness: "Naturalezza",
    pronunciation: "Pronuncia",
    fluency: "Fluidità",
    register: "Registro",
    communication: "Comunicazione",
};

const masteryColors = {
    not_observed: "#cbd5e1",
    unconfirmed: "#60a5fa",
    insufficient_evidence: "#eab308",
    needs_practice: "#f97316",
    developing: "#3b82f6",
    strong: "#16a34a",
};


function el(tag, text = "", className = "") {
    const element = document.createElement(tag);

    element.textContent = text;

    if (className) {
        element.className = className;
    }

    return element;
}


function number(value) {
    if (value === null || value === undefined) {
        return "—";
    }

    return Number(value).toLocaleString(
        "it-IT",
        {
            maximumFractionDigits: 2,
        }
    );
}


function duration(seconds) {
    seconds = Math.max(
        0,
        Math.floor(seconds || 0)
    );

    const hours = Math.floor(seconds / 3600);

    const minutes = Math.floor(
        seconds % 3600 / 60
    );

    const remaining = seconds % 60;

    if (hours > 0) {
        return `${hours} h ${minutes} min`;
    }

    return `${minutes} min ${remaining} s`;
}


function dateLabel(value) {
    return new Date(value).toLocaleDateString(
        "it-IT",
        {
            day: "2-digit",
            month: "2-digit",
            year: "numeric",
            timeZone: "Europe/Rome",
        }
    );
}


function calendarDate(value) {
    return dateLabel(`${value}T12:00:00+00:00`);
}


function score(value) {
    return value == null
        ? "—"
        : `${number(value)}/100`;
}


function percentage(value) {
    return value == null
        ? "—"
        : `${number(value)}%`;
}


function metric(label, value, description = "") {
    const card = el(
        "div",
        "",
        "metric-card"
    );

    card.append(
        el("div", label, "metric-label"),
        el("strong", String(value), "metric-value")
    );

    if (description) {
        card.append(
            el(
                "div",
                description,
                "metric-description"
            )
        );
    }

    return card;
}


function badge(status) {
    return el(
        "span",
        labels[status] ?? status,
        `status-badge ${status}`
    );
}


function renderTable(container, headers, rows) {
    container.replaceChildren();

    if (!rows.length) {
        container.append(
            el(
                "p",
                "Nessun dato disponibile.",
                "empty-state"
            )
        );

        return;
    }

    const table = el("table");
    const head = el("thead");
    const header = el("tr");

    for (const label of headers) {
        const cell = el("th", label);

        cell.scope = "col";

        header.append(cell);
    }

    head.append(header);
    table.append(head);

    const body = el("tbody");

    for (const row of rows) {
        const tr = el("tr");

        for (const value of row) {
            tr.append(
                el(
                    "td",
                    String(value ?? "—")
                )
            );
        }

        body.append(tr);
    }

    table.append(body);
    container.append(table);
}


function renderOverview(data) {
    const overview = data.overview;
    const streaks = data.activity.streaks;

    $("overview").replaceChildren(
        metric(
            "Tempo di conversazione",
            duration(overview.conversation_seconds),
            `${overview.conversation_sessions} sessioni`
        ),

        metric(
            "Conversazioni analizzate",
            number(overview.analyzed_sessions),
            duration(
                overview.analyzed_conversation_seconds
            )
        ),

        metric(
            "Serie attuale",
            `${streaks.current_streak_days} giorni`,
            `Record: ${streaks.longest_streak_days}`
        ),

        metric(
            "Giorni di studio",
            number(streaks.total_active_days)
        ),

        metric(
            "Livello di conversazione",
            overview.conversation_level ?? "—",
            "Livello di difficoltà adattivo"
        ),

        metric(
            "Argomenti osservati",
            `${overview.observed_topics}/${data.mastery.total_topics}`
        ),

        metric(
            "Parole studiate",
            number(data.vocabulary.studied_cards)
        ),

        metric(
            "Esercizi orali",
            number(
                overview.pronunciation_attempts
                + overview.shadowing_attempts
                + overview.oral_response_attempts
            )
        )
    );
}


function renderActivityChart(timeline) {
    const target = 900;

    const maximum = Math.max(
        target,
        ...timeline.map(
            day => day.conversation_seconds
        )
    );

    const chart = el(
        "div",
        "",
        "activity-chart"
    );

    for (const day of timeline) {
        const column = el(
            "div",
            "",
            "chart-column"
        );

        const area = el(
            "div",
            "",
            "chart-area"
        );

        const goal = el(
            "div",
            "",
            "chart-goal-line"
        );

        goal.style.bottom =
            `${target / maximum * 100}%`;

        const bar = el(
            "div",
            "",
            day.conversation_goal_completed
                ? "chart-bar goal"
                : "chart-bar"
        );

        bar.style.height = (
            `${day.conversation_seconds / maximum * 100}%`
        );

        if (day.conversation_seconds === 0) {
            bar.style.visibility = "hidden";
        }

        const description = (
            `${calendarDate(day.date)}: ` +
            duration(day.conversation_seconds)
        );

        bar.title = description;

        column.title = description;

        area.append(goal, bar);

        const label = el(
            "div",
            day.date.slice(8, 10) +
                "/" +
                day.date.slice(5, 7),
            "chart-label"
        );

        column.append(area, label);
        chart.append(column);
    }

    $("activity-chart").replaceChildren(chart);
}


function renderActivity() {
    if (!dashboard) {
        return;
    }

    const data = dashboard.activity.periods[period];
    const totals = data.totals;

    $("activity-metrics").replaceChildren(
        metric(
            "Giorni attivi",
            `${data.active_days}/${data.days}`,
            percentage(data.activity_rate)
        ),

        metric(
            "Conversazione",
            duration(totals.conversation_seconds)
        ),

        metric(
            "Media giornaliera",
            duration(
                data.average_daily_conversation_seconds
            )
        ),

        metric(
            "Obiettivo raggiunto",
            `${data.conversation_goal_days}/${data.days}`,
            percentage(data.conversation_goal_rate)
        ),

        metric(
            "Ripassi",
            number(totals.vocabulary_reviews)
        ),

        metric(
            "Risposte scritte",
            number(totals.written_attempts)
        ),

        metric(
            "Pronuncia",
            number(totals.pronunciation_attempts)
        ),

        metric(
            "Shadowing e risposte libere",
            number(
                totals.shadowing_attempts
                + totals.oral_response_attempts
            )
        )
    );

    renderActivityChart(data.timeline);

    renderTable(
        $("daily-activity-table"),
        [
            "Data",
            "Conversazione",
            "Ripassi",
            "Scritti",
            "Pronuncia",
            "Shadowing",
            "Risposte orali",
        ],
        [...data.timeline].reverse().map(
            day => [
                calendarDate(day.date),
                duration(day.conversation_seconds),
                day.vocabulary_reviews,
                day.written_attempts,
                day.pronunciation_attempts,
                day.shadowing_attempts,
                day.oral_response_attempts,
            ]
        )
    );

    for (const button of document.querySelectorAll(
        "[data-period]"
    )) {
        const selected = button.dataset.period === period;

        button.classList.toggle(
            "active",
            selected
        );

        button.setAttribute(
            "aria-pressed",
            String(selected)
        );
    }
}


function renderCEFR(data) {
    const overall = data.cefr.overall;

    const level = (
        overall.estimated_level
        ?? overall.provisional_level
        ?? "—"
    );

    const card = metric(
        "Livello CEFR stimato",
        level,
        `${overall.total_observations} osservazioni`
    );

    card.append(
        badge(overall.status),
        el(
            "p",
            overall.explanation_tr,
            "skill-note"
        )
    );

    $("cefr-overall").replaceChildren(card);

    $("skill-list").replaceChildren();

    for (const skill of data.cefr.skills) {
        const item = el(
            "div",
            "",
            "skill-card"
        );

        const skillLevel = (
            skill.estimated_level
            ?? skill.provisional_level
            ?? "—"
        );

        item.append(
            el(
                "h3",
                labels[skill.skill] ?? skill.skill
            ),

            badge(skill.status),

            el(
                "strong",
                score(skill.median_score),
                "skill-score"
            ),

            el(
                "p",
                `Livello: ${skillLevel}`,
                "skill-note"
            ),

            el(
                "p",
                `${skill.total_observations} osservazioni` +
                ` · ${duration(skill.evaluated_seconds)}`,
                "skill-note"
            ),

            el(
                "p",
                skill.explanation_tr,
                "skill-note"
            )
        );

        const observations = skill.observations || [];

        if (observations.length) {
            const details = el(
                "details",
                "",
                "skill-observations"
            );

            details.append(
                el("summary", "Ultime osservazioni")
            );

            for (const observation of observations) {
                details.append(
                    el(
                        "div",
                        `${dateLabel(observation.started_at)} · ` +
                        `${score(observation.score)} · ` +
                        `${observation.estimated_level}`
                    )
                );
            }

            item.append(details);
        }

        $("skill-list").append(item);
    }
}


function renderMastery(data) {
    const summary = data.mastery;
    const distribution = el(
        "div",
        "",
        "distribution-bar"
    );

    const legend = el(
        "div",
        "",
        "distribution-legend"
    );

    for (const [status, count] of Object.entries(
        summary.by_status
    )) {
        const color = (
            masteryColors[status] ?? "#cbd5e1"
        );

        const segment = el("div");

        segment.style.width = (
            `${summary.total_topics
                ? count / summary.total_topics * 100
                : 0}%`
        );

        segment.style.background = color;

        segment.title = (
            `${labels[status] ?? status}: ${count}`
        );

        distribution.append(segment);

        const entry = el(
            "div",
            "",
            "legend-item"
        );

        const dot = el(
            "span",
            "",
            "legend-dot"
        );

        dot.style.background = color;

        entry.append(
            dot,
            el(
                "span",
                `${labels[status] ?? status}: ${count}`
            )
        );

        legend.append(entry);
    }

    $("mastery-summary").replaceChildren(
        el(
            "strong",
            `${data.overview.observed_topics} di ` +
            `${summary.total_topics} argomenti osservati`
        ),
        distribution,
        legend,
        el(
            "p",
            `${summary.sufficient_evidence_topics} argomenti ` +
            "con evidenza sufficiente.",
            "footnote"
        ),
        el(
            "p",
            `${summary.assessment_mismatch_topics} argomenti ` +
            "con discrepanze tra valutazioni e osservazioni.",
            "footnote"
        )
    );

    const trends = data.trends.by_direction;

    $("trend-summary").replaceChildren(
        metric(
            "In miglioramento",
            number(trends.improving)
        ),

        metric(
            "Stabili",
            number(trends.stable)
        ),

        metric(
            "In calo",
            number(trends.declining)
        ),

        metric(
            "Evidenza insufficiente",
            number(trends.insufficient_evidence)
        )
    );
}


function renderTopicFilters() {
    const select = $("topic-group");
    const selected = select.value;

    const groups = [
        ...new Set(
            dashboard.topics
                .map(topic => topic.group)
                .filter(Boolean)
        )
    ].sort();

    select.replaceChildren();

    const all = el(
        "option",
        "Tutte le categorie"
    );

    all.value = "all";
    select.append(all);

    for (const group of groups) {
        const option = el(
            "option",
            groupLabels[group] ?? group
        );

        option.value = group;
        select.append(option);
    }

    select.value = groups.includes(selected)
        ? selected
        : "all";
}


function normalize(value) {
    return String(value ?? "")
        .toLowerCase()
        .normalize("NFD")
        .replace(/\p{Diacritic}/gu, "");
}


function renderTopic(topic) {
    const card = el(
        "details",
        "",
        "topic-card"
    );

    const summary = el("summary");

    const heading = el(
        "span",
        "",
        "topic-heading"
    );

    heading.append(
        el("strong", topic.topic_name),

        el(
            "span",
            topic.introduced_level ?? "—",
            "status-badge"
        ),

        badge(topic.status)
    );

    summary.append(heading);
    card.append(summary);

    const detail = el(
        "div",
        "",
        "topic-detail"
    );

    detail.append(
        el(
            "p",
            `Categoria: ${
                groupLabels[topic.group] ?? topic.group ?? "—"
            }`
        ),

        el(
            "p",
            `Usi confermati: ${topic.confirmed_uses}`
        ),

        el(
            "p",
            `Conversazioni con usi confermati: ${
                topic.confirmed_sessions
            }`
        ),

        el(
            "p",
            `Accuratezza complessiva: ${
                percentage(topic.lifetime_accuracy)
            }`
        ),

        el(
            "p",
            `Accuratezza recente: ${
                percentage(topic.recent_accuracy)
            }`
        ),

        el(
            "p",
            topic.explanation_tr
        )
    );

    if (topic.assessment_mismatch) {
        detail.append(
            el(
                "p",
                "Discrepanza nella valutazione: " +
                "interpretare i risultati con cautela.",
                "topic-alert"
            )
        );
    }

    if (topic.recurring_errors) {
        detail.append(
            el(
                "p",
                "Sono stati osservati errori ricorrenti.",
                "topic-alert"
            )
        );
    }

    if (topic.trend) {
        detail.append(
            el(
                "p",
                `Tendenza: ${
                    labels[topic.trend.direction]
                    ?? topic.trend.direction
                }`
            ),

            el(
                "p",
                topic.trend.explanation_tr,
                "skill-note"
            )
        );
    }

    for (const example of topic.error_examples || []) {
        const block = el(
            "div",
            "",
            "topic-example"
        );

        block.append(
            el(
                "p",
                `Originale: ${example.original}`
            ),

            el(
                "p",
                `Correzione: ${example.corrected}`
            )
        );

        if (example.natural_alternative) {
            block.append(
                el(
                    "p",
                    `Alternativa: ${example.natural_alternative}`
                )
            );
        }

        block.append(
            el(
                "p",
                example.explanation_tr
            )
        );

        detail.append(block);
    }

    const link = el(
        "a",
        "Vai alle lezioni",
        "task-link secondary"
    );

    link.href = "/static/lessons.html";

    detail.append(link);

    card.append(detail);

    return card;
}


function renderTopics() {
    if (!dashboard) {
        return;
    }

    const search = normalize(
        $("topic-search").value
    );

    const status = $("topic-status").value;
    const group = $("topic-group").value;
    const level = $("topic-level").value;

    const topics = dashboard.topics.filter(topic => {
        if (
            status === "observed" &&
            topic.status === "not_observed"
        ) {
            return false;
        }

        if (
            status !== "all" &&
            status !== "observed" &&
            topic.status !== status
        ) {
            return false;
        }

        if (
            group !== "all" &&
            topic.group !== group
        ) {
            return false;
        }

        if (
            level !== "all" &&
            topic.introduced_level !== level
        ) {
            return false;
        }

        const text = normalize(
            `${topic.topic_name} ` +
            `${topic.topic_name_tr ?? ""} ` +
            `${topic.topic_id}`
        );

        return text.includes(search);
    });

    const pageCount = Math.max(
        1,
        Math.ceil(
            topics.length / MAP_PAGE_SIZE
        )
    );

    mapPage = Math.max(
        1,
        Math.min(mapPage, pageCount)
    );

    const start =
        (mapPage - 1) * MAP_PAGE_SIZE;

    const end = Math.min(
        start + MAP_PAGE_SIZE,
        topics.length
    );

    $("topic-count").textContent =
        topics.length
            ? `${start + 1}–${end} di ${topics.length} argomenti (${dashboard.topics.length} totali)`
            : `0 di ${dashboard.topics.length} argomenti`;

    $("topic-list").replaceChildren();

    for (const topic of topics.slice(start, end)) {
        $("topic-list").append(
            renderTopic(topic)
        );
    }

    if (!topics.length) {
        $("topic-list").append(
            el(
                "p",
                "Nessun argomento trovato.",
                "empty-state"
            )
        );
    }

    $("map-pagination").hidden =
        pageCount <= 1;

    $("map-page-number").textContent =
        `${mapPage} / ${pageCount}`;

    $("map-previous").disabled =
        mapPage <= 1;

    $("map-next").disabled =
        mapPage >= pageCount;
}


function renderPronunciation(data) {
    const summary = data.pronunciation;

    $("pronunciation-metrics").replaceChildren(
        metric(
            "Registrazioni",
            number(summary.practice_attempt_count)
        ),

        metric(
            "Valutate",
            number(summary.assessed_practice_count)
        ),

        metric(
            "Da valutare",
            number(summary.pending_practice_count)
        ),

        metric(
            "Osservazioni",
            number(summary.finding_count)
        )
    );

    const history = summary.word_history || [];

    renderTable(
        $("pronunciation-table"),
        [
            "Parola",
            "Tentativi valutati",
            "Primo punteggio",
            "Ultimo punteggio",
            "Differenza",
        ],
        history.map(word => [
            word.word,
            word.attempt_count,
            score(word.first_score),
            score(word.latest_score),
            word.score_change == null
                ? "—"
                : (
                    word.score_change > 0
                        ? `+${number(word.score_change)}`
                        : number(word.score_change)
                ),
        ])
    );

    $("pronunciation-topics").replaceChildren();

    for (const topic of summary.topics) {
        const card = el(
            "div",
            "",
            "pronunciation-topic"
        );

        card.append(
            el("strong", topic.topic_name),

            el(
                "p",
                `Suoni: ${topic.target_sounds.join(", ") || "—"}`
            ),

            el(
                "p",
                topic.words.join(", ")
            ),

            el(
                "p",
                `${topic.conversation_findings
                    + topic.exercise_findings} osservazioni`
            )
        );

        $("pronunciation-topics").append(card);
    }
}


function renderVocabulary(data) {
    const summary = data.vocabulary;

    $("vocabulary-metrics").replaceChildren(
        metric(
            "Parole in memoria",
            number(summary.total_cards)
        ),

        metric(
            "Parole studiate",
            number(summary.studied_cards)
        ),

        metric(
            "Da ripassare",
            number(summary.due_cards)
        ),

        metric(
            "Nuove parole",
            number(summary.new_cards)
        ),

        metric(
            "Ripassi effettuati",
            number(summary.total_reviews)
        ),

        metric(
            "Ripassi non riusciti",
            number(summary.total_lapses)
        )
    );
}


function renderSpoken(data) {
    renderTable(
        $("shadowing-history"),
        [
            "Data",
            "Frase",
            "Pronuncia",
            "Ritmo",
            "Fluidità",
        ],
        [...data.spoken.shadowing].reverse().map(
            item => [
                dateLabel(item.created_at),
                item.task,
                score(item.pronunciation_score),
                score(item.rhythm_score),
                score(item.fluency_score),
            ]
        )
    );

    renderTable(
        $("oral-history"),
        [
            "Data",
            "Domanda",
            "Pronuncia",
            "Ritmo",
            "Fluidità",
            "Grammatica",
            "Vocabolario",
        ],
        [...data.spoken.oral_response].reverse().map(
            item => [
                dateLabel(item.created_at),
                item.task,
                score(item.pronunciation_score),
                score(item.rhythm_score),
                score(item.fluency_score),
                score(item.grammar_score),
                score(item.vocabulary_score),
            ]
        )
    );
}


function renderWarnings(data) {
    const warnings = data.warnings || [];

    $("warnings-panel").hidden = !warnings.length;

    $("warnings-list").replaceChildren();

    for (const warning of warnings) {
        $("warnings-list").append(
            el("li", warning)
        );
    }
}

function setProgressTab(
    tab,
    updateUrl = true
) {
    if (!PROGRESS_TABS.includes(tab)) {
        return;
    }

    activeProgressTab = tab;

    for (const button of document.querySelectorAll(
        "[data-progress-tab]"
    )) {
        const selected =
            button.dataset.progressTab === tab;

        button.setAttribute(
            "aria-pressed",
            String(selected)
        );
    }

    for (const panel of document.querySelectorAll(
        "[data-progress-panel]"
    )) {
        panel.hidden =
            panel.dataset.progressPanel !== tab;
    }

    if (updateUrl) {
        const url = new URL(
            window.location.href
        );

        url.searchParams.set(
            "view",
            tab
        );

        history.replaceState(
            history.state,
            "",
            url
        );
    }
}

function renderDashboard(data) {
    dashboard = data;

    $("updated-at").textContent = (
        "Ultimo aggiornamento: " +
        new Date(
            data.generated_at
        ).toLocaleString(
            "it-IT",
            { timeZone: data.timezone }
        )
    );

    renderOverview(data);
    renderActivity();
    renderCEFR(data);
    renderMastery(data);
    renderTopicFilters();
    renderTopics();
    renderPronunciation(data);
    renderVocabulary(data);
    renderSpoken(data);
    renderWarnings(data);

    setProgressTab(
        activeProgressTab,
        false
    );

    $("dashboard").hidden = false;
}


async function loadDashboard() {
    if (loading) {
        return;
    }

    loading = true;

    $("refresh-button").disabled = true;

    $("status").hidden = false;

    $("status").textContent =
        "Aggiornamento dei progressi...";

    try {
        const response = await fetch(
            "/api/progress",
            { cache: "no-store" }
        );

        if (!response.ok) {
            throw new Error(
                `HTTP ${response.status}`
            );
        }

        renderDashboard(
            await response.json()
        );

        $("status").hidden = true;

    } catch (error) {
        console.error(error);

        $("status").textContent =
            "Impossibile caricare i progressi.";

    } finally {
        loading = false;

        $("refresh-button").disabled = false;
    }
}


for (const button of document.querySelectorAll(
    "[data-period]"
)) {
    button.addEventListener(
        "click",
        () => {
            period = button.dataset.period;
            renderActivity();
        }
    );
}

function resetTopicFilters() {
    mapPage = 1;
    renderTopics();
}


$("topic-search").addEventListener(
    "input",
    resetTopicFilters
);


for (const id of [
    "topic-status",
    "topic-group",
    "topic-level",
]) {
    $(id).addEventListener(
        "change",
        resetTopicFilters
    );
}


for (const button of document.querySelectorAll(
    "[data-progress-tab]"
)) {
    button.addEventListener(
        "click",
        () => setProgressTab(
            button.dataset.progressTab
        )
    );
}


function changeMapPage(delta) {
    mapPage += delta;

    renderTopics();

    $("map-filters").scrollIntoView({
        block: "start",
        behavior: "auto",
    });
}


$("map-previous").addEventListener(
    "click",
    () => changeMapPage(-1)
);


$("map-next").addEventListener(
    "click",
    () => changeMapPage(1)
);

$("refresh-button").addEventListener(
    "click",
    loadDashboard
);

window.addEventListener(
    "pageshow",
    loadDashboard
);

document.addEventListener(
    "visibilitychange",
    () => {
        if (!document.hidden) {
            loadDashboard();
        }
    }
);