"""
MMT-RCA Platform Presentation Generator  —  Client Integration Pitch
Produces: MMT-RCA-Platform-Presentation.pptx
Audience: potential integration partner, no prior RCA knowledge
Goal:     convince them to plug MMT-RCA into their system
"""

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN

# ── Colour palette ──────────────────────────────────────────────────────────
BG_DARK    = RGBColor(0x10, 0x14, 0x28)
BG_CARD    = RGBColor(0x1E, 0x24, 0x3B)
BLUE       = RGBColor(0x00, 0x99, 0xFF)
CYAN       = RGBColor(0x00, 0xD4, 0xFF)
GREEN      = RGBColor(0x00, 0xE0, 0x96)
ORANGE     = RGBColor(0xFF, 0x8C, 0x00)
RED        = RGBColor(0xFF, 0x4D, 0x6D)
WHITE      = RGBColor(0xFF, 0xFF, 0xFF)
LIGHT_GREY = RGBColor(0xB0, 0xB8, 0xCC)
YELLOW     = RGBColor(0xFF, 0xD6, 0x00)

prs = Presentation()
prs.slide_width  = Inches(13.33)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]

# ── Helpers ──────────────────────────────────────────────────────────────────

def add_slide():
    s = prs.slides.add_slide(BLANK)
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = BG_DARK
    return s

def box(slide, x, y, w, h, fill=None, border_color=None, border_pt=0):
    shape = slide.shapes.add_shape(1, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill:
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill
    else:
        shape.fill.background()
    if border_color and border_pt:
        shape.line.color.rgb = border_color
        shape.line.width = Pt(border_pt)
    else:
        shape.line.fill.background()
    return shape

def txt(slide, text, x, y, w, h, size=18, bold=False, color=WHITE,
        align=PP_ALIGN.LEFT, italic=False, wrap=True):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = wrap
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    return tb

def heading(slide, text, size=30, color=CYAN, y=0.18):
    txt(slide, text, 0.5, y, 12.33, 0.6, size=size, bold=True,
        color=color, align=PP_ALIGN.LEFT)

def divider(slide, y, color=BLUE):
    box(slide, 0.5, y, 12.33, 0.04, fill=color)

def badge(slide, text, x, y, w=1.6, h=0.42, fill=BG_CARD,
          text_color=CYAN, size=13, bold=True, border=BLUE, border_pt=1.2):
    box(slide, x, y, w, h, fill=fill, border_color=border, border_pt=border_pt)
    txt(slide, text, x+0.05, y+0.03, w-0.1, h-0.06,
        size=size, bold=bold, color=text_color, align=PP_ALIGN.CENTER)

def step_box(slide, number, title, body, x, y, w=3.85, h=2.0,
             num_color=BLUE, border=BLUE):
    box(slide, x, y, w, h, fill=BG_CARD, border_color=border, border_pt=1.5)
    badge(slide, number, x+0.12, y+0.12, 0.52, 0.52,
          fill=num_color, text_color=BG_DARK, border=num_color, border_pt=0)
    txt(slide, title, x+0.75, y+0.15, w-0.88, 0.5, size=15, bold=True, color=WHITE)
    txt(slide, body, x+0.15, y+0.72, w-0.3, h-0.85, size=13, color=LIGHT_GREY)

def icon_row(slide, items, y, icon_size=28):
    n   = len(items)
    col_w = 12.33 / n
    for i, (icon, label, sub) in enumerate(items):
        x = 0.5 + i * col_w
        txt(slide, icon, x, y, col_w-0.1, 0.75, size=icon_size,
            align=PP_ALIGN.CENTER)
        txt(slide, label, x, y+0.82, col_w-0.1, 0.45, size=14,
            bold=True, color=WHITE, align=PP_ALIGN.CENTER)
        if sub:
            txt(slide, sub, x, y+1.3, col_w-0.1, 0.4, size=12,
                color=LIGHT_GREY, align=PP_ALIGN.CENTER)

def section_pill(slide, text, color=BLUE):
    box(slide, 0.5, 0.05, 3.0, 0.28, fill=color,
        border_color=color, border_pt=0)
    txt(slide, text, 0.58, 0.06, 2.85, 0.24, size=10,
        bold=True, color=BG_DARK)

def add_table(slide, headers, rows, x, y, w, h,
              header_fill=BLUE, row_fills=None):
    cols  = len(headers)
    nrows = len(rows) + 1
    tbl   = slide.shapes.add_table(nrows, cols,
                Inches(x), Inches(y), Inches(w), Inches(h)).table
    col_w = Inches(w / cols)
    for c in range(cols):
        tbl.columns[c].width = col_w

    def cfmt(cell, val, bg, fg=WHITE, bold=False, sz=12):
        cell.fill.solid()
        cell.fill.fore_color.rgb = bg
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = val; r.font.bold = bold
        r.font.size = Pt(sz); r.font.color.rgb = fg

    for c, h_text in enumerate(headers):
        cfmt(tbl.cell(0, c), h_text, header_fill, WHITE, bold=True, sz=13)
    alt = [BG_CARD, RGBColor(0x16,0x1C,0x32)]
    for r, row in enumerate(rows):
        fill = (row_fills[r] if row_fills else None) or alt[r % 2]
        for c, val in enumerate(row):
            cfmt(tbl.cell(r+1, c), val, fill, WHITE, sz=12)

def code_box(slide, code, x, y, w, h, size=12):
    box(slide, x, y, w, h, fill=RGBColor(0x0A,0x0E,0x1F),
        border_color=BLUE, border_pt=1)
    tb = slide.shapes.add_textbox(Inches(x+0.15), Inches(y+0.12),
                                   Inches(w-0.3), Inches(h-0.24))
    tf = tb.text_frame
    tf.word_wrap = False
    first = True
    for line in code.strip().split('\n'):
        if first:
            p = tf.paragraphs[0]; first = False
        else:
            p = tf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        run = p.add_run()
        run.text = line
        run.font.size = Pt(size)
        run.font.color.rgb = RGBColor(0xA8,0xD8,0xFF)
        run.font.name = "Courier New"

# ═══════════════════════════════════════════════════════════════════════
# SLIDE 1 — TITLE
# ═══════════════════════════════════════════════════════════════════════
s = add_slide()
box(s, 0, 0, 0.12, 7.5, fill=BLUE)
txt(s, "MMT-RCA", 0.5, 1.2, 12, 1.1, size=76, bold=True, color=WHITE)
txt(s, "Know why your system fails — automatically.",
    0.5, 2.38, 11, 0.65, size=28, color=CYAN)
divider(s, 3.2, BLUE)
txt(s, "Plug our platform into your system.\nGet real-time root cause analysis with zero manual investigation.",
    0.5, 3.35, 11, 0.8, size=19, color=LIGHT_GREY)
txt(s, "Montimage  ·  montimage.com", 0.5, 6.8, 12, 0.38,
    size=14, color=LIGHT_GREY, italic=True)

# ═══════════════════════════════════════════════════════════════════════
# SLIDE 2 — THE PROBLEM  ("We've all been there")
# ═══════════════════════════════════════════════════════════════════════
s = add_slide()
section_pill(s, "The Problem", RED)
heading(s, "Something is wrong. But why?", size=32)
divider(s, 0.88)

# Big quote
box(s, 0.5, 1.05, 12.33, 1.55, fill=RGBColor(0x28,0x08,0x10),
    border_color=RED, border_pt=2)
txt(s, '"',   0.7,  1.05, 0.6, 1.3, size=72, bold=True, color=RED)
txt(s, "Your system is down. Alerts are firing.\nYou have hundreds of metrics — but nobody knows which one caused it.",
    1.35, 1.2, 10.8, 1.2, size=20, italic=True, color=WHITE)

# The three painful realities
cols = [
    ("⏱", "Hours of investigation",
     "Engineers dig through logs, metrics and dashboards\nmanually — every single time."),
    ("🔁", "The same problem, again",
     "Without knowing the root cause,\nthe same incident recurs next week."),
    ("📊", "Data without answers",
     "You already collect monitoring data.\nBut that data sits unused when you need it most."),
]
for i, (icon, title, body) in enumerate(cols):
    x = 0.5 + i * 4.2
    box(s, x, 2.8, 3.95, 3.7, fill=BG_CARD,
        border_color=RED, border_pt=1.2)
    txt(s, icon, x, 2.88, 3.95, 0.72, size=30, align=PP_ALIGN.CENTER)
    txt(s, title, x+0.15, 3.65, 3.65, 0.52,
        size=16, bold=True, color=RED, align=PP_ALIGN.CENTER)
    txt(s, body, x+0.15, 4.24, 3.65, 2.1,
        size=13, color=LIGHT_GREY, align=PP_ALIGN.CENTER)

txt(s, "There is a better way.",
    0.5, 6.65, 12.33, 0.45, size=18, bold=True, color=CYAN,
    align=PP_ALIGN.CENTER)

# ═══════════════════════════════════════════════════════════════════════
# SLIDE 3 — WHAT IS ROOT CAUSE ANALYSIS?
# ═══════════════════════════════════════════════════════════════════════
s = add_slide()
section_pill(s, "What is RCA?", CYAN)
heading(s, "Root Cause Analysis — Think of it like a doctor", size=30)
divider(s, 0.88)

# Medical analogy (left)
box(s, 0.4, 1.05, 5.9, 5.95, fill=BG_CARD, border_color=CYAN, border_pt=1.5)
txt(s, "The Doctor Analogy", 0.6, 1.15, 5.5, 0.42,
    size=16, bold=True, color=CYAN)

rows_analogy = [
    ("👤  Patient", "🖥  Your System"),
    ("🤒  Symptoms\n(fever, cough, headache)", "⚠️  Alerts\n(high CPU, packet loss, delay)"),
    ("📋  Medical history\n(past diagnoses)", "🗄  Historical data\n(past known incidents)"),
    ("🩺  Diagnosis\n(flu? covid? allergy?)", "🎯  Root Cause\n(DDoS? memory leak? link failure?)"),
    ("💊  Treatment\n(take these pills)", "🔧  Actions\n(block IPs, restart service)"),
]
for i, (left, right) in enumerate(rows_analogy):
    y = 1.7 + i * 0.88
    box(s, 0.5, y, 2.5, 0.78, fill=RGBColor(0x00,0x22,0x44),
        border_color=BLUE, border_pt=0.6)
    txt(s, left, 0.6, y+0.04, 2.3, 0.7, size=12, color=WHITE)
    txt(s, "→", 3.05, y+0.2, 0.4, 0.38, size=18, bold=True,
        color=BLUE, align=PP_ALIGN.CENTER)
    box(s, 3.5, y, 2.65, 0.78, fill=RGBColor(0x00,0x2A,0x1A),
        border_color=GREEN, border_pt=0.6)
    txt(s, right, 3.6, y+0.04, 2.45, 0.7, size=12, color=WHITE)

# Right — the simple definition
box(s, 6.55, 1.05, 6.35, 5.95, fill=BG_CARD, border_color=BLUE, border_pt=1.5)
txt(s, "In simple terms", 6.75, 1.15, 5.95, 0.42,
    size=16, bold=True, color=BLUE)

txt(s, "Root Cause Analysis answers one question:",
    6.75, 1.72, 5.95, 0.45, size=15, color=LIGHT_GREY)
box(s, 6.65, 2.22, 6.15, 0.85, fill=BLUE)
txt(s, '"What actually caused this problem?"',
    6.75, 2.28, 6.0, 0.7, size=19, bold=True, color=WHITE,
    align=PP_ALIGN.CENTER)

txt(s, "Not just what failed — but why it failed\nand what to do about it.",
    6.75, 3.25, 5.95, 0.65, size=15, color=WHITE)

divider(s, 4.1, CYAN)
txt(s, "How does MMT-RCA do it?", 6.75, 4.2, 5.95, 0.42,
    size=15, bold=True, color=CYAN)
steps = [
    ("Learn", "We teach the platform what your\nnormal system looks like, and what\neach type of failure looks like."),
    ("Watch", "The platform monitors your system\nin real time, 24/7."),
    ("Explain", "When something goes wrong, it tells\nyou exactly what it is — in plain\nlanguage — and what to do."),
]
for i, (label, desc) in enumerate(steps):
    badge(s, label, 6.68, 4.72 + i*0.88, 1.1, 0.42,
          fill=CYAN, text_color=BG_DARK, border=CYAN, border_pt=0)
    txt(s, desc, 7.88, 4.72 + i*0.88, 4.9, 0.8, size=12, color=WHITE)

# ═══════════════════════════════════════════════════════════════════════
# SLIDE 4 — HOW IT WORKS  (3 steps, very visual)
# ═══════════════════════════════════════════════════════════════════════
s = add_slide()
section_pill(s, "How It Works", BLUE)
heading(s, "Three Steps — That's All", size=32)
divider(s, 0.88)

txt(s, "MMT-RCA works alongside your existing system. No rip-and-replace. No new sensors.",
    0.5, 0.97, 12.33, 0.42, size=16, color=LIGHT_GREY, italic=True)

step_data = [
    ("01", "Connect your data",
     "Point MMT-RCA at your existing monitoring data feed "
     "(MQTT, Kafka, REST, network traffic…).\n\nNo data format changes needed.\nOne configuration file.",
     ORANGE, ORANGE),
    ("02", "Teach it your system",
     "Run your system under normal conditions — and under each type of failure you know about.\n\n"
     "MMT-RCA records the 'fingerprint' of each state\nand builds its knowledge base.",
     CYAN, CYAN),
    ("03", "Get answers in real time",
     "From now on, MMT-RCA watches your system continuously.\n\n"
     "When an incident occurs, it identifies the root cause in seconds\nand tells you what to do.",
     GREEN, GREEN),
]

for i, (num, title, body, nc, bc) in enumerate(step_data):
    x = 0.4 + i * 4.25
    box(s, x, 1.52, 4.0, 5.0, fill=BG_CARD, border_color=bc, border_pt=2)
    badge(s, num, x+0.15, 1.65, 0.72, 0.72,
          fill=nc, text_color=BG_DARK, border=nc, border_pt=0)
    txt(s, title, x+0.15, 2.5, 3.7, 0.55, size=18, bold=True, color=WHITE)
    txt(s, body, x+0.15, 3.12, 3.7, 3.2, size=13, color=LIGHT_GREY)

# Arrow between steps
for ax in [4.43, 8.68]:
    txt(s, "▶", ax, 3.7, 0.4, 0.5, size=22, bold=True, color=BLUE,
        align=PP_ALIGN.CENTER)

txt(s, "Your system keeps running normally throughout. MMT-RCA is a passive observer — until it has something to tell you.",
    0.5, 6.65, 12.33, 0.4, size=13, color=LIGHT_GREY, italic=True,
    align=PP_ALIGN.CENTER)

# ═══════════════════════════════════════════════════════════════════════
# SLIDE 5 — STEP 1: CONNECT YOUR DATA
# ═══════════════════════════════════════════════════════════════════════
s = add_slide()
section_pill(s, "Step 1 — Connect", ORANGE)
heading(s, "Step 1 — Connect Your Data", size=30, color=ORANGE)
divider(s, 0.88)

txt(s, "You already send monitoring data somewhere. We simply listen to it.",
    0.5, 0.97, 12.33, 0.42, size=16, color=LIGHT_GREY, italic=True)

# Left: what data sources we support
box(s, 0.4, 1.48, 5.6, 5.5, fill=BG_CARD, border_color=ORANGE, border_pt=1.5)
txt(s, "We connect to your existing infrastructure",
    0.6, 1.58, 5.2, 0.45, size=15, bold=True, color=ORANGE)
sources = [
    ("📡", "MQTT broker",        "IoT sensors, gateways, industrial systems"),
    ("🌊", "Kafka / Redis",      "Enterprise event streams"),
    ("🌐", "HTTP / REST",        "Any system that can POST a JSON message"),
    ("📦", "Syslog / SNMP",      "Legacy network equipment, firewalls"),
    ("🔬", "MMT-Probe",          "Montimage passive network traffic analyser"),
    ("📂", "File / CSV / JSON",  "Historical data import for knowledge building"),
]
for i, (icon, label, desc) in enumerate(sources):
    txt(s, icon, 0.55, 2.12 + i*0.72, 0.45, 0.55, size=18)
    txt(s, label, 1.05, 2.15 + i*0.72, 1.65, 0.42,
        size=13, bold=True, color=WHITE)
    txt(s, desc, 2.75, 2.15 + i*0.72, 3.1, 0.42,
        size=12, color=LIGHT_GREY)

# Right: the config file (simplified, friendly version)
box(s, 6.2, 1.48, 6.7, 5.5, fill=BG_CARD, border_color=CYAN, border_pt=1)
txt(s, "Integration = one configuration file",
    6.4, 1.58, 6.3, 0.45, size=15, bold=True, color=CYAN)
txt(s, "Tell us where your data is. That's it.",
    6.4, 2.08, 6.3, 0.38, size=13, color=LIGHT_GREY, italic=True)
code_box(s, """\
# mmt-rca.yml  ← the only file you edit

project: your-system-name

inputs:
  - adapter: mqtt
    broker: "your-broker.example.com:1883"
    topics:
      - "sensors/+/metrics"
    feature_map:
      "$.cpu_percent":    "cpu"
      "$.free_memory_mb": "mem_free"
      "$.latency_ms":     "delay"
      "$.connections":    "nb_conn"
    group_by: "$.device_id"
""", 6.2, 2.55, 6.7, 3.55, size=12)
txt(s, "✓  No SDK to install in your code\n✓  No data format changes needed\n✓  Works with your existing broker",
    6.35, 6.2, 6.4, 0.72, size=13, color=GREEN)

# ═══════════════════════════════════════════════════════════════════════
# SLIDE 6 — STEP 2: BUILDING THE KNOWLEDGE BASE
# ═══════════════════════════════════════════════════════════════════════
s = add_slide()
section_pill(s, "Step 2 — Teach", CYAN)
heading(s, "Step 2 — Teach the Platform Your System", size=30, color=CYAN)
divider(s, 0.88)

txt(s, "Unlike generic ML models, MMT-RCA learns YOUR specific system. No two systems behave the same.",
    0.5, 0.97, 12.33, 0.42, size=16, color=LIGHT_GREY, italic=True)

# Two paths: active and passive
box(s, 0.4, 1.48, 5.9, 5.5, fill=BG_CARD, border_color=GREEN, border_pt=1.5)
badge(s, "PATH A — Active Learning", 0.52, 1.55, 5.65, 0.52,
      fill=GREEN, text_color=BG_DARK, border=GREEN, border_pt=0)
txt(s, "You trigger known scenarios. We record the fingerprint.",
    0.6, 2.15, 5.6, 0.42, size=14, color=WHITE, italic=True)
active_steps = [
    ("1", "Run your system normally for a few minutes\n→ MMT-RCA records 'normal operation'"),
    ("2", "Trigger a known failure (e.g. simulate a network attack,\ncause a memory leak, disconnect a link)\n→ MMT-RCA records that failure's fingerprint"),
    ("3", "Repeat for each incident type you want to detect"),
    ("4", "Done. The knowledge base is ready."),
]
for i, (num, desc) in enumerate(active_steps):
    badge(s, num, 0.55, 2.65 + i*0.88, 0.42, 0.42,
          fill=GREEN, text_color=BG_DARK, border=GREEN, border_pt=0)
    txt(s, desc, 1.1, 2.65 + i*0.88, 5.05, 0.82, size=13, color=WHITE)

box(s, 6.55, 1.48, 6.35, 5.5, fill=BG_CARD, border_color=BLUE, border_pt=1.5)
badge(s, "PATH B — Passive Learning", 6.67, 1.55, 6.1, 0.52,
      fill=BLUE, text_color=WHITE, border=BLUE, border_pt=0)
txt(s, "You already have incident history. We import it.",
    6.75, 2.15, 6.1, 0.42, size=14, color=WHITE, italic=True)
passive_items = [
    "Export past incident reports from your\nIDS, SIEM, ticketing system, or logs",
    "Import them into MMT-RCA — it extracts\nthe pattern automatically",
    "Label each one with a root cause\n(or let your team review and confirm)",
    "MMT-RCA is immediately ready to\ndetect those same patterns live",
]
for i, item in enumerate(passive_items):
    txt(s, "▸", 6.72, 2.65 + i*0.88, 0.3, 0.38,
        size=14, color=BLUE, bold=True)
    txt(s, item, 7.05, 2.65 + i*0.88, 5.7, 0.82, size=13, color=WHITE)

txt(s, "Both paths can be combined. The more you teach it, the more precise it becomes.",
    0.4, 7.08, 12.53, 0.38, size=13, color=CYAN, italic=True,
    align=PP_ALIGN.CENTER)

# ═══════════════════════════════════════════════════════════════════════
# SLIDE 7 — STEP 3: REAL-TIME DETECTION
# ═══════════════════════════════════════════════════════════════════════
s = add_slide()
section_pill(s, "Step 3 — Detection", GREEN)
heading(s, "Step 3 — Real-Time Detection & Root Cause Analysis", size=28, color=GREEN)
divider(s, 0.88)

txt(s, "Once set up, MMT-RCA runs continuously. Every new observation is analysed in under 5 seconds.",
    0.5, 0.97, 12.33, 0.42, size=16, color=LIGHT_GREY, italic=True)

# Pipeline flow
pipeline = [
    (ORANGE, "📥", "New data\narrives",         "Every 5 sec\nfrom your system"),
    (BLUE,   "🔍", "Anomaly\ndetected?",         "Statistical +\nML-based check"),
    (CYAN,   "🗄", "Match against\nknowledge base","Compare with\nknown incidents"),
    (YELLOW, "🧩", "Evidence\ncombined",          "All signals\nweighted together"),
    (GREEN,  "📋", "RCA Report\ngenerated",        "Root cause +\nconfidence + actions"),
]
for i, (c, icon, label, sub) in enumerate(pipeline):
    x = 0.4 + i * 2.55
    box(s, x, 1.52, 2.3, 2.3, fill=BG_CARD, border_color=c, border_pt=1.5)
    txt(s, icon, x, 1.6, 2.3, 0.65, size=28, align=PP_ALIGN.CENTER)
    txt(s, label, x+0.1, 2.3, 2.1, 0.58, size=14, bold=True,
        color=c, align=PP_ALIGN.CENTER)
    txt(s, sub, x+0.1, 2.92, 2.1, 0.8, size=11,
        color=LIGHT_GREY, align=PP_ALIGN.CENTER)
    if i < 4:
        txt(s, "▶", x+2.32, 2.35, 0.22, 0.45, size=18, bold=True,
            color=BLUE, align=PP_ALIGN.CENTER)

# Outcome: three detection types
txt(s, "Three possible outcomes for each observation:",
    0.5, 4.05, 12.33, 0.42, size=15, bold=True, color=WHITE)

outcomes = [
    (GREEN,  "✅ KNOWN EVENT",
     "A match is found in the knowledge base.\nRoot cause identified with high confidence."),
    (ORANGE, "⚠️  UNKNOWN ANOMALY",
     "Something is wrong, but it doesn't match any\nknown pattern. Flagged for expert review."),
    (BLUE,   "✔  NORMAL OPERATION",
     "Everything is within expected bounds.\nNo action needed. Observation logged."),
]
for i, (c, title, body) in enumerate(outcomes):
    x = 0.4 + i * 4.25
    box(s, x, 4.55, 4.0, 2.5, fill=BG_CARD, border_color=c, border_pt=1.5)
    txt(s, title, x+0.2, 4.65, 3.6, 0.48, size=15, bold=True, color=c)
    txt(s, body, x+0.2, 5.18, 3.6, 1.7, size=13, color=WHITE)

# ═══════════════════════════════════════════════════════════════════════
# SLIDE 8 — WHAT YOU RECEIVE: THE RCA REPORT
# ═══════════════════════════════════════════════════════════════════════
s = add_slide()
section_pill(s, "The Output", GREEN)
heading(s, "What You Receive — An Actionable RCA Report", size=30, color=GREEN)
divider(s, 0.88)

txt(s, "No dashboards to interpret. No logs to parse. Just a clear answer.",
    0.5, 0.97, 12.33, 0.42, size=16, color=LIGHT_GREY, italic=True)

# Mock report card (realistic example)
box(s, 0.4, 1.48, 8.5, 5.6, fill=RGBColor(0x08,0x12,0x25),
    border_color=GREEN, border_pt=2)
txt(s, "MMT-RCA  ·  Incident Report", 0.6, 1.56, 8.1, 0.38,
    size=13, color=GREEN, bold=True)
divider(s, 2.0, GREEN)

report = [
    ("Detected at",   "2026-05-28  14:31:42 UTC",          WHITE),
    ("Source",        "Gateway gw-01 / gw-02 / gw-03",     LIGHT_GREY),
    ("Event type",    "KNOWN INCIDENT",                     GREEN),
    ("Anomaly score", "0.793  (high confidence)",           RED),
    ("Best match",    "DoS attack — connection flood  (similarity: 100%)", GREEN),
    ("2nd match",     "Network congestion  (similarity: 81%)",             CYAN),
]
for i, (k, v, vc) in enumerate(report):
    txt(s, k + ":", 0.6, 2.1 + i*0.48, 2.4, 0.44,
        size=13, color=LIGHT_GREY)
    txt(s, v, 3.1, 2.1 + i*0.48, 5.6, 0.44,
        size=13, bold=True, color=vc)

divider(s, 5.05, GREEN)
txt(s, "Root Cause:", 0.6, 5.14, 2.4, 0.38, size=13, color=LIGHT_GREY)
txt(s, "The system is experiencing a connection flood due to a DoS attack.",
    3.1, 5.14, 5.6, 0.42, size=13, bold=True, color=WHITE)

txt(s, "Confidence:", 0.6, 5.6, 2.4, 0.38, size=13, color=LIGHT_GREY)
badge(s, "HIGH", 3.1, 5.55, 1.0, 0.42,
      fill=GREEN, text_color=BG_DARK, border=GREEN, border_pt=0)

txt(s, "Recommended actions:", 0.6, 6.1, 2.4, 0.38, size=13, color=LIGHT_GREY)
txt(s, "→ Block source IP ranges at the firewall   → Scale MQTT broker capacity   → Check upstream BGP/ISP status",
    3.1, 6.1, 5.6, 0.42, size=12, color=CYAN)

# Right side: what makes it useful
box(s, 9.1, 1.48, 4.0, 5.6, fill=BG_CARD, border_color=CYAN, border_pt=1)
txt(s, "What makes this\ndifferent", 9.3, 1.56, 3.6, 0.65,
    size=15, bold=True, color=CYAN)
points = [
    ("⚡", "Under 5 seconds\nfrom incident to report"),
    ("🌐", "Works on-premise\nData never leaves your network"),
    ("🤖", "Plain language\nNo expert needed to read it"),
    ("🎯", "Specific actions\nNot just 'something is wrong'"),
    ("📈", "Improves over time\nEvery confirmed incident refines it"),
    ("🔌", "No rip-and-replace\nPlugs into what you already have"),
]
for i, (icon, desc) in enumerate(points):
    txt(s, icon, 9.18, 2.3 + i*0.78, 0.42, 0.55, size=18)
    txt(s, desc, 9.68, 2.32 + i*0.78, 3.3, 0.7, size=13, color=WHITE)

# ═══════════════════════════════════════════════════════════════════════
# SLIDE 9 — WORKS WITH YOUR SYSTEM  (any domain)
# ═══════════════════════════════════════════════════════════════════════
s = add_slide()
section_pill(s, "Compatibility", BLUE)
heading(s, "Works With Any Monitored System", size=30)
divider(s, 0.88)

txt(s, "MMT-RCA is domain-agnostic. If your system produces monitoring data, we can analyse it.",
    0.5, 0.97, 12.33, 0.42, size=16, color=LIGHT_GREY, italic=True)

domains = [
    ("🌐", "Network\nInfrastructure",
     "Routers, switches, firewalls\nMQTT brokers, 5G/IoT gateways\nTraffic metrics, connection stats"),
    ("🏭", "Industrial /\nIoT Systems",
     "SCADA, ICS, PLCs\nSensors, actuators\nEnergy, temperature, pressure"),
    ("🔒", "Cybersecurity",
     "IDS/IPS alert feeds\nFirewall logs\nAuthentication events"),
    ("🖥", "IT Infrastructure",
     "Server CPU, RAM, disk\nApplication logs\nCloud metrics (AWS, Azure, GCP)"),
]

for i, (icon, title, desc) in enumerate(domains):
    x = 0.5 + i * 3.2
    box(s, x, 1.55, 3.0, 4.3, fill=BG_CARD, border_color=BLUE, border_pt=1.2)
    txt(s, icon, x, 1.62, 3.0, 0.7, size=32, align=PP_ALIGN.CENTER)
    txt(s, title, x+0.1, 2.38, 2.8, 0.6, size=15, bold=True,
        color=CYAN, align=PP_ALIGN.CENTER)
    txt(s, desc, x+0.12, 3.05, 2.76, 2.6, size=13, color=WHITE)

# Data sources bottom banner
box(s, 0.4, 6.0, 12.53, 1.05, fill=BG_CARD, border_color=ORANGE, border_pt=1)
txt(s, "Supported data sources:", 0.6, 6.12, 2.6, 0.38,
    size=13, bold=True, color=ORANGE)
sources_txt = "MQTT  ·  Kafka  ·  Redis Streams  ·  HTTP Webhook  ·  REST API  ·  Syslog  ·  SNMP  ·  MMT-Probe (network traffic)  ·  File / CSV"
txt(s, sources_txt, 3.3, 6.12, 9.5, 0.38, size=13, color=WHITE)
txt(s, "New data source? A new YAML adapter can be written in 1–2 days.",
    0.6, 6.55, 12.1, 0.38, size=12, color=LIGHT_GREY, italic=True)

# ═══════════════════════════════════════════════════════════════════════
# SLIDE 10 — DEPLOYMENT
# ═══════════════════════════════════════════════════════════════════════
s = add_slide()
section_pill(s, "Deployment", BLUE)
heading(s, "Deployment — Flexible, Secure, One Command", size=30)
divider(s, 0.88)

deploy_options = [
    (BLUE, "🏢", "On-Premise",
     "Runs entirely within your infrastructure.\nData never leaves your network.\n\nIdeal for: regulated industries,\nclassified environments, air-gapped systems.",
     "→ docker compose up -d\n   All services start on your server."),
    (CYAN, "☁️",  "Cloud / Hosted",
     "We host and operate the platform.\nYour system sends data to our secure endpoint.\n\nIdeal for: quick start,\nno infrastructure management.",
     "→ Configure your broker to forward\n   to our secure ingest endpoint."),
    (GREEN,"🔀", "Hybrid",
     "Collector and data processing run on-site.\nReporting dashboard accessible remotely.\n\nIdeal for: distributed systems,\nmultiple sites.",
     "→ On-site collector + analysis.\n   Cloud dashboard + alerting."),
]

for i, (c, icon, title, desc, how) in enumerate(deploy_options):
    x = 0.4 + i * 4.25
    box(s, x, 1.15, 4.0, 5.9, fill=BG_CARD, border_color=c, border_pt=1.8)
    txt(s, icon, x, 1.22, 4.0, 0.72, size=34, align=PP_ALIGN.CENTER)
    txt(s, title, x+0.15, 2.0, 3.7, 0.52, size=18, bold=True,
        color=c, align=PP_ALIGN.CENTER)
    txt(s, desc, x+0.15, 2.62, 3.7, 2.0, size=13, color=WHITE)
    divider(s, 4.78 + (0 if i == 0 else 0), c)
    box(s, x+0.12, 4.85, 3.76, 1.95, fill=RGBColor(0x0A,0x0E,0x1F),
        border_color=c, border_pt=0.5)
    txt(s, how, x+0.22, 4.9, 3.56, 1.85, size=12,
        color=RGBColor(0xA8,0xD8,0xFF))

txt(s, "The LLM (AI explanation engine) runs locally with Ollama — no external API calls, no data sent to OpenAI or any cloud.",
    0.4, 7.1, 12.53, 0.38, size=13, bold=True, color=CYAN, italic=True,
    align=PP_ALIGN.CENTER)

# ═══════════════════════════════════════════════════════════════════════
# SLIDE 11 — LIVE DEMO INTRO
# ═══════════════════════════════════════════════════════════════════════
s = add_slide()
section_pill(s, "Live Demo", ORANGE)
heading(s, "Live Demo — See It In Action", size=32, color=ORANGE)
divider(s, 0.88)

txt(s, "We will simulate a real monitored network with 3 gateways and trigger 5 different incidents.",
    0.5, 0.97, 12.33, 0.42, size=16, color=LIGHT_GREY, italic=True)

# Left: setup
box(s, 0.4, 1.48, 5.6, 5.5, fill=BG_CARD, border_color=ORANGE, border_pt=1.5)
txt(s, "Demo setup", 0.6, 1.58, 5.2, 0.42, size=15, bold=True, color=ORANGE)
setup = [
    ("🖥", "3 simulated gateways",     "Publishing metrics every 5 seconds via MQTT"),
    ("🗄", "MMT-RCA running locally",   "Analysis API + PostgreSQL + Ollama (llama3.2)"),
    ("📚", "Knowledge base pre-built", "5 scenarios recorded in advance"),
    ("🌐", "Control panel",            "http://localhost:8001  —  switch scenarios live"),
]
for i, (icon, label, sub) in enumerate(setup):
    txt(s, icon, 0.55, 2.15 + i*0.88, 0.45, 0.55, size=20)
    txt(s, label, 1.05, 2.18 + i*0.88, 2.2, 0.42,
        size=13, bold=True, color=WHITE)
    txt(s, sub, 1.05, 2.6 + i*0.88, 4.8, 0.38, size=12, color=LIGHT_GREY)

# Right: scenarios
box(s, 6.2, 1.48, 6.7, 5.5, fill=BG_CARD, border_color=BLUE, border_pt=1.2)
txt(s, "5 scenarios we will demonstrate", 6.4, 1.58, 6.3, 0.42,
    size=15, bold=True, color=BLUE)
scenarios = [
    (GREEN,  "✔", "Normal operation",              "Baseline — everything within normal range"),
    (RED,    "⚠", "DoS attack",                    "Massive connection flood → broker saturated"),
    (ORANGE, "⚠", "Malware",                       "CPU elevated, stealthy C2 beaconing"),
    (YELLOW, "⚠", "Network congestion",            "Upstream link failure → extreme latency"),
    (RED,    "⚠", "Resource exhaustion",           "Memory leak → CPU 97%, RAM almost gone"),
]
for i, (c, sym, label, desc) in enumerate(scenarios):
    txt(s, sym, 6.35, 2.15 + i*0.88, 0.38, 0.55, size=20, color=c, bold=True)
    txt(s, label, 6.78, 2.18 + i*0.88, 2.3, 0.42,
        size=13, bold=True, color=c)
    txt(s, desc, 6.78, 2.6 + i*0.88, 5.9, 0.38, size=12, color=LIGHT_GREY)

txt(s, "We will switch scenarios live — detection happens within one 5-second observation cycle.",
    0.4, 7.08, 12.53, 0.38, size=13, color=CYAN, italic=True,
    align=PP_ALIGN.CENTER)

# ═══════════════════════════════════════════════════════════════════════
# SLIDE 12 — DEMO RESULTS
# ═══════════════════════════════════════════════════════════════════════
s = add_slide()
section_pill(s, "Demo Results", GREEN)
heading(s, "Demo Results — All 5 Scenarios Correctly Identified", size=28, color=GREEN)
divider(s, 0.88)

results = [
    (GREEN,  "Normal operation",         "✔ NORMAL",  "0.00", "—",                             "—"),
    (RED,    "DoS attack",               "✔ KNOWN",   "0.79", "DoS attack — connection flood",  "1.00"),
    (ORANGE, "Malware",                  "✔ KNOWN",   "0.77", "Malware — stealthy C2 beacon",   "0.96"),
    (YELLOW, "Network congestion",       "✔ KNOWN",   "0.78", "Network congestion",             "0.93"),
    (RED,    "Resource exhaustion",      "✔ KNOWN",   "0.77", "Resource exhaustion",            "0.98"),
]

col_widths = [2.5, 1.4, 0.85, 3.6, 1.0]
headers    = ["Scenario triggered", "Detection", "Anomaly\nscore", "Root Cause identified", "Similarity"]
add_table(s, headers, [r[1:] for r in results],
          0.4, 1.05, 12.53, 3.85,
          header_fill=BLUE,
          row_fills=[
              RGBColor(0x0D,0x2A,0x1A),
              RGBColor(0x2A,0x0D,0x0D),
              RGBColor(0x2A,0x1A,0x0D),
              RGBColor(0x1A,0x1A,0x00),
              RGBColor(0x2A,0x0D,0x0D),
          ])

# LLM example report
box(s, 0.4, 5.05, 12.53, 2.0, fill=RGBColor(0x08,0x12,0x25),
    border_color=GREEN, border_pt=1.5)
txt(s, "Example LLM report for the DoS scenario:", 0.6, 5.13, 12.0, 0.38,
    size=13, bold=True, color=GREEN)
txt(s, "Root Cause:", 0.6, 5.57, 1.8, 0.35, size=12, color=LIGHT_GREY)
txt(s, '"The system is experiencing a connection flood due to a DoS attack."',
    2.5, 5.57, 9.5, 0.38, size=13, bold=True, color=WHITE)
badge(s, "Confidence: HIGH", 2.5, 5.57, 2.0, 0.38,
      fill=GREEN, text_color=BG_DARK, border=GREEN, border_pt=0)
txt(s, "Actions:", 0.6, 6.04, 1.8, 0.35, size=12, color=LIGHT_GREY)
txt(s, "→ Block source IP ranges at the firewall   → Scale MQTT broker capacity   → Check upstream BGP / ISP status",
    2.5, 6.04, 9.9, 0.38, size=12, color=CYAN)

txt(s, "⚡ Time from incident start to report: under 5 seconds",
    0.4, 6.52, 12.53, 0.38, size=13, bold=True, color=ORANGE,
    align=PP_ALIGN.CENTER)

# ═══════════════════════════════════════════════════════════════════════
# SLIDE 13 — GETTING STARTED
# ═══════════════════════════════════════════════════════════════════════
s = add_slide()
section_pill(s, "Getting Started", CYAN)
heading(s, "Getting Started — 4 Steps to Go Live", size=30, color=CYAN)
divider(s, 0.88)

txt(s, "From first contact to live root cause analysis — typically 1 to 2 weeks.",
    0.5, 0.97, 12.33, 0.42, size=16, color=LIGHT_GREY, italic=True)

onboarding = [
    (ORANGE, "Week 1 — Day 1–2",  "Kickoff & Connect",
     "Share your monitoring setup with us.\nWe write the YAML config for your data source\nand deploy MMT-RCA to your environment.",
     ["What we need from you:", "• Your MQTT/Kafka broker address", "• The data topics you publish", "• A list of the incident types you want to detect"]),
    (CYAN,   "Week 1 — Day 3–5",  "Teach",
     "Together we run recording sessions:\n  • 1 session for normal operation\n  • 1 session per incident type\n   (typically 5–10 minutes each)",
     ["What you do:", "• Trigger each known failure type", "• We record the fingerprints", "• You confirm the labels"]),
    (GREEN,  "Week 2",            "Validate",
     "MMT-RCA runs in parallel with your current monitoring.\nWe compare its detections with real events\nand tune the thresholds together.",
     ["What you get:", "• A report of all detections", "• False positive analysis", "• Threshold adjustments"]),
    (BLUE,   "End of Week 2",     "Go Live",
     "MMT-RCA is live in your production environment.\nAlerts are sent to your chosen output\n(MQTT, webhook, Slack, SIEM…).",
     ["Ongoing:", "• Add new incident types anytime", "• Knowledge base grows over time", "• Support and updates included"]),
]

for i, (c, when, title, body, checklist) in enumerate(onboarding):
    x = 0.4 + i * 3.2
    box(s, x, 1.52, 3.0, 5.45, fill=BG_CARD, border_color=c, border_pt=1.5)
    badge(s, when, x+0.1, 1.6, 2.8, 0.42,
          fill=c, text_color=BG_DARK, border=c, border_pt=0)
    txt(s, title, x+0.12, 2.1, 2.76, 0.48, size=15, bold=True, color=WHITE)
    txt(s, body, x+0.12, 2.65, 2.76, 1.55, size=12, color=LIGHT_GREY)
    divider(s, 4.3, c)
    for j, item in enumerate(checklist):
        is_header = j == 0
        txt(s, item, x+0.12, 4.38 + j*0.44, 2.76, 0.42,
            size=11 if not is_header else 12,
            color=c if is_header else WHITE,
            bold=is_header)

# ═══════════════════════════════════════════════════════════════════════
# SLIDE 14 — WHY MONTIMAGE / CALL TO ACTION
# ═══════════════════════════════════════════════════════════════════════
s = add_slide()
section_pill(s, "Why Montimage", BLUE)
heading(s, "Why MMT-RCA  ·  Why Montimage", size=30)
divider(s, 0.88)

# Left: key differentiators
box(s, 0.4, 1.05, 6.0, 5.95, fill=BG_CARD, border_color=BLUE, border_pt=1.5)
txt(s, "What makes MMT-RCA different", 0.6, 1.15, 5.6, 0.42,
    size=15, bold=True, color=CYAN)
differentiators = [
    (GREEN,  "Learns your system",
     "Not a generic model — tuned to YOUR behaviour"),
    (BLUE,   "Any data source",
     "MQTT, Kafka, REST, network traffic — one config"),
    (ORANGE, "On-premise LLM",
     "AI explanation powered by Ollama (llama3.2)\nData never leaves your network"),
    (GREEN,  "Deployed in days",
     "No major integration project — 1–2 weeks"),
    (CYAN,   "Multi-method detection",
     "Statistical + ML + knowledge similarity working together"),
    (YELLOW, "Self-improving",
     "Every confirmed incident makes it more accurate"),
]
for i, (c, label, desc) in enumerate(differentiators):
    badge(s, label, 0.55, 1.72 + i*0.82, 2.0, 0.45,
          fill=BG_DARK, text_color=c, border=c, border_pt=1.2)
    txt(s, desc, 2.68, 1.72 + i*0.82, 3.55, 0.75, size=13, color=WHITE)

# Right: Montimage background + CTA
box(s, 6.6, 1.05, 6.3, 2.65, fill=BG_CARD, border_color=CYAN, border_pt=1)
txt(s, "About Montimage", 6.8, 1.15, 5.9, 0.38, size=14, bold=True, color=CYAN)
txt(s, "French deep-tech company specialising in\nnetwork monitoring, security analysis and AI.\n"
       "Partners: ENACT, PRECINCT, INDRA, AI4CYBER,\nPUZZLE, 5G-IoT and more EU projects.",
    6.8, 1.6, 5.9, 1.0, size=13, color=WHITE)

# CTA
box(s, 6.6, 3.85, 6.3, 3.15, fill=BLUE)
txt(s, "Next Step", 6.8, 3.95, 5.9, 0.42, size=16, bold=True, color=WHITE)
txt(s, "Schedule a technical session\nwhere we connect MMT-RCA\nto your test environment\nand run the first detection together.",
    6.8, 4.45, 5.9, 1.65, size=16, color=WHITE)
txt(s, "vinh_hoa.la@montimage.com",
    6.8, 6.18, 5.9, 0.42, size=14, bold=True, color=YELLOW)

# ═══════════════════════════════════════════════════════════════════════
# SLIDE 15 — Q&A / THANK YOU
# ═══════════════════════════════════════════════════════════════════════
s = add_slide()
box(s, 0, 0, 0.12, 7.5, fill=CYAN)
txt(s, "Questions?", 0.5, 1.5, 12, 1.0, size=72, bold=True, color=WHITE)
divider(s, 2.7, BLUE)
txt(s, "We're here to make this work for your system.",
    0.5, 2.85, 12, 0.58, size=26, color=CYAN)

refs = [
    ("Try it now",        "docker compose up  →  running in 2 minutes"),
    ("Control panel",     "http://localhost:8001"),
    ("Analysis API docs", "http://localhost:8000/docs"),
    ("Health check",      "curl http://localhost:8000/health"),
    ("Contact",           "vinh_hoa.la@montimage.com"),
    ("Website",           "montimage.com"),
]
for i, (label, val) in enumerate(refs):
    col = i % 2
    row = i // 2
    x = 0.5 + col * 6.3
    y = 3.65 + row * 0.82
    txt(s, label + ":", x, y, 2.5, 0.38, size=14, color=LIGHT_GREY)
    txt(s, val, x + 2.55, y, 3.5, 0.38, size=14, color=CYAN, bold=True)

txt(s, "Thank you  ·  Montimage  ·  montimage.com",
    0.5, 6.92, 12.33, 0.38, size=13, color=LIGHT_GREY, italic=True,
    align=PP_ALIGN.CENTER)

# ═══════════════════════════════════════════════════════════════════════
# Save
# ═══════════════════════════════════════════════════════════════════════
import os
out = os.path.join(os.path.dirname(__file__), "MMT-RCA-Platform-Presentation.pptx")
prs.save(out)
print(f"Saved: {out}")
print(f"Slides: {len(prs.slides)}")
