"""Build submission PDFs: Agency proposal (half page) and Agency plan (with workflow diagram). Usage: python scripts/build_docs.py"""
import io, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
from ecogrid.agency import DEFS
from ecogrid.config import ROLES
D = pathlib.Path(__file__).resolve().parents[1] / "docs"; st = getSampleStyleSheet()

def diagram():
    fig, ax = plt.subplots(figsize=(10, 4.2)); ax.axis("off"); ax.set_xlim(0, 10); ax.set_ylim(0, 4.2)
    def box(x, y, w, t, c):
        ax.add_patch(FancyBboxPatch((x, y), w, .5, boxstyle="round,pad=.03", fc=c, ec="none")); ax.text(x + w / 2, y + .25, t, ha="center", va="center", color="white", fontsize=8, weight="bold")
    def arrow(x1, y1, x2, y2): ax.annotate("", (x2, y2), (x1, y1), arrowprops=dict(arrowstyle="->", color="#555"))
    box(4, 3.6, 2, "BOSS (dashboard / chat)", "#1F2A24"); box(4, 2.8, 2, "ATLAS (PM)", "#0B3D2E"); arrow(5, 3.6, 5, 3.3)
    box(.2, 1.9, 1.6, "PULSE", "#10B981"); arrow(4.2, 2.8, 1, 2.45)
    for x, n in ((2.4, "SENTINEL"), (4.2, "ORACLE"), (6, "CARBON")): box(x, 1.2, 1.6, n, "#10B981"); arrow(1, 1.9, x + .8, 1.75)
    box(2.4, .4, 1.6, "ECONOVA", "#10B981"); box(4.2, .4, 1.6, "OPTIMA", "#10B981"); box(6.6, .4, 1.6, "VISION", "#10B981")
    arrow(5, 1.2, 3.2, .95); arrow(3.2, .65, 4.2, .65); arrow(5.8, .65, 6.6, .65); arrow(6.8, 1.2, 7.2, .95)
    box(8.2, 2.8, 1.7, "Sheets + Email", "#555"); arrow(6, 3.05, 8.2, 3.05); arrow(8.2, .65, 9, 2.8)
    b = io.BytesIO(); fig.savefig(b, format="png", dpi=150, bbox_inches="tight"); plt.close(fig); return b.getvalue()

p = SimpleDocTemplate(str(D / "EcoGrid_AI_Agency_Proposal.pdf"), pagesize=A4, topMargin=2*cm, leftMargin=2.2*cm, rightMargin=2.2*cm)
prop = [Paragraph("EcoGrid AI - Agency Proposal", st["Title"])]
for l in (open(D / "AGENCY_PROPOSAL.md").read().split("\n\n")[1:]):
    prop += [Paragraph(l.replace("**", "<b>", 1).replace("**", "</b>", 1), st["BodyText"]), Spacer(1, 6)]
p.build(prop)
c = st["BodyText"].clone("c"); c.fontSize = 6.5; c.leading = 8
rows = [["Employee", "Responsibilities / outputs", "Inputs", "Tools", "KPIs", "Reports to / hands to"]]
for a, d in DEFS.items(): rows.append([Paragraph(f"<b>{a}</b><br/>{ROLES[a]}", c), Paragraph(d["outputs"], c), Paragraph(d["inputs"], c), Paragraph(d["tools"], c), Paragraph(d["kpis"], c), Paragraph(f"{d['reports_to']} -> {d['hands_to']}", c)])
t = Table(rows, colWidths=[3*cm, 5.5*cm, 4.5*cm, 3.5*cm, 4*cm, 4.5*cm], repeatRows=1)
t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B3D2E")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTSIZE", (0, 0), (-1, 0), 7), ("GRID", (0, 0), (-1, -1), .3, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
SimpleDocTemplate(str(D / "EcoGrid_AI_Agency_Plan.pdf"), pagesize=landscape(A4), topMargin=1.2*cm, bottomMargin=1*cm, leftMargin=1.2*cm, rightMargin=1.2*cm).build(
    [Paragraph("EcoGrid AI - Agency Plan (AI Energy Management & Sustainability Intelligence)", st["Heading2"]), t, Spacer(1, 6), Paragraph("Workflow diagram", st["Heading3"]), Image(io.BytesIO(diagram()), width=17*cm, height=7*cm)])
print("PDFs written")
