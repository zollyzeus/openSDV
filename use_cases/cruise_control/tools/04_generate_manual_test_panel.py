#!/usr/bin/env python3
"""
04_generate_manual_test_panel.py — Step 4 of VF pipeline.

Reads:
  02_requirements/ic_vf_requirements_extended.csv
  02_requirements/vf_test_plan.csv

Writes:
  02_requirements/vf_manual_test_panel.html

Human-readable QA checklist for manual sign-off against ic_panel.py before
automated tests are locked. Tester opens the file in a browser and works through
each VF card, checking steps against the live IC vECU display.
"""
import csv, os, html, collections

CRUISE_DIR  = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REQ_CSV     = os.path.join(CRUISE_DIR, "02_requirements", "ic_vf_requirements_extended.csv")
PLAN_CSV    = os.path.join(CRUISE_DIR, "02_requirements", "vf_test_plan.csv")
OUT_HTML    = os.path.join(CRUISE_DIR, "02_requirements", "vf_manual_test_panel.html")

CATEGORY_NAMES = {
    "PWR": "PWR — Powertrain",
    "SAF": "SAF — Safety",
    "BDY": "BDY — Body",
    "ADS": "ADS — ADAS",
    "NAV": "NAV — Navigation",
    "SYS": "SYS — System",
    "PFM": "PFM — Performance",
    "EV":  "EV — Electric Vehicle",
    "SEC": "SEC — Security",
    "V2X": "V2X — Vehicle-to-Everything",
    "AUT": "AUT — AUTOSAR",
}


def load_csv(path):
    with open(path) as f:
        lines = [l for l in f if not l.startswith("#")]
    return list(csv.DictReader(lines))


def fsm_steps(state_machine: str) -> list:
    """Convert 'A->B:event|B->C:event2' to human-readable test steps."""
    if not state_machine or state_machine.strip() in ("ACTIVE", ""):
        return []
    steps = []
    for t in state_machine.split("|"):
        if "->" in t:
            arrow, _, event = t.partition(":")
            src, _, dst = arrow.partition("->")
            event_human = event.replace("_", " ").replace("valid input", "valid signal present")
            steps.append(f"Trigger <strong>{event_human}</strong>: state {src.strip()} → {dst.strip()}")
    return steps


def vf_card(vf, tcs):
    vid   = html.escape(vf["VF_ID"])
    name  = html.escape(vf["Short_Name"])
    asil  = html.escape(vf["ASIL"])
    desc  = html.escape(vf["Description"])
    sig   = html.escape(vf.get("Nominal_Input_Signal", ""))
    val   = html.escape(vf.get("Nominal_Input_Value", ""))
    ac    = html.escape(vf.get("Acceptance_Criteria", ""))
    sm    = vf.get("State_Machine", "")
    swc   = html.escape(vf.get("SWC", ""))

    asil_cls = {"B": "asil-b", "A": "asil-a"}.get(asil, "asil-qm")
    badge_cls = {"B": "badge-b", "A": "badge-a"}.get(asil, "badge-qm")

    lines = [
        f'<div class="vf-card {asil_cls}" id="{vid}">',
        f'  <div class="vf-header">{vid} &mdash; {name} '
        f'<span class="badge {badge_cls}">ASIL-{asil}</span> '
        f'<span class="swc-tag">{swc}</span></div>',
        f'  <div class="desc">{desc}</div>',
    ]

    step_n = 1
    # Nominal input step
    if sig and val:
        lines.append(f'  <div class="step"><input type="checkbox" data-vf="{vid}" data-step="{step_n}"> '
                     f'{step_n}. Set <strong>{sig}</strong> = <strong>{val}</strong> '
                     f'via ic_panel.py slider or CAN inject</div>')
        step_n += 1

    # Acceptance criteria step
    if ac:
        lines.append(f'  <div class="step"><input type="checkbox" data-vf="{vid}" data-step="{step_n}"> '
                     f'{step_n}. Verify: {ac.replace("_", " ")}</div>')
        step_n += 1

    # State machine transition steps
    for fsm_step in fsm_steps(sm):
        lines.append(f'  <div class="step"><input type="checkbox" data-vf="{vid}" data-step="{step_n}"> '
                     f'{step_n}. {fsm_step}</div>')
        step_n += 1

    # Test plan TC steps (up to 4)
    for tc in tcs[:4]:
        tc_name  = html.escape(tc["TC_Name"].replace("_", " "))
        criteria = html.escape(tc.get("Pass_Criteria", ""))
        lines.append(f'  <div class="step"><input type="checkbox" data-vf="{vid}" data-step="{step_n}"> '
                     f'{step_n}. <em>TC {html.escape(tc["TC_ID"])}</em>: {tc_name} '
                     f'&mdash; <span class="criteria">{criteria}</span></div>')
        step_n += 1

    lines += [
        f'  <div class="signoff">',
        f'    Tester: <input type="text" class="inline-input" placeholder="name"> &nbsp;',
        f'    Date: <input type="text" class="inline-input" placeholder="YYYY-MM-DD"> &nbsp;',
        f'    Result: <label><input type="radio" name="r_{vid}" value="pass"> PASS</label> &nbsp;',
        f'    <label><input type="radio" name="r_{vid}" value="fail"> FAIL</label> &nbsp;',
        f'    Notes: <input type="text" class="notes-input" placeholder="...">',
        f'  </div>',
        f'</div>',
    ]
    return "\n".join(lines)


def main():
    vfs  = load_csv(REQ_CSV)
    plan = load_csv(PLAN_CSV)

    # Build TC lookup: vf_id → [rows]
    tc_map = collections.defaultdict(list)
    for row in plan:
        tc_map[row["VF_ID"]].append(row)

    # Stats
    total   = len(vfs)
    by_asil = collections.Counter(v["ASIL"] for v in vfs)
    by_cat  = collections.Counter(v["Category"] for v in vfs)

    # Group VFs by category, sorted
    by_category = collections.defaultdict(list)
    for v in vfs:
        by_category[v["Category"]].append(v)

    # Build HTML
    cards_html = []
    for cat in sorted(by_category.keys()):
        cat_label = CATEGORY_NAMES.get(cat, cat)
        cards_html.append(f'<div class="category-header">{html.escape(cat_label)}</div>')
        for vf in sorted(by_category[cat], key=lambda x: x["VF_ID"]):
            cards_html.append(vf_card(vf, tc_map.get(vf["VF_ID"], [])))

    summary_parts = [f"<strong>{total}</strong> VFs"]
    for asil in ("B", "A", "QM"):
        n = by_asil.get(asil, 0)
        if n:
            summary_parts.append(f"{n} ASIL-{asil}")

    html_out = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>IC VF Manual Test Panel</title>
<style>
:root {{
  --bg: #0b0e14; --surface: #131720; --surface2: #1c2130;
  --border: #2a3245; --accent: #4d9fff; --green: #3ecf6e;
  --yellow: #f5b942; --red: #e05252; --muted: #7a8aaa; --fg: #d8e1f3;
  font-size: 14px;
}}
* {{ box-sizing: border-box; margin: 0; padding: 0 }}
body {{ background: var(--bg); color: var(--fg); font-family: 'Inter', system-ui, sans-serif;
       padding: 24px max(16px, 2vw) }}
h1 {{ font-size: 20px; font-weight: 600; color: var(--fg); margin-bottom: 4px }}
.meta {{ font-size: 12px; color: var(--green); margin-bottom: 8px }}
.prereq {{ font-size: 12px; color: var(--muted); margin-bottom: 20px; border-left: 3px solid var(--accent);
           padding-left: 10px; line-height: 1.8 }}
.stats {{ display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 24px }}
.stat-pill {{ background: var(--surface); border: 1px solid var(--border); border-radius: 6px;
              padding: 6px 14px; font-size: 12px }}
.stat-pill strong {{ color: var(--accent) }}
.category-header {{ font-size: 15px; font-weight: 600; color: var(--green);
                    margin: 28px 0 10px; border-bottom: 1px solid var(--border);
                    padding-bottom: 6px }}
.vf-card {{ border: 1px solid var(--border); border-radius: 8px; margin: 10px 0;
            padding: 14px 16px; background: var(--surface) }}
.asil-b {{ border-left: 3px solid var(--red) }}
.asil-a {{ border-left: 3px solid var(--yellow) }}
.asil-qm {{ border-left: 3px solid var(--muted) }}
.vf-header {{ font-weight: 600; font-size: 13px; color: var(--accent); margin-bottom: 5px }}
.desc {{ font-size: 12px; color: var(--muted); margin-bottom: 8px; line-height: 1.5 }}
.step {{ margin: 5px 0 5px 4px; font-size: 13px; line-height: 1.6 }}
.step input[type=checkbox] {{ margin-right: 8px; cursor: pointer; accent-color: var(--green) }}
.criteria {{ color: var(--muted); font-size: 12px }}
.badge {{ display: inline-block; padding: 1px 7px; border-radius: 3px; font-size: 10px;
          font-weight: 700; text-transform: uppercase; letter-spacing: .5px; margin-left: 6px }}
.badge-b {{ background: #3a1a1a; color: var(--red); border: 1px solid #5a2828 }}
.badge-a {{ background: #3a2d10; color: var(--yellow); border: 1px solid #5a4820 }}
.badge-qm {{ background: var(--surface2); color: var(--muted); border: 1px solid var(--border) }}
.swc-tag {{ font-size: 10px; color: var(--muted); font-family: monospace; margin-left: 6px }}
.signoff {{ margin-top: 10px; padding-top: 8px; border-top: 1px solid var(--border);
            font-size: 12px; color: var(--muted); display: flex; flex-wrap: wrap; gap: 8px;
            align-items: center }}
.inline-input {{ background: var(--surface2); border: 1px solid var(--border); border-radius: 4px;
                 color: var(--fg); padding: 2px 8px; font-size: 12px; width: 120px }}
.notes-input {{ background: var(--surface2); border: 1px solid var(--border); border-radius: 4px;
                color: var(--fg); padding: 2px 8px; font-size: 12px; width: 200px }}
#copy-btn {{ background: var(--accent); color: #0b0e14; border: none; border-radius: 6px;
             padding: 8px 18px; font-size: 13px; font-weight: 600; cursor: pointer;
             margin-bottom: 20px }}
#copy-btn:hover {{ opacity: .9 }}
#copy-status {{ font-size: 12px; color: var(--green); margin-left: 10px }}
</style>
</head>
<body>
<h1>IC VF Manual Test Panel</h1>
<p class="meta">Generated by tools/04_generate_manual_test_panel.py &mdash;
{', '.join(summary_parts)} &mdash; run against ic_panel.py at http://localhost:8765</p>
<div class="prereq">
  <strong>Prerequisites before starting:</strong><br>
  1. <code>python3 10_simulation/ic_panel.py</code> running on port 8765<br>
  2. <code>sudo modprobe vcan &amp;&amp; sudo ip link add vcan0 type vcan &amp;&amp; sudo ip link set up vcan0</code><br>
  3. QEMU IC vECU running: <code>bash 09_vecu/ic_display/run_ic_display.sh</code><br>
  4. Browser open at <a href="http://localhost:8765" style="color:var(--accent)">http://localhost:8765</a>
</div>
<div class="stats">
  {''.join(f'<div class="stat-pill"><strong>{v}</strong> {k}</div>' for k, v in [
      ("Total VFs", total),
      ("ASIL-B", by_asil.get("B", 0)),
      ("ASIL-A", by_asil.get("A", 0)),
      ("QM", by_asil.get("QM", 0)),
  ] + [(CATEGORY_NAMES.get(c, c).split("—")[0].strip(), n) for c, n in sorted(by_cat.items())])}
</div>
<button id="copy-btn" onclick="copyChecklist()">Copy checklist summary</button>
<span id="copy-status"></span>

{''.join(cards_html)}

<script>
function copyChecklist() {{
  const lines = [];
  document.querySelectorAll('.vf-card').forEach(card => {{
    const hdr = card.querySelector('.vf-header');
    const steps = card.querySelectorAll('.step');
    lines.push(hdr ? hdr.textContent.trim() : '');
    steps.forEach(s => lines.push('  ' + s.textContent.trim()));
    lines.push('');
  }});
  const text = lines.join('\\n');
  navigator.clipboard.writeText(text).then(() => {{
    document.getElementById('copy-status').textContent = 'Copied!';
    setTimeout(() => document.getElementById('copy-status').textContent = '', 2000);
  }}).catch(() => {{
    document.getElementById('copy-status').textContent = 'Copy failed — select all and Ctrl+C';
  }});
}}
</script>
</body>
</html>
"""
    with open(OUT_HTML, "w") as f:
        f.write(html_out)

    n_cards = html_out.count('class="vf-card')
    size_kb  = os.path.getsize(OUT_HTML) // 1024
    print(f"vf_manual_test_panel.html: {n_cards} VF cards, {size_kb} KB → {OUT_HTML}")


if __name__ == "__main__":
    main()
