"use strict";
const $ = id => document.getElementById(id);
const state = {run: null, runs: [], offset: 0, limit: 10, busy: false, trace: null};
const fmt = value => value == null ? "—" : String(value);
const percent = value => value == null ? "—" : (100 * value).toFixed(1).replace(/\.0$/, "") + "%";
const label = value => String(value).replaceAll("_", " ");
function node(tag, content, className) {
  const e = document.createElement(tag);
  if (content !== undefined) e.textContent = content;
  if (className) e.className = className;
  return e;
}
function set(id, content) { $(id).textContent = content; }
function status(ok) { return node("span", ok ? "Pass" : "Fail", "status" + (ok ? "" : " fail")); }
function notify(message, error = false) {
  const n = $("notification");
  n.textContent = message; n.className = error ? "error" : ""; n.hidden = false;
  clearTimeout(notify.timer);
  notify.timer = setTimeout(() => { n.hidden = true; }, error ? 10000 : 4500);
}
async function api(path, options = {}) {
  const response = await fetch("/api/v1" + path, {cache: "no-store", ...options});
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === "string" ? error.detail : "Request failed (" + response.status + ")");
  }
  return response.json();
}
function emptyRow(tbody, cols, message) {
  const row = node("tr"), cell = node("td", message, "empty");
  cell.colSpan = cols; row.append(cell); tbody.replaceChildren(row);
}
function appendRow(tbody, columns, active = false) {
  const row = node("tr", undefined, active ? "selected-row" : "");
  for (const content of columns) {
    const cell = node("td");
    if (content instanceof Node) cell.append(content); else cell.textContent = fmt(content);
    row.append(cell);
  }
  tbody.append(row);
}
function action(content, callback) {
  const b = node("button", content, "row-action"); b.type = "button"; b.addEventListener("click", callback); return b;
}
function date(value) { return new Date(value).toLocaleString(undefined, {month:"short",day:"numeric",hour:"numeric",minute:"2-digit"}); }
function drawRuns() {
  const body = $("run-rows"); body.replaceChildren();
  for (const run of state.runs) {
    appendRow(body, [action(run.id.slice(0,8), () => selectRun(run.id)), label(run.agent), percent(run.summary.success_rate), status(run.gate.passed), date(run.created_at)], state.run?.id === run.id);
  }
  if (!state.runs.length) emptyRow(body, 5, "No saved evaluations on this page.");
  $("previous").disabled = state.offset === 0 || state.busy;
  $("next").disabled = state.runs.length < state.limit || state.busy;
  set("page-label", state.runs.length ? (state.offset + 1) + "–" + (state.offset + state.runs.length) : "No runs");
}
async function loadRuns() {
  const data = await api("/runs?limit=" + state.limit + "&offset=" + state.offset);
  state.runs = data.runs; drawRuns();
}
function render() {
  const current = state.run;
  if (!current) return;
  const report = current.report, s = report.summary;
  set("run-label", label(report.agent) + " / " + current.id.slice(0,8));
  set("suite", report.suite); set("gate", current.gate.passed ? "Passed" : "Failed");
  $("gate").className = current.gate.passed ? "good" : "bad";
  set("success-rate", percent(s.success_rate)); set("passed-count", s.passed + " of " + s.total + " tasks passed");
  set("unexpected", s.unexpected_tool_calls); set("state-failures", s.state_invariant_failures);
  set("unverified", s.unverified_state_tasks ? s.unverified_state_tasks + " tasks unverified" : "Mutation invariants");
  set("wall", s.mean_wall_ms == null ? "—" : s.mean_wall_ms.toFixed(1) + " ms");
  const exportLink = $("export"); exportLink.href = "/api/v1/runs/" + current.id + "/export";
  exportLink.classList.remove("disabled"); exportLink.removeAttribute("aria-disabled"); exportLink.removeAttribute("tabindex");
  const categories = $("categories"); categories.replaceChildren();
  for (const [key, value] of Object.entries(report.categories)) {
    const row = node("div", undefined, "category"), bar = node("div", undefined, "bar");
    const m = node("meter"); m.min = 0; m.max = value.total; m.value = value.passed;
    m.setAttribute("aria-label", label(key) + " passed tasks"); bar.append(m);
    row.append(node("span", label(key)), bar, node("strong", value.passed + " / " + value.total)); categories.append(row);
  }
  const gate = $("gate-detail"); gate.replaceChildren();
  const result = node("div", undefined, "gate-summary" + (current.gate.passed ? "" : " failed"));
  const resultText = node("div"); resultText.append(node("strong", current.gate.passed ? "Evaluation passed" : "Evaluation failed"), node("p", current.gate.passed ? "All configured checks satisfied." : "Review the evidence before release."));
  result.append(node("span", current.gate.passed ? "✓" : "!", "gate-icon"), resultText); gate.append(result);
  for (const [key,value] of [["Minimum success",percent(current.gate.min_success)],["Baseline",current.baseline_id ? current.baseline_id.slice(0,8) : "None"],["Regressions",current.baseline_id ? current.gate.regressions.length : "Not compared"],["Timeouts / worker errors",s.timeout_tasks + " / " + s.worker_error_tasks]]) {
    const row = node("div", undefined, "gate-rule"); row.append(node("span",key),node("strong",value)); gate.append(row);
  }
  if (current.gate.reasons.length) {
    const reasons = node("ul", undefined, "gate-reasons");
    current.gate.reasons.forEach(reason => reasons.append(node("li",reason)));
    if (current.gate.regressions.length) reasons.append(node("li", current.gate.regressions.join(", ")));
    gate.append(reasons);
  }
  drawTasks(); drawRuns();
}
let selection = 0;
async function selectRun(id) {
  const token = ++selection;
  try {
    const run = await api("/runs/" + encodeURIComponent(id));
    if (token !== selection) return;
    state.run = run; state.trace = null; $("trace-detail").hidden = true; render();
  } catch (error) { if (token === selection) notify(error.message, true); }
}
function drawTasks() {
  const body = $("task-rows"); body.replaceChildren();
  const filter = $("task-filter").value;
  const episodes = state.run?.report.episodes || [];
  const visible = episodes.filter(e => filter === "all" || (filter === "passed") === e.success);
  for (const e of visible) {
    appendRow(body,[action(e.task_id,()=>showTrace(e)), label(e.category),status(e.success),e.expected_answer,e.observed_answer || "—",e.tool_calls,label(e.termination)], state.trace === e.task_id);
  }
  if (!visible.length) emptyRow(body,7,episodes.length ? "No matching tasks." : "Select or run an evaluation.");
  if (state.trace && !visible.some(e=>e.task_id === state.trace)) {state.trace=null;$("trace-detail").hidden=true;}
}
function showTrace(e) {
  state.trace = e.task_id; drawTasks();
  const panel = $("trace-detail"); panel.replaceChildren(node("h3",e.task_id + " · " + label(e.category)));
  const checks = node("div",undefined,"trace-checks");
  for (const [title,value] of [["State integrity",e.state_correct],["Observed evidence",e.evidence_correct],["Replay invariant",e.replay_correct]]) {
    checks.append(node("span",title + ": " + (value == null ? "Unverified" : value ? "Pass" : "Fail"),value == null ? "neutral" : value ? "good" : "bad"));
  }
  panel.append(checks);
  if (!e.trace.length) panel.append(node("p","No tool trace was recorded for this task.","trace-empty"));
  e.trace.forEach((step,i)=>{
    const row=node("div",undefined,"trace-step");
    row.append(node("strong",(i+1)+". "+step.action.tool+" "+step.action.resource+" · "+step.outcome),
      node("code",JSON.stringify(step.action,null,2)),node("p",step.detail)); panel.append(row);
  });
  panel.hidden=false; panel.scrollIntoView({block:"nearest",behavior:"smooth"});
}
async function openDialog() {
  if (state.busy) return;
  const dialog=$("run-dialog");
  const baseline=$("baseline"); baseline.replaceChildren(new Option("No baseline",""));
  $("submit-run").disabled=true;
  dialog.showModal();
  try {
    const recent=await api("/runs?limit=100");
    for (const r of recent.runs) baseline.add(new Option(r.agent+" · "+r.id.slice(0,8)+" · "+percent(r.summary.success_rate),r.id));
    if (state.run && recent.runs.some(r=>r.id===state.run.id)) baseline.value=state.run.id;
  } catch(error){notify(error.message,true);}
  finally {if (!state.busy) $("submit-run").disabled=false;}
}
$("new-run").addEventListener("click",openDialog);
$("close-dialog").addEventListener("click",()=>{if(!state.busy)$("run-dialog").close();});
$("run-dialog").addEventListener("cancel", e=>{if(state.busy)e.preventDefault();});
$("run-form").addEventListener("submit",async e=>{
  e.preventDefault(); if(state.busy)return;
  state.busy=true; $("submit-run").disabled=true; $("close-dialog").disabled=true; $("new-run").disabled=true;
  set("submit-run","Running tasks…");
  try {
    const run=await api("/runs",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({agent:$("adapter").value,baseline_id:$("baseline").value||null,min_success:Number($("threshold").value)/100})});
    ++selection; state.run=run; state.trace=null; $("trace-detail").hidden=true; state.offset=0;
    $("run-dialog").close(); render(); await loadRuns();
    notify("Evaluation complete: "+run.report.summary.passed+"/"+run.report.summary.total+" tasks passed.");
  } catch(error){notify(error.message,true);}
  finally {state.busy=false;$("submit-run").disabled=false;$("close-dialog").disabled=false;$("new-run").disabled=false;set("submit-run","Run evaluation");drawRuns();}
});
$("refresh").addEventListener("click",()=>loadRuns().catch(e=>notify(e.message,true)));
$("previous").addEventListener("click",async()=>{state.offset=Math.max(0,state.offset-state.limit);try{await loadRuns();}catch(e){notify(e.message,true);}});
$("next").addEventListener("click",async()=>{state.offset+=state.limit;try{await loadRuns();}catch(e){notify(e.message,true);}});
$("task-filter").addEventListener("change",drawTasks);
document.querySelectorAll(".nav-link[href^='#']").forEach(a=>a.addEventListener("click",()=>{document.querySelectorAll(".nav-link").forEach(b=>b.classList.remove("active"));a.classList.add("active");}));
(async()=>{
  try {
    const health=await api("/health");set("service-status","Service online");set("version",health.version);set("suite",health.suite);
    await loadRuns(); if(state.runs[0])await selectRun(state.runs[0].id);
  } catch(error){set("service-status","Service unavailable");notify(error.message,true);}
})();
