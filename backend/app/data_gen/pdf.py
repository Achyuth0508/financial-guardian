"""Render simple text documents to PDF with reportlab (used for the synthetic policy library and reports)."""

import io

from reportlab import rl_config

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from xml.sax.saxutils import escape


def render_policy_pdf(policy: dict, disclaimer: str) -> bytes:
    # invariant mode removes timestamps/random IDs so the same policy always
    # renders to identical bytes (stable SHA-256 -> duplicate detection works).
    rl_config.invariant = 1
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                            bottomMargin=18 * mm, title=policy["title"], author="Financial Guardian (synthetic)")
    ss = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=ss["BodyText"], fontSize=10, leading=14)
    small = ParagraphStyle("small", parent=body, fontSize=8, textColor="#666666")
    story = [
        Paragraph(escape(f"{policy['code']} {policy['title']}"), ss["Title"]),
        Paragraph(escape(f"Version {policy['version']}. Effective {policy['effective']}. Owner: {policy['owner']}."), small),
        Paragraph(escape(disclaimer), small),
        Spacer(1, 6 * mm),
    ]
    for heading, text in policy["sections"]:
        story.append(Paragraph(escape(heading), ss["Heading3"]))
        story.append(Paragraph(escape(text), body))
        story.append(Spacer(1, 2 * mm))
    doc.build(story)
    return buf.getvalue()
