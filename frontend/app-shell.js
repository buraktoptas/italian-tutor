const SECTIONS = [
    {
        id: "today",
        label: "Oggi",
        icon: "⌂",
        href: "/static/daily.html",
        pages: [
            {
                label: "Oggi",
                href: "/static/daily.html",
            },
        ],
    },
    {
        id: "speaking",
        label: "Parla",
        icon: "◉",
        href: "/",
        pages: [
            {
                label: "Conversa",
                href: "/",
            },
            {
                label: "Pronuncia",
                href: "/static/pronunciation.html",
            },
            {
                label: "Pratica",
                href: "/static/speaking.html",
            },
        ],
    },
    {
        id: "study",
        label: "Studia",
        icon: "▤",
        href: "/static/lessons.html",
        pages: [
            {
                label: "Lezioni",
                href: "/static/lessons.html",
            },
            {
                label: "Vocabolario",
                href: "/static/vocabulary.html",
            },
        ],
    },
    {
        id: "progress",
        label: "Progressi",
        icon: "↗",
        href: "/static/progress.html",
        pages: [
            {
                label: "I tuoi progressi",
                href: "/static/progress.html",
            },
            {
                label: "Cronologia",
                href: "/static/history.html",
            },
        ],
    },
];


function createElement(tag, className = "", text = "") {
    const element = document.createElement(tag);

    if (className) {
        element.className = className;
    }

    if (text) {
        element.textContent = text;
    }

    return element;
}


function normalizePath(path) {
    return path === "/static/index.html"
        ? "/"
        : path;
}


function getActiveSection() {
    const path = normalizePath(
        window.location.pathname
    );

    return SECTIONS.find(section =>
        section.pages.some(
            page => page.href === path
        )
    ) || SECTIONS[0];
}


function createBrand() {
    const link = createElement(
        "a",
        "tutor-brand"
    );

    link.href = "/static/daily.html";

    const icon = createElement(
        "span",
        "tutor-brand-icon",
        "IT"
    );

    icon.setAttribute("aria-hidden", "true");

    const text = createElement(
        "span",
        "tutor-brand-text",
        "Italian Tutor"
    );

    link.append(icon, text);

    return link;
}


function createNavigation(activeSection) {
    const nav = createElement(
        "nav",
        "tutor-nav"
    );

    nav.setAttribute(
        "aria-label",
        "Navigazione principale"
    );

    for (const section of SECTIONS) {
        const link = createElement(
            "a",
            "tutor-nav-link"
        );

        link.href = section.href;

        if (section.id === activeSection.id) {
            link.classList.add("is-active");

            link.setAttribute(
                "aria-current",
                "true"
            );
        }

        const icon = createElement(
            "span",
            "tutor-nav-icon",
            section.icon
        );

        icon.setAttribute("aria-hidden", "true");

        const label = createElement(
            "span",
            "",
            section.label
        );

        link.append(icon, label);

        nav.append(link);
    }

    return nav;
}


function createSectionNavigation(section) {
    if (section.pages.length <= 1) {
        return null;
    }

    const path = normalizePath(
        window.location.pathname
    );

    const nav = createElement(
        "nav",
        "tutor-subnav"
    );

    nav.setAttribute(
        "aria-label",
        section.label
    );

    for (const page of section.pages) {
        const link = createElement(
            "a",
            "",
            page.label
        );

        link.href = page.href;

        if (page.href === path) {
            link.classList.add("is-active");

            link.setAttribute(
                "aria-current",
                "page"
            );
        }

        nav.append(link);
    }

    return nav;
}


function renderAppShell() {
    const header = document.getElementById(
        "app-shell"
    );

    if (!header) {
        return;
    }

    const activeSection = getActiveSection();

    header.classList.add("tutor-header");

    const wrapper = createElement(
        "div",
        "tutor-header-inner"
    );

    wrapper.append(
        createBrand(),
        createNavigation(activeSection)
    );

    header.replaceChildren(wrapper);

    const subnav = createSectionNavigation(
        activeSection
    );

    if (subnav) {
        header.append(subnav);
    }
}


renderAppShell();