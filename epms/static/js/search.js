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
        const res = await fetch(`/api/suggest?q=${encodeURIComponent(q)}`, {
            signal: controller.signal,
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);

        const items = await res.json();
        console.log(items);
        list.innerHTML = items.map(n => `<a href="/categories/part/${n.part_id}"><button>${n.name}</button></a>`).join("");
    } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        console.error(err);
    }
}, 250));