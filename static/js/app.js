// TrioPlan page controller: form validation, streaming the agents' work, results and export.
import { ApiError, streamPlan } from "./api.js";
import { AGENT_NAMES, el, money } from "./dom.js";
import { renderPlan } from "./render.js";

const $ = (id) => document.getElementById(id);
const form = $("plan-form");
const FIELDS = ["event_type", "event_date", "budget", "guests", "event_name", "city", "start_time", "duration_hours", "notes"];
const LABELS = { event_type: "Event type", event_date: "Event date", budget: "Total budget", guests: "Number of guests",
  event_name: "Event name", city: "City", start_time: "Start time", duration_hours: "Length in hours", notes: "Notes", general: "Event details" };
const CLIENT_TIMEOUT_MS = 90_000;
let controller = null;

function isoToday(offsetDays = 0) {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

const EXAMPLES = {
  college_fest: { event_type: "college_fest", event_date: isoToday(45), budget: 200000, guests: 800, event_name: "TechNova 2027",
    city: "Pune", start_time: "09:00", duration_hours: 10, notes: "Outdoor stage, evening concert, 3 chief guests." },
  workshop: { event_type: "workshop", event_date: isoToday(20), budget: 30000, guests: 60, event_name: "Intro to AI Workshop",
    city: "Bengaluru", start_time: "10:00", duration_hours: 6, notes: "Hands-on laptops session, vegetarian lunch." },
  birthday_party: { event_type: "birthday_party", event_date: isoToday(14), budget: 15000, guests: 25, event_name: "Aarav turns 8",
    city: "Mumbai", start_time: "17:00", duration_hours: 4, notes: "Kids' party with games and a superhero theme." },
};

// --- Validation (mirrors the server rules; the server checks again) ---------------------
function readForm() {
  const value = (name) => form.elements[name].value.trim();
  const payload = { event_type: value("event_type"), event_date: value("event_date"), currency: value("currency"),
    budget: Number(value("budget")), guests: Number(value("guests")) };
  for (const name of ["event_name", "city", "notes"]) if (value(name)) payload[name] = value(name);
  if (value("start_time")) payload.start_time = value("start_time");
  if (value("duration_hours")) payload.duration_hours = Number(value("duration_hours"));
  return payload;
}

function validate(p) {
  const errors = [];
  const whole = (n, min, max) => Number.isInteger(n) && n >= min && n <= max;
  if (!p.event_type) errors.push(["event_type", "Choose an event type."]);
  if (!p.event_date) errors.push(["event_date", "Enter the event date."]);
  else if (p.event_date < isoToday()) errors.push(["event_date", "Event date cannot be in the past."]);
  if (!whole(p.budget, 500, 50_000_000)) errors.push(["budget", "Enter a whole budget between 500 and 5,00,00,000."]);
  if (!whole(p.guests, 1, 10_000)) errors.push(["guests", "Enter a whole number of guests between 1 and 10,000."]);
  if (p.duration_hours !== undefined && !whole(p.duration_hours, 1, 16)) errors.push(["duration_hours", "Enter between 1 and 16 hours."]);
  else if (p.start_time) {
    const [h, m] = p.start_time.split(":").map(Number);
    if (h * 60 + m + (p.duration_hours ?? 6) * 60 > 1440) errors.push(["duration_hours", "The event must end by midnight."]);
  }
  return errors;
}

function clearErrors() {
  for (const name of FIELDS) {
    const input = form.elements[name];
    const message = $(`${name}-error`);
    input.removeAttribute("aria-invalid");
    const hint = $(`${name}-hint`);
    if (hint) input.setAttribute("aria-describedby", hint.id); else input.removeAttribute("aria-describedby");
    if (message) { message.hidden = true; message.textContent = ""; }
  }
  $("error-summary").hidden = true;
}

function showErrors(errors) {
  clearErrors();
  const list = $("error-list");
  list.replaceChildren();
  for (const [field, text] of errors) {
    const name = FIELDS.includes(field) ? field : "event_type";
    const input = form.elements[name];
    if (FIELDS.includes(field)) {
      if (name !== "event_type" && input.closest("details")) input.closest("details").open = true;
      input.setAttribute("aria-invalid", "true");
      const message = $(`${name}-error`);
      message.textContent = text;
      message.hidden = false;
      input.setAttribute("aria-describedby", [input.getAttribute("aria-describedby"), message.id].filter(Boolean).join(" "));
    }
    const link = el("a", { href: `#${name}` }, `${LABELS[field] || field}: ${text}`);
    link.addEventListener("click", (e) => { e.preventDefault(); input.focus(); });
    list.append(el("li", {}, link));
  }
  $("error-summary").hidden = false;
  $("error-summary").focus();
}

// --- Agent activity ---------------------------------------------------------------------
function setStatus(text, busy = false) {
  $("status").textContent = text;
  $("status").classList.toggle("busy", busy);
}

function logEvent(event) {
  if (event.kind === "final") return;
  const who = AGENT_NAMES[event.agent] || "TrioPlan";
  $("timeline").append(el("li", { className: `t-${event.agent}` },
    el("span", { className: `who who-${event.agent}` }, `${who}:`), event.message));
  $("timeline").lastElementChild.scrollIntoView({ block: "nearest" });
}

function setBusy(busy) {
  $("submit-button").disabled = busy;
  $("submit-button").textContent = busy ? "Planning…" : "Plan my event";
  $("cancel-button").hidden = !busy;
  $("results").setAttribute("aria-busy", String(busy));
}

// --- Export -----------------------------------------------------------------------------
function toMarkdown(plan) {
  const r = plan.request;
  const lines = [`# ${r.event_name || "Event plan"} (${r.event_type.replace("_", " ")})`, "",
    `Date: ${r.event_date} · Guests: ${r.guests} · Budget: ${money(r.budget, r.currency)}`, "", "## Schedule", "",
    ...plan.plan.schedule.items.map((s) => `- ${s.start}-${s.end} ${s.activity}`), "", "## Budget", "",
    "| Category | Amount |", "| --- | ---: |", ...plan.plan.budget.lines.map((b) => `| ${b.category} | ${money(b.amount, r.currency)} |`),
    "", "## Checklist", "", ...plan.plan.checklist.items.map((c) => `- [ ] ${c.item} (due ${c.due_date}, ${c.priority})`),
    "", "_Generated by TrioPlan. Verify prices and bookings before paying._", ""];
  return lines.join("\n");
}

function download(filename, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = el("a", { href: url, download: filename });
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function toolbar(plan) {
  const print = el("button", { type: "button", className: "button-secondary" }, "Print or save as PDF");
  print.addEventListener("click", () => window.print());
  const md = el("button", { type: "button", className: "button-secondary" }, "Download as Markdown");
  md.addEventListener("click", () => download("trioplan-event-plan.md", toMarkdown(plan), "text/markdown"));
  return el("div", { className: "toolbar", role: "group", "aria-label": "Export the plan" }, print, md);
}

function storageKeyFor(request) {
  let hash = 5381;
  for (const ch of JSON.stringify(request)) hash = ((hash * 33) ^ ch.charCodeAt(0)) >>> 0;
  return `trioplan:checklist:${hash.toString(36)}`;
}

function showPlan(plan) {
  renderPlan($("results-body"), plan, storageKeyFor(plan.request), toolbar(plan));
  $("results").hidden = false;
  $("results-heading").focus();
}

// --- Submit -----------------------------------------------------------------------------
async function onSubmit(event) {
  event.preventDefault();
  const payload = readForm();
  const errors = validate(payload);
  if (errors.length) { showErrors(errors); return; }
  clearErrors();
  controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), CLIENT_TIMEOUT_MS);
  $("timeline").replaceChildren();
  setBusy(true);
  setStatus("The agents are working. This usually takes 10 to 30 seconds.", true);
  let finalPlan = null;
  try {
    await streamPlan(payload, (e) => {
      logEvent(e);
      if (e.kind === "final") finalPlan = e.data;
      if (e.kind === "error") throw new ApiError(500, e.message);
    }, controller.signal);
    if (!finalPlan) throw new ApiError(500, "The plan did not finish. Please try again.");
    setStatus("Your plan is ready. It is shown below.");
    showPlan(finalPlan);
  } catch (error) {
    if (error.name === "AbortError") setStatus("Planning stopped.");
    else if (error instanceof ApiError && error.fieldErrors.length) {
      setStatus("Please fix the details and try again.");
      showErrors(error.fieldErrors.map((f) => [f.field, f.message]));
    } else setStatus(error instanceof ApiError ? error.message : "Could not reach the server. Check your connection and try again.");
  } finally {
    clearTimeout(timer);
    setBusy(false);
  }
}

function fillExample(name) {
  const example = EXAMPLES[name];
  for (const [key, value] of Object.entries(example)) form.elements[key].value = value;
  form.elements.currency.value = "INR";
  $("notes-count").textContent = String(form.elements.notes.value.length);
  clearErrors();
  form.elements.event_type.focus();
  setStatus(`Example loaded: ${form.elements.event_type.selectedOptions[0].text}. Press "Plan my event" to start.`);
}

form.addEventListener("submit", onSubmit);
$("cancel-button").addEventListener("click", () => controller?.abort());
$("event_date").min = isoToday();
form.elements.notes.addEventListener("input", () => { $("notes-count").textContent = String(form.elements.notes.value.length); });
document.querySelectorAll("[data-example]").forEach((b) => b.addEventListener("click", () => fillExample(b.dataset.example)));
