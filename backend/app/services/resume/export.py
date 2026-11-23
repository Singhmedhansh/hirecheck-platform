"""ATS-friendly exports: single column, conventional headings, selectable text, no graphics."""
from __future__ import annotations

from xml.sax.saxutils import escape

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import HRFlowable, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer

from ...core.config import get_settings
from ...core.security import new_token, storage_path

NAVY = RGBColor(0x0F, 0x1B, 0x2D)


def _out_path(user_id: str, ext: str) -> tuple[str, str]:
    rel = f"{user_id}/{new_token()[:20]}.{ext}"
    p = storage_path(get_settings().generated_dir, rel)
    p.parent.mkdir(parents=True, exist_ok=True)
    return rel, str(p)


# ===================== resume =====================
def _contact_line(h: dict) -> str:
    return "  |  ".join(x for x in [h.get("email"), h.get("phone"), h.get("location"), *h.get("links", [])] if x)


def resume_docx(user_id: str, content: dict) -> str:
    d = Document()
    for s in d.sections:
        s.top_margin = s.bottom_margin = Inches(0.7)
        s.left_margin = s.right_margin = Inches(0.8)
    st = d.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(10.5)

    def heading(text: str):
        p = d.add_paragraph()
        p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(10), Pt(3)
        r = p.add_run(text.upper())
        r.bold, r.font.size, r.font.color.rgb = True, Pt(11), NAVY
        return p

    def line(left: str, right: str = "", bold_left: bool = True):
        p = d.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(left)
        r.bold = bold_left
        if right:
            p.add_run("    " + right).italic = True
        return p

    def bullet(text: str):
        p = d.add_paragraph(text, style="List Bullet")
        p.paragraph_format.space_after = Pt(1)

    h = content["header"]
    t = d.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = t.add_run(h.get("name") or "Your name")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(20), NAVY
    if content.get("headline"):
        d.add_paragraph(content["headline"])
    d.add_paragraph(_contact_line(h))
    if content.get("summary"):
        heading("Summary")
        d.add_paragraph(content["summary"])
    if content.get("skills"):
        heading("Skills")
        for g in content["skills"]:
            p = d.add_paragraph()
            p.paragraph_format.space_after = Pt(1)
            p.add_run(f"{g['category']}: ").bold = True
            p.add_run(", ".join(g["items"]))
    if content.get("experience"):
        heading("Experience")
        for e in content["experience"]:
            line(", ".join(x for x in (e["role"], e["organisation"]) if x), e["dates"])
            for b in e["bullets"]:
                bullet(b["text"])
    if content.get("projects"):
        heading("Projects")
        for p_ in content["projects"]:
            line(p_["name"], p_["url"])
            if p_["technologies"]:
                d.add_paragraph("Technologies: " + ", ".join(p_["technologies"])).paragraph_format.space_after = Pt(1)
            for b in p_["bullets"]:
                bullet(b["text"])
    if content.get("education"):
        heading("Education")
        for e in content["education"]:
            title = ", ".join(x for x in (e["degree"], e["field_of_study"]) if x)
            line(title or e["institution"], e["years"])
            if title and e["institution"]:
                d.add_paragraph(e["institution"] + (f" — {e['grade']}" if e["grade"] else "")).paragraph_format.space_after = Pt(2)
    if content.get("achievements"):
        heading("Certifications and achievements")
        for a in content["achievements"]:
            bullet(" — ".join(x for x in (a["title"], a["issuer"], str(a["year"] or "")) if x))
    rel, path = _out_path(user_id, "docx")
    d.save(path)
    return rel


def _styles():
    ss = getSampleStyleSheet()
    base = ParagraphStyle("hc", parent=ss["Normal"], fontName="Helvetica", fontSize=9.8, leading=13, alignment=TA_LEFT)
    return {
        "name": ParagraphStyle("name", parent=base, fontName="Helvetica-Bold", fontSize=19, leading=23, textColor="#0F1B2D"),
        "h": ParagraphStyle("h", parent=base, fontName="Helvetica-Bold", fontSize=10.5, leading=13, textColor="#0F1B2D", spaceBefore=9, spaceAfter=2),
        "b": base,
        "line": ParagraphStyle("line", parent=base, fontName="Helvetica-Bold", spaceAfter=0),
        "bullet": ParagraphStyle("bul", parent=base, leftIndent=0),
    }


def resume_pdf(user_id: str, content: dict) -> str:
    rel, path = _out_path(user_id, "pdf")
    S = _styles()
    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=0.8 * inch, rightMargin=0.8 * inch, topMargin=0.7 * inch, bottomMargin=0.7 * inch, title=f"{content['header'].get('name','')} resume", author=content["header"].get("name", ""))
    f = []
    P = lambda t, s="b": Paragraph(escape(t), S[s])  # noqa: E731

    def head(t: str):
        f.append(Paragraph(escape(t.upper()), S["h"]))
        f.append(HRFlowable(width="100%", thickness=0.5, color="#9AA5B1", spaceAfter=3))

    def bullets(items: list[str]):
        f.append(ListFlowable([ListItem(Paragraph(escape(i), S["bullet"]), leftIndent=12) for i in items], bulletType="bullet", start="•", leftIndent=12, bulletFontSize=8))

    h = content["header"]
    f.append(P(h.get("name") or "Your name", "name"))
    if content.get("headline"):
        f.append(P(content["headline"]))
    f.append(P(_contact_line(h)))
    if content.get("summary"):
        head("Summary")
        f.append(P(content["summary"]))
    if content.get("skills"):
        head("Skills")
        for g in content["skills"]:
            f.append(Paragraph(f"<b>{escape(g['category'])}:</b> {escape(', '.join(g['items']))}", S["b"]))
    if content.get("experience"):
        head("Experience")
        for e in content["experience"]:
            f.append(Paragraph(escape(", ".join(x for x in (e["role"], e["organisation"]) if x)) + (f"  <i>{escape(e['dates'])}</i>" if e["dates"] else ""), S["line"]))
            if e["bullets"]:
                bullets([b["text"] for b in e["bullets"]])
            f.append(Spacer(1, 3))
    if content.get("projects"):
        head("Projects")
        for p in content["projects"]:
            f.append(Paragraph(escape(p["name"]) + (f"  <i>{escape(p['url'])}</i>" if p["url"] else ""), S["line"]))
            if p["technologies"]:
                f.append(P("Technologies: " + ", ".join(p["technologies"])))
            if p["bullets"]:
                bullets([b["text"] for b in p["bullets"]])
            f.append(Spacer(1, 3))
    if content.get("education"):
        head("Education")
        for e in content["education"]:
            title = ", ".join(x for x in (e["degree"], e["field_of_study"]) if x) or e["institution"]
            f.append(Paragraph(escape(title) + (f"  <i>{escape(e['years'])}</i>" if e["years"] else ""), S["line"]))
            if title != e["institution"] and e["institution"]:
                f.append(P(e["institution"] + (f" — {e['grade']}" if e["grade"] else "")))
    if content.get("achievements"):
        head("Certifications and achievements")
        bullets([" — ".join(x for x in (a["title"], a["issuer"], str(a["year"] or "")) if x) for a in content["achievements"]])
    doc.build(f)
    return rel


# ===================== cover letter =====================
def letter_docx(user_id: str, text: str, name: str) -> str:
    d = Document()
    for s in d.sections:
        s.top_margin = s.bottom_margin = Inches(1)
        s.left_margin = s.right_margin = Inches(1)
    d.styles["Normal"].font.name = "Calibri"
    d.styles["Normal"].font.size = Pt(11)
    for para in [p for p in text.split("\n\n") if p.strip()]:
        p = d.add_paragraph(para.strip())
        p.paragraph_format.space_after = Pt(10)
    rel, path = _out_path(user_id, "docx")
    d.save(path)
    return rel


def letter_pdf(user_id: str, text: str, name: str) -> str:
    rel, path = _out_path(user_id, "pdf")
    S = _styles()
    body = ParagraphStyle("lb", parent=S["b"], fontSize=11, leading=15, spaceAfter=10)
    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=inch, rightMargin=inch, topMargin=inch, bottomMargin=inch, title=f"{name} cover letter", author=name)
    doc.build([Paragraph(escape(p.strip()).replace("\n", "<br/>"), body) for p in text.split("\n\n") if p.strip()])
    return rel
