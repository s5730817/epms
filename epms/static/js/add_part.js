const nameInput = document.getElementById("name");
const nameHelp = document.getElementById("name-help");
const maxLength = Number(nameInput.dataset.maxLength);
const quantityInput = document.getElementById("quantity");
const quantityHelp = document.getElementById("quantity-help");
const maxQuantity = BigInt(quantityInput.max);
const quantityHint = `Enter a whole number from 0 to ${maxQuantity.toLocaleString()}.`;

nameInput.addEventListener("input", () => {
    const length = Array.from(nameInput.value).length;
    const exceededBy = length - maxLength;
    const shortBy = 3 - length;
    const isTooLong = exceededBy > 0;
    const isTooShort = shortBy > 0;
    const difference = isTooLong ? exceededBy : shortBy;

    nameHelp.textContent = isTooLong || isTooShort
        ? `Part name is too ${isTooLong ? "long" : "short"} by ${difference} character${difference === 1 ? "" : "s"}.`
        : `${length} / ${maxLength} characters`;
    nameHelp.classList.toggle("form-error", isTooLong || isTooShort);
    nameInput.setCustomValidity(
        isTooLong
            ? `Part name must be at most ${maxLength} characters.`
            : isTooShort
                ? "Part name must be at least 3 characters."
                : ""
    );
});

quantityInput.addEventListener("input", () => {
    const value = quantityInput.value;
    let message = "";

    if (quantityInput.validity.badInput) {
        message = "Quantity must be a whole number.";
    } else if (!value) {
        message = "Quantity is required.";
    } else if (!/^[+-]?\d+$/.test(value)) {
        message = "Quantity must be a whole number.";
    } else if (BigInt(value) < 0n) {
        message = "Quantity cannot be negative.";
    } else if (BigInt(value) > maxQuantity) {
        message = `Quantity cannot exceed ${maxQuantity.toLocaleString()}.`;
    }

    quantityHelp.textContent = message || quantityHint;
    quantityHelp.classList.toggle("form-error", Boolean(message));
    quantityInput.setCustomValidity(message);
});
