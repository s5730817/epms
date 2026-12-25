const input = document.getElementById("search");
const list = document.getElementById("suggestions");
let controller = null;

function debounce(fn, ms) {
    let t;
    return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}

input.addEventListener("input", debounce(async () => {
    const q = input.value.trim();
    if (q.length < 2) {
        list.innerHTML = "";
        return;
    }

    if (controller) controller.abort();
    controller = new AbortController();

    try {
        const res = await fetch(`/api/parts/suggestions?q=${encodeURIComponent(q)}`, {
            signal: controller.signal,
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);

        const items = await res.json();

        list.replaceChildren();

        items.forEach(n => {
            const item = document.createElement("li");
            const a = document.createElement("a");
            a.href = `/parts/${n.part_id}`;
            a.className = "button";
            a.textContent = n.name;
            item.appendChild(a);
            list.appendChild(item);
        });

    } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        console.error(err);
    }
}, 250));