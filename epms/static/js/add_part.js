const nameInput = document.getElementById("name");
const nameHelp = document.getElementById("name-help");
const maxLength = Number(nameInput.dataset.maxLength);

nameInput.addEventListener("input", () => {
    const length = Array.from(nameInput.value).length;
    const exceededBy = length - maxLength;
    const isTooLong = exceededBy > 0;

    nameHelp.textContent = isTooLong
        ? `Part name is too long by ${exceededBy} character${exceededBy === 1 ? "" : "s"}.`
        : `${length} / ${maxLength} characters`;
    nameHelp.classList.toggle("form-error", isTooLong);
    nameInput.setCustomValidity(
        isTooLong ? `Part name must be at most ${maxLength} characters.` : ""
    );
});
