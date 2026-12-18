"""Agent registry: the six specialist modules (PRD §10). The orchestrator is separate."""

from __future__ import annotations

from apps.agents.base_agent import BaseAgent
from apps.agents.business_requirements.agent import BusinessRequirementsAgent
from apps.agents.business_understanding.agent import BusinessUnderstandingAgent
from apps.agents.competitor_intelligence.agent import CompetitorIntelligenceAgent
from apps.agents.financial_feasibility.agent import FinancialFeasibilityAgent
from apps.agents.market_research.agent import MarketResearchAgent
from apps.agents.strategy_roadmap.agent import StrategyRoadmapAgent

BU = "business_understanding"
MARKET = "market_research"
COMPETITORS = "competitor_intelligence"
FINANCE = "financial_feasibility"
REQUIREMENTS = "business_requirements"
ROADMAP = "strategy_roadmap"

MODULE_ORDER = [BU, MARKET, COMPETITORS, FINANCE, REQUIREMENTS, ROADMAP]
INDEPENDENT_MODULES = [MARKET, COMPETITORS, FINANCE, REQUIREMENTS]
GOAL_TO_MODULE = {
    "market": MARKET,
    "competitors": COMPETITORS,
    "financials": FINANCE,
    "requirements": REQUIREMENTS,
    "roadmap": ROADMAP,
}
MODULE_TO_GOAL = {v: k for k, v in GOAL_TO_MODULE.items()}
ALL_GOALS = list(GOAL_TO_MODULE)

AGENTS: dict[str, BaseAgent] = {
    agent.key: agent
    for agent in (
        BusinessUnderstandingAgent(),
        MarketResearchAgent(),
        CompetitorIntelligenceAgent(),
        FinancialFeasibilityAgent(),
        BusinessRequirementsAgent(),
        StrategyRoadmapAgent(),
    )
}

LABELS = {key: agent.label for key, agent in AGENTS.items()}


def get_agent(key: str) -> BaseAgent:
    return AGENTS[key]


def describe_agents() -> list[dict]:
    return [AGENTS[key].describe() for key in MODULE_ORDER]
