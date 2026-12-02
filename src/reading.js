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

    const cards = Array.from(list.querySelectorAll("article"));
    const mode = document.querySelector("[data-sort]");
    const hideRead = document.querySelector("[data-hide-read]");
    const count = document.querySelector("[data-count]");
    const readIds = new Set(cards.filter(card =>
        preferences.read(`read:${card.dataset.id}`) === "yes"
    ).map(card => card.dataset.id));
    hideRead.checked = preferences.read("hide-read") === "yes";
    document.querySelector(".browse-controls").hidden = false;

    function refresh() {
        cards.sort((left, right) => {
            const score = Number(right.dataset.score) - Number(left.dataset.score);
            const day = right.dataset.day.localeCompare(left.dataset.day);
            const id = right.dataset.id.localeCompare(left.dataset.id);
            return mode.value === "date" ? day || score || id : score || day || id;
        });

        let visible = 0;
        for (const card of cards) {
            const read = readIds.has(card.dataset.id);
            const button = card.querySelector("[data-read]");
            button.hidden = false;
            button.textContent = read ? "Mark unread" : "Mark read";
            button.setAttribute("aria-pressed", String(read));
            card.hidden = read && hideRead.checked;
            if (!card.hidden) visible += 1;
            list.append(card);
        }
        count.textContent = `${visible} of ${cards.length} papers`;
    }

    mode.addEventListener("change", refresh);
    hideRead.addEventListener("change", () => {
        preferences.write("hide-read", hideRead.checked ? "yes" : "no");
        refresh();
    });
    list.addEventListener("click", event => {
        const button = event.target.closest("[data-read]");
        if (!button) return;
        const id = button.closest("article").dataset.id;
        if (readIds.has(id)) readIds.delete(id);
        else readIds.add(id);
        preferences.write(`read:${id}`, readIds.has(id) ? "yes" : "no");
        refresh();
        if (button.closest("article").hidden) hideRead.focus();
        else button.focus();
    });
    refresh();
});
