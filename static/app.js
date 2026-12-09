// Small progressive enhancements. Everything still works without JavaScript.

// Draw Mermaid diagrams, if the library loaded.
if (window.mermaid) {
  window.mermaid.initialize({ startOnLoad: true, securityLevel: "strict", theme: "neutral" });
}

// Move focus to an error summary so screen reader users hear it straight away.
const errorSummary = document.querySelector("[data-focus]");
if (errorSummary) {
  errorSummary.focus();
  if (!document.title.startsWith("Error:")) {
    document.title = "Error: " + document.title;
  }
}

// While an agent is working, stop double submissions and tell the user what is happening.
document.querySelectorAll("form[data-working-message]").forEach((form) => {
  form.addEventListener("submit", () => {
    const status = form.querySelector(".working");
    if (status) {
      status.textContent = form.dataset.workingMessage;
    }
    document.querySelectorAll("form button[type=submit]").forEach((button) => {
      // Disable on the next tick so this form's data is still sent.
      setTimeout(() => { button.disabled = true; }, 0);
    });
  });
});
