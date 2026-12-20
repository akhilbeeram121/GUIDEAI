"""Deterministic, evidence-based Business Viability Score & Decision Engine."""

from __future__ import annotations

from typing import Any

from apps.agents.models import AgentExecution, AnalysisRun, ExecutionStatus
from apps.reports.models import BusinessReport, BusinessViabilityAssessment

SCORING_VERSION = "viability.v1"

CATEGORY_WEIGHTS: dict[str, float] = {
    "market": 0.25,
    "financial": 0.25,
    "competition": 0.15,
    "operational": 0.15,
    "compliance": 0.10,
    "risk": 0.10,
}

CLASSIFICATION_THRESHOLDS: list[tuple[int, str]] = [
    (85, "Strong Viability"),
    (70, "Promising"),
    (55, "Needs Improvement"),
    (40, "Weak Viability"),
    (0, "High Risk"),
]


def classify_score(score: float | None) -> str:
    if score is None:
        return "Insufficient Evidence"
    for threshold, label in CLASSIFICATION_THRESHOLDS:
        if score >= threshold:
            return label
    return "High Risk"


def _clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return round(max(lo, min(hi, value)), 1)


def _safe_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _execution_map(run: AnalysisRun) -> dict[str, AgentExecution]:
    return {e.agent_key: e for e in run.executions.filter(is_current=True)}


def _output_data(execution: AgentExecution | None) -> dict[str, Any]:
    if not execution or not isinstance(execution.output, dict):
        return {}
    data = execution.output.get("data")
    return data if isinstance(data, dict) else {}


def _is_usable(execution: AgentExecution | None) -> bool:
    return bool(execution and execution.status in {ExecutionStatus.COMPLETED, ExecutionStatus.PARTIAL})


class ViabilityScoringService:
    """Computes normalized 0-100 category scores from validated agent outputs."""

    @staticmethod
    def score_market(executions: dict[str, AgentExecution], profile: dict[str, Any]) -> dict[str, Any]:
        ex = executions.get("market_research")
        if not _is_usable(ex):
            return {
                "score": None,
                "status": "missing",
                "reasons": ["Market research has not completed yet."],
                "strengths": [],
                "weaknesses": [],
                "missing_info": [m.get("question") for m in (ex.missing_inputs if ex else []) if isinstance(m, dict) and m.get("question")] or ["Completed market research"],
                "actions": ["Run or retry Market Research to evaluate customer demand."],
                "sources": [],
            }

        data = _output_data(ex)
        findings = data.get("findings") or []
        sources = data.get("sources") or []
        segments = data.get("segments") or data.get("customer_segments") or []
        target_customers = profile.get("target_customers") or []

        base = 52.0
        strengths: list[str] = []
        weaknesses: list[str] = []
        actions: list[str] = []

        if len(findings) >= 3:
            base += 16
            strengths.append(f"{len(findings)} market demand findings identified from available research.")
        elif len(findings) >= 1:
            base += 8
            strengths.append("Initial market demand signals identified.")
        else:
            base -= 10
            weaknesses.append("Limited verified market demand findings.")
            actions.append("Gather local customer demand evidence before scaling.")

        if len(sources) >= 2:
            base += 12
        elif len(sources) == 1:
            base += 6
        else:
            base -= 8
            weaknesses.append("Few external market sources cited.")

        if segments or target_customers:
            base += 10
            strengths.append("Target customer segments are clearly defined.")
        else:
            weaknesses.append("Target customer segments need sharper definition.")
            actions.append("Define primary customer segments in your business profile.")

        if ex and ex.status == ExecutionStatus.PARTIAL:
            base -= 8
            weaknesses.append("Market research completed partially with some gaps.")

        score = _clamp(base)
        return {
            "score": score,
            "status": classify_score(score),
            "reasons": strengths or weaknesses or ["Evaluated from market research findings and sources."],
            "strengths": strengths,
            "weaknesses": weaknesses,
            "missing_info": [m.get("question") for m in (ex.missing_inputs if ex else []) if isinstance(m, dict) and m.get("question")],
            "actions": actions or ["Monitor local demand trends and validate customer willingness to pay."],
            "sources": [{"title": s.get("title") or s.get("url"), "url": s.get("url")} for s in sources[:4] if isinstance(s, dict) and s.get("url")],
        }

    @staticmethod
    def score_financial(executions: dict[str, AgentExecution], profile: dict[str, Any]) -> dict[str, Any]:
        ex = executions.get("financial_feasibility")
        if not _is_usable(ex):
            return {
                "score": None,
                "status": "missing",
                "reasons": ["Financial feasibility analysis has not completed yet."],
                "strengths": [],
                "weaknesses": [],
                "missing_info": [m.get("question") for m in (ex.missing_inputs if ex else []) if isinstance(m, dict) and m.get("question")] or ["Financial pricing, cost, and volume assumptions"],
                "actions": ["Add unit price, costs, and expected sales volume in Financials."],
                "sources": [],
                "critical_blocker": None,
            }

        data = _output_data(ex)
        summary = data.get("summary") if isinstance(data.get("summary"), dict) else {}
        monthly_profit = _safe_float(summary.get("monthly_net_profit") or summary.get("net_profit") or data.get("monthly_net_profit"))
        margin = _safe_float(summary.get("contribution_margin_pct") or summary.get("gross_margin_pct") or data.get("contribution_margin_pct"))
        break_even_months = _safe_float(summary.get("break_even_months") or data.get("break_even_months"))
        startup_gap = _safe_float(summary.get("funding_gap") or data.get("funding_gap"))
        budget = _safe_float((profile.get("budget") or {}).get("amount"))

        base = 58.0
        strengths: list[str] = []
        weaknesses: list[str] = []
        actions: list[str] = []
        critical_blocker: str | None = None

        if monthly_profit is not None:
            if monthly_profit > 0:
                base += 16
                strengths.append("Projected monthly revenue exceeds estimated operating and variable costs.")
            else:
                base -= 22
                weaknesses.append("Projected monthly net profit is negative under current assumptions.")
                actions.append("Review pricing, fixed overhead, or expected monthly sales volume.")
                critical_blocker = "Projected monthly cash flow is negative under current financial assumptions."

        if margin is not None:
            if margin >= 35:
                base += 12
                strengths.append("Healthy contribution margin provides buffer for fixed costs.")
            elif margin >= 15:
                base += 5
            else:
                base -= 12
                weaknesses.append("Low contribution margin leaves narrow room for operating expenses.")

        if break_even_months is not None:
            if break_even_months <= 12:
                base += 10
                strengths.append("Estimated break-even timeline is within 12 months.")
            elif break_even_months <= 24:
                base += 4
            else:
                base -= 10
                weaknesses.append("Break-even timeline extends beyond 24 months.")

        if startup_gap is not None and startup_gap > 0:
            base -= 18
            weaknesses.append("Available budget falls short of estimated startup and working capital needs.")
            actions.append("Reduce initial capex or secure additional startup capital.")
            if not critical_blocker:
                critical_blocker = "Available investment does not cover estimated startup and working capital requirements."
        elif budget and budget > 0:
            base += 6
            strengths.append("Initial investment budget is documented for startup planning.")

        if ex and ex.status == ExecutionStatus.PARTIAL:
            base -= 10
            weaknesses.append("Some financial assumptions are missing; estimates are partial.")
            actions.append("Complete missing price, variable cost, or volume assumptions.")

        score = _clamp(base)
        return {
            "score": score,
            "status": classify_score(score),
            "reasons": strengths or weaknesses or ["Evaluated from financial feasibility calculations."],
            "strengths": strengths,
            "weaknesses": weaknesses,
            "missing_info": [m.get("question") for m in (ex.missing_inputs if ex else []) if isinstance(m, dict) and m.get("question")],
            "actions": actions or ["Track monthly actuals against projected unit economics."],
            "sources": [],
            "critical_blocker": critical_blocker,
        }

    @staticmethod
    def score_competition(executions: dict[str, AgentExecution], profile: dict[str, Any]) -> dict[str, Any]:
        ex = executions.get("competitor_intelligence")
        if not _is_usable(ex):
            return {
                "score": None,
                "status": "missing",
                "reasons": ["Competitor intelligence has not completed yet."],
                "strengths": [],
                "weaknesses": [],
                "missing_info": [m.get("question") for m in (ex.missing_inputs if ex else []) if isinstance(m, dict) and m.get("question")] or ["Completed competitor analysis"],
                "actions": ["Add business location and run Competitor Intelligence."],
                "sources": [],
            }

        data = _output_data(ex)
        competitors = data.get("competitors") or []
        gaps = data.get("gaps") or data.get("opportunities") or []
        sources = data.get("sources") or []

        base = 64.0
        strengths: list[str] = []
        weaknesses: list[str] = []
        actions: list[str] = []

        count = len(competitors)
        if count == 0:
            base -= 6
            weaknesses.append("Limited verified nearby competitor data available.")
            actions.append("Verify local competitors in person to confirm pricing and footfall.")
        elif count <= 4:
            base += 12
            strengths.append(f"Moderate local competition ({count} nearby competitors identified) leaves room for differentiation.")
        elif count <= 8:
            base += 2
            weaknesses.append(f"{count} established competitors operate nearby, requiring clear positioning.")
        else:
            base -= 10
            weaknesses.append(f"High competitor density ({count} nearby businesses) increases customer acquisition pressure.")
            actions.append("Differentiate pricing, menu, or delivery speed to stand out locally.")

        if gaps:
            base += 10
            strengths.append("Specific market gaps and differentiation opportunities were identified.")
        if ex and ex.status == ExecutionStatus.PARTIAL:
            base -= 6

        score = _clamp(base)
        return {
            "score": score,
            "status": classify_score(score),
            "reasons": strengths or weaknesses or ["Evaluated from nearby competitor density and positioning."],
            "strengths": strengths,
            "weaknesses": weaknesses,
            "missing_info": [m.get("question") for m in (ex.missing_inputs if ex else []) if isinstance(m, dict) and m.get("question")],
            "actions": actions or ["Benchmark pricing and service quality against top local competitors."],
            "sources": [{"title": s.get("title") or s.get("url"), "url": s.get("url")} for s in sources[:4] if isinstance(s, dict) and s.get("url")],
        }

    @staticmethod
    def score_operational(executions: dict[str, AgentExecution], profile: dict[str, Any]) -> dict[str, Any]:
        bu = executions.get("business_understanding")
        roadmap = executions.get("strategy_roadmap")
        if not _is_usable(bu):
            return {
                "score": None,
                "status": "missing",
                "reasons": ["Business profile understanding is incomplete."],
                "strengths": [],
                "weaknesses": [],
                "missing_info": ["Confirmed business profile"],
                "actions": ["Complete and confirm your business profile."],
                "sources": [],
            }

        location = profile.get("location") or {}
        premises = profile.get("premises") or {}
        team = profile.get("team") or {}
        products = profile.get("products") or []

        base = 50.0
        strengths: list[str] = []
        weaknesses: list[str] = []
        actions: list[str] = []

        if location.get("city") and location.get("state"):
            base += 14
            strengths.append(f"Operating location confirmed in {location.get('city')}, {location.get('state')}.")
        else:
            weaknesses.append("Business city or locality is not fully specified.")
            actions.append("Confirm your exact city and locality in Business Profile.")

        if products:
            base += 12
            strengths.append(f"Core product/service offering defined ({len(products)} item(s)).")
        else:
            weaknesses.append("Product or service lineup needs definition.")

        if premises.get("status") and premises.get("status") != "unknown":
            base += 10
            strengths.append("Premises status is accounted for in operational planning.")
        else:
            weaknesses.append("Premises availability and space requirements are not yet confirmed.")
            actions.append("Confirm premises status and size in Business Profile.")

        if team.get("size") is not None:
            base += 8
        else:
            weaknesses.append("Staffing and team size requirements need confirmation.")

        if _is_usable(roadmap):
            base += 6

        score = _clamp(base)
        return {
            "score": score,
            "status": classify_score(score),
            "reasons": strengths or weaknesses or ["Evaluated from location, premises, products, and staffing readiness."],
            "strengths": strengths,
            "weaknesses": weaknesses,
            "missing_info": [],
            "actions": actions or ["Confirm supplier lead times and opening staffing schedule."],
            "sources": [],
        }

    @staticmethod
    def score_compliance(executions: dict[str, AgentExecution], profile: dict[str, Any]) -> dict[str, Any]:
        ex = executions.get("business_requirements")
        if not _is_usable(ex):
            return {
                "score": None,
                "status": "missing",
                "reasons": ["Compliance and licensing analysis has not completed yet."],
                "strengths": [],
                "weaknesses": [],
                "missing_info": [m.get("question") for m in (ex.missing_inputs if ex else []) if isinstance(m, dict) and m.get("question")] or ["Completed compliance checklist"],
                "actions": ["Confirm business location and run Compliance analysis."],
                "sources": [],
                "critical_blocker": None,
            }

        data = _output_data(ex)
        reqs = data.get("requirements") or []
        sources = data.get("sources") or []
        mandatory = [r for r in reqs if isinstance(r, dict) and r.get("applicability") in {"required", "mandatory", "likely_required"}]
        blockers = [r for r in reqs if isinstance(r, dict) and r.get("is_blocker")]

        base = 76.0
        strengths: list[str] = []
        weaknesses: list[str] = []
        actions: list[str] = []
        critical_blocker: str | None = None

        if reqs:
            strengths.append(f"{len(reqs)} applicable licences and regulatory requirements identified.")
        if mandatory:
            base -= min(18, len(mandatory) * 3)
            weaknesses.append(f"{len(mandatory)} mandatory registration(s) must be completed before launch.")
            actions.append("Complete mandatory registrations listed in the Compliance checklist.")
        if blockers:
            base -= 25
            critical_blocker = f"{len(blockers)} critical regulatory blocker(s) require resolution."
        if ex and ex.status == ExecutionStatus.PARTIAL:
            base -= 10
            weaknesses.append("Compliance verification is partial due to missing location or activity details.")

        score = _clamp(base)
        return {
            "score": score,
            "status": classify_score(score),
            "reasons": strengths or weaknesses or ["Evaluated from identified regulatory requirements."],
            "strengths": strengths,
            "weaknesses": weaknesses,
            "missing_info": [m.get("question") for m in (ex.missing_inputs if ex else []) if isinstance(m, dict) and m.get("question")],
            "actions": actions or ["Prepare required identity, premises, and registration documents early."],
            "sources": [{"title": s.get("title") or s.get("url"), "url": s.get("url")} for s in sources[:4] if isinstance(s, dict) and s.get("url")],
            "critical_blocker": critical_blocker,
        }

    @staticmethod
    def score_risk(executions: dict[str, AgentExecution], report: BusinessReport | None) -> dict[str, Any]:
        usable_count = sum(1 for k in ("market_research", "competitor_intelligence", "financial_feasibility", "business_requirements") if _is_usable(executions.get(k)))
        if usable_count == 0:
            return {
                "score": None,
                "status": "missing",
                "reasons": ["Insufficient completed modules to assess overall risk."],
                "strengths": [],
                "weaknesses": [],
                "missing_info": ["Completed analysis modules"],
                "actions": ["Run core analysis modules to evaluate business risks."],
                "sources": [],
            }

        risks: list[str] = []
        for k in ("market_research", "competitor_intelligence", "financial_feasibility", "business_requirements", "strategy_roadmap"):
            ex = executions.get(k)
            if ex:
                for w in ex.warnings or []:
                    if isinstance(w, str) and w.strip():
                        risks.append(w.strip())
                data = _output_data(ex)
                for r in data.get("risks") or []:
                    txt = r.get("text") if isinstance(r, dict) else str(r)
                    if txt:
                        risks.append(txt)

        base = 78.0 - min(38.0, len(risks) * 6.0)
        strengths: list[str] = []
        weaknesses: list[str] = []
        actions: list[str] = []

        if len(risks) <= 2:
            strengths.append("Identified operational and financial risks appear manageable.")
        else:
            weaknesses.append(f"{len(risks)} risk factor(s) identified across financial, market, or compliance checks.")
            actions.append("Address top risks in the 90-day execution roadmap before scaling.")

        score = _clamp(base)
        return {
            "score": score,
            "status": classify_score(score),
            "reasons": weaknesses or strengths or ["Evaluated from cross-module warnings and risk findings."],
            "strengths": strengths,
            "weaknesses": weaknesses,
            "missing_info": [],
            "actions": actions or ["Maintain a 3-month working capital reserve for demand fluctuations."],
            "sources": [],
        }


class EvidenceConfidenceService:
    """Computes evidence confidence separately from viability score."""

    @staticmethod
    def evaluate(run: AnalysisRun, executions: dict[str, AgentExecution], categories: dict[str, dict[str, Any]]) -> tuple[str, dict[str, Any]]:
        core_keys = ["business_understanding", "market_research", "competitor_intelligence", "financial_feasibility", "business_requirements"]
        completed = sum(1 for k in core_keys if executions.get(k) and executions[k].status == ExecutionStatus.COMPLETED)
        partial = sum(1 for k in core_keys if executions.get(k) and executions[k].status == ExecutionStatus.PARTIAL)
        total_sources = sum(len(c.get("sources") or []) for c in categories.values())
        completeness = float(run.profile_version.completeness or 0.0)
        missing_count = sum(len(c.get("missing_info") or []) for c in categories.values())

        if completed <= 1 or categories["financial"]["score"] is None or categories["market"]["score"] is None:
            level = BusinessViabilityAssessment.Confidence.INSUFFICIENT
            explanation = "More information is required to calculate a reliable business viability score."
        elif completed >= 4 and completeness >= 0.7 and total_sources >= 2 and missing_count == 0:
            level = BusinessViabilityAssessment.Confidence.HIGH
            explanation = "Supported by completed research, verified financial inputs, and cited external sources."
        elif (completed + partial) >= 3 and completeness >= 0.5:
            level = BusinessViabilityAssessment.Confidence.MODERATE
            explanation = "Supported by core analysis modules, though additional local data or financial inputs would improve certainty."
        else:
            level = BusinessViabilityAssessment.Confidence.LOW
            explanation = "Confidence is limited because several required inputs or external market sources are incomplete."

        return level, {
            "completed_agents": completed,
            "partial_agents": partial,
            "profile_completeness": round(completeness, 2),
            "source_count": total_sources,
            "missing_count": missing_count,
            "explanation": explanation,
        }


class BusinessDecisionService:
    """Deterministic YES / NO / PENDING recommendation engine."""

    @staticmethod
    def decide(
        *,
        overall_score: float | None,
        financial_score: float | None,
        confidence: str,
        evaluation_status: str,
        critical_blockers: list[str],
        reasons_count: int,
    ) -> tuple[str, str]:
        if (
            evaluation_status != BusinessViabilityAssessment.EvaluationStatus.COMPLETED
            or overall_score is None
            or confidence == BusinessViabilityAssessment.Confidence.INSUFFICIENT
            or reasons_count < 5
        ):
            return (
                BusinessViabilityAssessment.Decision.PENDING,
                "Decision pending — Complete the missing analysis and required details before committing investment.",
            )

        if overall_score >= 70 and (financial_score is not None and financial_score >= 55) and not critical_blockers:
            return (
                BusinessViabilityAssessment.Decision.YES,
                "The available evidence supports proceeding with your business plan, subject to the identified risks and recommended actions.",
            )

        return (
            BusinessViabilityAssessment.Decision.NO,
            "The current plan contains significant risks or financial gaps that should be resolved before committing your investment.",
        )


class AssessmentExplanationService:
    """Builds ranked decision reasons, strengths, weaknesses, and actionable improvements."""

    @staticmethod
    def build(categories: dict[str, dict[str, Any]], report: BusinessReport | None) -> dict[str, Any]:
        strengths: list[str] = []
        weaknesses: list[str] = []
        improvements: list[dict[str, Any]] = []
        reasons: list[dict[str, Any]] = []
        references: list[dict[str, str]] = []

        order = [
            ("market", "Market Demand", "market"),
            ("financial", "Financial Feasibility", "financials"),
            ("competition", "Competitive Position", "competitors"),
            ("operational", "Operational Readiness", "profile"),
            ("compliance", "Compliance Readiness", "requirements"),
            ("risk", "Risk Management", "roadmap"),
        ]

        for key, title, route in order:
            cat = categories[key]
            for s in cat.get("strengths") or []:
                if s not in strengths:
                    strengths.append(s)
            for w in cat.get("weaknesses") or []:
                if w not in weaknesses:
                    weaknesses.append(w)
            for act in cat.get("actions") or []:
                if not any(i["action"] == act for i in improvements):
                    improvements.append(
                        {
                            "action": act,
                            "reason": (cat.get("weaknesses") or cat.get("reasons") or ["Supports business readiness."])[0],
                            "priority": "high" if (cat.get("score") is not None and cat["score"] < 60) else "medium",
                            "expected_benefit": f"Strengthens {title.lower()} readiness.",
                            "route": route,
                        }
                    )
            for src in cat.get("sources") or []:
                if src not in references:
                    references.append(src)

            if cat.get("score") is not None:
                score = cat["score"]
                impact = "positive" if score >= 70 else "negative" if score < 55 else "action_required"
                explanation = (cat.get("reasons") or [f"{title} scored {score:.0f}/100."])[0]
                reasons.append(
                    {
                        "rank": len(reasons) + 1,
                        "category": key,
                        "heading": f"{title} ({score:.0f}/100)",
                        "explanation": explanation,
                        "impact": impact,
                        "source_label": f"View {title.lower()} details",
                        "source_route": route,
                    }
                )

        return {
            "strengths": strengths[:3],
            "weaknesses": weaknesses[:3],
            "recommended_improvements": improvements[:3],
            "decision_reasons": reasons[:6],
            "evidence_references": references[:10],
        }


class ScoreHistoryService:
    """Computes score deltas across comparable completed assessments."""

    @staticmethod
    def build_history(workspace) -> dict[str, Any]:
        items = list(
            BusinessViabilityAssessment.objects.filter(
                workspace=workspace,
                scoring_version=SCORING_VERSION,
                overall_score__isnull=False,
            )
            .select_related("report", "analysis")
            .order_by("created_at")[:20]
        )
        points = [
            {
                "id": str(a.id),
                "analysis_id": str(a.analysis_id),
                "report_id": str(a.report_id) if a.report_id else None,
                "overall_score": a.overall_score,
                "classification": a.classification,
                "decision": a.decision,
                "created_at": a.created_at.isoformat(),
                "scores": {
                    "market": a.market_score,
                    "financial": a.financial_score,
                    "competition": a.competition_score,
                    "operational": a.operational_score,
                    "compliance": a.compliance_score,
                    "risk": a.risk_score,
                },
            }
            for a in items
        ]
        delta: float | None = None
        improved: list[str] = []
        declined: list[str] = []
        if len(points) >= 2:
            prev, curr = points[-2], points[-1]
            delta = round((curr["overall_score"] or 0) - (prev["overall_score"] or 0), 1)
            for k in ("market", "financial", "competition", "operational", "compliance", "risk"):
                ps = prev["scores"].get(k)
                cs = curr["scores"].get(k)
                if ps is not None and cs is not None:
                    if cs > ps:
                        improved.append(k)
                    elif cs < ps:
                        declined.append(k)

        return {
            "scoring_version": SCORING_VERSION,
            "points": points,
            "delta": delta,
            "improved_categories": improved,
            "declined_categories": declined,
        }


def evaluate_run_viability(run: AnalysisRun) -> BusinessViabilityAssessment:
    """Calculate and persist a deterministic BusinessViabilityAssessment for an AnalysisRun."""
    executions = _execution_map(run)
    profile = run.profile_version.data if run.profile_version and isinstance(run.profile_version.data, dict) else {}
    report = run.reports.order_by("-version").first()

    categories = {
        "market": ViabilityScoringService.score_market(executions, profile),
        "financial": ViabilityScoringService.score_financial(executions, profile),
        "competition": ViabilityScoringService.score_competition(executions, profile),
        "operational": ViabilityScoringService.score_operational(executions, profile),
        "compliance": ViabilityScoringService.score_compliance(executions, profile),
        "risk": ViabilityScoringService.score_risk(executions, report),
    }

    missing_info: list[str] = []
    critical_blockers: list[str] = []
    for cat in categories.values():
        for m in cat.get("missing_info") or []:
            if m not in missing_info:
                missing_info.append(m)
        if cat.get("critical_blocker"):
            critical_blockers.append(cat["critical_blocker"])

    all_scored = all(categories[k]["score"] is not None for k in CATEGORY_WEIGHTS)
    if all_scored:
        weighted = sum(float(categories[k]["score"]) * CATEGORY_WEIGHTS[k] for k in CATEGORY_WEIGHTS)
        overall_score: float | None = float(round(weighted))
        evaluation_status = BusinessViabilityAssessment.EvaluationStatus.COMPLETED
    else:
        overall_score = None
        evaluation_status = BusinessViabilityAssessment.EvaluationStatus.INCOMPLETE

    confidence, confidence_details = EvidenceConfidenceService.evaluate(run, executions, categories)
    explained = AssessmentExplanationService.build(categories, report)
    decision, decision_summary = BusinessDecisionService.decide(
        overall_score=overall_score,
        financial_score=categories["financial"]["score"],
        confidence=confidence,
        evaluation_status=evaluation_status,
        critical_blockers=critical_blockers,
        reasons_count=len(explained["decision_reasons"]),
    )

    assessment, _ = BusinessViabilityAssessment.objects.update_or_create(
        analysis=run,
        scoring_version=SCORING_VERSION,
        defaults={
            "workspace": run.workspace,
            "report": report,
            "profile_version": run.profile_version,
            "overall_score": overall_score,
            "classification": classify_score(overall_score),
            "market_score": categories["market"]["score"],
            "financial_score": categories["financial"]["score"],
            "competition_score": categories["competition"]["score"],
            "operational_score": categories["operational"]["score"],
            "compliance_score": categories["compliance"]["score"],
            "risk_score": categories["risk"]["score"],
            "category_details": categories,
            "evidence_confidence": confidence,
            "confidence_details": confidence_details,
            "decision": decision,
            "decision_summary": decision_summary,
            "decision_reasons": explained["decision_reasons"],
            "strengths": explained["strengths"],
            "weaknesses": explained["weaknesses"],
            "recommended_improvements": explained["recommended_improvements"],
            "critical_blockers": critical_blockers,
            "missing_information": missing_info,
            "evidence_references": explained["evidence_references"],
            "evaluation_status": evaluation_status,
            "is_demo": run.is_demo,
        },
    )
    return assessment
