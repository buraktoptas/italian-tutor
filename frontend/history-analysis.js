const skillLabels = {
    grammar: "Grammatica",
    vocabulary: "Vocabolario",
    naturalness: "Naturalezza",
    pronunciation: "Pronuncia",
    fluency: "Fluidità",
    comprehension: "Comprensione",
};

const categoryLabels = {
    grammar: "Grammatica",
    vocabulary: "Vocabolario",
    naturalness: "Naturalezza",
    pronunciation: "Pronuncia",
    syntax: "Sintassi",
    register: "Registro",
    literal_translation: "Traduzione letterale",
    fluency: "Fluidità",
};

const severityLabels = {
    critical: "Critico",
    high: "Importante",
    medium: "Medio",
    low: "Lieve",
    suggestion: "Suggerimento",
};


function el(tag, text = "", className = "") {
    const element = document.createElement(tag);

    element.textContent = text;

    if (className) {
        element.className = className;
    }

    return element;
}


function line(container, label, value) {
    if (
        value === null ||
        value === undefined ||
        value === ""
    ) {
        return;
    }

    const paragraph = el("p");

    paragraph.append(
        el("strong", `${label}: `),
        document.createTextNode(String(value))
    );

    container.append(paragraph);
}


function list(container, title, values) {
    if (!values?.length) {
        return;
    }

    container.append(
        el("h4", title)
    );

    const items = el("ul");

    for (const value of values) {
        items.append(
            el("li", value)
        );
    }

    container.append(items);
}


function section(title, count = null) {
    const details = el(
        "details",
        "",
        "analysis-section"
    );

    details.append(
        el(
            "summary",
            count === null
                ? title
                : `${title} (${count})`
        )
    );

    const content = el(
        "div",
        "",
        "analysis-section-content"
    );

    details.append(content);

    return {
        details,
        content,
    };
}


function entry() {
    return el(
        "div",
        "",
        "analysis-entry"
    );
}


function confidence(value) {
    return value == null
        ? "—"
        : `${Math.round(value * 100)}%`;
}


function score(value) {
    return value == null
        ? "—"
        : `${value.toLocaleString("it-IT")}/100`;
}


function formatDate(value) {
    return new Date(value).toLocaleString(
        "it-IT",
        {
            timeZone: "Europe/Rome",
        }
    );
}


function empty(container, message) {
    container.append(
        el(
            "p",
            message,
            "history-muted"
        )
    );
}


function renderEvidence(container, evidence) {
    if (!evidence) {
        return;
    }

    const details = section("Evidenza");

    line(
        details.content,
        "Citazione",
        evidence.quote
    );

    const sources = {
        transcript: "Trascrizione",
        audio: "Audio",
        both: "Audio e trascrizione",
    };

    line(
        details.content,
        "Fonte",
        sources[evidence.source]
            ?? evidence.source
    );

    line(
        details.content,
        "Confidenza IA",
        confidence(evidence.confidence)
    );

    if (
        evidence.audio_start_seconds != null &&
        evidence.audio_end_seconds != null
    ) {
        line(
            details.content,
            "Intervallo audio",
            `${evidence.audio_start_seconds.toFixed(2)} – ` +
            `${evidence.audio_end_seconds.toFixed(2)} s`
        );
    }

    container.append(details.details);
}


function renderSkills(assessment) {
    const block = section("Competenze linguistiche");

    const grid = el(
        "div",
        "",
        "analysis-skill-grid"
    );

    for (const [key, label] of Object.entries(
        skillLabels
    )) {
        const skill = assessment[key];

        if (!skill) {
            continue;
        }

        const card = el(
            "div",
            "",
            "analysis-skill"
        );

        card.append(
            el("h4", label),

            el(
                "strong",
                score(skill.score),
                "analysis-score"
            )
        );

        line(
            card,
            "Livello",
            skill.estimated_level ?? "—"
        );

        line(
            card,
            "Confidenza IA",
            confidence(skill.confidence)
        );

        card.append(
            el("p", skill.explanation_tr)
        );

        list(
            card,
            "Güçlü yönler",
            skill.strengths_tr
        );

        list(
            card,
            "Geliştirilecek noktalar",
            skill.weaknesses_tr
        );

        grid.append(card);
    }

    block.content.append(grid);

    return block.details;
}


function renderMistakes(mistakes, title) {
    const block = section(
        title,
        mistakes.length
    );

    if (!mistakes.length) {
        empty(
            block.content,
            "Nessuna osservazione disponibile."
        );
    }

    for (const mistake of mistakes) {
        const card = entry();

        card.append(
            el("h4", mistake.topic_name)
        );

        line(
            card,
            "Categoria",
            categoryLabels[mistake.category]
        );

        line(
            card,
            "Gravità",
            severityLabels[mistake.severity]
        );

        if (mistake.possible_transcription_error) {
            card.append(
                el(
                    "p",
                    "Possibile errore di trascrizione. " +
                    "L'osservazione non è definitiva.",
                    "analysis-warning"
                )
            );
        }

        card.append(
            el(
                "p",
                mistake.original,
                "analysis-original"
            ),

            el(
                "p",
                mistake.corrected,
                "analysis-corrected"
            )
        );

        line(
            card,
            "Alternativa naturale",
            mistake.natural_alternative
        );

        card.append(
            el("p", mistake.explanation_tr)
        );

        list(
            card,
            "Esempi",
            mistake.examples_it
        );

        if (mistake.observed_correction) {
            const correction = mistake.observed_correction;

            line(
                card,
                "Correzione osservata",
                correction.kind === "self"
                    ? "Autocorrezione"
                    : "Con l'aiuto del tutor"
            );

            line(
                card,
                "Espressione",
                correction.expression
            );
        }

        renderEvidence(
            card,
            mistake.evidence
        );

        block.content.append(card);
    }

    return block.details;
}


function renderCorrectedMessages(messages) {
    const block = section(
        "Frasi corrette",
        messages.length
    );

    for (const message of messages) {
        const card = entry();

        line(
            card,
            "Originale",
            message.original
        );

        line(
            card,
            "Correzione",
            message.corrected
        );

        line(
            card,
            "Alternativa naturale",
            message.natural
        );

        line(
            card,
            "Significato preservato",
            message.meaning_preserved
                ? "Sì"
                : "Da verificare"
        );

        line(
            card,
            "Confidenza IA",
            confidence(message.confidence)
        );

        block.content.append(card);
    }

    return block.details;
}


function renderVocabulary(suggestions) {
    const block = section(
        "Vocabolario suggerito",
        suggestions.length
    );

    for (const item of suggestions) {
        const card = entry();

        card.append(
            el("h4", item.expression)
        );

        line(
            card,
            "Anlamı",
            item.meaning_tr
        );

        line(
            card,
            "Livello",
            item.estimated_level
        );

        line(
            card,
            "Registro",
            item.language_register
        );

        card.append(
            el("p", item.explanation_tr),
            el("p", item.reason_tr)
        );

        list(
            card,
            "Esempi",
            item.examples_it
        );

        list(
            card,
            "Espressioni correlate",
            item.related_expressions
        );

        block.content.append(card);
    }

    const link = el(
        "a",
        "Apri il vocabolario",
        "analysis-link"
    );

    link.href = "/static/vocabulary.html";

    block.content.append(link);

    return block.details;
}


function renderCorrectUsages(usages) {
    const block = section(
        "Usi corretti osservati",
        usages.length
    );

    for (const usage of usages) {
        const card = entry();

        card.append(
            el("h4", usage.topic_name),

            el(
                "p",
                usage.expression,
                "analysis-corrected"
            ),

            el("p", usage.explanation_tr)
        );

        renderEvidence(
            card,
            usage.evidence
        );

        block.content.append(card);
    }

    return block.details;
}


function renderTopicStatistics(record) {
    const verified = (
        record.learning_data?.topic_statistics
    );

    const block = section(
        "Argomenti e osservazioni"
    );

    if (verified?.length) {
        empty(
            block.content,
            "Statistiche basate sugli usi confermati."
        );

        for (const topic of verified) {
            const card = entry();

            card.append(
                el("h4", topic.topic_name)
            );

            line(
                card,
                "Usi corretti",
                topic.correct_uses
            );

            line(
                card,
                "Usi non corretti",
                topic.incorrect_uses
            );

            line(
                card,
                "Usi incerti",
                topic.uncertain_uses
            );

            block.content.append(card);
        }

    } else {
        empty(
            block.content,
            "Statistiche verificate non disponibili."
        );
    }

    const reported = section(
        "Valutazioni riportate dal modello"
    );

    empty(
        reported.content,
        "Questi conteggi possono differire " +
        "dalle osservazioni confermate."
    );

    for (const topic of (
        record.result.topic_assessments || []
    )) {
        const card = entry();

        card.append(
            el("h4", topic.topic_name)
        );

        line(
            card,
            "Opportunità",
            topic.opportunities
        );

        line(
            card,
            "Usi corretti",
            topic.correct_uses
        );

        line(
            card,
            "Usi non corretti",
            topic.incorrect_uses
        );

        card.append(
            el("p", topic.explanation_tr)
        );

        reported.content.append(card);
    }

    block.content.append(reported.details);

    return block.details;
}


function renderPriorities(result) {
    const block = section(
        "Obiettivi di apprendimento"
    );

    for (const priority of (
        result.learning_priorities || []
    )) {
        const card = entry();

        card.append(
            el("h4", priority.topic_name),

            el("p", priority.reason_tr),

            el("p", priority.learning_objective_tr)
        );

        list(
            card,
            "Esempi da praticare",
            priority.practice_examples_it
        );

        block.content.append(card);
    }

    list(
        block.content,
        "Prossimi obiettivi suggeriti",
        result.next_conversation_goals
    );

    const link = el(
        "a",
        "Apri il piano di oggi",
        "analysis-link"
    );

    link.href = "/static/daily.html";

    block.content.append(link);

    return block.details;
}


function renderMetrics(metrics) {
    const block = section(
        "Metriche della conversazione"
    );

    const labels = {
        user_speaking_seconds: "Secondi di parlato",
        words_per_minute: "Parole al minuto",
        filler_count: "Intercalari",
        repetition_count: "Ripetizioni",
        hesitation_count: "Esitazioni",
        self_correction_count: "Autocorrezioni",
    };

    for (const [key, label] of Object.entries(labels)) {
        const value = metrics?.[key];

        line(
            block.content,
            label,
            value
        );
    }

    empty(
        block.content,
        "Le metriche sono indicative."
    );

    return block.details;
}

export function setAnalysisView(container, view) {
    if (!container) {
        return;
    }

    container.dataset.analysisView = view;

    container.querySelectorAll(
        ":scope > [data-analysis-view]"
    ).forEach(panel => {
        panel.hidden =
            panel.dataset.analysisView !== view;
    });
}


function createAnalysisView(name, ...children) {
    const panel = el("section");

    panel.dataset.analysisView = name;

    panel.append(...children);

    return panel;
}

function renderRecord(container, data) {
    container.replaceChildren();

    const record = data.record;
    const result = record.result;
    const assessment = result.assessment;

    const overview = el(
        "div",
        "",
        "analysis-overview"
    );

    overview.append(
        el("h3", result.title_it),

        el("p", result.summary_it),

        el("p", result.summary_tr)
    );

    line(
        overview,
        "Livello stimato nella sessione",
        assessment.estimated_level ?? "—"
    );

    line(
        overview,
        "Confidenza IA",
        confidence(assessment.confidence)
    );

    line(
        overview,
        "Audio analizzato",
        record.audio_analyzed
            ? "Sì"
            : "No"
    );

    overview.append(
        el(
            "p",
            assessment.overall_feedback_tr
        )
    );

    list(
        overview,
        "Limitazioni",
        assessment.limitations_tr
    );

    const mistakes = result.mistakes || [];

    const pronunciation = mistakes.filter(
        item => item.category === "pronunciation"
    );

    const language = mistakes.filter(
        item => item.category !== "pronunciation"
    );

    const overviewView = createAnalysisView(
        "overview",
        overview,
        renderMetrics(
            assessment.fluency_metrics
        )
    );

    const skills = renderSkills(assessment);

    skills.open = true;

    const skillsView = createAnalysisView(
        "skills",
        skills
    );

    const mistakesBlock = renderMistakes(
        language,
        "Errori e suggerimenti linguistici"
    );

    mistakesBlock.open = true;

    const correctionsView = createAnalysisView(
        "corrections",

        mistakesBlock,

        renderMistakes(
            pronunciation,
            "Osservazioni sulla pronuncia"
        ),

        renderCorrectedMessages(
            result.corrected_messages || []
        ),

        renderCorrectUsages(
            result.correct_usages || []
        )
    );

    const vocabularyBlock = renderVocabulary(
        result.vocabulary_suggestions || []
    );

    vocabularyBlock.open = true;

    const vocabularyView = createAnalysisView(
        "vocabulary",
        vocabularyBlock
    );

    const priorities = renderPriorities(result);

    priorities.open = true;

    const goalsView = createAnalysisView(
        "goals",

        priorities,

        renderTopicStatistics(record)
    );

    container.append(
        overviewView,
        skillsView,
        correctionsView,
        vocabularyView,
        goalsView
    );

    const metadata = section(
        "Informazioni sulla valutazione"
    );

    line(
        metadata.content,
        "Versione",
        data.version
    );

    line(
        metadata.content,
        "Modello",
        record.model
    );

    line(
        metadata.content,
        "Data",
        formatDate(record.created_at)
    );

    line(
        metadata.content,
        "Token riportati",
        record.usage?.total_token_count?.toLocaleString(
            "it-IT"
        )
    );

    list(
        metadata.content,
        "Avvisi di validazione",
        record.validation_warnings
    );

    empty(
        metadata.content,
        "La valutazione è una stima dell'IA, " +
        "non una certificazione linguistica."
    );

    overviewView.append(metadata.details);

    setAnalysisView(
        container,
        container.dataset.analysisView || "overview"
    );
}


export function getAnalysisStatus(session) {
    if (session.status === "in_progress") {
        return "Analisi dopo la conversazione";
    }

    if (session.analysis_status === "completed") {
        return "Analisi completata";
    }

    if (session.analysis_status === "processing") {
        return "Analisi in corso";
    }

    if (session.analysis_status === "failed") {
        return "Analisi non riuscita";
    }

    if (
        session.recording_finalized === false ||
        session.status === "failed" ||
        (session.duration_seconds ?? 0) < 60 ||
        (
            session.user_message_count != null &&
            session.user_message_count < 2
        )
    ) {
        return "Analisi automatica non prevista";
    }

    return "Analisi in attesa";
}


async function request(url, options = {}) {
    const response = await fetch(
        url,
        {
            cache: "no-store",
            ...options,
        }
    );

    const data = await response.json();

    if (!response.ok) {
        throw new Error(
            typeof data.detail === "string"
                ? data.detail
                : `HTTP ${response.status}`
        );
    }

    return data;
}


export async function renderAnalysisPanel(
    session,
    container,
    onRefresh
) {
    container.replaceChildren();

    const base = (
        `/api/sessions/${session.session_id}/analysis`
    );

    if (session.analysis_version != null) {
        empty(
            container,
            "Caricamento dell'analisi..."
        );

        try {
            const data = await request(base);

            renderRecord(
                container,
                data
            );

        } catch (error) {
            container.replaceChildren(
                el(
                    "p",
                    "Impossibile caricare l'analisi salvata.",
                    "history-error"
                )
            );

            const retry = el(
                "button",
                "Ricarica",
                "details-button"
            );

            retry.addEventListener(
                "click",
                () => renderAnalysisPanel(
                    session,
                    container,
                    onRefresh
                )
            );

            container.append(retry);
        }

        return;
    }

    container.append(
        el(
            "p",
            getAnalysisStatus(session),
            "history-muted"
        )
    );

    if (session.analysis_status !== "failed") {
        return;
    }

    line(
        container,
        "Errore",
        session.analysis_error?.message
    );

    line(
        container,
        "Tentativi effettuati",
        session.analysis_attempts ?? 0
    );

    const button = el(
        "button",
        "Riprova l'analisi",
        "details-button"
    );

    const message = el(
        "p",
        "",
        "history-muted"
    );

    button.addEventListener("click", async () => {
        if (!window.confirm(
            "Avviare una nuova analisi IA? " +
            "Saranno utilizzati altri token."
        )) {
            return;
        }

        button.disabled = true;

        try {
            await request(
                `${base}/retry`,
                { method: "POST" }
            );

            message.textContent =
                "Analisi aggiunta alla coda.";

            await onRefresh();

        } catch (error) {
            message.textContent = error.message;

            button.disabled = false;
        }
    });

    container.append(button, message);
}