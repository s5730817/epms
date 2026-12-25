const input = document.querySelector("[data-part-search]");
const list = document.getElementById("suggestions");
const suggestionsStatus = document.getElementById("suggestions-status");
let controller = null;

function debounce(fn, ms) {
    let t;
    return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}

const searchParts = debounce(async q => {
    if (q.length < 2) return;
    const requestController = new AbortController();
    controller = requestController;
    try {
        const res = await fetch(`/api/parts/suggestions?q=${encodeURIComponent(q)}`, {
            signal: requestController.signal,
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);

        const items = await res.json();
        if (requestController.signal.aborted) return;

        items.forEach(n => {
            const item = document.createElement("li");
            const a = document.createElement("a");
            a.href = `/parts/${n.part_id}`;
            a.className = "button";
            a.textContent = n.name;
            item.appendChild(a);
            list.appendChild(item);
        });
        if (suggestionsStatus) {
            suggestionsStatus.textContent = items.length
                ? "Existing parts: select one to view or add it to your stock."
                : "No matching parts found.";
        }
    } catch (err) {
        if (requestController.signal.aborted) return;
        console.error(err);
        if (suggestionsStatus) suggestionsStatus.textContent = "Unable to search existing parts. Please try again.";
    }
}, 250);

input.addEventListener("input", () => {
    if (controller) controller.abort();
    list.replaceChildren();
    if (suggestionsStatus) suggestionsStatus.textContent = "";
    searchParts(input.value.trim());
});