const statusElement = document.getElementById("datasheet-status");

async function updateDatasheetStatus() {
    try {
        const response = await fetch(statusElement.dataset.statusUrl, {cache: "no-store"});
        if (!response.ok || response.redirected) throw new Error(`HTTP ${response.status}`);
        const result = await response.json();
        if (result.status === "queued") {
            if (statusElement.dataset.status !== result.status) {
                statusElement.textContent = "Queued for parsing.";
            }
        } else if (result.status === "running") {
            if (statusElement.dataset.status !== result.status) {
                statusElement.textContent = "Parsing in progress.";
            }
        } else if (["complete", "failed", "duplicate"].includes(result.status)) {
            const messages = {
                complete: "Parsing complete. ",
                failed: "Parsing failed. ",
                duplicate: "This datasheet already exists. ",
            };
            const link = document.createElement("a");
            link.href = location.href;
            link.textContent = "Reload to view details.";
            statusElement.replaceChildren(messages[result.status], link);
            statusElement.dataset.status = result.status;
            return;
        } else {
            throw new Error("Unexpected datasheet status");
        }
        statusElement.dataset.status = result.status;
    } catch (error) {
        console.error("Could not check datasheet status", error);
        statusElement.textContent = "Unable to check parsing status. Reload the page to try again.";
        statusElement.dataset.status = "error";
        return;
    }
    setTimeout(updateDatasheetStatus, 5000);
}

setTimeout(updateDatasheetStatus, 5000);
