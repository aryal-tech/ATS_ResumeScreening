// UnrealIQ Hire: small progressive enhancements. Every page works without JavaScript.
(function () {
  "use strict";

  function csrf() {
    var el = document.querySelector("input[name=csrfmiddlewaretoken]");
    return el ? el.value : "";
  }

  // Mobile navigation
  var toggle = document.querySelector(".nav-toggle");
  if (toggle) {
    toggle.addEventListener("click", function () {
      var header = document.querySelector(".site-header");
      var open = header.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  // Confirm destructive actions
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      if (!window.confirm(form.getAttribute("data-confirm"))) e.preventDefault();
    });
  });

  // Auto-submit filters
  document.querySelectorAll("[data-autosubmit]").forEach(function (el) {
    el.addEventListener("change", function () { el.form.submit(); });
  });

  // Drop zones: show selected files
  document.querySelectorAll(".dropzone").forEach(function (zone) {
    var input = zone.querySelector("input[type=file]");
    var label = zone.querySelector("[data-file-label]");
    if (!input) return;
    function show() {
      if (!label) return;
      var n = input.files.length;
      label.textContent = n ? (n === 1 ? input.files[0].name : n + " files selected") : label.getAttribute("data-empty");
    }
    input.addEventListener("change", show);
    ["dragenter", "dragover"].forEach(function (ev) {
      zone.addEventListener(ev, function (e) { e.preventDefault(); zone.classList.add("drag"); });
    });
    ["dragleave", "drop"].forEach(function (ev) {
      zone.addEventListener(ev, function (e) { e.preventDefault(); zone.classList.remove("drag"); });
    });
    zone.addEventListener("drop", function (e) {
      if (e.dataTransfer && e.dataTransfer.files.length) { input.files = e.dataTransfer.files; show(); }
    });
  });

  // Pipeline: change stage inline
  document.querySelectorAll("select[data-stage-url]").forEach(function (sel) {
    sel.addEventListener("change", function () {
      var body = new URLSearchParams({ stage: sel.value });
      sel.disabled = true;
      fetch(sel.getAttribute("data-stage-url"), {
        method: "POST", body: body, credentials: "same-origin",
        headers: { "X-CSRFToken": csrf(), "X-Requested-With": "fetch" }
      }).then(function (r) {
        sel.disabled = false;
        if (!r.ok) throw new Error("failed");
        sel.classList.add("saved");
      }).catch(function () {
        sel.disabled = false;
        alert("Could not update the stage. Please try again.");
      });
    });
  });

  // Pipeline: poll while resumes are being analysed, then refresh
  var poll = document.querySelector("[data-poll-url]");
  if (poll) {
    var url = poll.getAttribute("data-poll-url");
    var counter = poll.querySelector("[data-pending]");
    var timer = setInterval(function () {
      fetch(url, { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (d) {
        if (counter) counter.textContent = d.pending;
        if (d.pending === 0) { clearInterval(timer); window.location.reload(); }
      }).catch(function () { clearInterval(timer); });
    }, 3000);
  }

  // Job form: detect requirements from the description
  var detect = document.querySelector("[data-analyze-url]");
  if (detect) {
    detect.addEventListener("click", function () {
      var form = detect.closest("form");
      var status = document.querySelector("[data-analyze-status]");
      var body = new URLSearchParams({
        description: form.querySelector("[name=description]").value,
        title: form.querySelector("[name=title]").value
      });
      status.textContent = "Reading the description…";
      fetch(detect.getAttribute("data-analyze-url"), {
        method: "POST", body: body, credentials: "same-origin", headers: { "X-CSRFToken": csrf() }
      }).then(function (r) { return r.json(); }).then(function (d) {
        if (!d.ok) { status.textContent = d.error || "Could not analyse the description."; return; }
        var must = form.querySelector("[name=must_have]");
        var nice = form.querySelector("[name=nice_to_have]");
        var years = form.querySelector("[name=min_years]");
        var edu = form.querySelector("[name=education_level]");
        if (d.must_have.length) must.value = d.must_have.join(", ");
        if (d.nice_to_have.length) nice.value = d.nice_to_have.join(", ");
        if (d.min_years && !years.value) years.value = d.min_years;
        if (d.education_level && !edu.value) edu.value = String(d.education_level);
        status.textContent = "Detected " + d.must_have.length + " must-have and " + d.nice_to_have.length +
          " nice-to-have skills. Review and edit before saving.";
      }).catch(function () { status.textContent = "Could not analyse the description."; });
    });
  }
})();
