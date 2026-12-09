// Renders the final plan: summary, schedule, budget, checklist and the review report.
import { el, money, niceDate } from "./dom.js";

const SOURCE = { rule: "code check", llm: "AI review" };

function severityBadge(severity) {
  const label = severity[0].toUpperCase() + severity.slice(1);
  return el("span", { className: `badge sev-${severity}` }, label);
}

function summary(plan) {
  const caught = plan.reviews
    .filter((r) => r.verdict === "revise")
    .reduce((n, r) => n + r.issues.filter((x) => x.severity !== "minor").length, 0);
  const total = plan.plan.budget.lines.reduce((sum, line) => sum + line.amount, 0);
  const stat = (value, label) => el("div", { className: "stat" }, el("strong", {}, value), label);
  return el("div", { className: "summary" },
    stat(String(plan.reviews.length), plan.reviews.length === 1 ? "review round" : "review rounds"),
    stat(String(caught), "problems caught and sent back"),
    stat(money(total, plan.request.currency), "budget, fully allocated"),
    stat(`${(plan.duration_ms / 1000).toFixed(1)} s`, "planning time"));
}

function notices(plan) {
  const items = [];
  if (plan.mode !== "ai") {
    items.push(el("p", { className: "notice" }, plan.mode === "fallback"
      ? "The AI service was unavailable, so the offline planner made this plan. It still passed every check."
      : "Part of this plan came from the offline planner because the AI service failed for that section."));
  }
  const last = plan.reviews[plan.reviews.length - 1];
  if (last.verdict === "approved" && plan.warnings.length === 0) {
    items.push(el("p", { className: "notice ok" }, "Devil's Advocate approved this plan with no open issues."));
  }
  return items;
}

function scheduleTable(plan) {
  return el("div", { className: "table-wrap" }, el("table", {},
    el("caption", {}, `Run-sheet for ${niceDate(plan.request.event_date)}`),
    el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "Time"), el("th", { scope: "col" }, "Activity"), el("th", { scope: "col" }, "Notes"))),
    el("tbody", {}, plan.plan.schedule.items.map((s) => el("tr", {},
      el("td", {}, `${s.start}–${s.end}`), el("td", {}, s.activity), el("td", {}, [s.owner, s.notes].filter(Boolean).join(". ")))))));
}

function budgetTable(plan) {
  const { currency, budget } = plan.request;
  return el("div", { className: "table-wrap" }, el("table", {},
    el("caption", {}, `Total ${money(budget, currency)}`),
    el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "Category"), el("th", { scope: "col", className: "num" }, "Amount"),
      el("th", { scope: "col", className: "num" }, "Share"), el("th", { scope: "col" }, "Why"))),
    el("tbody", {}, plan.plan.budget.lines.map((line) => {
      const share = (100 * line.amount) / budget;
      return el("tr", {}, el("th", { scope: "row" }, line.category), el("td", { className: "num" }, money(line.amount, currency)),
        el("td", { className: "num" }, `${share.toFixed(0)}%`, el("div", { className: "bar", style: { width: `${Math.min(share, 100)}%` }, "aria-hidden": "true" })),
        el("td", {}, line.rationale));
    }))));
}

function checklistView(plan, storageKey) {
  const saved = new Set(JSON.parse(localStorage.getItem(storageKey) || "[]"));
  const items = [...plan.plan.checklist.items].sort((a, b) => a.due_date.localeCompare(b.due_date));
  const progress = el("progress", { max: items.length, value: 0, "aria-labelledby": "progress-label" });
  const label = el("p", { id: "progress-label", className: "meta" });
  const update = () => {
    const done = items.filter((_, i) => saved.has(i)).length;
    progress.value = done;
    label.textContent = `${done} of ${items.length} tasks done (saved in this browser only).`;
  };
  const list = el("ul", { className: "checklist" }, items.map((item, i) => {
    const box = el("input", { type: "checkbox", id: `task-${i}`, checked: saved.has(i) });
    box.addEventListener("change", () => {
      if (box.checked) saved.add(i); else saved.delete(i);
      localStorage.setItem(storageKey, JSON.stringify([...saved]));
      update();
    });
    return el("li", {}, box, el("label", { for: `task-${i}` }, item.item,
      el("span", { className: "meta" }, ` Due ${niceDate(item.due_date)} · ${item.category} · ${item.priority} priority`)));
  }));
  update();
  return [label, progress, list];
}

function issueList(issues) {
  return el("ul", { className: "issues" }, issues.map((i) => el("li", {}, severityBadge(i.severity),
    i.message, el("span", { className: "meta" }, ` Fix: ${i.suggested_fix} (${SOURCE[i.source]})`))));
}

function reviewReport(plan) {
  const parts = plan.reviews.map((r) => [
    el("h4", {}, `Round ${r.round}: ${r.verdict === "approved" ? "approved" : "sent back to Workhorse"}`),
    r.issues.length ? issueList(r.issues) : el("p", {}, "No issues found."),
  ]);
  if (plan.repairs.length) parts.push(el("h4", {}, "Automatic fixes"), el("ul", {}, plan.repairs.map((x) => el("li", {}, x))));
  if (plan.warnings.length) parts.push(el("h4", {}, "Please double-check"), issueList(plan.warnings));
  parts.push(el("h4", {}, "Mastermind's task plan"),
    el("ol", {}, plan.tasks.map((t) => el("li", {}, el("strong", {}, t.title), ` (${t.deliverable}): ${t.instructions}`))));
  return parts;
}

export function renderPlan(container, plan, storageKey, toolbar) {
  const section = (id, title, ...body) => el("section", { "aria-labelledby": id }, el("h3", { id }, title), ...body);
  container.replaceChildren(
    summary(plan), ...notices(plan), toolbar,
    section("schedule-h", "Schedule", scheduleTable(plan)),
    section("budget-h", "Budget split", budgetTable(plan)),
    section("checklist-h", "Checklist", ...checklistView(plan, storageKey)),
    section("review-h", "What Devil's Advocate checked", ...reviewReport(plan).flat()),
    el("p", { className: "meta" }, "AI-generated plan. Verify prices, availability and local rules before booking."));
}
