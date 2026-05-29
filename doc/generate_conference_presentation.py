"""
MMT-RCA Conference / Workshop / Exposition Presentation Generator
Produces: MMT-RCA-Conference-Presentation.pptx

Audience : researchers, academics, industry professionals (technical)
Context  : 15–20 min conference talk or workshop demo
Goal     : present the platform as a research contribution
"""

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN

# ── Colour palette ───────────────────────────────────────────────────────────
BG       = RGBColor(0x0D, 0x14, 0x2B)   # main background
CARD     = RGBColor(0x18, 0x22, 0x3A)   # card fill
CARD2    = RGBColor(0x12, 0x1C, 0x32)   # alternate card
BLUE     = RGBColor(0x14, 0x8F, 0xFF)   # primary
CYAN     = RGBColor(0x00, 0xD8, 0xFF)   # secondary
GREEN    = RGBColor(0x00, 0xE0, 0x96)
ORANGE   = RGBColor(0xFF, 0x8C, 0x00)
RED      = RGBColor(0xFF, 0x4D, 0x6D)
WHITE    = RGBColor(0xFF, 0xFF, 0xFF)
SILVER   = RGBColor(0xB0, 0xBA, 0xCC)
YELLOW   = RGBColor(0xFF, 0xD6, 0x00)
GOLD     = RGBColor(0xFF, 0xBB, 0x33)

prs = Presentation()
prs.slide_width  = Inches(13.33)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]

# ── Helpers ──────────────────────────────────────────────────────────────────

def slide():
    s = prs.slides.add_slide(BLANK)
    f = s.background.fill
    f.solid(); f.fore_color.rgb = BG
    return s

def rect(s, x, y, w, h, fill=None, border=None, bw=0):
    sh = s.shapes.add_shape(1, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill: sh.fill.solid(); sh.fill.fore_color.rgb = fill
    else:    sh.fill.background()
    if border and bw:
        sh.line.color.rgb = border
        sh.line.width = Pt(bw)
    else:
        sh.line.fill.background()
    return sh

def t(s, text, x, y, w, h, sz=14, bold=False, color=WHITE,
      align=PP_ALIGN.LEFT, italic=False, wrap=True):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame; tf.word_wrap = wrap
    p = tf.paragraphs[0]; p.alignment = align
    r = p.add_run()
    r.text = text; r.font.size = Pt(sz)
    r.font.bold = bold; r.font.italic = italic
    r.font.color.rgb = color
    return tb

def multiline(s, lines, x, y, w, sz=13, leading=0.42):
    """lines: list of (text, color, bold) tuples"""
    for i, (text, color, bold) in enumerate(lines):
        t(s, text, x, y + i*leading, w, leading+0.05,
          sz=sz, color=color, bold=bold)

def h1(s, text, y=0.15, color=CYAN):
    t(s, text, 0.48, y, 12.4, 0.62, sz=30, bold=True, color=color)

def h2(s, text, y=0.15, color=CYAN):
    t(s, text, 0.48, y, 12.4, 0.52, sz=22, bold=True, color=color)

def rule(s, y, color=BLUE, x=0.48, w=12.37):
    rect(s, x, y, w, 0.035, fill=color)

def pill(s, text, x, y, w=1.8, h=0.38, fill=BLUE, tc=WHITE, sz=12, bold=True):
    rect(s, x, y, w, h, fill=fill)
    t(s, text, x+0.05, y+0.03, w-0.1, h-0.06, sz=sz, bold=bold,
      color=tc, align=PP_ALIGN.CENTER)

def tag(s, text, x=0.48, y=0.04, color=BLUE):
    rect(s, x, y, 2.8, 0.28, fill=color)
    t(s, text, x+0.06, y+0.02, 2.68, 0.24, sz=10, bold=True,
      color=BG)

def card(s, x, y, w, h, border=BLUE, bw=1.4, fill=CARD):
    rect(s, x, y, w, h, fill=fill, border=border, bw=bw)

def code(s, lines, x, y, w, h, sz=11):
    rect(s, x, y, w, h, fill=RGBColor(0x07,0x0C,0x1A), border=BLUE, bw=0.8)
    tb = s.shapes.add_textbox(Inches(x+0.14), Inches(y+0.1),
                               Inches(w-0.28), Inches(h-0.2))
    tf = tb.text_frame; tf.word_wrap = False
    first = True
    for line in lines.strip().split('\n'):
        if first: p = tf.paragraphs[0]; first = False
        else:     p = tf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        r = p.add_run(); r.text = line
        r.font.size = Pt(sz)
        r.font.color.rgb = RGBColor(0xA8,0xD8,0xFF)
        r.font.name = "Courier New"

def table(s, headers, rows, x, y, w, h, hfill=BLUE, row_colors=None):
    nc = len(headers); nr = len(rows)+1
    tbl = s.shapes.add_table(nr, nc,
                Inches(x), Inches(y), Inches(w), Inches(h)).table
    cw = Inches(w/nc)
    for c in range(nc): tbl.columns[c].width = cw

    def cf(cell, val, bg, fg=WHITE, bold=False, sz=12):
        cell.fill.solid(); cell.fill.fore_color.rgb = bg
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run(); r.text = val
        r.font.bold = bold; r.font.size = Pt(sz)
        r.font.color.rgb = fg

    for c, hd in enumerate(headers):
        cf(tbl.cell(0,c), hd, hfill, WHITE, bold=True, sz=13)
    alts = [CARD, CARD2]
    for r, row in enumerate(rows):
        fill = (row_colors[r] if row_colors else None) or alts[r%2]
        for c, val in enumerate(row):
            cf(tbl.cell(r+1,c), val, fill, WHITE, sz=12)

# ═══════════════════════════════════════════════════════════════════════════
# SLIDE 1 — TITLE
# ═══════════════════════════════════════════════════════════════════════════
s = slide()
# Top bar
rect(s, 0, 0, 13.33, 0.08, fill=BLUE)
# Bottom bar
rect(s, 0, 7.42, 13.33, 0.08, fill=BLUE)
# Left accent
rect(s, 0, 0.08, 0.08, 7.34, fill=CYAN)

t(s, "MMT-RCA", 0.35, 0.9, 12.5, 1.25, sz=80, bold=True, color=WHITE)
t(s, "Montimage Monitoring Tool — Root Cause Analysis",
  0.35, 2.2, 12.5, 0.65, sz=26, color=CYAN)
rule(s, 3.05)
t(s, "A Generic, Config-Driven Platform for Anomaly Detection and Root Cause Analysis\n"
     "in Complex Monitored Systems",
  0.35, 3.18, 12.5, 0.88, sz=18, color=SILVER, italic=True)

rect(s, 0.35, 4.3, 5.8, 0.55, fill=CARD, border=CYAN, bw=0.8)
t(s, "Projects: ENACT · PRECINCT · INDRA · AI4CYBER · PUZZLE · 5G-IoT",
  0.45, 4.36, 5.6, 0.44, sz=12, color=SILVER)

t(s, "Montimage  ·  vinh_hoa.la@montimage.com",
  0.35, 7.05, 9, 0.35, sz=13, color=SILVER, italic=True)
t(s, "2026", 11.8, 7.05, 1.4, 0.35, sz=13, color=SILVER,
  align=PP_ALIGN.RIGHT)

# ═══════════════════════════════════════════════════════════════════════════
# SLIDE 2 — MOTIVATION & PROBLEM
# ═══════════════════════════════════════════════════════════════════════════
s = slide()
tag(s, "01 / Motivation")
h1(s, "Problem Statement", y=0.35)
rule(s, 1.05)

# Left: the core question
card(s, 0.35, 1.2, 5.9, 5.95, border=CYAN, bw=1.5)
t(s, "The RCA Question", 0.55, 1.32, 5.5, 0.44, sz=16, bold=True, color=CYAN)
t(s, "When a complex system misbehaves,\nwhich observable metric\nchanged first — and why?",
  0.55, 1.85, 5.5, 1.1, sz=19, bold=True, color=WHITE)

rule(s, 3.1, CYAN, x=0.48, w=5.75)

t(s, "Target systems:", 0.55, 3.22, 5.5, 0.38, sz=13, bold=True, color=SILVER)
domains = [
    ("🌐", "Networks & 5G/IoT infrastructure"),
    ("🏭", "Industrial control systems (ICS/SCADA)"),
    ("🔒", "Cybersecurity event streams"),
    ("🖥", "Cloud & edge IT infrastructure"),
]
for i,(ic,lbl) in enumerate(domains):
    t(s, ic, 0.52, 3.68+i*0.55, 0.38, 0.5, sz=16)
    t(s, lbl, 0.95, 3.72+i*0.55, 5.1, 0.45, sz=13, color=WHITE)

# Right: key challenges
card(s, 6.45, 1.2, 6.5, 5.95, border=ORANGE, bw=1.5)
t(s, "Key Challenges", 6.65, 1.32, 6.1, 0.44, sz=16, bold=True, color=ORANGE)
challenges = [
    ("Heterogeneous data",
     "Metrics, logs, traffic — different formats,\nprotocols, time resolutions"),
    ("High dimensionality",
     "Hundreds of attributes; many redundant;\nnot all equally informative"),
    ("Novel incidents",
     "Unknown attack patterns not present\nin any prior training dataset"),
    ("Cascade failures",
     "Root cause originates upstream;\nonly symptoms are visible locally"),
    ("No universal solution",
     "Each monitored system has a unique\nbehavioural signature"),
]
for i,(title,desc) in enumerate(challenges):
    pill(s, title, 6.6, 1.82+i*0.88, 1.95, 0.42,
         fill=ORANGE, tc=BG, sz=11)
    t(s, desc, 8.65, 1.82+i*0.88, 4.15, 0.82, sz=12, color=WHITE)

t(s, "MMT-RCA addresses all five with a single, config-driven platform.",
  0.35, 7.12, 12.6, 0.35, sz=13, bold=True, color=CYAN,
  align=PP_ALIGN.CENTER)

# ═══════════════════════════════════════════════════════════════════════════
# SLIDE 3 — PRINCIPAL IDEA  (from Generic_RCA)
# ═══════════════════════════════════════════════════════════════════════════
s = slide()
tag(s, "02 / Principal Idea")
h1(s, "MMT-RCA — Principal Idea", y=0.35)
rule(s, 1.05)

t(s, "The system state can be characterised by a set of n attributes  S(a₀, a₁, …, aₙ) — a point in n-dimensional space.",
  0.35, 1.12, 12.6, 0.42, sz=15, color=SILVER, italic=True)

# Core concept: 3 columns
cols3 = [
    (CYAN,  "Observe",
     "Collect monitoring data from\nthe target system:\n\n• metrics · logs · traffic\n• via MQTT, Kafka, REST\n  or passive network probe",
     "Data Collector /\nAnalyser"),
    (ORANGE,"Compare",
     "Compare the system's current\nstate vector against a\nhistorical knowledge base:\n\n• Known incident fingerprints\n• Normal behaviour baseline\n• Using similarity metrics",
     "RCA Tool\n(Similarity Engine)"),
    (GREEN, "Explain",
     "Rank the most similar past\nincidents and declare the\nprobable root cause:\n\n• Root cause label\n• Confidence score\n• Mitigation actions",
     "Ranked Results\n+ LLM Narrative"),
]
for i,(c,title,body,label) in enumerate(cols3):
    x = 0.35 + i*4.3
    card(s, x, 1.65, 4.0, 4.0, border=c, bw=1.5)
    pill(s, title, x+0.15, 1.72, 1.8, 0.45, fill=c, tc=BG, sz=13)
    t(s, body, x+0.15, 2.26, 3.7, 3.2, sz=13, color=WHITE)
    pill(s, label, x+0.15, 5.35, 3.7, 0.58,
         fill=RGBColor(0x0A,0x0E,0x1F), tc=c, sz=12, bold=False)

# Arrows
for ax in [4.38, 8.68]:
    t(s, "▶", ax, 3.4, 0.38, 0.5, sz=22, bold=True, color=BLUE,
      align=PP_ALIGN.CENTER)

# Two modes bottom banner
rect(s, 0.35, 6.08, 12.6, 1.0, fill=CARD, border=BLUE, bw=1)
t(s, "Two learning modes:", 0.55, 6.16, 3.2, 0.38, sz=13, bold=True, color=BLUE)
t(s, "ACTIVE  —  Montimage injects known incidents; system records the fingerprint during the event",
  3.85, 6.16, 5.3, 0.38, sz=12, color=WHITE)
t(s, "PASSIVE  —  Historical IDS/SIEM records are imported to seed the knowledge base",
  3.85, 6.62, 5.3, 0.38, sz=12, color=WHITE)
pill(s, "ACTIVE",  0.52, 6.12, 1.1, 0.38, fill=ORANGE, tc=BG, sz=11)
pill(s, "PASSIVE", 0.52, 6.58, 1.1, 0.38, fill=BLUE,   tc=WHITE, sz=11)

# ═══════════════════════════════════════════════════════════════════════════
# SLIDE 4 — RELATED WORK & CONTRIBUTION
# ═══════════════════════════════════════════════════════════════════════════
s = slide()
tag(s, "03 / Contribution")
h1(s, "Related Work & Contributions", y=0.35)
rule(s, 1.05)

# Left: prior work
card(s, 0.35, 1.2, 5.9, 5.95, border=SILVER, bw=1)
t(s, "Prior Work — Per-Project Implementations",
  0.55, 1.3, 5.5, 0.44, sz=14, bold=True, color=SILVER)
prior = [
    ("ENACT (2021)",     "IoT DevOps — first RCA prototype;\nMQTT-based, similarity-only"),
    ("PRECINCT (2023)",  "Cyber-physical security — Node-RED GUI;\nDocker-deployed, MQTT ingestion"),
    ("AI4TRIAGE",        "Cybersecurity triage — KNN, MITRE ATT&CK,\nKafka/NATS ingestion, STIX reporting"),
    ("INDRA (2022)",     "Cross-border incident response — TLS MQTT,\nreport forwarding"),
    ("Limitation",       "Each project = a new codebase.\n69 scripts, 5× duplicated adapters,\nno generic reuse."),
]
for i,(label,desc) in enumerate(prior):
    c = RED if label=="Limitation" else SILVER
    pill(s, label, 0.5, 1.82+i*0.88, 1.55, 0.42, fill=CARD2, tc=c, sz=11)
    t(s, desc, 2.18, 1.82+i*0.88, 3.95, 0.82, sz=12, color=WHITE)

# Right: our contributions
card(s, 6.45, 1.2, 6.5, 5.95, border=CYAN, bw=1.8)
t(s, "MMT-RCA Contributions",
  6.65, 1.3, 6.1, 0.44, sz=14, bold=True, color=CYAN)
contribs = [
    (CYAN,  "Generic platform",
     "One codebase for all domains;\nclient integration via config file only"),
    (BLUE,  "Config-driven adapters",
     "MQTT · Kafka · Redis · HTTP · Syslog\n· MMT-Probe — zero code per client"),
    (ORANGE,"Multi-method detection",
     "Z-score + Isolation Forest +\nadjusted cosine similarity — combined"),
    (GREEN, "On-premise LLM",
     "Ollama + llama3.2: human-readable\nroot cause narrative, no cloud dependency"),
    (YELLOW,"Persistent knowledge base",
     "PostgreSQL + TimescaleDB + pgvector;\nlearning sessions with normalization"),
    (CYAN,  "Docker Compose deploy",
     "Full stack in one command;\nHybrid on-prem / cloud support"),
]
for i,(c,title,desc) in enumerate(contribs):
    t(s, "✦", 6.6, 1.82+i*0.8, 0.35, 0.45, sz=14, color=c, bold=True)
    t(s, title, 6.98, 1.82+i*0.8, 1.75, 0.42, sz=13, bold=True, color=c)
    t(s, desc, 8.78, 1.82+i*0.8, 4.05, 0.72, sz=12, color=WHITE)

# ═══════════════════════════════════════════════════════════════════════════
# SLIDE 5 — ARCHITECTURE
# ═══════════════════════════════════════════════════════════════════════════
s = slide()
tag(s, "04 / Architecture")
h1(s, "Platform Architecture", y=0.35)
rule(s, 1.05)

# Data sources (far left)
card(s, 0.25, 1.2, 1.85, 5.95, border=ORANGE, bw=1.2)
t(s, "Data\nSources", 0.32, 1.28, 1.7, 0.55, sz=12, bold=True, color=ORANGE,
  align=PP_ALIGN.CENTER)
srcs = ["MQTT","Kafka","Redis","HTTP","Syslog","MMT-Probe"]
for i,src in enumerate(srcs):
    rect(s, 0.32, 1.92+i*0.72, 1.62, 0.55,
         fill=RGBColor(0x2A,0x18,0x00), border=ORANGE, bw=0.6)
    t(s, src, 0.35, 1.97+i*0.72, 1.55, 0.44, sz=12,
      color=ORANGE, align=PP_ALIGN.CENTER)

# Arrow
t(s, "→", 2.15, 3.9, 0.38, 0.5, sz=22, bold=True, color=BLUE,
  align=PP_ALIGN.CENTER)

# Collector
card(s, 2.58, 2.2, 1.95, 3.95, border=BLUE, bw=1.4)
t(s, "Collector", 2.65, 2.28, 1.8, 0.38, sz=13, bold=True,
  color=BLUE, align=PP_ALIGN.CENTER)
rule(s, 2.72, BLUE, x=2.62, w=1.87)
for i,lbl in enumerate(["TypeScript","Config-driven","Feature map","Windowed agg."]):
    t(s, lbl, 2.65, 2.82+i*0.72, 1.8, 0.65, sz=11, color=WHITE,
      align=PP_ALIGN.CENTER)

# Arrow
t(s, "→", 4.58, 3.9, 0.38, 0.5, sz=22, bold=True, color=BLUE,
  align=PP_ALIGN.CENTER)

# Analysis service (centre, tallest)
card(s, 5.0, 1.2, 3.2, 5.95, border=CYAN, bw=1.8,
     fill=RGBColor(0x08,0x18,0x2E))
t(s, "Analysis Service", 5.1, 1.28, 3.0, 0.42, sz=14, bold=True,
  color=CYAN, align=PP_ALIGN.CENTER)
rule(s, 1.76, CYAN, x=5.04, w=3.12)
layers = [
    (ORANGE, "Normalize"),
    (BLUE,   "Z-Score / Isolation Forest"),
    (CYAN,   "Similarity Search (cosine)"),
    (YELLOW, "Evidence Fusion"),
    (GREEN,  "LLM Synthesis (Ollama)"),
]
for i,(c,lbl) in enumerate(layers):
    rect(s, 5.1, 1.88+i*0.88, 2.98, 0.72, fill=CARD, border=c, bw=0.8)
    t(s, lbl, 5.15, 1.94+i*0.88, 2.88, 0.58, sz=12,
      bold=True, color=c, align=PP_ALIGN.CENTER)

# Arrow
t(s, "→", 8.25, 3.9, 0.38, 0.5, sz=22, bold=True, color=BLUE,
  align=PP_ALIGN.CENTER)

# Storage
card(s, 8.68, 1.2, 2.15, 2.85, border=BLUE, bw=1.2)
t(s, "Storage", 8.75, 1.28, 2.0, 0.38, sz=13, bold=True,
  color=BLUE, align=PP_ALIGN.CENTER)
for i,(lbl,c) in enumerate([
    ("PostgreSQL\n+ TimescaleDB", BLUE),
    ("pgvector", CYAN),
    ("Redis", ORANGE),
]):
    rect(s, 8.75, 1.72+i*0.72, 2.0, 0.58, fill=CARD2, border=c, bw=0.6)
    t(s, lbl, 8.8, 1.76+i*0.72, 1.9, 0.48, sz=11,
      color=c, align=PP_ALIGN.CENTER)

# Outputs
card(s, 8.68, 4.2, 2.15, 2.95, border=GREEN, bw=1.2)
t(s, "Outputs", 8.75, 4.28, 2.0, 0.38, sz=13, bold=True,
  color=GREEN, align=PP_ALIGN.CENTER)
for i,(lbl,c) in enumerate([
    ("REST API\n+ WebSocket", GREEN),
    ("Web GUI", CYAN),
    ("Webhook/MQTT", ORANGE),
]):
    rect(s, 8.75, 4.72+i*0.72, 2.0, 0.58, fill=CARD2, border=c, bw=0.6)
    t(s, lbl, 8.8, 4.76+i*0.72, 1.9, 0.48, sz=11,
      color=c, align=PP_ALIGN.CENTER)

# Far right: API / GUI
card(s, 11.0, 1.2, 2.0, 5.95, border=GREEN, bw=1.2)
t(s, "API /\nGUI", 11.08, 1.28, 1.85, 0.62, sz=13, bold=True,
  color=GREEN, align=PP_ALIGN.CENTER)
for i,(lbl,c) in enumerate([
    ("Live feed\nWebSocket", GREEN),
    ("Incident\ninvestigation", CYAN),
    ("KB editor\n(learning)", ORANGE),
    ("SHAP charts\n+ causal graph", YELLOW),
]):
    rect(s, 11.05, 1.98+i*1.1, 1.85, 0.95, fill=CARD2, border=c, bw=0.6)
    t(s, lbl, 11.08, 2.04+i*1.1, 1.78, 0.82, sz=11,
      color=c, align=PP_ALIGN.CENTER)

# ═══════════════════════════════════════════════════════════════════════════
# SLIDE 6 — CONFIG-DRIVEN INTEGRATION
# ═══════════════════════════════════════════════════════════════════════════
s = slide()
tag(s, "05 / Integration")
h1(s, "Config-Driven Integration — Zero Code per Client", y=0.35)
rule(s, 1.05)

t(s, "New client = new YAML file. The platform code does not change.",
  0.48, 1.12, 12.4, 0.38, sz=15, color=SILVER, italic=True)

code(s, """\
# mmt-rca.yml  ← partner fills in this file, nothing else

project: precinct-ll1

inputs:
  - name: iot_gateways
    adapter: mqtt                       # mqtt | kafka | redis | http | mmt-probe
    broker: "mqtt.client-site.com:1883"
    topics:
      - "109/101/+/+/500/+/101/#"       # hardware metrics per gateway
      - "109/100/+/+/500/+/101/#"       # network metrics per gateway
    feature_map:                        # JSONPath  →  attribute name
      "$.Nodes[0].SA[0].Resources.5700": "cpu"
      "$.Nodes[0].SA[1].Resources.5700": "ram"
      "$.Nodes[0].SA[6].Resources.5700": "ms_delay"
    group_by: "$.Root.Gateway"          # one observation per gateway per message

monitoring:
  similarity_threshold: 0.75           # above this  →  KNOWN event
  anomaly_threshold:    0.60           # Isolation Forest threshold
  top_k: 5                             # top-k KB matches returned

outputs:
  - type: websocket                     # real-time push to GUI
  - type: mqtt
    broker: "mqtt.client-site.com:1883"
    topic:  "mmt-rca/alerts"
""", 0.35, 1.58, 8.1, 5.7, sz=12)

# Annotations right
ann = [
    (ORANGE, "adapter",         "Protocol plug-in\nAny of:\nmqtt · kafka · redis\nhttp · otlp · syslog\nmmt-probe"),
    (BLUE,   "feature_map",     "JSONPath → attribute\nWorks with any\ndata schema;\nno transformation\nneeded in source"),
    (CYAN,   "monitoring",      "Detection thresholds\ntunable per client"),
    (GREEN,  "outputs",         "Send alerts to any\ncombination of:\nWebSocket · MQTT\nWebhook · file"),
]
card(s, 8.6, 1.58, 4.6, 5.7, border=CYAN, bw=1)
for i,(c,label,desc) in enumerate(ann):
    pill(s, label, 8.72, 1.72+i*1.3, 1.65, 0.42, fill=CARD2, tc=c, sz=11)
    t(s, desc, 8.72, 2.2+i*1.3, 4.35, 0.95, sz=12, color=WHITE)

# ═══════════════════════════════════════════════════════════════════════════
# SLIDE 7 — TWO-PHASE METHODOLOGY
# ═══════════════════════════════════════════════════════════════════════════
s = slide()
tag(s, "06 / Methodology")
h1(s, "Two-Phase Methodology", y=0.35)
rule(s, 1.05)

# Phase 1
card(s, 0.35, 1.15, 6.1, 6.0, border=ORANGE, bw=2)
pill(s, "PHASE 1 — KNOWLEDGE ACQUISITION", 0.48, 1.22, 5.85, 0.55,
     fill=ORANGE, tc=BG, sz=13)
t(s, "Source: ENACT Chapter 8 / Generic_RCA methodology",
  0.52, 1.85, 5.7, 0.35, sz=11, color=SILVER, italic=True)

p1steps = [
    (ORANGE, "System",       "Metrics · Logs · Traffic collected\nby monitoring tool (MMT-Probe / adapters)"),
    (BLUE,   "Events",       "Actively inject or passively detect\nknown incident types"),
    (CYAN,   "Gather",       "Extract raw attribute vectors\nfor each incident window"),
    (CYAN,   "Process",      "Selection · Normalisation\nDimension reduction"),
    (GREEN,  "Knowledge Base","[Events · Symptoms · Root-causes\nImpacts · Mitigation actions]"),
]
for i,(c,label,desc) in enumerate(p1steps):
    pill(s, label, 0.48, 2.28+i*0.82, 1.2, 0.42, fill=c, tc=BG, sz=11)
    t(s, desc, 1.78, 2.28+i*0.82, 4.5, 0.75, sz=12, color=WHITE)

# Phase 2
card(s, 6.65, 1.15, 6.3, 6.0, border=CYAN, bw=2)
pill(s, "PHASE 2 — REAL-TIME MONITORING", 6.78, 1.22, 6.05, 0.55,
     fill=CYAN, tc=BG, sz=13)
t(s, "Continuous loop — new data triggers analysis",
  6.82, 1.85, 5.9, 0.35, sz=11, color=SILVER, italic=True)

p2steps = [
    (ORANGE, "New Data",     "Incoming metrics/logs/traffic\nfrom monitored system"),
    (BLUE,   "Normalize",    "Apply learning-phase statistics\n(mean · stdev · min/max per attr)"),
    (CYAN,   "Detect",       "Z-score + Isolation Forest\nanomaly score for each observation"),
    (CYAN,   "Search KB",    "ANN similarity search\n(adjusted cosine vs KB entries)"),
    (YELLOW, "Fuse",         "Weight & combine detector scores\n+ KB similarity score"),
    (GREEN,  "Report",       "LLM generates root cause narrative\n+ confidence + mitigation actions"),
]
for i,(c,label,desc) in enumerate(p2steps):
    pill(s, label, 6.82, 2.28+i*0.77, 1.2, 0.42, fill=c, tc=BG, sz=11)
    t(s, desc, 8.12, 2.28+i*0.77, 4.65, 0.7, sz=12, color=WHITE)

# Update arrow (KB update from phase 2 back to 1)
t(s, "KB update ↑", 5.88, 4.8, 0.78, 0.55, sz=10, color=GOLD,
  bold=True, align=PP_ALIGN.CENTER)

# ═══════════════════════════════════════════════════════════════════════════
# SLIDE 8 — MULTI-METHOD RCA
# ═══════════════════════════════════════════════════════════════════════════
s = slide()
tag(s, "07 / Multi-Method RCA")
h1(s, "Multi-Method Detection & Root Cause Analysis", y=0.35)
rule(s, 1.05)

t(s, "Four complementary methods run in parallel — evidence fused into a single weighted score.",
  0.48, 1.12, 12.4, 0.38, sz=15, color=SILVER, italic=True)

methods = [
    (ORANGE, "Statistical\n(Z-Score)",
     "• Per-attribute mean ± k·σ\n  from normal baseline\n• Flags univariate spikes\n• No training required\n• Always on",
     "Fast detection of\nindividual metric\ndeviations",
     "anomaly if |z| > 3.0"),
    (BLUE,   "Isolation Forest\n(Unsupervised ML)",
     "• Trains on normal-period\n  observations\n• Multivariate anomaly\n  score [0–1]\n• Detects correlated\n  deviations",
     "Multivariate patterns,\nno labels needed",
     "sklearn decision_\nfunction → score"),
    (CYAN,   "KB Similarity\n(Adjusted Cosine)",
     "• Normalized feature\n  vector vs KB entries\n• Returns top-k matches\n  with similarity score\n• SHAP attribution per\n  attribute",
     "Known event types\nwith root cause labels",
     "1 - cosine(a - μ,\nb - μ) ∈ [0, 1]"),
    (GREEN,  "LLM Synthesis\n(Ollama / llama3.2)",
     "• Structured evidence\n  prompt → JSON output\n• root_cause · confidence\n  · evidence · actions\n• On-premise, no API\n  key required",
     "Novel events, natural\nlanguage explanation",
     "One call at a time\n(semaphore-gated)"),
]

for i,(c,name,details,use_case,mechanism) in enumerate(methods):
    x = 0.35 + i*3.22
    card(s, x, 1.58, 3.08, 5.58, border=c, bw=1.5)
    t(s, name, x+0.12, 1.65, 2.85, 0.62, sz=15,
      bold=True, color=c, align=PP_ALIGN.CENTER)
    rule(s, 2.38, c, x=x+0.1, w=2.88)
    t(s, details, x+0.12, 2.45, 2.85, 2.6, sz=12, color=WHITE)
    rule(s, 5.1, c, x=x+0.1, w=2.88)
    t(s, "Best for:", x+0.12, 5.17, 2.85, 0.3, sz=10, color=SILVER, italic=True)
    t(s, use_case, x+0.12, 5.5, 2.85, 0.5, sz=12, color=c, bold=True)
    t(s, mechanism, x+0.12, 6.05, 2.85, 0.42, sz=10, color=SILVER)

# Bottom: weights
rect(s, 0.35, 7.1, 12.6, 0.38, fill=CARD, border=BLUE, bw=0.6)
t(s, "Evidence fusion weights:  Z-Score × 0.4  +  Isolation Forest × 0.6  →  overall anomaly score"
     "   |   if best_similarity > 0.75  →  event_type = KNOWN",
  0.48, 7.15, 12.4, 0.28, sz=11, color=SILVER)

# ═══════════════════════════════════════════════════════════════════════════
# SLIDE 9 — LLM EXPLANATION
# ═══════════════════════════════════════════════════════════════════════════
s = slide()
tag(s, "08 / LLM Synthesis")
h1(s, "On-Premise LLM Root Cause Explanation", y=0.35)
rule(s, 1.05)

# Left: how it works
card(s, 0.35, 1.15, 5.7, 5.95, border=GREEN, bw=1.5)
t(s, "Pipeline", 0.55, 1.25, 5.3, 0.38, sz=14, bold=True, color=GREEN)

pipeline = [
    (ORANGE, "Detect",    "Anomaly detectors flag an event"),
    (BLUE,   "Search",    "Similarity engine finds top-k KB matches"),
    (CYAN,   "Attribute", "SHAP computes per-attribute contribution"),
    (YELLOW, "Build",     "PromptBuilder assembles structured context:\n"
                          "z-scores · SHAP values · KB match · timestamp"),
    (GREEN,  "Generate",  "Ollama / llama3.2 generates structured JSON:\n"
                          "root_cause · confidence · evidence · actions"),
    (BLUE,   "Persist",   "Narrative written to DB asynchronously\n"
                          "(DB connection released before LLM call)"),
]
for i,(c,label,desc) in enumerate(pipeline):
    pill(s, label, 0.48, 1.72+i*0.72, 1.0, 0.42, fill=c, tc=BG, sz=11)
    t(s, desc, 1.58, 1.72+i*0.72, 4.35, 0.65, sz=12, color=WHITE)

# Centre: model table
card(s, 6.2, 1.15, 3.6, 2.95, border=CYAN, bw=1)
t(s, "Supported models (Ollama)", 6.38, 1.25, 3.35, 0.38,
  sz=13, bold=True, color=CYAN)
table(s,
      ["Model", "Size", "Speed"],
      [("llama3.2:latest","2.0 GB","~3s  ✓"),
       ("llama3.1:8b",    "4.7 GB","~5s"),
       ("mistral:7b",     "4.1 GB","~5s"),
       ("phi3:mini",      "2.3 GB","~2s")],
      6.25, 1.68, 3.5, 2.35, hfill=CYAN)

# Centre: example output
card(s, 6.2, 4.25, 3.6, 2.85, border=GREEN, bw=1)
t(s, "Example JSON output", 6.38, 4.35, 3.35, 0.38,
  sz=13, bold=True, color=GREEN)
code(s, """\
{
 "root_cause": "DoS — connection flood",
 "confidence": "HIGH",
 "evidence":   ["nb_conn 7× normal",
                "recv_rate near zero"],
 "actions":    ["Block source IPs",
                "Scale broker capacity"]
}""", 6.25, 4.78, 3.5, 2.2, sz=10)

# Right: key design decisions
card(s, 10.0, 1.15, 3.15, 5.95, border=BLUE, bw=1.2)
t(s, "Design Decisions", 10.18, 1.25, 2.85, 0.38,
  sz=13, bold=True, color=BLUE)
decisions = [
    (GREEN,  "On-prem only",
     "No cloud API calls;\ndata stays on-site;\nOllama runs locally"),
    (ORANGE, "Semaphore gate",
     "Only 1 LLM call at a time;\nprevents Ollama queue\nbuild-up under load"),
    (CYAN,   "Async background",
     "LLM fires after DB\nconnection released;\nno pool exhaustion"),
    (YELLOW, "Graceful fallback",
     "If Ollama unavailable:\nempty narrative returned;\ndetection still works"),
]
for i,(c,title,desc) in enumerate(decisions):
    t(s, "●", 10.05, 1.72+i*1.08, 0.3, 0.38, sz=14, color=c, bold=True)
    t(s, title, 10.38, 1.72+i*1.08, 2.65, 0.38, sz=12, bold=True, color=c)
    t(s, desc, 10.38, 2.12+i*1.08, 2.65, 0.68, sz=11, color=WHITE)

# ═══════════════════════════════════════════════════════════════════════════
# SLIDE 10 — TECH STACK
# ═══════════════════════════════════════════════════════════════════════════
s = slide()
tag(s, "09 / Tech Stack")
h1(s, "Technology Stack", y=0.35)
rule(s, 1.05)

rows = [
    ("Collector",             "TypeScript + Node.js",
     "Protocol adapters (MQTT/Kafka/Redis);\nconfig-driven JSONPath feature extractor"),
    ("Analysis Engine",       "Python 3.11 + FastAPI",
     "scipy · scikit-learn (IsolationForest) · SHAP · numpy;\nasync DB access via SQLAlchemy + asyncpg"),
    ("LLM Inference",         "Ollama + llama3.2 / llama3.1",
     "On-premise; structured JSON prompts;\nsemaphore-gated, async background task"),
    ("Primary Database",      "PostgreSQL 16 + TimescaleDB",
     "Time-series hypertables (raw_obs, detected_events);\nautomatic compression & partitioning"),
    ("Vector Similarity",     "pgvector extension",
     "HNSW index (cosine); SQL-native ANN search;\nno separate vector DB required"),
    ("Cache / Pub-Sub",       "Redis 7",
     "WebSocket push for real-time GUI;\nsimilarity result cache"),
    ("MQTT Broker",           "Eclipse Mosquitto 2",
     "Lightweight broker for IoT / local testing;\nTLS-capable"),
    ("Deployment",            "Docker Compose → Helm / K8s",
     "One-command stack; profiles for GPU;\nHybrid on-prem / cloud"),
]

hdr_y = 1.12
rect(s, 0.35, hdr_y, 3.55, 0.38, fill=BLUE)
t(s, "Component", 0.45, hdr_y+0.04, 3.35, 0.28, sz=12, bold=True, color=WHITE)
rect(s, 3.93, hdr_y, 3.1, 0.38, fill=BLUE)
t(s, "Technology", 4.0, hdr_y+0.04, 2.95, 0.28, sz=12, bold=True, color=WHITE)
rect(s, 7.06, hdr_y, 6.0, 0.38, fill=BLUE)
t(s, "Responsibility / Notes", 7.14, hdr_y+0.04, 5.85, 0.28, sz=12, bold=True, color=WHITE)

colors_l = [ORANGE, BLUE, GREEN, CYAN, CYAN, ORANGE, BLUE, GREEN]
for i,(comp,tech,why) in enumerate(rows):
    y = 1.55 + i*0.72
    bg = CARD if i%2==0 else CARD2
    c  = colors_l[i]
    rect(s, 0.35, y, 3.55, 0.65, fill=bg, border=c, bw=0.6)
    t(s, comp, 0.45, y+0.1, 3.35, 0.48, sz=12, bold=True, color=c)
    rect(s, 3.93, y, 3.1, 0.65, fill=bg)
    t(s, tech, 4.0, y+0.1, 2.95, 0.48, sz=12, color=YELLOW)
    rect(s, 7.06, y, 6.0, 0.65, fill=bg)
    t(s, why, 7.14, y+0.1, 5.85, 0.48, sz=11, color=WHITE)

# ═══════════════════════════════════════════════════════════════════════════
# SLIDE 11 — EVALUATION / DEMO RESULTS
# ═══════════════════════════════════════════════════════════════════════════
s = slide()
tag(s, "10 / Evaluation")
h1(s, "Experimental Results — 5 Simulated Scenarios", y=0.35)
rule(s, 1.05)

t(s, "Setup: 3 MQTT-publishing devices · 5 scenarios · 60s recording per scenario · Ollama llama3.2:latest",
  0.48, 1.12, 12.4, 0.38, sz=14, color=SILVER, italic=True)

table(s,
    ["Scenario", "Injected behaviour", "Detection", "Anomaly score", "Best KB match", "Similarity"],
    [("Normal operation",        "Baseline — all in range",     "✔ NORMAL",  "0.00",  "—",                              "—"),
     ("DoS attack",              "Connection flood (×7 normal)","✔ KNOWN",   "0.793", "DoS — connection flood",         "1.000"),
     ("Malware (C2 beacon)",     "Elevated CPU, stealthy traffic","✔ KNOWN", "0.772", "Malware — C2 beacon",            "0.961"),
     ("Network congestion",      "Upstream link failure",       "✔ KNOWN",   "0.781", "Network congestion",             "0.931"),
     ("Resource exhaustion",     "Memory leak (CPU 97%, RAM 3%)","✔ KNOWN",  "0.768", "Resource exhaustion",            "0.978"),
    ],
    0.35, 1.58, 12.6, 3.25, hfill=BLUE,
    row_colors=[
        RGBColor(0x0D,0x2A,0x1A),
        RGBColor(0x2A,0x0D,0x0D),
        RGBColor(0x2A,0x1A,0x0D),
        RGBColor(0x1A,0x1A,0x00),
        RGBColor(0x2A,0x0D,0x0D),
    ])

# LLM example
rect(s, 0.35, 4.95, 8.0, 2.18, fill=RGBColor(0x07,0x10,0x22),
     border=GREEN, bw=1.5)
t(s, "Example LLM output — DoS scenario:", 0.52, 5.04, 7.7, 0.35,
  sz=12, bold=True, color=GREEN)
t(s, "Root cause:", 0.52, 5.48, 1.8, 0.32, sz=11, color=SILVER)
t(s, '"The system is experiencing a connection flood due to a DoS attack."',
  2.38, 5.48, 5.8, 0.35, sz=12, bold=True, color=WHITE)
pill(s, "Confidence: HIGH", 2.38, 5.48, 1.9, 0.35, fill=GREEN, tc=BG, sz=10)
t(s, "Actions:", 0.52, 5.92, 1.8, 0.32, sz=11, color=SILVER)
t(s, "Block source IPs  ·  Scale MQTT broker  ·  Check upstream BGP",
  2.38, 5.92, 5.8, 0.35, sz=12, color=CYAN)
t(s, "Response time:", 0.52, 6.38, 1.8, 0.32, sz=11, color=SILVER)
t(s, "< 5 seconds from incident start to full RCA report",
  2.38, 6.38, 5.8, 0.35, sz=12, bold=True, color=ORANGE)

# Key metrics right
card(s, 8.5, 4.95, 4.45, 2.18, border=CYAN, bw=1)
t(s, "Key metrics", 8.68, 5.04, 4.15, 0.35, sz=13, bold=True, color=CYAN)
kpi = [
    ("Detection accuracy", "100%  (5/5 scenarios correct)"),
    ("Similarity (KNOWN)", "0.93–1.00  (all above 0.75 threshold)"),
    ("Response latency",   "< 5 s  incident → report"),
    ("Setup time",         "~2 h  (connect + 5 learning sessions)"),
]
for i,(k,v) in enumerate(kpi):
    t(s, k + ":", 8.62, 5.48+i*0.38, 2.3, 0.34, sz=11, color=SILVER)
    t(s, v, 11.0, 5.48+i*0.38, 1.82, 0.34, sz=11, bold=True,
      color=GREEN, align=PP_ALIGN.RIGHT)

# ═══════════════════════════════════════════════════════════════════════════
# SLIDE 12 — CONCLUSION & FUTURE WORK
# ═══════════════════════════════════════════════════════════════════════════
s = slide()
tag(s, "11 / Conclusion")
h1(s, "Conclusion & Future Work", y=0.35)
rule(s, 1.05)

# Contributions summary
card(s, 0.35, 1.15, 6.0, 5.95, border=CYAN, bw=1.5)
t(s, "Summary of Contributions", 0.55, 1.25, 5.6, 0.42,
  sz=15, bold=True, color=CYAN)
contribs = [
    (CYAN,   "Generic platform",
     "Config-driven; works with any monitored\ndomain — network, ICS, security, IT"),
    (ORANGE, "Multi-method detection",
     "Z-score + Isolation Forest + adjusted cosine\nsimilarity — fused into one confidence score"),
    (GREEN,  "On-premise LLM",
     "Ollama + llama3.2 generates human-readable\nroot cause report; no cloud dependency"),
    (BLUE,   "Two-phase methodology",
     "Active / passive knowledge acquisition;\nnormalised feature vectors for fair comparison"),
    (YELLOW, "Validated on 5 scenarios",
     "100% detection accuracy; similarity 0.93–1.0;\nresponse time < 5 seconds"),
]
for i,(c,title,desc) in enumerate(contribs):
    t(s, "✦", 0.48, 1.75+i*0.88, 0.32, 0.42, sz=15, color=c, bold=True)
    t(s, title, 0.82, 1.75+i*0.88, 2.1, 0.42, sz=13, bold=True, color=c)
    t(s, desc, 2.98, 1.75+i*0.88, 3.2, 0.75, sz=12, color=WHITE)

# Future work
card(s, 6.55, 1.15, 6.4, 5.95, border=ORANGE, bw=1.5)
t(s, "Future Work", 6.75, 1.25, 6.0, 0.42, sz=15, bold=True, color=ORANGE)
future = [
    (ORANGE,"Causal discovery",
     "Granger causality + PC algorithm to learn\ncausal DAG of the monitored system;\ntrace cascade failures to origin node"),
    (BLUE,  "FAISS ANN at scale",
     "Replace pgvector with FAISS for KB\nbases exceeding 1M entries;\nsub-millisecond similarity search"),
    (YELLOW,"Anomaly Transformer",
     "State-of-the-art time-series anomaly\ndetection (attention-based);\nreplaces Isolation Forest for drift"),
    (GREEN, "Active learning",
     "Analyst feedback (confirm / reject RCA)\nretrains detectors online;\nknowledge base improves over time"),
    (CYAN,  "MITRE ATT&CK / STIX",
     "Map detected incidents to ATT&CK\ntechniques; generate STIX 2.1 bundles\nfor threat-intelligence sharing"),
]
for i,(c,title,desc) in enumerate(future):
    t(s, "▶", 6.68, 1.75+i*0.88, 0.32, 0.42, sz=13, color=c, bold=True)
    t(s, title, 7.02, 1.75+i*0.88, 1.75, 0.42, sz=12, bold=True, color=c)
    t(s, desc, 8.82, 1.75+i*0.88, 4.0, 0.75, sz=12, color=WHITE)

t(s, "Prototype available:  ~/Montimage/mmt-rca/  ·  docker compose up  →  full stack in 2 minutes",
  0.35, 7.1, 12.6, 0.38, sz=12, bold=True, color=CYAN,
  align=PP_ALIGN.CENTER)

# ═══════════════════════════════════════════════════════════════════════════
# SLIDE 13 — Q&A / CONTACT
# ═══════════════════════════════════════════════════════════════════════════
s = slide()
rect(s, 0, 0, 13.33, 0.08, fill=BLUE)
rect(s, 0, 7.42, 13.33, 0.08, fill=BLUE)
rect(s, 0, 0.08, 0.08, 7.34, fill=CYAN)

t(s, "Thank You", 0.35, 1.2, 12.5, 0.9, sz=70, bold=True, color=WHITE)
t(s, "Questions & Discussion", 0.35, 2.2, 12.5, 0.55,
  sz=26, color=CYAN)
rule(s, 2.95)

t(s, "MMT-RCA is open for collaboration and integration.",
  0.35, 3.1, 12.5, 0.45, sz=18, color=SILVER, italic=True)

contact = [
    ("Contact",      "vinh_hoa.la@montimage.com"),
    ("Institution",  "Montimage  ·  montimage.com"),
    ("Projects",     "ENACT · PRECINCT · INDRA · AI4CYBER · PUZZLE"),
    ("Repository",   "~/Montimage/mmt-rca/  (Docker Compose)"),
    ("API docs",     "http://localhost:8000/docs"),
    ("Demo panel",   "http://localhost:8001"),
]
for i,(k,v) in enumerate(contact):
    col = i % 2; row = i // 2
    x = 0.35 + col*6.5; y = 3.72 + row*0.82
    t(s, k+":", x, y, 2.2, 0.38, sz=14, color=SILVER)
    t(s, v, x+2.25, y, 3.95, 0.38, sz=14, bold=True, color=CYAN)

# ═══════════════════════════════════════════════════════════════════════════
# Save
# ═══════════════════════════════════════════════════════════════════════════
import os
out = os.path.join(os.path.dirname(__file__), "MMT-RCA-Conference-Presentation.pptx")
prs.save(out)
print(f"Saved: {out}")
print(f"Slides: {len(prs.slides)}")
