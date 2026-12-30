"use strict";

const preferences = {
    read(key) {
        try {
            return localStorage.getItem(`arxiv-reading:${key}`);
        } catch {
            return null;
        }
    },
    write(key, value) {
        try {
            localStorage.setItem(`arxiv-reading:${key}`, value);
        } catch {
            // The current page still works when browser storage is disabled.
        }
    }
};

function applyTheme(theme) {
    if (theme === "light" || theme === "dark") {
        document.documentElement.dataset.theme = theme;
    } else {
        delete document.documentElement.dataset.theme;
    }
}

const chosenTheme = preferences.read("theme") || "system";
applyTheme(chosenTheme);

function readArray(key) {
    try {
        const value = JSON.parse(preferences.read(key));
        return Array.isArray(value) ? value : null;
    } catch {
        return null;
    }
}

function searchText(text) {
    return text.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().trim();
}

function savedPapers() {
    const section = document.querySelector(".saved-papers");
    const list = section.querySelector("[data-saved]");
    const storageKey = "arxiv-reading:saved";

    function readSaved() {
        try {
            const raw = localStorage.getItem(storageKey);
            const papers = raw === null ? [] : JSON.parse(raw);
            if (!Array.isArray(papers)) return null;
            return new Map(papers
                .filter(paper => paper && typeof paper.id === "string" &&
                    /^[a-z0-9./-]+$/i.test(paper.id))
                .map(paper => [paper.id, paper]));
        } catch {
            return null;
        }
    }

    const initial = readSaved();
    const saved = initial || new Map();
    let memoryOnly = initial === null;

    function readLatest() {
        if (memoryOnly) return false;
        const latest = readSaved();
        if (latest === null) {
            memoryOnly = true;
            return false;
        }
        saved.clear();
        for (const [id, paper] of latest) saved.set(id, paper);
        return true;
    }

    function render() {
        section.querySelector("[data-saved-count]").textContent =
            `(${saved.size})`;
        section.querySelector("[data-saved-empty]").hidden = saved.size > 0;
        list.replaceChildren();
        for (const paper of [...saved.values()].reverse()) {
            const item = document.createElement("li");
            const link = document.createElement("a");
            link.href = `https://arxiv.org/abs/${paper.id}`;
            link.textContent = paper.title;

            const details = document.createElement("p");
            details.className = "meta";
            details.textContent = `${paper.authors} · ${paper.categories}`;
            const remove = document.createElement("button");
            remove.type = "button";
            remove.dataset.remove = paper.id;
            remove.textContent = "Remove";
            remove.setAttribute("aria-label", `Remove ${paper.title} from saved papers`);

            item.append(link, details, remove);
            list.append(item);
        }
    }

    async function setSaved(paper, shouldSave) {
        // Apply the action the user saw, not a toggle of possibly newer state.
        function commit() {
            readLatest();
            if (shouldSave) {
                if (!saved.has(paper.id)) saved.set(paper.id, paper);
            } else {
                saved.delete(paper.id);
            }
            if (!memoryOnly) {
                try {
                    localStorage.setItem(storageKey, JSON.stringify([...saved.values()]));
                } catch {
                    // Keep subsequent changes usable in this tab even if writing fails.
                    memoryOnly = true;
                }
            }
        }

        // Serialize concurrent updates in browsers supporting Web Locks.
        // Otherwise, rereading before each write still avoids stale sequential edits.
        if (!memoryOnly && navigator.locks?.request) {
            try {
                await navigator.locks.request(storageKey, commit);
            } catch {
                commit();
            }
        } else {
            commit();
        }
        render();
    }

    function sync(event) {
        if (event.key !== storageKey && event.key !== null) return false;
        if (!readLatest()) return false;
        render();
        return true;
    }

    section.hidden = false;
    render();
    return {section, list, saved, setSaved, sync};
}

document.addEventListener("DOMContentLoaded", () => {
    const picker = document.querySelector("[data-theme-picker]");
    picker.value = chosenTheme;
    picker.closest("label").hidden = false;
    picker.addEventListener("change", () => {
        applyTheme(picker.value);
        preferences.write("theme", picker.value);
    });

    const list = document.querySelector("[data-papers]");
    if (!list) return;

    const controls = document.querySelector(".browse-controls");
    const cards = Array.from(list.querySelectorAll("article"), card => {
        const title = card.querySelector("h3 a").textContent;
        const authors = card.querySelector(".authors").textContent;
        const summary = card.querySelector(".paper-summary")?.textContent || "";
        const tags = [...card.querySelectorAll(".application-tags li")]
            .map(label => label.textContent);
        const {id, day, score, categories} = card.dataset;
        return {card, id, day, score: Number(score), title, authors, categories, tags,
            subjects: categories.split(", "), search: searchText(
                `${title} ${authors} ${summary}`
            )};
    });
    const mode = controls.querySelector("[data-sort]");
    const application = controls.querySelector("[data-application]");
    const applicationKey = `application:${list.dataset.papers}`;
    const defaultApplication = application.value;
    const hideRead = controls.querySelector("[data-hide-read]");
    const search = controls.querySelector("[data-search]");
    const categories = [...controls.querySelectorAll("[data-category]")];
    const count = controls.querySelector("[data-count]");
    const noMatches = document.querySelector("[data-no-matches]");
    const readingList = savedPapers();
    const readIds = new Set(cards.filter(paper =>
        preferences.read(`read:${paper.id}`) === "yes"
    ).map(paper => paper.id));
    const lastCategories = readArray("categories");

    mode.value = preferences.read("sort") === "date" ? "date" : "score";
    const lastApplication = preferences.read(applicationKey);
    if ([...application.options].some(option => option.value === lastApplication)) {
        application.value = lastApplication;
    }
    hideRead.checked = preferences.read("hide-read") === "yes";
    for (const option of categories) {
        option.checked = !lastCategories || lastCategories.includes(option.value);
    }

    function sortCards() {
        cards.sort((left, right) => {
            const score = right.score - left.score;
            const day = right.day.localeCompare(left.day);
            const id = right.id.localeCompare(left.id);
            return mode.value === "date" ? day || score || id : score || day || id;
        });
        list.append(...cards.map(paper => paper.card));
    }

    function refresh() {
        const selected = categories.filter(option => option.checked)
            .map(option => option.value);
        const terms = searchText(search.value).split(/\s+/);
        let visible = 0;

        for (const paper of cards) {
            const {card, id} = paper;
            const read = readIds.has(id);
            const mark = card.querySelector("[data-read]");
            const save = card.querySelector("[data-save]");
            const saved = readingList.saved.has(id);
            mark.textContent = read ? "Mark unread" : "Mark read";
            mark.setAttribute("aria-pressed", String(read));
            save.textContent = saved ? "Remove from saved" : "Save for later";
            const matchesApplication = application.value === "*" ? paper.tags.length > 0 :
                !application.value || paper.tags.includes(application.value);
            card.hidden = (read && hideRead.checked) ||
                (categories.length > 0 &&
                    !paper.subjects.some(category => selected.includes(category))) ||
                !matchesApplication || !terms.every(term => paper.search.includes(term));

            if (!card.hidden) visible += 1;
        }
        count.textContent = `${visible} of ${cards.length} papers`;
        noMatches.hidden = !cards.length || visible > 0;
    }

    controls.addEventListener("change", event => {
        if (event.target === search) return;
        const selected = categories.filter(option => option.checked)
            .map(option => option.value);
        preferences.write("categories", selected.length === categories.length ?
            "null" : JSON.stringify(selected));
        preferences.write("sort", mode.value);
        preferences.write(applicationKey, application.value);
        preferences.write("hide-read", hideRead.checked ? "yes" : "no");
        if (event.target === mode) sortCards();
        refresh();
    });
    search.addEventListener("input", refresh);
    controls.querySelector("[data-reset]").addEventListener("click", () => {
        for (const option of categories) option.checked = true;
        search.value = "";
        hideRead.checked = false;
        application.value = defaultApplication;
        mode.value = "score";
        mode.dispatchEvent(new Event("change", {bubbles: true}));
    });

    window.addEventListener("storage", event => {
        if (readingList.sync(event)) refresh();
    });

    list.addEventListener("click", async event => {
        const button = event.target.closest("button");
        if (!button) return;
        const id = button.closest("article").dataset.id;
        if (button.matches("[data-read]")) {
            if (readIds.has(id)) readIds.delete(id);
            else readIds.add(id);
            preferences.write(`read:${id}`, readIds.has(id) ? "yes" : "no");
        } else if (button.matches("[data-save]")) {
            const {title, authors, categories} = cards.find(paper => paper.id === id);
            await readingList.setSaved({id, title, authors, categories},
                !readingList.saved.has(id));
        }
        refresh();
        if (button.closest("article").hidden) hideRead.focus();
    });
    readingList.list.addEventListener("click", async event => {
        const remove = event.target.closest("[data-remove]");
        if (!remove) return;
        const next = remove.closest("li").nextElementSibling;
        const nextId = next?.querySelector("[data-remove]").dataset.remove;
        await readingList.setSaved({id: remove.dataset.remove}, false);
        refresh();
        const target = [...readingList.list.querySelectorAll("[data-remove]")]
            .find(button => button.dataset.remove === nextId);
        (target || readingList.section.querySelector("summary")).focus();
    });

    controls.hidden = false;
    for (const {card} of cards) card.querySelector(".paper-actions").hidden = false;
    sortCards();
    refresh();
});
