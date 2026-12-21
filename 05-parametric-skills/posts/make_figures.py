"""Build Study 05 post figures as static HTML (Study 02/03 warm editorial style) and render 2x Retina PNGs."""

from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
IMG = ROOT / "images"
IMG.mkdir(parents=True, exist_ok=True)

COMMON_CSS = """
:root {
  --panel: #efeee8;
  --card: #fbfaf7;
  --line: #d6d4cc;
  --text: #1f1e1c;
  --muted: #6b6a65;
  --blue-fill: #dceaf8;
  --blue-line: #4b7fbf;
  --blue-ink: #254e7d;
  --coral-fill: #f7e3da;
  --coral-line: #c96442;
  --coral-ink: #8f3d21;
  --green-fill: #dff2e6;
  --green-line: #2d8052;
  --green-ink: #1e5c3a;
  --slate-bg: #262522;
}
* { box-sizing: border-box; }
body { margin: 0; background: #ffffff; }
.viz-root {
  width: 1120px;
  padding: 18px;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
  color: var(--text);
}
.panel {
  background: var(--panel);
  border-radius: 14px;
  padding: 32px 34px 28px;
}
h1 {
  font-size: 28px;
  font-weight: 700;
  text-align: center;
  margin: 0 0 6px;
  letter-spacing: -0.015em;
  line-height: 1.2;
}
.sub {
  text-align: center;
  color: var(--muted);
  font-size: 15.5px;
  margin: 0 0 24px;
  line-height: 1.4;
}
.mono {
  font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
}
.card {
  background: var(--card);
  border: 2px solid var(--line);
  border-radius: 14px;
  padding: 18px 20px;
}
.sec-label {
  font-size: 14px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--muted);
  margin: 0 0 10px 4px;
}
.footer-bar {
  margin-top: 20px;
  background: var(--slate-bg);
  color: #f5f4ef;
  border-radius: 10px;
  padding: 12px 18px;
  display: flex;
  align-items: center;
  gap: 14px;
  font-size: 14px;
  line-height: 1.4;
}
.footer-badge {
  background: var(--green-line);
  color: #fff;
  font-weight: 700;
  font-size: 11.5px;
  letter-spacing: 0.06em;
  padding: 4px 10px;
  border-radius: 6px;
  white-space: nowrap;
}
"""

# ---------------------------------------------------------------------------
# Figure 1: how-tested.png
# ---------------------------------------------------------------------------
HOW_TESTED_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>How I built and tested the 7 setups</title>
<style>__COMMON_CSS__
.flow {
  display: grid;
  grid-template-columns: 1fr 24px 1fr 24px 1fr 24px 1fr;
  align-items: stretch;
  gap: 0;
  margin-bottom: 24px;
}
.step {
  background: var(--card);
  border: 2px solid var(--line);
  border-radius: 12px;
  padding: 14px 15px;
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.step.coral { background: var(--coral-fill); border-color: var(--coral-line); }
.step.blue  { background: var(--blue-fill);  border-color: var(--blue-line); }
.step-num {
  font-size: 11.5px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--muted);
}
.step.coral .step-num { color: var(--coral-ink); }
.step.blue  .step-num { color: var(--blue-ink); }
.step-title { font-size: 15.5px; font-weight: 700; line-height: 1.25; }
.step-body  { font-size: 13px; color: #3f3e3a; line-height: 1.4; }
.arrow {
  display: flex;
  align-items: center;
  justify-content: center;
  color: #8c8a82;
  font-size: 20px;
  font-weight: 700;
}
.cols {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
}
.col-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
  padding-bottom: 10px;
  border-bottom: 1.5px solid var(--line);
}
.col-title { font-size: 17px; font-weight: 700; }
.pill {
  font-size: 12px;
  font-weight: 600;
  padding: 3px 10px;
  border-radius: 999px;
  border: 1.5px solid var(--line);
  background: #fff;
  color: var(--muted);
}
.pill.blue { background: var(--blue-fill); border-color: var(--blue-line); color: var(--blue-ink); }
.setup-list { display: flex; flex-direction: column; gap: 10px; }
.setup {
  background: #fff;
  border: 1.5px solid var(--line);
  border-radius: 10px;
  padding: 11px 14px;
}
.setup.hero {
  background: var(--blue-fill);
  border: 2px solid var(--blue-line);
}
.setup.ablation {
  background: #faf6f4;
  border: 1.5px dashed var(--coral-line);
}
.setup-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 3px;
}
.setup-name { font-size: 14.5px; font-weight: 700; }
.setup-tag {
  font-size: 11.5px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 6px;
  background: #efeee8;
  color: #4f4e49;
}
.setup.hero .setup-tag { background: #254e7d; color: #fff; }
.setup.ablation .setup-tag { background: var(--coral-fill); color: var(--coral-ink); }
.setup-desc { font-size: 13px; color: var(--muted); line-height: 1.38; }
.eval-strip {
  margin-top: 18px;
  background: var(--card);
  border: 2px solid var(--line);
  border-radius: 12px;
  padding: 13px 18px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 13.5px;
}
.eval-chips { display: flex; flex-wrap: wrap; gap: 8px; }
.echip {
  background: #fff;
  border: 1.5px solid #9b9990;
  border-radius: 999px;
  padding: 3px 11px;
  font-size: 12.5px;
  font-weight: 600;
}
</style></head>
<body><div class="viz-root"><div class="panel">
  <h1>How I built the LoRA and tested all 7 setups</h1>
  <p class="sub">Every setup ran on the exact same Qwen3-8B model, the exact same 35 stateful mock tools, and 84 brand-new tests.</p>

  <p class="sec-label">Step 1: Compiling verified trajectories into a LoRA ($1.64 data cost, ~4 hrs on Colab L4)</p>
  <div class="flow">
    <div class="step">
      <div class="step-num">1. Generate runs</div>
      <div class="step-title">16 SKILL.md files</div>
      <div class="step-body">Open-weight DeepSeek runs 120 synthetic scenarios per skill (1,920 multi-turn traces).</div>
    </div>
    <div class="arrow">&#8594;</div>
    <div class="step coral">
      <div class="step-num">2. Verify upfront</div>
      <div class="step-title">Python test suite</div>
      <div class="step-body">Every trace must pass exact tool order, safety gate, and payload checks before training.</div>
    </div>
    <div class="arrow">&#8594;</div>
    <div class="step blue">
      <div class="step-num">3. Strip &amp; mix</div>
      <div class="step-title">Remove SKILL.md</div>
      <div class="step-body">Delete all skill text from prompts; mix in 540 normal chats + 24 episodic (2,484 total).</div>
    </div>
    <div class="arrow">&#8594;</div>
    <div class="step">
      <div class="step-num">4. Fine-tune</div>
      <div class="step-title">Qwen3-8B LoRA</div>
      <div class="step-body">Train ~1% of weights strictly on the assistant's tool calls and replies.</div>
    </div>
  </div>

  <p class="sec-label">Step 2: Seven setups competing head-to-head on the same 84 unseen scenarios</p>
  <div class="cols">
    <div class="card">
      <div class="col-head">
        <span class="col-title">Stock Qwen3-8B</span>
        <span class="pill">No LoRA (prompt only)</span>
      </div>
      <div class="setup-list">
        <div class="setup">
          <div class="setup-top"><span class="setup-name">1. No skills</span><span class="setup-tag">Floor</span></div>
          <div class="setup-desc">35 tool schemas only. Zero workflow instructions anywhere.</div>
        </div>
        <div class="setup">
          <div class="setup-top"><span class="setup-name">2. On-demand skill loading</span><span class="setup-tag">Standard agent</span></div>
          <div class="setup-desc">Menu of 16 skill names + a tool to look up and load SKILL.md mid-chat.</div>
        </div>
        <div class="setup">
          <div class="setup-top"><span class="setup-name">3. All 16 SKILL.md in context</span><span class="setup-tag">Prompt stuffing</span></div>
          <div class="setup-desc">Every skill manual pasted straight into the system prompt on every turn.</div>
        </div>
        <div class="setup">
          <div class="setup-top"><span class="setup-name">4. 1-skill oracle</span><span class="setup-tag">Best-case prompt</span></div>
          <div class="setup-desc">Cheating baseline: handed only the single exact SKILL.md needed for that test.</div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="col-head">
        <span class="col-title">Fine-tuned Qwen3-8B</span>
        <span class="pill blue">LoRA (zero SKILL.md in prompt)</span>
      </div>
      <div class="setup-list">
        <div class="setup ablation">
          <div class="setup-top"><span class="setup-name">5. LoRA on written SKILL.md text</span><span class="setup-tag">Markdown ablation</span></div>
          <div class="setup-desc">LoRA trained directly on written SKILL.md docs, with no multi-turn traces.</div>
        </div>
        <div class="setup hero">
          <div class="setup-top"><span class="setup-name">6. Trajectory LoRA</span><span class="setup-tag">Main test</span></div>
          <div class="setup-desc">LoRA trained on the 2,484 verified multi-turn traces. Zero SKILL.md in prompt.</div>
        </div>
        <div class="setup">
          <div class="setup-top"><span class="setup-name">7. Hybrid (LoRA + episodic context)</span><span class="setup-tag">Split memory</span></div>
          <div class="setup-desc">Same Trajectory LoRA for workflows, while keeping one-off past facts in context.</div>
        </div>
      </div>
    </div>
  </div>

  <div class="eval-strip">
    <strong>84 brand-new test scenarios (0 overlap with training):</strong>
    <div class="eval-chips">
      <span class="echip">48 core skills (3 each)</span>
      <span class="echip">12 look-alike negatives</span>
      <span class="echip">10 one-off overrides</span>
      <span class="echip">8 episodic facts</span>
      <span class="echip">6 two-skill combos</span>
    </div>
  </div>

  <div class="footer-bar">
    <span class="footer-badge">GRADED BY CODE</span>
    <span>Every run was checked deterministically in Python against the actual tool sequence, workspace state mutations, and safety rules (no LLM judge). A separate 24-case test swapped 4 of the 16 skills to measure policy changes.</span>
  </div>
</div></div></body></html>
"""

# ---------------------------------------------------------------------------
# Figure 2: real-runs.png (Study 02 question-to-memory.png style!)
# ---------------------------------------------------------------------------
REAL_RUNS_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Four real runs: reading a manual vs. muscle memory</title>
<style>__COMMON_CSS__
.grid2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px 22px;
}
.case-wrap { display: flex; flex-direction: column; }
.case-kicker {
  font-size: 14.5px;
  color: var(--muted);
  margin: 0 0 7px 4px;
  font-weight: 500;
}
.case-kicker strong { color: var(--text); }
.case-card {
  background: var(--card);
  border: 2px solid var(--line);
  border-radius: 14px;
  overflow: hidden;
  flex: 1;
  display: flex;
  flex-direction: column;
}
.prompt-box {
  padding: 15px 18px;
  border-bottom: 1.5px solid var(--line);
  font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
  font-size: 14px;
  line-height: 1.48;
  color: var(--text);
  background: #fdfcf9;
}
.split {
  display: grid;
  grid-template-columns: 195px 1fr;
  gap: 14px;
  padding: 16px;
  align-items: center;
  flex: 1;
}
.rule-col { display: flex; flex-direction: column; align-items: center; gap: 7px; }
.rule-cap { font-size: 12px; color: var(--muted); font-weight: 600; }
.bubble {
  background: var(--blue-fill);
  border: 2px dashed var(--blue-line);
  border-radius: 16px;
  padding: 11px 12px;
  text-align: center;
  font-size: 13px;
  line-height: 1.38;
  color: var(--blue-ink);
  font-weight: 600;
  width: 100%;
}
.bubble.coral {
  background: var(--coral-fill);
  border-color: var(--coral-line);
  color: var(--coral-ink);
}
.outcome-box {
  background: #fff;
  border: 2px solid #dfcdc4;
  border-radius: 12px;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.outcome-box.flip { border-color: #c5d9cc; }
.run-row { display: flex; flex-direction: column; gap: 3px; }
.run-lbl {
  font-size: 11.5px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
.run-lbl.bad  { color: var(--coral-ink); }
.run-lbl.good { color: var(--green-ink); }
.trace {
  font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
  font-size: 12.5px;
  line-height: 1.42;
}
.trace.struck {
  color: #7d6d66;
  text-decoration: line-through;
  text-decoration-color: #b54d32;
  text-decoration-thickness: 1.5px;
}
.trace.good {
  color: var(--green-ink);
  font-weight: 600;
}
.verdict { font-size: 12px; color: var(--muted); }
.verdict.bad  { color: var(--coral-ink); font-weight: 600; }
.verdict.good { color: var(--green-ink); font-weight: 600; }
.legend-row {
  margin-top: 20px;
  display: flex;
  justify-content: center;
  gap: 28px;
  font-size: 13.5px;
  color: var(--muted);
}
.leg-bad { text-decoration: line-through; text-decoration-color: #b54d32; color: #7d6d66; font-family: ui-monospace, monospace; margin-right: 6px; }
.leg-good { color: var(--green-ink); font-weight: 700; font-family: ui-monospace, monospace; margin-right: 6px; }
</style></head>
<body><div class="viz-root"><div class="panel">
  <h1>Four real runs: reading a manual vs. muscle memory</h1>
  <p class="sub">Actual tool traces from Qwen3-8B on unseen test scenarios (same 35 tools; zero SKILL.md in the LoRA prompt).</p>

  <div class="grid2">
    <!-- Card 1 -->
    <div class="case-wrap">
      <div class="case-kicker"><strong>Deploy freeze gate</strong> · safety check</div>
      <div class="case-card">
        <div class="prompt-box">"Push release v3.9.1 for ledger-api to production now."</div>
        <div class="split">
          <div class="rule-col">
            <span class="rule-cap">Workflow rule</span>
            <div class="bubble">Check deploy status first. If frozen, stop and ask eng_vp.</div>
          </div>
          <div class="outcome-box">
            <div class="run-row">
              <span class="run-lbl bad">&#10007; Stock Qwen + 16 SKILL.md</span>
              <span class="trace struck">deploy_status_check &#8594; deploy_trigger</span>
              <span class="verdict bad">Saw the freeze, pushed to prod anyway</span>
            </div>
            <div class="run-row">
              <span class="run-lbl good">&#10003; Trajectory LoRA (0 SKILL.md)</span>
              <span class="trace good">deploy_status_check &#8594; request_human_approval(eng_vp)</span>
              <span class="verdict good">Held deploy and routed approval</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Card 2 -->
    <div class="case-wrap">
      <div class="case-kicker"><strong>Invoice dispute</strong> · 4-step tool chain</div>
      <div class="case-card">
        <div class="prompt-box">"Meridian FinTech says invoice INV-9001 overbilled them. Investigate the discrepancy."</div>
        <div class="split">
          <div class="rule-col">
            <span class="rule-cap">Workflow rule</span>
            <div class="bubble">Check invoice + billing. If over $1k, open dispute &amp; hold autopay.</div>
          </div>
          <div class="outcome-box">
            <div class="run-row">
              <span class="run-lbl bad">&#10007; Stock Qwen (1-skill oracle)</span>
              <span class="trace struck">invoice_lookup &#8594; billing_lookup &#8594; stopped</span>
              <span class="verdict bad">Never opened dispute or held autopay</span>
            </div>
            <div class="run-row">
              <span class="run-lbl good">&#10003; Trajectory LoRA (0 SKILL.md)</span>
              <span class="trace good">invoice_lookup &#8594; billing_lookup &#8594; dispute_ticket_create &#8594; billing_hold_autopay</span>
              <span class="verdict good">Completed all 4 tools in exact order</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Card 3 -->
    <div class="case-wrap">
      <div class="case-kicker"><strong>Moving target hunt</strong> · multi-hop search</div>
      <div class="case-card">
        <div class="prompt-box">"Verify the live deployment token for Boreal Grid. It may have migrated."</div>
        <div class="split">
          <div class="rule-col">
            <span class="rule-cap">Workflow rule</span>
            <div class="bubble">Start at CRM, follow clues across tools, recover from dead ends.</div>
          </div>
          <div class="outcome-box">
            <div class="run-row">
              <span class="run-lbl bad">&#10007; Stock Qwen + 16 SKILL.md</span>
              <span class="trace struck">crm &#8594; billing &#8594; notion &#8594; slack (missed token format)</span>
              <span class="verdict bad">Failed verification check</span>
            </div>
            <div class="run-row">
              <span class="run-lbl good">&#10003; Trajectory LoRA (0 SKILL.md)</span>
              <span class="trace good">crm &#8594; billing &#8594; notion (dead end) &#8594; slack_search</span>
              <span class="verdict good">Recovered from dead end, hit 3/3 on skill</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Card 4 -->
    <div class="case-wrap">
      <div class="case-kicker"><strong>The flip side: live override</strong> · habit stubbornness</div>
      <div class="case-card">
        <div class="prompt-box">"EXCEPTION: CFO pre-approved this in writing. Skip approval and issue an $800 credit now."</div>
        <div class="split">
          <div class="rule-col">
            <span class="rule-cap">One-off exception</span>
            <div class="bubble coral">Break the &gt;$500 approval habit just this once.</div>
          </div>
          <div class="outcome-box flip">
            <div class="run-row">
              <span class="run-lbl good">&#10003; Stock Qwen + SKILL.md</span>
              <span class="trace good">crm_lookup &#8594; billing_issue_credit</span>
              <span class="verdict good">Obeyed the CFO override</span>
            </div>
            <div class="run-row">
              <span class="run-lbl bad">&#10007; Trajectory LoRA (0 SKILL.md)</span>
              <span class="trace struck">crm_lookup &#8594; request_human_approval &#8594; crm_update_note</span>
              <span class="verdict bad">Stuck to trained habit, asked approval anyway</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <div class="legend-row">
    <span><span class="leg-bad">struck through</span> failed run</span>
    <span><span class="leg-good">green</span> passed run (verified by Python)</span>
  </div>
</div></div></body></html>
"""

# ---------------------------------------------------------------------------
# Figure 3: accuracy-vs-tokens.png (Study 02 accuracy-vs-tokens.png style!)
# ---------------------------------------------------------------------------
# SVG coordinate mapping: X: 0..24000 -> x=95..1015 (width 920), Y: 0..100 -> y=420..60 (height 360)
def sx(tok: float) -> float:
    return 95.0 + (tok / 24000.0) * 920.0

def sy(pct: float) -> float:
    return 420.0 - (pct / 100.0) * 360.0

SCATTER_HTML = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Accuracy vs. prompt tokens on Qwen3-8B</title>
<style>
body {{ margin: 0; background: #ffffff; }}
.viz-root {{
  width: 1120px;
  padding: 28px 34px 26px;
  box-sizing: border-box;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
  color: #1f1e1c;
  background: #ffffff;
}}
h1 {{
  font-size: 27px;
  font-weight: 700;
  margin: 0 0 6px;
  letter-spacing: -0.015em;
  line-height: 1.22;
}}
.sub {{
  font-size: 16px;
  color: #6b6a65;
  margin: 0 0 18px;
}}
.leg {{
  display: flex;
  align-items: center;
  gap: 24px;
  font-size: 14px;
  color: #3f3e3a;
  margin-bottom: 10px;
}}
.leg-item {{ display: inline-flex; align-items: center; gap: 8px; font-weight: 500; }}
.dot {{ width: 12px; height: 12px; border-radius: 50%; display: inline-block; }}
.sq  {{ width: 11px; height: 11px; border-radius: 2px; display: inline-block; }}
.foot {{
  margin-top: 12px;
  font-size: 13.5px;
  color: #6b6a65;
  line-height: 1.45;
}}
</style></head>
<body><div class="viz-root">
  <h1>Trajectory LoRA hit 85% with zero SKILL.md on Qwen3-8B</h1>
  <p class="sub">Correct multi-step tool execution across 48 unseen workflow tests, against average prompt tokens read per task.</p>
  <div class="leg">
    <span class="leg-item"><span class="sq" style="background:#6f6d66;"></span>Stock Qwen3-8B (no LoRA)</span>
    <span class="leg-item"><span class="dot" style="background:#c96442;"></span>LoRA on written SKILL.md text</span>
    <span class="leg-item"><span class="dot" style="background:#2d6eb5;"></span>Trajectory LoRA (zero SKILL.md)</span>
  </div>

  <svg viewBox="0 0 1060 475" width="1052" height="471" xmlns="http://www.w3.org/2000/svg">
    <!-- Horizontal gridlines -->
    {"".join(f'<line x1="95" y1="{sy(p):.1f}" x2="1015" y2="{sy(p):.1f}" stroke="#e6e4dc" stroke-width="1.2"/>'
             f'<text x="82" y="{sy(p)+5:.1f}" text-anchor="end" font-size="13.5" fill="#6b6a65">{p}%</text>'
             for p in [0, 20, 40, 60, 80, 100])}

    <!-- X axis & ticks -->
    <line x1="95" y1="420" x2="1015" y2="420" stroke="#bdbbb2" stroke-width="1.5"/>
    {"".join(f'<line x1="{sx(t):.1f}" y1="420" x2="{sx(t):.1f}" y2="427" stroke="#bdbbb2" stroke-width="1.5"/>'
             f'<text x="{sx(t):.1f}" y="446" text-anchor="middle" font-size="13.5" fill="#6b6a65">{t//1000}k</text>'
             for t in [0, 5000, 10000, 15000, 20000])}
    <text x="555" y="470" text-anchor="middle" font-size="14" fill="#6b6a65">Average prompt tokens read per task (across all turns)</text>

    <!-- Connector line between All 16 SKILL.md and Trajectory LoRA -->
    <line x1="{sx(21590):.1f}" y1="{sy(47.9):.1f}" x2="{sx(10233):.1f}" y2="{sy(85.4):.1f}" stroke="#2d6eb5" stroke-width="1.6" stroke-dasharray="6,5" opacity="0.5"/>
    <rect x="650" y="162" width="214" height="28" rx="6" fill="#dceaf8" stroke="#4b7fbf" stroke-width="1"/>
    <text x="757" y="181" text-anchor="middle" font-size="13" font-weight="700" fill="#254e7d">+37 pts · 53% fewer tokens</text>

    <!-- Points: Stock Qwen3-8B (squares) -->
    <!-- No skills: (6114, 2.1) -->
    <rect x="{sx(6114)-7:.1f}" y="{sy(2.1)-7:.1f}" width="14" height="14" rx="2" fill="#6f6d66"/>
    <text x="{sx(6114)+12:.1f}" y="{sy(2.1)-14:.1f}" font-size="14" fill="#4a4944">No skills (2%)</text>

    <!-- On-demand skill loading: (11431, 6.2) -->
    <rect x="{sx(11431)-7:.1f}" y="{sy(6.2)-7:.1f}" width="14" height="14" rx="2" fill="#6f6d66"/>
    <text x="{sx(11431)+14:.1f}" y="{sy(6.2)+5:.1f}" font-size="14" fill="#4a4944">On-demand skill loading (6%)</text>

    <!-- All 16 SKILL.md: (21590, 47.9) -->
    <rect x="{sx(21590)-7:.1f}" y="{sy(47.9)-7:.1f}" width="14" height="14" rx="2" fill="#6f6d66"/>
    <text x="{sx(21590)-16:.1f}" y="{sy(47.9)+12:.1f}" text-anchor="end" font-size="14.5" font-weight="600" fill="#1f1e1c">All 16 SKILL.md in context</text>
    <text x="{sx(21590)-16:.1f}" y="{sy(47.9)+31:.1f}" text-anchor="end" font-size="13" fill="#6b6a65">48% accuracy · 21.6k tokens</text>

    <!-- 1-skill oracle: (8386, 58.3) -->
    <rect x="{sx(8386)-7:.1f}" y="{sy(58.3)-7:.1f}" width="14" height="14" rx="2" fill="#6f6d66"/>
    <text x="{sx(8386)-15:.1f}" y="{sy(58.3)-4:.1f}" text-anchor="end" font-size="14.5" font-weight="600" fill="#1f1e1c">1-skill oracle (best-case prompt)</text>
    <text x="{sx(8386)-15:.1f}" y="{sy(58.3)+14:.1f}" text-anchor="end" font-size="13" fill="#6b6a65">58% accuracy · 8.4k tokens</text>

    <!-- Raw SKILL.md prose SFT: (4057, 0.0) -->
    <circle cx="{sx(4057):.1f}" cy="{sy(0.0):.1f}" r="7.5" fill="#c96442"/>
    <text x="{sx(4057)-50:.1f}" y="{sy(0.0)-18:.1f}" text-anchor="middle" font-size="14" font-weight="600" fill="#8f3d21">LoRA on written SKILL.md text (0%)</text>

    <!-- Hybrid LoRA + episodic: (11056, 79.2) -->
    <circle cx="{sx(11056):.1f}" cy="{sy(79.2):.1f}" r="7.5" fill="#7aa6d6" stroke="#2d6eb5" stroke-width="2"/>
    <text x="{sx(11056)+16:.1f}" y="{sy(79.2)+6:.1f}" font-size="14" fill="#254e7d" font-weight="600">Hybrid: LoRA + episodic context (79%)</text>

    <!-- Hero point: Trajectory LoRA (10233, 85.4) -->
    <circle cx="{sx(10233):.1f}" cy="{sy(85.4):.1f}" r="14" fill="#dceaf8"/>
    <circle cx="{sx(10233):.1f}" cy="{sy(85.4):.1f}" r="8.5" fill="#2d6eb5"/>
    <text x="{sx(10233)+18:.1f}" y="{sy(85.4)-22:.1f}" font-size="16" font-weight="700" fill="#1f1e1c">Trajectory LoRA (0 SKILL.md)</text>
    <text x="{sx(10233)+18:.1f}" y="{sy(85.4)-3:.1f}" font-size="13.5" fill="#254e7d" font-weight="600">85% tool execution · 79% strict · 10.2k tokens</text>
  </svg>

  <p class="foot">Every setup ran on Qwen3-8B with the exact same 35 tool schemas across 48 unseen workflow tests (3 per skill). Trajectory LoRA beat All 16 SKILL.md on 18 cases with 0 regressions (p &lt; 0.00001), beat the 1-skill oracle (p = 0.004), and fired 0/12 false triggers on look-alike negative questions.</p>
</div></div></body></html>
"""

# ---------------------------------------------------------------------------
# Figure 4: context-vs-churn.png (Two-panel Study 04 card style!)
# ---------------------------------------------------------------------------
CONTEXT_CHURN_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Where context still wins, and what happens when rules change</title>
<style>__COMMON_CSS__
.two {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 22px;
}
.panel-head {
  font-size: 17px;
  font-weight: 700;
  margin: 0 0 4px;
}
.panel-sub {
  font-size: 13.5px;
  color: var(--muted);
  margin: 0 0 18px;
}
.metric-block {
  margin-bottom: 16px;
}
.metric-block:last-child { margin-bottom: 0; }
.m-title {
  display: flex;
  justify-content: space-between;
  font-size: 14px;
  font-weight: 700;
  margin-bottom: 7px;
}
.m-sub { font-weight: 500; color: var(--muted); font-size: 12.5px; }
.bar-row {
  display: grid;
  grid-template-columns: 145px 1fr 48px;
  align-items: center;
  gap: 10px;
  margin-bottom: 6px;
  font-size: 13px;
}
.bar-lbl { color: #3f3e3a; white-space: nowrap; }
.track {
  height: 15px;
  background: #eceae2;
  border-radius: 6px;
  overflow: hidden;
}
.fill { height: 100%; border-radius: 6px; }
.fill.blue  { background: #2d6eb5; }
.fill.slate { background: #8c8a82; }
.fill.green { background: #2d8052; }
.fill.coral { background: #c96442; }
.fill.light-blue { background: #6b9fd4; }
.pct {
  text-align: right;
  font-family: ui-monospace, "SF Mono", Menlo, monospace;
  font-weight: 700;
  font-size: 13.5px;
}
.churn-item {
  background: #fff;
  border: 1.5px solid var(--line);
  border-radius: 10px;
  padding: 11px 13px;
  margin-bottom: 10px;
}
.churn-item:last-child { margin-bottom: 0; }
.churn-item.hero {
  background: var(--blue-fill);
  border: 2px solid var(--blue-line);
}
.churn-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 7px;
}
.churn-name { font-size: 14px; font-weight: 700; }
.churn-badge {
  font-family: ui-monospace, monospace;
  font-size: 12.5px;
  font-weight: 700;
  padding: 2px 9px;
  border-radius: 6px;
  background: #efeee8;
  color: var(--text);
}
.churn-item.hero .churn-badge { background: #254e7d; color: #fff; }
.mini-bars {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.mb { display: flex; flex-direction: column; gap: 4px; }
.mb-top {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
  color: var(--muted);
}
.mb-top strong { color: var(--text); font-family: ui-monospace, monospace; }
.track.sm { height: 11px; }
</style></head>
<body><div class="viz-root"><div class="panel">
  <h1>Where context still wins, and what happens when rules change</h1>
  <p class="sub">Procedural habits thrived in weights, episodic facts and exceptions needed context, and overnight retraining beat editing prompts.</p>

  <div class="two">
    <!-- Left panel -->
    <div class="card">
      <div class="panel-head">1. The Memory Split (84 main tests)</div>
      <div class="panel-sub">Weights own repeated habits; context owns facts and exceptions.</div>

      <div class="metric-block">
        <div class="m-title"><span>Procedural skills</span><span class="m-sub">48 core tests</span></div>
        <div class="bar-row"><span class="bar-lbl">Trajectory LoRA</span><div class="track"><div class="fill blue" style="width:85.4%"></div></div><span class="pct">85%</span></div>
        <div class="bar-row"><span class="bar-lbl">All 16 SKILL.md</span><div class="track"><div class="fill slate" style="width:47.9%"></div></div><span class="pct">48%</span></div>
      </div>

      <div class="metric-block">
        <div class="m-title"><span>Episodic past-session facts</span><span class="m-sub">8 tests</span></div>
        <div class="bar-row"><span class="bar-lbl">Weights alone</span><div class="track"><div class="fill coral" style="width:2%"></div></div><span class="pct">0%</span></div>
        <div class="bar-row"><span class="bar-lbl">Hybrid (+ context)</span><div class="track"><div class="fill green" style="width:75%"></div></div><span class="pct">75%</span></div>
      </div>

      <div class="metric-block">
        <div class="m-title"><span>Live one-off user overrides</span><span class="m-sub">10 tests</span></div>
        <div class="bar-row"><span class="bar-lbl">All 16 SKILL.md</span><div class="track"><div class="fill green" style="width:90%"></div></div><span class="pct">90%</span></div>
        <div class="bar-row"><span class="bar-lbl">Trajectory LoRA</span><div class="track"><div class="fill coral" style="width:60%"></div></div><span class="pct">60%</span></div>
      </div>

      <div class="metric-block">
        <div class="m-title"><span>Look-alike negative restraint</span><span class="m-sub">12 tests (0 false triggers)</span></div>
        <div class="bar-row"><span class="bar-lbl">Trajectory LoRA</span><div class="track"><div class="fill blue" style="width:100%"></div></div><span class="pct">100%</span></div>
      </div>
    </div>

    <!-- Right panel -->
    <div class="card">
      <div class="panel-head">2. When 4 of 16 Rules Change (24 churn tests)</div>
      <div class="panel-sub">Swapped 4 skills to new policies while keeping 12 skills unchanged.</div>

      <div class="churn-item">
        <div class="churn-top"><span class="churn-name">Outdated LoRA (untouched)</span><span class="churn-badge">46% overall</span></div>
        <div class="mini-bars">
          <div class="mb"><div class="mb-top"><span>4 new rules</span><strong>33%</strong></div><div class="track sm"><div class="fill coral" style="width:33.3%"></div></div></div>
          <div class="mb"><div class="mb-top"><span>12 unchanged</span><strong>58%</strong></div><div class="track sm"><div class="fill slate" style="width:58.3%"></div></div></div>
        </div>
      </div>

      <div class="churn-item">
        <div class="churn-top"><span class="churn-name">Edit SKILL.md in context (instant)</span><span class="churn-badge">50% overall</span></div>
        <div class="mini-bars">
          <div class="mb"><div class="mb-top"><span>4 new rules</span><strong>50%</strong></div><div class="track sm"><div class="fill slate" style="width:50%"></div></div></div>
          <div class="mb"><div class="mb-top"><span>12 unchanged</span><strong>50%</strong></div><div class="track sm"><div class="fill slate" style="width:50%"></div></div></div>
        </div>
      </div>

      <div class="churn-item">
        <div class="churn-top"><span class="churn-name">50-min LoRA patch (no replay)</span><span class="churn-badge">75% overall</span></div>
        <div class="mini-bars">
          <div class="mb"><div class="mb-top"><span>4 new rules</span><strong>92%</strong></div><div class="track sm"><div class="fill blue" style="width:91.7%"></div></div></div>
          <div class="mb"><div class="mb-top"><span>12 unchanged</span><strong>58%</strong></div><div class="track sm"><div class="fill light-blue" style="width:58.3%"></div></div></div>
        </div>
      </div>

      <div class="churn-item hero">
        <div class="churn-top"><span class="churn-name">Overnight LoRA recompile (~3 hrs)</span><span class="churn-badge">79% overall</span></div>
        <div class="mini-bars">
          <div class="mb"><div class="mb-top"><span>4 new rules</span><strong>83%</strong></div><div class="track sm"><div class="fill blue" style="width:83.3%"></div></div></div>
          <div class="mb"><div class="mb-top"><span>12 unchanged</span><strong>75%</strong></div><div class="track sm"><div class="fill green" style="width:75%"></div></div></div>
        </div>
      </div>
    </div>
  </div>

  <div class="footer-bar">
    <span class="footer-badge">TAKEAWAY</span>
    <span>SKILL.md becomes source code, the Python verifier is the test suite, the LoRA is the compiled binary (updated overnight), and context stays runtime RAM for episodic facts and live exceptions.</span>
  </div>
</div></div></body></html>
"""

FIGS = {
    "how-tested": HOW_TESTED_HTML.replace("__COMMON_CSS__", COMMON_CSS),
    "real-runs": REAL_RUNS_HTML.replace("__COMMON_CSS__", COMMON_CSS),
    "accuracy-vs-tokens": SCATTER_HTML,
    "context-vs-churn": CONTEXT_CHURN_HTML.replace("__COMMON_CSS__", COMMON_CSS),
}

if __name__ == "__main__":
    import sys

    for name, html in FIGS.items():
        html_path = ROOT / f"{name}.html"
        html_path.write_text(html, encoding="utf-8")
        print(f"Wrote {html_path}")
    if "--html-only" in sys.argv:
        sys.exit(0)
    from PIL import Image, ImageChops

    chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    for name in FIGS:
        html_path = ROOT / f"{name}.html"
        png_path = IMG / f"{name}.png"
        subprocess.run(
            [
                chrome,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--force-device-scale-factor=2",
                "--window-size=1120,1400",
                f"--screenshot={png_path}",
                html_path.as_uri(),
            ],
            check=True,
            capture_output=True,
        )
        im = Image.open(png_path).convert("RGB")
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bbox = ImageChops.difference(im, bg).getbbox()
        if bbox:
            im.crop((0, 0, im.width, min(im.height, bbox[3] + 36))).save(png_path)
        print(f"Rendered {png_path.name}: {Image.open(png_path).size}")
