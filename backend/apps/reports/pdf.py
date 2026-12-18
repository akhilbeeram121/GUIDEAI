"""PDF export of a report snapshot (FR-018) using ReportLab.

Includes currency, dates, evidence, warnings, assumptions, financial formulas,
requirements with official sources and the roadmap. Demo data is labelled.
"""

from __future__ import annotations

import io
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.businesses.display import display_value
from apps.common.money import MoneyError, format_money, format_quantity

NAVY = colors.HexColor("#0A3D91")
BLUE = colors.HexColor("#0078FF")
ORANGE = colors.HexColor("#FF8A00")
GRAY = colors.HexColor("#64748B")
LIGHT = colors.HexColor("#EEF2F8")

_REPLACEMENTS = {
    "₹": "Rs. ",
    "−": "-",
    "≥": ">=",
    "≤": "<=",
    "→": "->",
    "←": "<-",
    "✓": "v",
    "×": "x",
    "÷": "/",
    "\u2009": " ",
    "\u202f": " ",
    "\u00a0": " ",
}


def clean(text: Any) -> str:
    value = "" if text is None else str(text)
    for src, dst in _REPLACEMENTS.items():
        value = value.replace(src, dst)
    value = value.encode("cp1252", errors="replace").decode("cp1252")
    return escape(value)


def _money(value: Any, currency: str) -> str:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return clean(value)
    return clean(format_money(amount, currency))


def _quantity(value: Any) -> str:
    try:
        return clean(format_quantity(value))
    except (MoneyError, InvalidOperation, TypeError, ValueError):
        return clean(value)


def _input_value(row: dict[str, Any], currency: str) -> str:
    """Inputs keep their stored value; only the display is formatted (money, counts, percentages)."""
    category = row.get("category") or ("volume" if str(row.get("label", "")).lower() == "units" else "money")
    if category == "volume":
        shown = _quantity(row.get("value"))
    elif category == "wastage":
        shown = f"{_quantity(row.get('value'))}%"
    else:
        shown = _money(row.get("value"), currency)
    unit = row.get("unit") or ""
    return f"{shown} {clean(unit)}".strip() if category != "wastage" else shown


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("title", parent=base["Title"], textColor=NAVY, fontSize=20, leading=24, alignment=TA_LEFT, spaceAfter=4),
        "h1": ParagraphStyle("h1", parent=base["Heading2"], textColor=NAVY, fontSize=14, leading=18, spaceBefore=10, spaceAfter=4),
        "h2": ParagraphStyle("h2", parent=base["Heading3"], textColor=NAVY, fontSize=11, leading=14, spaceBefore=6, spaceAfter=2),
        "body": ParagraphStyle("body", parent=base["BodyText"], fontSize=9, leading=12),
        "small": ParagraphStyle("small", parent=base["BodyText"], fontSize=7.5, leading=10, textColor=GRAY),
        "banner": ParagraphStyle("banner", parent=base["BodyText"], fontSize=9, leading=12, textColor=colors.white, backColor=ORANGE, borderPadding=4),
        "cell": ParagraphStyle("cell", parent=base["BodyText"], fontSize=8, leading=10),
    }


def _table(rows: list[list[Any]], widths: list[float], styles) -> Table:
    data = [[Paragraph(clean(c), styles["cell"]) for c in row] for row in rows]
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), LIGHT),
                ("TEXTCOLOR", (0, 0), (-1, 0), NAVY),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def _local(dt_text: str | None, tz: str) -> str:
    if not dt_text:
        return "unknown"
    try:
        dt = datetime.fromisoformat(dt_text)
        return dt.astimezone(ZoneInfo(tz)).strftime("%d %b %Y %H:%M %Z")
    except (ValueError, TypeError):
        return dt_text


def render_report_pdf(report, workspace) -> bytes:
    styles = _styles()
    buffer = io.BytesIO()
    currency = workspace.currency
    tz = workspace.timezone
    generated = datetime.now(ZoneInfo(tz)).strftime("%d %b %Y %H:%M %Z")

    def on_page(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(GRAY)
        footer = f"GuidAI report v{report.version} for {workspace.name} | Generated {generated} | Decision support only - not legal, tax or financial advice. | Page {doc.page}"
        canvas.drawString(15 * mm, 10 * mm, footer.encode("cp1252", errors="replace").decode("cp1252")[:180])
        if report.is_demo:
            canvas.setFillColor(ORANGE)
            canvas.drawRightString(195 * mm, 287 * mm, "DEMO DATA - simulated results")
        canvas.restoreState()

    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=18 * mm,
                            title=f"GuidAI report v{report.version}", author="GuidAI")
    s = report.sections or {}
    story: list[Any] = []
    story.append(Paragraph(clean(report.title), styles["title"]))
    run = s.get("run", {})
    story.append(
        Paragraph(
            clean(
                f"Status: {report.status} | Created: {_local(report.created_at.isoformat(), tz)} | Profile version: {run.get('profile_revision', '-')} | "
                f"Currency: {currency} | Goals: {', '.join(run.get('goals', []))}"
            ),
            styles["small"],
        )
    )
    if report.is_demo:
        story.append(Spacer(1, 4))
        story.append(Paragraph("Demo data: this report contains simulated research results from local demo mode. They are not real findings.", styles["banner"]))
    story.append(Spacer(1, 6))

    modules = s.get("modules", {})
    if modules:
        story.append(Paragraph("Analysis modules", styles["h1"]))
        rows = [["Module", "Status", "Attempt", "Note"]]
        for info in modules.values():
            note = (info.get("error") or {}).get("message") or "; ".join(m.get("question", "") for m in info.get("missing_inputs", [])) or ""
            rows.append([info["label"], info["status"] + (" (demo)" if info.get("is_demo") else ""), str(info.get("attempt", 1)), note])
        story.append(_table(rows, [45 * mm, 25 * mm, 15 * mm, 95 * mm], styles))

    if report.warnings:
        story.append(Paragraph("Warnings and limitations", styles["h1"]))
        for warning in report.warnings:
            story.append(Paragraph(f"&bull; {clean(warning)}", styles["body"]))

    profile = s.get("profile", {})
    if profile:
        story.append(Paragraph("Business profile (confirmed)", styles["h1"]))
        cls = profile.get("classification", {})
        location = profile.get("location", {})
        budget = profile.get("budget", {})
        rows = [
            ["Field", "Value"],
            ["Activity", f"{display_value('activity.primary', (cls.get('activity') or {}).get('primary'))} ({(cls.get('activity') or {}).get('detail') or '-'})"],
            ["Business model", display_value("business_models", cls.get("business_models") or None)],
            ["Revenue model", display_value("revenue_models", cls.get("revenue_models") or None)],
            ["Sales channels", display_value("sales_channels", cls.get("sales_channels") or None)],
            ["Products", ", ".join(profile.get("products", [])) or "unknown"],
            ["Location", ", ".join(filter(None, [location.get("city"), location.get("state"), location.get("country")])) or "unknown"],
            ["Stage", display_value("stage", profile.get("stage"))],
            ["Budget", _money(budget.get("amount"), budget.get("currency") or currency) if budget.get("amount") else "unknown"],
            ["Target customers", ", ".join(profile.get("target_customers", [])) or "unknown"],
        ]
        story.append(_table(rows, [45 * mm, 135 * mm], styles))

    evidence = s.get("evidence", [])
    ref_numbers = {e["id"]: i + 1 for i, e in enumerate(evidence)}

    def refs(ids: list[str]) -> str:
        nums = [f"[{ref_numbers[i]}]" for i in ids or [] if i in ref_numbers]
        return " ".join(nums)

    market = s.get("market")
    story.append(Paragraph("Market research", styles["h1"]))
    if market and market.get("findings"):
        for finding in market["findings"]:
            story.append(Paragraph(f"&bull; <b>{clean(finding['category'])}</b> ({clean(finding['label'])}): {clean(finding['statement'])} {clean(refs(finding.get('evidence_ids', [])))}", styles["body"]))
    else:
        story.append(Paragraph("No sourced market findings are available in this report.", styles["body"]))
    for gap in (market or {}).get("gaps", []):
        story.append(Paragraph(f"Gap: {clean(gap)}", styles["small"]))

    competitors = s.get("competitors")
    story.append(Paragraph("Competitors", styles["h1"]))
    if competitors and competitors.get("comparison", {}).get("rows"):
        rows = [["Name", "Origin", "Products", "Pricing evidence", "Channels", "Sources"]]
        for row in competitors["comparison"]["rows"]:
            origin = {"discovered": "From sources", "user_added": "Added by you"}.get(row["origin"], row["origin"])
            channels = [c.strip() for c in str(row.get("channels") or "").split(",") if c.strip() and c.strip() != "Unknown"]
            rows.append([row["name"], origin, row["products"], row["pricing"], display_value("sales_channels", channels) if channels else "Unknown", refs(row.get("evidence_ids", [])) or "-"])
        story.append(_table(rows, [35 * mm, 20 * mm, 35 * mm, 35 * mm, 35 * mm, 20 * mm], styles))
    else:
        story.append(Paragraph("No competitor records are available in this report.", styles["body"]))
    for limitation in (competitors or {}).get("limitations", []):
        story.append(Paragraph(f"Limitation: {clean(limitation)}", styles["small"]))

    financials = s.get("financials")
    story.append(Paragraph(f"Financial feasibility ({currency})", styles["h1"]))
    if financials and financials.get("products"):
        for product in financials["products"]:
            story.append(Paragraph(f"{clean(product['product'])} (per {clean(product.get('unit') or 'unit')}, {clean(product.get('period') or 'period')})", styles["h2"]))
            rows = [["Metric", "Value", "Formula", "Status"]]
            for metric in product.get("metrics", {}).values():
                value = metric.get("value")
                if value is not None and metric["unit"] == "currency":
                    shown = _money(metric.get("exact_value"), currency)
                elif value is not None and metric["unit"] == "ratio":
                    shown = f"{(Decimal(metric['exact_value']) * 100).quantize(Decimal('0.01'))}%"
                elif value is not None and metric["unit"] == "percent":
                    shown = f"{Decimal(metric['exact_value']).quantize(Decimal('0.01'))}%"
                else:
                    shown = clean(value) if value is not None else "Unavailable"
                rows.append([metric["label"], shown, metric.get("formula", ""), metric["status"] + (f" - {metric['reason']}" if metric.get("reason") else "")])
            story.append(_table(rows, [40 * mm, 30 * mm, 75 * mm, 35 * mm], styles))
            for line in product.get("explanations", []):
                story.append(Paragraph(clean(line), styles["body"]))
            for scenario in product.get("scenarios", []):
                op = scenario["metrics"].get("operating_profit", {})
                story.append(Paragraph(f"Scenario {clean(scenario['key'])}: {clean('; '.join(scenario['assumptions']))} -> operating profit {_money(op.get('exact_value'), currency)}", styles["small"]))
        inputs = financials.get("inputs_table", [])
        if inputs:
            story.append(Paragraph("Inputs and their sources", styles["h2"]))
            rows = [["Input", "Value", "Source"]]
            for row in inputs:
                rows.append([f"{row.get('label')} {('(' + row['product'] + ')') if row.get('product') else ''}", _input_value(row, currency), row.get("source_type", "")])
            story.append(_table(rows, [80 * mm, 50 * mm, 50 * mm], styles))
        if financials.get("disclaimer"):
            story.append(Paragraph(clean(financials["disclaimer"]), styles["small"]))
    else:
        story.append(Paragraph("Financial calculations need inputs (price, variable cost, fixed costs, volume).", styles["body"]))

    requirements = s.get("requirements")
    story.append(Paragraph("Requirements and licences", styles["h1"]))
    if requirements and (requirements.get("requirements") or requirements.get("schemes")):
        rows = [["Requirement", "Label", "Jurisdiction", "Verified", "Official source"]]
        for req in requirements.get("requirements", []) + requirements.get("schemes", []):
            rows.append([req["name"], req["status_label"], req["jurisdiction"], req.get("verified_at") or "-", f"{req['source_title']} - {req['official_url']}"])
        story.append(_table(rows, [42 * mm, 30 * mm, 28 * mm, 20 * mm, 60 * mm], styles))
        for note in requirements.get("coverage", {}).get("notes", []):
            story.append(Paragraph(f"Coverage: {clean(note)}", styles["small"]))
        story.append(Paragraph(clean(requirements.get("disclaimer", "")), styles["small"]))
    else:
        story.append(Paragraph("No requirements checklist is available in this report.", styles["body"]))

    roadmap = s.get("roadmap")
    story.append(Paragraph("Roadmap (30/60/90 days)", styles["h1"]))
    if roadmap and roadmap.get("tasks"):
        by_id = {t["temp_id"]: t for t in roadmap["tasks"]}
        for phase in roadmap.get("phases", []):
            story.append(Paragraph(clean(phase["label"]), styles["h2"]))
            rows = [["Task", "Priority", "Window", "Success criteria", "Depends on"]]
            for temp_id in phase["tasks"]:
                task = by_id[temp_id]
                deps = ", ".join(by_id[d]["title"][:30] for d in task.get("dependencies", []) if d in by_id) or "-"
                rows.append([task["title"], task["priority"], f"Days {task['due_start_day']}-{task['due_end_day']}", task["success_criteria"], deps])
            if len(rows) > 1:
                story.append(_table(rows, [55 * mm, 17 * mm, 20 * mm, 55 * mm, 33 * mm], styles))
    else:
        story.append(Paragraph("No roadmap is available in this report.", styles["body"]))

    if report.assumptions:
        story.append(Paragraph("Assumptions", styles["h1"]))
        for item in report.assumptions:
            story.append(Paragraph(f"&bull; {clean(item)}", styles["body"]))

    story.append(Paragraph("Evidence", styles["h1"]))
    if evidence:
        for index, item in enumerate(evidence, start=1):
            demo = " [DEMO DATA]" if item.get("is_demo") else ""
            story.append(
                KeepTogether(
                    Paragraph(
                        f"[{index}] <b>{clean(item['source_title'])}</b>{demo} - {clean(item.get('publisher'))}. {clean(item.get('url'))} "
                        f"(accessed {clean(_local(item.get('accessed_at'), tz))}; {clean(item.get('source_type'))}; confidence {clean(item.get('confidence'))})",
                        styles["small"],
                    )
                )
            )
    else:
        story.append(Paragraph("No external evidence was used in this report.", styles["body"]))
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return buffer.getvalue()
