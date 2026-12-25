const userSearch = document.getElementById("user-search");
const userRows = document.querySelectorAll("#user-list tr[data-username]");
const userSearchStatus = document.getElementById("user-search-status");

userSearch.addEventListener("input", () => {
    const query = userSearch.value.trim().toLowerCase();
    let matches = 0;

    userRows.forEach(row => {
        const matchesQuery = row.dataset.username.toLowerCase().includes(query);
        row.hidden = !matchesQuery;
        if (matchesQuery) matches++;
    });

    userSearchStatus.textContent = query
        ? matches === 0
            ? "No users found."
            : `${matches} user${matches === 1 ? "" : "s"} found.`
        : "";
});
