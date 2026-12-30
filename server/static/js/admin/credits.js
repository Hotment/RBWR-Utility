/* Admin panel: the people on the /credits page. */
window.CreditsEditor = (() => {
    const { esc, api, toast } = AdminUtils;
    const $ = (id) => document.getElementById(id);

    let initialized = false;
    let people = [];
    let editing = null; // id of the person in the form, null = adding a new one

    async function load() {
        try {
            render(await api("/api/admin/credits"));
        } catch (err) { toast(err.message, "error"); }
    }

    function render(d) {
        people = d.people;
        const firstMovable = people.findIndex((p) => !p.featured);
        $("cr-body").innerHTML = people.map((p, i) => `
            <tr>
                <td>
                    <div class="auth-user">
                        ${AdminUtils.avatar(p.github ? `https://github.com/${encodeURIComponent(p.github)}.png?size=64` : "", p.name)}
                        <div><div class="name">${esc(p.name)}</div><div class="sub">${esc(p.role)}</div></div>
                    </div>
                </td>
                <td>${p.items.length}</td>
                <td style="text-align:right;white-space:nowrap">
                    ${p.featured ? "" : `
                    <button type="button" class="qbtn c-grey" data-cr-move="up" data-id="${esc(p.id)}" aria-label="Move ${esc(p.name)} up" ${i === firstMovable ? "disabled" : ""}>↑</button>
                    <button type="button" class="qbtn c-grey" data-cr-move="down" data-id="${esc(p.id)}" aria-label="Move ${esc(p.name)} down" ${i === people.length - 1 ? "disabled" : ""}>↓</button>`}
                    <button type="button" class="qbtn c-grey" data-cr-edit data-id="${esc(p.id)}">Edit</button>
                    ${p.featured ? "" : `<button type="button" class="qbtn c-red" data-cr-delete data-id="${esc(p.id)}">Delete</button>`}
                </td>
            </tr>`).join("");
    }

    // ------------------------------------------------------------ form rows

    function addLink(link = {}) {
        const row = document.createElement("div");
        row.className = "btn-row cr-link";
        row.style.marginBottom = "8px";
        row.innerHTML = `
            <input class="adm-input" data-f="label" required maxlength="60" placeholder="Text on the button" aria-label="Button text" style="flex:1 1 160px;width:auto" value="${esc(link.label)}">
            <input class="adm-input" data-f="url" required maxlength="500" placeholder="https://" aria-label="Button link" pattern="(https?:/)?/.*" title="Starts with https:// (or / for a page on this site)" style="flex:2 1 220px;width:auto" value="${esc(link.url)}">
            <button type="button" class="qbtn c-red" data-row-remove>Remove</button>`;
        $("cr-links").appendChild(row);
        return row;
    }

    function addItem(item = {}) {
        const row = document.createElement("div");
        row.className = "cr-item";
        row.style.cssText = "border:1px solid var(--border-color);border-radius:8px;padding:12px;margin-bottom:10px";
        row.innerHTML = `
            <input class="adm-input" data-f="title" maxlength="120" placeholder="Title (optional)" aria-label="Box title" style="margin-bottom:8px" value="${esc(item.title)}">
            <textarea class="adm-textarea" data-f="text" required maxlength="2000" rows="3" placeholder="Description" aria-label="Box description" style="min-height:70px;margin-bottom:8px">${esc(item.text)}</textarea>
            <div class="btn-row">
                <button type="button" class="qbtn c-blue" data-row-link>Insert link</button>
                <button type="button" class="qbtn c-grey" data-row-move="up" aria-label="Move box up">↑</button>
                <button type="button" class="qbtn c-grey" data-row-move="down" aria-label="Move box down">↓</button>
                <button type="button" class="qbtn c-red" data-row-remove>Remove</button>
            </div>`;
        $("cr-items").appendChild(row);
        return row;
    }

    /** Turns the selected text into [text](url). */
    function insertLink(area) {
        const { selectionStart: start, selectionEnd: end } = area;
        const url = (prompt("Link address:", "https://") || "").trim();
        if (!url) return;
        if (!/^https?:\/\/[^\s)]+$/.test(url) || url === "https://") {
            toast("The link must start with https:// and can't contain spaces or ).", "error");
            return;
        }
        const label = area.value.slice(start, end).trim() || "link";
        area.setRangeText(`[${label}](${url})`, start, end, "end");
        area.focus();
        queuePreview();
    }

    const readRows = (selector) => [...document.querySelectorAll(selector)].map((row) =>
        Object.fromEntries([...row.querySelectorAll("[data-f]")].map((el) => [el.dataset.f, el.value.trim()])));

    const formBody = () => ({
        id: editing || "",
        name: $("cr-name").value.trim(),
        role: $("cr-role").value.trim(),
        github: $("cr-github").value.trim(),
        color: $("cr-color").value,
        links: readRows("#cr-links .cr-link"),
        items: readRows("#cr-items .cr-item"),
    });

    // ------------------------------------------------------------ live preview

    let previewTimer = null;
    let previewRun = 0; // answers to older requests are ignored

    function queuePreview() {
        clearTimeout(previewTimer);
        previewTimer = setTimeout(renderPreview, 300);
    }

    /** The server renders the same card as /credits. Rows that aren't filled in yet are left out. */
    async function renderPreview() {
        const run = ++previewRun;
        const draft = formBody();
        draft.name = draft.name || "Name";
        draft.links = draft.links.filter((l) => l.label && l.url);
        draft.items = draft.items.filter((i) => i.text);
        let error = "";
        try {
            const { html } = await api("/api/admin/credits/preview", { method: "POST", body: draft });
            if (run !== previewRun) return;
            $("cr-preview").innerHTML = html;
        } catch (err) {
            if (run !== previewRun) return;
            error = `Preview not updated: ${err.message}`;
        }
        $("cr-preview-error").textContent = error;
        $("cr-preview-error").classList.toggle("hidden", !error);
    }

    function edit(person) {
        editing = person ? person.id : null;
        $("cr-name").value = person?.name || "";
        $("cr-role").value = person?.role || "";
        $("cr-github").value = person?.github || "";
        $("cr-color").value = person?.color || "blue";
        $("cr-links").innerHTML = "";
        $("cr-items").innerHTML = "";
        (person?.links || []).forEach(addLink);
        (person ? person.items : [{}]).forEach(addItem);
        $("cr-form-title").textContent = person ? `Edit ${person.name}` : "Add a person";
        $("cr-submit").textContent = person ? "Save changes" : "Add person";
        $("cr-cancel").classList.toggle("hidden", !person);
        queuePreview();
        if (person) $("cr-form-title").scrollIntoView({ behavior: "smooth" });
    }

    // ------------------------------------------------------------ wiring

    function bind() {
        $("cr-add-link").addEventListener("click", () => addLink().querySelector("input").focus());
        $("cr-add-item").addEventListener("click", () => addItem().querySelector("input").focus());
        $("cr-cancel").addEventListener("click", () => edit(null));

        $("cr-form").addEventListener("click", (e) => {
            const b = e.target.closest("button");
            const row = b?.closest(".cr-item, .cr-link");
            if (!row) return;
            if ("rowRemove" in b.dataset) row.remove();
            if ("rowLink" in b.dataset) insertLink(row.querySelector("textarea"));
            if (b.dataset.rowMove === "up") row.previousElementSibling?.before(row);
            if (b.dataset.rowMove === "down") row.nextElementSibling?.after(row);
            queuePreview();
        });

        $("cr-form").addEventListener("input", queuePreview);

        $("cr-form").addEventListener("submit", async (e) => {
            e.preventDefault();
            $("cr-submit").disabled = true;
            try {
                render(await api("/api/admin/credits", {
                    method: "POST",
                    body: formBody(),
                }));
                toast(editing ? "Changes saved." : "Person added.");
                edit(null);
            } catch (err) { toast(err.message, "error"); }
            $("cr-submit").disabled = false;
        });

        $("cr-body").addEventListener("click", async (e) => {
            const b = e.target.closest("button");
            const person = b && people.find((p) => p.id === b.dataset.id);
            if (!person) return;
            const url = `/api/admin/credits/${encodeURIComponent(person.id)}`;
            if ("crEdit" in b.dataset) return edit(person);
            try {
                if (b.dataset.crMove) render(await api(`${url}/move`, { method: "POST", body: { direction: b.dataset.crMove } }));
                if ("crDelete" in b.dataset) {
                    if (!confirm(`Remove ${person.name} from the credits?`)) return;
                    render(await api(url, { method: "DELETE" }));
                    if (editing === person.id) edit(null);
                    toast("Person removed.");
                }
            } catch (err) { toast(err.message, "error"); }
        });
    }

    function open() {
        if (!initialized) {
            initialized = true;
            bind();
            edit(null);
        }
        load();
    }

    return { open };
})();
