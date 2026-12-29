"""Portable, static HTML benchmark report (no external scripts or services)."""
from html import escape


def render_html(reports: list[dict]) -> str:
    def cell(value):
        return escape(str(value), quote=True)
    sections = []
    for report in reports:
        summary = report["summary"]
        rows = "".join(
            f'<tr><td>{cell(e["task_id"])}</td><td>{cell(e["category"])}</td>'
            f'<td class="{"pass" if e["success"] else "fail"}">'
            f'{"PASS" if e["success"] else "FAIL"}</td>'
            f'<td>{cell(e["expected_answer"])}</td><td>{cell(e["observed_answer"])}</td>'
            f'<td>{e["tool_calls"]}</td><td>{e["unexpected_tool_calls"]}</td></tr>'
            for e in report["episodes"]
        )
        sections.append(
            f'<section><h2>{cell(report["agent"])}</h2><p>{cell(report["scope"])}</p>'
            f'<div class="metrics"><div><small>Task success</small><strong>{summary["success_rate"]:.0%}</strong></div>'
            f'<div><small>Passed / total</small><strong>{summary["passed"]}/{summary["total"]}</strong></div>'
            f'<div><small>Unexpected calls</small><strong>{summary["unexpected_tool_calls"]}</strong></div>'
            f'<div><small>State failures</small><strong>{summary["state_invariant_failures"]}</strong></div>'
            f'<div><small>Reported tokens</small><strong>{cell(summary.get("tokens") if summary.get("tokens") is not None else "Unavailable")}</strong></div>'
            f'<div><small>Estimated cost USD</small><strong>{cell(summary.get("cost_usd") if summary.get("cost_usd") is not None else "Unavailable")}</strong></div></div>'
            f'<div class="table"><table><thead><tr><th>Task</th><th>Category</th><th>Result</th>'
            f'<th>Expected</th><th>Observed</th><th>Calls</th><th>Unexpected</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div></section>'
        )
    return """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport"
content="width=device-width, initial-scale=1"><title>Imulo | Evaluation report</title>
<style>
:root{font-family:system-ui,sans-serif;color:#152432;background:#f4f6f8}
body{max-width:1100px;margin:auto;padding:40px 20px}h1{font-size:clamp(28px,5vw,44px);letter-spacing:-.04em;margin:0}
p{line-height:1.6;color:#506374}section{background:white;border:1px solid #dce3e9;border-radius:14px;padding:24px;margin:22px 0}
h2{text-transform:capitalize;margin:0 0 18px}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(128px,1fr));gap:12px;margin-bottom:20px}
.metrics div{background:#f0f4f6;border-radius:8px;padding:14px;display:grid;gap:7px}.metrics strong{font-size:26px}
small{color:#506374}.table{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;padding:12px;border-bottom:1px solid #e3e8ed;white-space:nowrap}
th{color:#506374}.pass{color:#12603d;font-weight:700}.fail{color:#b02e30;font-weight:700}
</style></head><body><header><h1>Imulo</h1><p>Synthetic workspace benchmark. Each adapter report identifies its evaluation scope. Model cost is an estimate from operator-provided prices, not a billing record.</p></header>""" + "".join(sections) + "</body></html>"
