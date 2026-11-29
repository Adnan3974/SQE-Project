# ruff: noqa: E501, RUF001
"""Compile docs/team/*.md into the final Project_24I-3129_24I-3082_C.pdf report."""

from __future__ import annotations

import html
import re
import subprocess
import tempfile
from pathlib import Path

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[2]
DOCS_DIR = ROOT / "docs" / "team"
OUT_PDF = ROOT.parent / "Project_24I-3129_24I-3082_C.pdf"
OUT_HTML = ROOT / "reports" / "team" / "final_report.html"

DOC_FILES = [
    "01_SETUP_AND_SCOPE.md",
    "02_TEST_PLAN_AND_RISKS.md",
    "03_STATIC_ANALYSIS_AND_COMPLEXITY.md",
    "04_WHITEBOX_MCC_MCDC.md",
    "05_TRACEABILITY_MATRIX.md",
    "06_API_AND_DATAGEN.md",
    "07_USE_CASES_AND_ACCESSIBILITY.md",
    "08_SECURITY_ASSESSMENT.md",
    "09_MUTATION_AND_CI.md",
    "10_PERFORMANCE_AND_RECOVERY.md",
    "11_DEFECTS_RCA_COMPLETION_AND_AI.md",
]

CFG_SVG = """
<div class="diagram-box">
<div class="diagram-title">Control Flow Graph — LoanService.borrow() (N=23, E=32, V(G)=11)</div>
<svg viewBox="0 0 760 410" xmlns="http://www.w3.org/2000/svg" style="width:100%;max-width:740px;height:auto;font-family:sans-serif;font-size:11px;">
  <defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#334155"/></marker></defs>
  <rect x="20" y="15" width="150" height="32" rx="6" fill="#eef2ff" stroke="#4f46e5"/><text x="95" y="35" text-anchor="middle" fill="#1e1b4b">N1: Entry &amp; lookup member</text>
  <polygon points="270,12 340,31 270,50 200,31" fill="#fef3c7" stroke="#d97706"/><text x="270" y="35" text-anchor="middle">D1: member None?</text>
  <rect x="380" y="15" width="145" height="32" rx="6" fill="#eef2ff" stroke="#4f46e5"/><text x="452" y="35" text-anchor="middle">N3: _ensure_active</text>
  <polygon points="620,12 700,31 620,50 540,31" fill="#fef3c7" stroke="#d97706"/><text x="620" y="35" text-anchor="middle">D2: has_overdue?</text>

  <polygon points="270,92 345,112 270,132 195,112" fill="#fef3c7" stroke="#d97706"/><text x="270" y="116" text-anchor="middle">D3: unpaid fines?</text>
  <polygon points="452,92 535,112 452,132 370,112" fill="#fef3c7" stroke="#d97706"/><text x="452" y="116" text-anchor="middle">D4: loans &gt;= 5?</text>
  <polygon points="620,92 695,112 620,132 545,112" fill="#fef3c7" stroke="#d97706"/><text x="620" y="116" text-anchor="middle">D5: book None?</text>

  <rect x="20" y="175" width="160" height="34" rx="6" fill="#eef2ff" stroke="#4f46e5"/><text x="100" y="196" text-anchor="middle">N8: release holds + queue</text>
  <polygon points="270,172 340,192 270,212 200,192" fill="#fef3c7" stroke="#d97706"/><text x="270" y="196" text-anchor="middle">D6a: queue?</text>
  <polygon points="452,172 535,192 452,212 370,192" fill="#fef3c7" stroke="#d97706"/><text x="452" y="196" text-anchor="middle">D6b: q[0]!=member?</text>
  <polygon points="620,172 695,192 620,212 545,192" fill="#fef3c7" stroke="#d97706"/><text x="620" y="196" text-anchor="middle">D7: copy None?</text>

  <rect x="20" y="260" width="170" height="34" rx="6" fill="#eef2ff" stroke="#4f46e5"/><text x="105" y="281" text-anchor="middle">N11: Create Loan + ON_LOAN</text>
  <polygon points="270,257 340,277 270,297 200,277" fill="#fef3c7" stroke="#d97706"/><text x="270" y="281" text-anchor="middle">D8a: queue?</text>
  <polygon points="452,257 535,277 452,297 370,277" fill="#fef3c7" stroke="#d97706"/><text x="452" y="281" text-anchor="middle">D8b: q[0]==member?</text>
  <rect x="560" y="260" width="160" height="34" rx="6" fill="#dcfce7" stroke="#16a34a"/><text x="640" y="281" text-anchor="middle">N12: FULFILLED -&gt; N13 Commit</text>

  <rect x="250" y="345" width="260" height="36" rx="8" fill="#fee2e2" stroke="#dc2626"/><text x="380" y="367" text-anchor="middle" fill="#7f1d1d">R1..R7 Exceptions / N13 Return -&gt; Unified Exit (X)</text>

  <line x1="170" y1="31" x2="200" y2="31" stroke="#334155" marker-end="url(#arr)"/>
  <line x1="340" y1="31" x2="380" y2="31" stroke="#334155" marker-end="url(#arr)"/>
  <line x1="525" y1="31" x2="540" y2="31" stroke="#334155" marker-end="url(#arr)"/>
  <line x1="620" y1="50" x2="620" y2="92" stroke="#334155" marker-end="url(#arr)"/>
  <line x1="545" y1="112" x2="535" y2="112" stroke="#334155" marker-end="url(#arr)"/>
  <line x1="370" y1="112" x2="345" y2="112" stroke="#334155" marker-end="url(#arr)"/>
  <line x1="195" y1="112" x2="100" y2="175" stroke="#334155" marker-end="url(#arr)"/>
  <line x1="180" y1="192" x2="200" y2="192" stroke="#334155" marker-end="url(#arr)"/>
  <line x1="340" y1="192" x2="370" y2="192" stroke="#334155" marker-end="url(#arr)"/>
  <line x1="535" y1="192" x2="545" y2="192" stroke="#334155" marker-end="url(#arr)"/>
  <line x1="580" y1="205" x2="180" y2="260" stroke="#334155" marker-end="url(#arr)"/>
  <line x1="190" y1="277" x2="200" y2="277" stroke="#334155" marker-end="url(#arr)"/>
  <line x1="340" y1="277" x2="370" y2="277" stroke="#334155" marker-end="url(#arr)"/>
  <line x1="535" y1="277" x2="560" y2="277" stroke="#334155" marker-end="url(#arr)"/>
  <line x1="380" y1="297" x2="380" y2="345" stroke="#334155" marker-end="url(#arr)"/>
  <line x1="640" y1="294" x2="480" y2="345" stroke="#334155" marker-end="url(#arr)"/>
</svg>
</div>
"""

FISHBONE_1_SVG = """
<div class="diagram-box">
<div class="diagram-title">Fishbone (Ishikawa) Diagram — DEF-01: Non-positive IDs (&lt;= 0) Accepted</div>
<svg viewBox="0 0 720 200" xmlns="http://www.w3.org/2000/svg" style="width:100%;max-width:700px;height:auto;font-family:sans-serif;font-size:11px;">
  <defs><marker id="fa1" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 1 L 10 5 L 0 9 z" fill="#0f172a"/></marker></defs>
  <line x1="40" y1="100" x2="510" y2="100" stroke="#0f172a" stroke-width="2.5" marker-end="url(#fa1)"/>
  <rect x="515" y="75" width="190" height="50" rx="8" fill="#fee2e2" stroke="#dc2626" stroke-width="1.5"/>
  <text x="610" y="96" text-anchor="middle" font-weight="bold" fill="#7f1d1d">DEF-01</text>
  <text x="610" y="113" text-anchor="middle" fill="#7f1d1d">IDs &lt;= 0 return 404/200</text>
  <line x1="140" y1="30" x2="200" y2="100" stroke="#475569" stroke-width="1.5"/>
  <rect x="40" y="12" width="180" height="24" rx="4" fill="#eef2ff" stroke="#4f46e5"/><text x="130" y="28" text-anchor="middle">People: Assumed DB PK check suffices</text>
  <line x1="340" y1="30" x2="400" y2="100" stroke="#475569" stroke-width="1.5"/>
  <rect x="255" y="12" width="205" height="24" rx="4" fill="#eef2ff" stroke="#4f46e5"/><text x="357" y="28" text-anchor="middle">Process: No OpenAPI BVA in CI</text>
  <line x1="140" y1="170" x2="200" y2="100" stroke="#475569" stroke-width="1.5"/>
  <rect x="25" y="162" width="215" height="24" rx="4" fill="#eef2ff" stroke="#4f46e5"/><text x="132" y="178" text-anchor="middle">Code: Missing Field(gt=0) &amp; Path(gt=0)</text>
  <line x1="340" y1="170" x2="400" y2="100" stroke="#475569" stroke-width="1.5"/>
  <rect x="260" y="162" width="215" height="24" rx="4" fill="#eef2ff" stroke="#4f46e5"/><text x="367" y="178" text-anchor="middle">Tests: Upstream skipped &lt;=0 boundaries</text>
</svg>
</div>
"""

FISHBONE_2_SVG = """
<div class="diagram-box">
<div class="diagram-title">Fishbone (Ishikawa) Diagram — DEF-04: WCAG Contrast &amp; Skipped Heading Order</div>
<svg viewBox="0 0 720 200" xmlns="http://www.w3.org/2000/svg" style="width:100%;max-width:700px;height:auto;font-family:sans-serif;font-size:11px;">
  <defs><marker id="fa2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 1 L 10 5 L 0 9 z" fill="#0f172a"/></marker></defs>
  <line x1="40" y1="100" x2="510" y2="100" stroke="#0f172a" stroke-width="2.5" marker-end="url(#fa2)"/>
  <rect x="515" y="75" width="190" height="50" rx="8" fill="#fef3c7" stroke="#d97706" stroke-width="1.5"/>
  <text x="610" y="96" text-anchor="middle" font-weight="bold" fill="#78350f">DEF-04</text>
  <text x="610" y="113" text-anchor="middle" fill="#78350f">2.56:1 Contrast &amp; h1-&gt;h3 Skip</text>
  <line x1="140" y1="30" x2="200" y2="100" stroke="#475569" stroke-width="1.5"/>
  <rect x="35" y="12" width="195" height="24" rx="4" fill="#eef2ff" stroke="#4f46e5"/><text x="132" y="28" text-anchor="middle">People: Styled without WCAG check</text>
  <line x1="340" y1="30" x2="400" y2="100" stroke="#475569" stroke-width="1.5"/>
  <rect x="255" y="12" width="215" height="24" rx="4" fill="#eef2ff" stroke="#4f46e5"/><text x="362" y="28" text-anchor="middle">Components: Hardcoded h3 in BookCard</text>
  <line x1="140" y1="170" x2="200" y2="100" stroke="#475569" stroke-width="1.5"/>
  <rect x="25" y="162" width="215" height="24" rx="4" fill="#eef2ff" stroke="#4f46e5"/><text x="132" y="178" text-anchor="middle">Tooling: No axe/Lighthouse in CI</text>
  <line x1="340" y1="170" x2="400" y2="100" stroke="#475569" stroke-width="1.5"/>
  <rect x="260" y="162" width="215" height="24" rx="4" fill="#eef2ff" stroke="#4f46e5"/><text x="367" y="178" text-anchor="middle">Guidelines: No shared contrast token</text>
</svg>
</div>
"""

CSS = """
@page {
  size: A4;
  margin: 15mm 14mm 16mm 14mm;
  @bottom-right {
    content: "SE3002 SQE Final Project · Page " counter(page) " of " counter(pages);
    font-size: 9px;
    color: #64748b;
  }
}
body {
  font-family: 'Segoe UI', Roboto, Arial, sans-serif;
  color: #1e293b;
  font-size: 10.5pt;
  line-height: 1.48;
  margin: 0;
}
.cover {
  border: 2px solid #4f46e5;
  border-radius: 10px;
  padding: 28px 32px;
  background: linear-gradient(135deg, #eef2ff 0%, #ffffff 65%);
  margin-bottom: 24px;
  page-break-after: always;
}
.cover h1 { font-size: 24pt; color: #1e1b4b; margin: 6px 0 10px 0; border: none; }
.cover .subtitle { font-size: 12pt; color: #4338ca; font-weight: 600; margin-bottom: 18px; }
.meta-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 18px; margin-top: 14px; font-size: 9.8pt; }
.meta-card { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; padding: 10px 12px; }
.meta-card strong { color: #312e81; display: block; margin-bottom: 3px; font-size: 9pt; text-transform: uppercase; }
.section { page-break-before: always; }
.section:first-of-type { page-break-before: auto; }
h1 { font-size: 16pt; color: #1e1b4b; border-bottom: 2px solid #4f46e5; padding-bottom: 4px; margin-top: 18px; }
h2 { font-size: 12.5pt; color: #312e81; margin-top: 16px; margin-bottom: 6px; }
h3 { font-size: 11pt; color: #334155; margin-top: 12px; margin-bottom: 4px; }
table { width: 100%; border-collapse: collapse; margin: 10px 0 14px 0; font-size: 8.8pt; page-break-inside: auto; }
tr { page-break-inside: avoid; }
th, td { border: 1px solid #cbd5e1; padding: 5px 7px; text-align: left; vertical-align: top; }
th { background: #e0e7ff; color: #1e1b4b; font-weight: 600; }
tr:nth-child(even) td { background: #f8fafc; }
code { background: #f1f5f9; padding: 1px 4px; border-radius: 3px; font-family: 'DejaVu Sans Mono', monospace; font-size: 8.6pt; color: #0f172a; }
pre { background: #0f172a; color: #f8fafc; padding: 10px 12px; border-radius: 6px; overflow-x: auto; font-size: 8.3pt; line-height: 1.4; page-break-inside: avoid; }
pre code { background: transparent; color: inherit; padding: 0; }
.diagram-box { border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px; background: #ffffff; margin: 12px 0; text-align: center; page-break-inside: avoid; }
.diagram-title { font-weight: 600; font-size: 9.5pt; color: #312e81; margin-bottom: 6px; }
ul, ol { margin: 5px 0 10px 0; padding-left: 20px; }
li { margin-bottom: 3px; }
"""


def replace_mermaid_blocks(md_text: str, filename: str) -> str:
    counter = {"idx": 0}

    def _sub(match: re.Match[str]) -> str:
        counter["idx"] += 1
        if filename.startswith("03_"):
            return "\n" + CFG_SVG + "\n"
        if filename.startswith("11_") and counter["idx"] == 1:
            return "\n" + FISHBONE_1_SVG + "\n"
        if filename.startswith("11_") and counter["idx"] == 2:
            return "\n" + FISHBONE_2_SVG + "\n"
        return f"\n<pre><code>{html.escape(match.group(1))}</code></pre>\n"

    return re.sub(r"```mermaid\s*\n(.*?)```", _sub, md_text, flags=re.DOTALL)


def main() -> None:
    md = MarkdownIt("commonmark", {"html": True}).enable("table")
    rendered_sections: list[str] = []

    for fname in DOC_FILES:
        raw = (DOCS_DIR / fname).read_text(encoding="utf-8")
        cleaned = replace_mermaid_blocks(raw, fname)
        rendered_sections.append(f'<section class="section">\n{md.render(cleaned)}\n</section>')

    cover_html = """
    <div class="cover">
      <div style="font-size:10pt;font-weight:700;color:#4f46e5;letter-spacing:0.06em;">SE3002 · SOFTWARE QUALITY ENGINEERING · FALL 2026</div>
      <h1>Automated Testing &amp; Quality Assurance of Library Manager MIS</h1>
      <div class="subtitle">Final Project Report — Circulation / Lending Module (Borrow, Return &amp; Renew Workflows)</div>

      <div class="meta-grid">
        <div class="meta-card">
          <strong>Group Members (Section C)</strong>
          Adnan Ali — Roll No: <code>24I-3129</code> (GitHub: <code>Adnan3974</code>)<br/>
          Emaan Hassan — Roll No: <code>24I-3082</code> (GitHub: <code>pixelpisher2024</code>)
        </div>
        <div class="meta-card">
          <strong>Repositories &amp; Baseline</strong>
          Team Repo: <code>https://github.com/Adnan3974/SQE-Project</code><br/>
          Upstream: <code>https://github.com/tmko33/library-manager</code> (MIT, <code>ed5a427</code>)
        </div>
        <div class="meta-card">
          <strong>Key Quantitative Outcomes</strong>
          Circulation Unit Coverage: <strong>100% Stmt &amp; Branch</strong> (215 stmts, 70 branches)<br/>
          Mutation Score: <strong>97.45% mutmut</strong> (229/235) + <strong>100% Custom BR</strong> (6/6)<br/>
          Backend &amp; E2E Suites: <strong>105/105 Backend</strong> + <strong>11/11 Playwright</strong> Pass
        </div>
        <div class="meta-card">
          <strong>Security, A11y &amp; Performance</strong>
          Security: <strong>7/7 RBAC</strong>, 0 Dependency CVEs, ZAP Passive Reviewed<br/>
          A11y Fix (<code>BookCard.tsx</code>): Lighthouse <strong>92 → 100</strong>, axe <strong>2 → 0</strong><br/>
          k6 (1 &amp; 5 VUs, 2×65s): Max p95 = <strong>86.52 ms</strong> (&lt;500ms), <strong>0.00%</strong> Errors
        </div>
      </div>

      <h2 style="margin-top:18px;">Area Ownership &amp; Evidence Index</h2>
      <table>
        <thead><tr><th>Member</th><th>Primary Owned Areas</th><th>Shared Areas</th></tr></thead>
        <tbody>
          <tr><td><strong>Adnan Ali (24I-3129)</strong></td><td>Area 1 (SonarQube static analysis, CFG/V(G), white-box unit + MCC/MC-DC, mutation + custom operators, CI quality gate) &amp; Area 3a (UC-1, UC-2, Usability/Accessibility Lighthouse + axe-core + UI fix)</td><td>Test Plan, Risk Register, DEF-01 RCA, Progress &amp; Completion Report</td></tr>
          <tr><td><strong>Emaan Hassan (24I-3082)</strong></td><td>Area 2 (OpenAPI specs, EP/3-point BVA generator &amp; constraint-diff, API/integration suite) &amp; Area 3b (UC-3, UC-4, Defensive Security RBAC/ZAP/audits, Performance k6 &amp; Recovery)</td><td>PERT Estimation, Traceability Matrix, DEF-04 RCA, Weekly GQM</td></tr>
        </tbody>
      </table>
      <p style="font-size:9.3pt;margin-top:8px;">
        <strong>Evidence Artifacts in Repository:</strong>
        <code>tests/team/</code> (unit, API, recovery, datagen, E2E, k6) ·
        <code>scripts/team/</code> (OpenAPI generator, custom mutator, CI gates, a11y runner) ·
        <code>reports/team/</code> (SonarQube JSONs, <code>mutmut_results*.txt</code>, <code>a11y_before/after</code>, <code>zap_passive_report.html</code>, <code>pip_audit.json</code>, <code>npm_audit.json</code>, <code>k6_*.log</code>) ·
        <strong>Release Recommendation:</strong> <strong>CONDITIONAL RELEASE</strong> (Go for Staging; apply prod CORS &amp; CSP headers prior to public deployment).
      </p>
    </div>
    """

    full_html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>SE3002 SQE Final Project — 24I-3129 &amp; 24I-3082 (Section C)</title>
<style>{CSS}</style>
</head>
<body>
{cover_html}
{"".join(rendered_sections)}
</body>
</html>
"""
    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(full_html, encoding="utf-8")

    with tempfile.NamedTemporaryFile(suffix=".html", delete=False) as tmp:
        tmp_path = Path(tmp.name)
        tmp_path.write_text(full_html, encoding="utf-8")

    try:
        subprocess.run(
            [
                "/usr/bin/google-chrome",
                "--headless",
                "--no-sandbox",
                "--disable-gpu",
                f"--print-to-pdf={OUT_PDF}",
                f"file://{OUT_HTML.resolve()}",
            ],
            check=True,
        )
    finally:
        tmp_path.unlink(missing_ok=True)

    print(f"PDF generated: {OUT_PDF} ({OUT_PDF.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
