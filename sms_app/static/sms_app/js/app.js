/* =============================================================================
   OWNER: M2 (Frontend / UX)
   File:  sms_app/static/sms_app/js/app.js
   What:  Small UI helpers (no libraries needed):
          1. Show/hide password on the login page
          2. Character counter with SMS parts (160 per SMS, 70 with emoji)
          3. Live phone preview of the message
          4. Tidy number format when leaving the field (0917 123 4567)
          5. Spinner + lock on buttons so a message cannot be sent twice
   Note:  The server (forms.py) always checks the input again. This file only
          makes the page friendlier.
   ============================================================================= */

(function () {
  "use strict";

  // ---------------------------------------------------------------------------
  // 1. Show / hide password
  // ---------------------------------------------------------------------------
  document.querySelectorAll("[data-toggle-password]").forEach(function (button) {
    button.addEventListener("click", function () {
      var input = document.getElementById(button.dataset.togglePassword);
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      button.setAttribute("aria-pressed", String(show));
      button.setAttribute("aria-label", show ? "Hide password" : "Show password");
      button.querySelector("i").className = show ? "bi bi-eye-slash" : "bi bi-eye";
    });
  });

  // ---------------------------------------------------------------------------
  // 2. Character counter
  // ---------------------------------------------------------------------------
  // GSM-7 is the normal SMS alphabet. Anything outside it (like emoji) switches
  // the SMS to Unicode, which fits fewer characters per SMS.
  var GSM_BASIC =
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?" +
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà";
  var GSM_EXTENDED = "^{}\\[~]|€"; // these count as 2 characters

  function smsInfo(text) {
    var units = 0;
    var isGsm = true;
    for (var ch of text) {
      if (GSM_BASIC.indexOf(ch) !== -1) { units += 1; }
      else if (GSM_EXTENDED.indexOf(ch) !== -1) { units += 2; }
      else { isGsm = false; break; }
    }
    var single = isGsm ? 160 : 70;
    var multi = isGsm ? 153 : 67;
    if (!isGsm) { units = text.length; } // Unicode counts UTF-16 units
    var parts = units === 0 ? 0 : units <= single ? 1 : Math.ceil(units / multi);
    return { parts: parts, isGsm: isGsm };
  }

  var message = document.getElementById("id_message");
  var counter = document.getElementById("messageCounter");
  var unicodeNote = document.getElementById("unicodeNote");
  var previewMessage = document.getElementById("previewMessage");

  function updateMessage() {
    if (!message || !counter) { return; }
    var text = message.value;
    var max = parseInt(message.dataset.maxLength || "459", 10);
    var chars = Array.from(text).length;
    var info = smsInfo(text);

    counter.textContent = chars + " / " + max + " characters · " + info.parts + " SMS";
    counter.classList.toggle("is-over", chars > max);
    counter.classList.toggle("is-near", chars <= max && chars >= max * 0.9);
    if (unicodeNote) { unicodeNote.classList.toggle("d-none", info.isGsm || text.length === 0); }

    if (previewMessage) {
      if (text.trim()) { previewMessage.textContent = text; }
      else { previewMessage.innerHTML = '<span class="text-secondary">Your message will appear here.</span>'; }
    }
  }

  if (message) {
    message.addEventListener("input", updateMessage);
    updateMessage();
  }

  // ---------------------------------------------------------------------------
  // 3 + 4. Recipient preview and tidy format
  // ---------------------------------------------------------------------------
  var recipient = document.getElementById("id_recipient");
  var previewRecipient = document.getElementById("previewRecipient");

  function tidyNumber(value) {
    var digits = value.replace(/[\s-]/g, "");
    var m = digits.match(/^0(9\d{2})(\d{3})(\d{4})$/);
    if (m) { return "0" + m[1] + " " + m[2] + " " + m[3]; }
    m = digits.match(/^\+?63(9\d{2})(\d{3})(\d{4})$/);
    if (m) { return "+63 " + m[1] + " " + m[2] + " " + m[3]; }
    return value; // leave anything else for the server to explain
  }

  function updateRecipient() {
    if (previewRecipient && recipient) {
      previewRecipient.textContent = recipient.value.trim() || "—";
    }
  }

  if (recipient) {
    recipient.addEventListener("input", updateRecipient);
    recipient.addEventListener("blur", function () {
      recipient.value = tidyNumber(recipient.value.trim());
      updateRecipient();
    });
    updateRecipient();
  }

  // ---------------------------------------------------------------------------
  // Clear a field's red error as soon as the user starts fixing it
  // ---------------------------------------------------------------------------
  document.querySelectorAll(".is-invalid").forEach(function (field) {
    field.addEventListener("input", function () {
      field.classList.remove("is-invalid");
      field.removeAttribute("aria-invalid");
      var box = field.closest(".input-group") || field.parentElement;
      box.querySelectorAll(".invalid-feedback").forEach(function (note) { note.remove(); });
    }, { once: true });
  });

  // ---------------------------------------------------------------------------
  // 5. Spinner + lock so forms are not submitted twice
  // ---------------------------------------------------------------------------
  function lockOnSubmit(form) {
    form.addEventListener("submit", function (event) {
      if (form.dataset.submitted === "true") { event.preventDefault(); return; }
      form.dataset.submitted = "true";
      var button = form.querySelector("button[type=submit]");
      if (button) {
        button.classList.add("is-loading");
        button.setAttribute("aria-busy", "true");
        // Disable after the browser has collected the form data.
        setTimeout(function () { button.disabled = true; }, 0);
      }
    });
  }

  var sendForm = document.getElementById("sendForm");
  if (sendForm) { lockOnSubmit(sendForm); }
  document.querySelectorAll("form[data-loading-form]").forEach(lockOnSubmit);

  // If the user comes back with the browser's Back button, unlock the forms.
  window.addEventListener("pageshow", function () {
    document.querySelectorAll("form").forEach(function (form) {
      form.dataset.submitted = "";
      var button = form.querySelector("button[type=submit].is-loading");
      if (button) { button.classList.remove("is-loading"); button.disabled = false; button.removeAttribute("aria-busy"); }
    });
  });
})();
