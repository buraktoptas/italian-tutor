const elements = {
    dashboard: document.getElementById("dashboard"),
    status: document.getElementById("page-status"),
    date: document.getElementById("today-date"),

    refresh: document.getElementById("refresh-button"),

    ring: document.getElementById("progress-ring"),

    percentage: document.getElementById(
        "progress-percentage"
    ),

    message: document.getElementById(
        "progress-message"
    ),

    completed: document.getElementById(
        "completed-count"
    ),

    nextTask: document.getElementById(
        "next-task-message"
    ),

    planned: document.getElementById(
        "planned-minutes"
    ),

    remaining: document.getElementById(
        "remaining-minutes"
    ),

    level: document.getElementById(
        "conversation-level"
    ),

    tasks: document.getElementById("task-list"),

    warningsPanel: document.getElementById(
        "warnings-panel"
    ),

    warnings: document.getElementById(
        "warnings-list"
    ),
};


const statuses = {
    pending: "Da iniziare",
    in_progress: "In corso",
    completed: "Completato",
    not_needed: "Non necessario oggi",
};


const units = {
    reviews: "ripassi",
    exercises: "esercizi",
    words: "parole",
    recordings: "registrazioni",
};


function createElement(
    tag,
    text = "",
    className = ""
) {
    const element = document.createElement(tag);

    element.textContent = text;

    if (className) {
        element.className = className;
    }

    return element;
}


function formatDuration(seconds) {
    seconds = Math.max(
        0,
        Math.floor(seconds)
    );

    const minutes = Math.floor(seconds / 60);

    const remainder = seconds % 60;

    return (
        `${minutes}:` +
        `${String(remainder).padStart(2, "0")}`
    );
}


function formatProgress(task) {
    if (task.unit === "seconds") {
        return (
            `${formatDuration(task.completed)} / ` +
            `${formatDuration(task.target)} min`
        );
    }

    return (
        `${task.completed} / ${task.target} ` +
        `${units[task.unit] ?? ""}`
    );
}


function getTaskHref(task) {
    if (task.task_id === "shadowing") {
        return "/static/speaking.html?mode=shadowing";
    }

    if (task.task_id === "oral_response") {
        return "/static/speaking.html?mode=oral_response";
    }

    return task.href;
}


function renderDetails(task, container) {
    const details = task.details || {};

    if (task.task_id === "vocabulary") {
        container.append(
            createElement(
                "p",
                `Da ripassare: ${details.due_cards ?? 0}` +
                ` · Nuove parole: ${details.new_cards ?? 0}`,
                "task-meta"
            )
        );
    }

    if (task.task_id === "grammar") {
        if (details.topic_id) {
            container.append(
                createElement(
                    "p",
                    details.lesson_available
                        ? "Lezione disponibile"
                        : "Lezione da generare",
                    "task-meta"
                )
            );
        }
    }

    if (task.task_id === "pronunciation") {
        const words = details.suggested_words || [];

        const practiced = new Set(
            details.practiced_words || []
        );

        if (!words.length) {
            return;
        }

        const list = createElement(
            "div",
            "",
            "word-list"
        );

        for (const word of words) {
            const completed = practiced.has(
                word.toLowerCase().trim()
            );

            list.append(
                createElement(
                    "span",
                    word,
                    completed
                        ? "word practiced"
                        : "word"
                )
            );
        }

        container.append(list);
    }
}


function renderTask(task) {
    const card = createElement(
        "article",
        "",
        `task-card ${task.status}`
    );

    const content = createElement(
        "div",
        "",
        "task-content"
    );

    const heading = createElement(
        "div",
        "",
        "task-heading"
    );

    heading.append(
        createElement(
            "h3",
            task.title
        ),

        createElement(
            "span",
            statuses[task.status] ?? task.status,
            `task-status ${task.status}`
        )
    );

    content.append(
        heading,

        createElement(
            "p",
            task.description,
            "task-description"
        )
    );

    renderDetails(task, content);

    if (task.target > 0) {
        const progressValue = Math.max(
            0,
            Math.min(
                100,
                task.completed / task.target * 100
            )
        );

        const progress = createElement(
            "div",
            "",
            "task-progress"
        );

        progress.setAttribute(
            "role",
            "progressbar"
        );

        progress.setAttribute(
            "aria-label",
            task.title
        );

        progress.setAttribute(
            "aria-valuemin",
            "0"
        );

        progress.setAttribute(
            "aria-valuemax",
            "100"
        );

        progress.setAttribute(
            "aria-valuenow",
            String(Math.round(progressValue))
        );

        const fill = createElement(
            "div",
            "",
            "task-progress-fill"
        );

        fill.style.width = `${progressValue}%`;

        progress.append(fill);
        content.append(progress);
    }

    const bottom = createElement(
        "div",
        "",
        "task-bottom"
    );

    const meta = task.target === 0
        ? "Nessuna attività richiesta"
        : (
            `${formatProgress(task)}` +
            ` · circa ${task.estimated_minutes} min`
        );

    bottom.append(
        createElement(
            "span",
            meta,
            "task-meta"
        )
    );

    const inactive = (
        task.status === "completed" ||
        task.status === "not_needed"
    );

    const link = createElement(
        "a",
        inactive ? "Apri" : "Inizia",
        inactive
            ? "task-link secondary"
            : "task-link"
    );

    link.href = getTaskHref(task);

    bottom.append(link);

    content.append(bottom);
    card.append(content);

    return card;
}


function renderPlan(plan) {
    const localDate = new Date(
        `${plan.date}T12:00:00`
    );

    elements.date.textContent =
        localDate.toLocaleDateString(
            "it-IT",
            {
                weekday: "long",
                day: "numeric",
                month: "long",
                year: "numeric",
            }
        );

    const percentage = Math.max(
        0,
        Math.min(
            100,
            plan.progress_percentage
        )
    );

    elements.percentage.textContent = (
        `${percentage.toLocaleString("it-IT")}%`
    );

    elements.ring.style.background = (
        `conic-gradient(` +
        `#16a34a ${percentage}%, ` +
        `#e2e8f0 ${percentage}%` +
        `)`
    );

    elements.completed.textContent = (
        `${plan.completed_tasks} di ` +
        `${plan.total_tasks} attività completate`
    );

    const nextTask = plan.tasks.find(
        task => (
            task.status === "pending" ||
            task.status === "in_progress"
        )
    );

    if (!nextTask) {
        elements.message.textContent =
            "Hai completato il piano di oggi!";

        elements.nextTask.textContent =
            "Puoi continuare ad allenarti se lo desideri.";

    } else {
        elements.message.textContent =
            "Il tuo allenamento di oggi";

        elements.nextTask.textContent =
            `Prossima attività: ${nextTask.title}`;
    }

    elements.planned.textContent =
        `${plan.estimated_minutes} min`;

    elements.remaining.textContent =
        `${plan.remaining_estimated_minutes} min`;

    elements.level.textContent =
        plan.conversation_level ?? "—";

    elements.tasks.replaceChildren();

    for (const task of plan.tasks) {
        elements.tasks.append(
            renderTask(task)
        );
    }

    const warnings = plan.warnings || [];

    elements.warningsPanel.hidden =
        warnings.length === 0;

    elements.warnings.replaceChildren();

    for (const warning of warnings) {
        elements.warnings.append(
            createElement("li", warning)
        );
    }

    elements.dashboard.hidden = false;
}


let loading = false;


async function loadPlan() {
    if (loading) {
        return;
    }

    loading = true;

    elements.refresh.disabled = true;

    elements.status.hidden = false;

    elements.status.textContent =
        "Aggiornamento del piano...";

    try {
        const response = await fetch(
            "/api/daily-plan",
            {
                cache: "no-store",
            }
        );

        if (!response.ok) {
            throw new Error(
                `HTTP ${response.status}`
            );
        }

        const plan = await response.json();

        renderPlan(plan);

        elements.status.hidden = true;

    } catch (error) {
        console.error(error);

        elements.status.textContent =
            "Impossibile aggiornare il piano giornaliero.";

    } finally {
        loading = false;

        elements.refresh.disabled = false;
    }
}


elements.refresh.addEventListener(
    "click",
    loadPlan
);

window.addEventListener(
    "pageshow",
    loadPlan
);

document.addEventListener(
    "visibilitychange",
    () => {
        if (!document.hidden) {
            loadPlan();
        }
    }
);