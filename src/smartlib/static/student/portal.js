/* Native dialog enhancement; standard links and POST forms remain the fallback. */
(() => {
  const dialog = document.getElementById("booking-dialog");
  const content = document.getElementById("dialog-content");
  if (!dialog || typeof dialog.showModal !== "function") return;
  let opener = null;
  let opening = false;
  let pending = false;
  const headers = {"X-Requested-With": "XMLHttpRequest"};

  function updateCount(scope) {
    const input = scope.querySelector('[name="member_codes"]');
    const output = scope.querySelector('[data-member-count]');
    if (!input || !output) return;
    const codes = input.value.split(/[,\n]/).map(code => code.trim()).filter(Boolean);
    codes.push(output.dataset.representative);
    output.textContent = String(new Set(codes).size);
  }
  function focusForm() {
    const invalid = content.querySelector('[aria-invalid="true"]');
    const first = content.querySelector('input:not([type="hidden"]):not([readonly]), select, textarea, button');
    (invalid || first || dialog.querySelector('[data-dialog-close]')).focus();
  }
  function showContent(html) {
    const documentCopy = new DOMParser().parseFromString(html, "text/html");
    const panel = documentCopy.querySelector('[data-modal-content]');
    if (!panel) throw new Error("Form is unavailable.");
    content.replaceChildren(document.importNode(panel, true));
    dialog.setAttribute("aria-label", content.querySelector("h1")?.textContent || "Booking form");
    updateCount(content);
  }
  function closeDialog(event) {
    if (pending) { event?.preventDefault(); return; }
    if (dialog.open) dialog.close();
  }
  dialog.addEventListener("keydown", event => {
    if (event.key !== "Tab") return;
    const controls = [...dialog.querySelectorAll(
      'a[href], button:not([disabled]), input:not([type="hidden"]):not([disabled]), select:not([disabled]), textarea:not([disabled])'
    )].filter(control => control.getClientRects().length);
    const first = controls[0];
    const last = controls[controls.length - 1];
    if (!first) { event.preventDefault(); return; }
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault(); last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault(); first.focus();
    }
  });
  dialog.addEventListener("cancel", event => { if (pending) event.preventDefault(); });
  dialog.addEventListener("close", () => { content.replaceChildren(); opener?.focus(); });
  dialog.querySelector('[data-dialog-close]').addEventListener("click", closeDialog);

  document.addEventListener("click", async event => {
    const dismiss = event.target.closest('[data-close-modal]');
    if (dismiss && dialog.open && dialog.contains(dismiss)) {
      event.preventDefault(); closeDialog(event); return;
    }
    const link = event.target.closest('a[data-modal-link]');
    if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (opening || dialog.open) return;
    opening = true;
    opener = link;
    link.setAttribute("aria-busy", "true");
    try {
      const response = await fetch(link.href, {headers});
      if (!response.ok) throw new Error("Unable to open form.");
      if (response.headers.get("content-type")?.includes("application/json")) {
        const result = await response.json(); window.location.assign(result.redirect); return;
      }
      if (response.redirected) { window.location.assign(response.url); return; }
      showContent(await response.text());
      dialog.showModal(); focusForm();
    } catch (_) { window.location.assign(link.href); }
    finally { opening = false; link.removeAttribute("aria-busy"); }
  });
  document.addEventListener("input", event => {
    if (event.target.name === "member_codes") updateCount(event.target.closest('[data-modal-content]'));
  });
  document.querySelectorAll('[data-modal-content]').forEach(updateCount);

  document.addEventListener("submit", async event => {
    const form = event.target;
    if (!dialog.open || !dialog.contains(form)) return;
    event.preventDefault();
    if (pending) return;
    pending = true;
    const buttons = [...form.querySelectorAll('button[type="submit"]')];
    const data = new FormData(form);
    buttons.forEach(button => { button.disabled = true; });
    form.setAttribute("aria-busy", "true");
    let navigating = false;
    try {
      const response = await fetch(form.action, {method: "POST", body: data, headers});
      if (!response.ok) throw new Error("Request failed.");
      if (response.headers.get("content-type")?.includes("application/json")) {
        const result = await response.json();
        navigating = true; window.location.assign(result.redirect); return;
      }
      if (response.redirected) {
        navigating = true; window.location.assign(response.url); return;
      }
      showContent(await response.text()); focusForm();
    } catch (_) {
      let alert = content.querySelector('[data-network-error]');
      if (!alert) {
        alert = document.createElement("p"); alert.dataset.networkError = "";
        alert.setAttribute("role", "alert"); alert.className = "error-summary";
        form.prepend(alert);
      }
      alert.textContent = "Could not confirm the result. Check My bookings before trying again.";
    } finally {
      if (!navigating) {
        pending = false; buttons.forEach(button => { button.disabled = false; });
        form.removeAttribute("aria-busy");
      }
    }
  });
})();
