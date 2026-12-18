"""Owner-editable onboarding question wording (PRD §8.1, §7.1, FR-002/FR-003).

Change the text here to customise tone. Keys and ``fields`` are used by the
onboarding engine and tests, so keep them stable.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from apps.businesses.profile_schema import FIELD_MAP


@dataclass(frozen=True)
class QuestionDef:
    key: str
    text: str
    why: str
    fields: tuple[str, ...]
    group: str
    input_hint: str = ""
    options_field: str | None = None
    multi: bool = False
    extra: dict = field(default_factory=dict)


GROUP_QUESTIONS: dict[str, QuestionDef] = {
    "activity_products": QuestionDef(
        key="group:activity_products",
        text="Tell me about your business idea. What will the business do, and what will you sell or provide?",
        why="This tells me which specialists, rules and calculations are relevant to you.",
        fields=("activity.primary", "products"),
        group="activity_products",
        input_hint="For example: a bakery selling bread, cakes and puffs.",
    ),
    "location": QuestionDef(
        key="group:location",
        text="Where will the business operate? Please share the city or town and the state.",
        why="Location decides which local rules may apply and where to look for demand and competitors.",
        fields=("location.city", "location.state"),
        group="location",
        input_hint="For example: Vijayawada, Andhra Pradesh. You can answer “not decided yet”.",
    ),
    "stage_goal": QuestionDef(
        key="group:stage_goal",
        text="What stage is the business at, and what is your main goal right now?",
        why="Your stage and goal decide which analysis is useful first.",
        fields=("stage", "goals"),
        group="stage_goal",
        input_hint="For example: preparing to open; I want to check costs and licences.",
        options_field="stage",
    ),
    "customers_channels": QuestionDef(
        key="group:customers_channels",
        text="Who are your target customers, and how will they buy from you (shop, website, Instagram, delivery apps…)?",
        why="Customers and channels shape the market research and classify your business model.",
        fields=("target_customers", "sales_channels"),
        group="customers_channels",
        input_hint="For example: families and office workers nearby; walk-in shop and WhatsApp orders.",
    ),
    "budget_currency": QuestionDef(
        key="group:budget_currency",
        text="What budget do you have available to start or grow the business, and in which currency?",
        why="The budget is compared with startup costs and the cash you may need before sales stabilise.",
        fields=("budget.amount", "budget.currency"),
        group="budget_currency",
        input_hint="An estimate is fine, for example ₹2,00,000.",
    ),
    "resources_constraints": QuestionDef(
        key="group:resources_constraints",
        text="What resources do you already have — premises, equipment, team — and is anything limiting you?",
        why="Existing resources change setup tasks, costs and which requirements may apply.",
        fields=("premises.status", "team.size"),
        group="resources_constraints",
        input_hint="For example: I have a rented shop and two chefs; time is limited on weekdays.",
    ),
}

FIELD_QUESTIONS: dict[str, QuestionDef] = {
    "activity.primary": QuestionDef(
        "field:activity.primary",
        "Which option best describes what the business does?",
        "The activity decides which specialists and requirements are relevant.",
        ("activity.primary",),
        "activity_products",
        options_field="activity.primary",
    ),
    "products": QuestionDef(
        "field:products",
        "What products or services will you sell? A short list is enough.",
        "Products are needed for market research, competitor comparison and unit costing.",
        ("products",),
        "activity_products",
        input_hint="Separate items with commas.",
    ),
    "location.city": QuestionDef(
        "field:location.city",
        "Which city or town will the business operate in?",
        "Local demand, competitors and municipal rules depend on the city.",
        ("location.city",),
        "location",
    ),
    "location.state": QuestionDef(
        "field:location.state",
        "Which state or region is {city} in?",
        "State-level registrations and rules depend on the state.",
        ("location.state",),
        "location",
    ),
    "stage": QuestionDef(
        "field:stage",
        "Which stage is the business at?",
        "Pre-launch and running businesses need different analysis.",
        ("stage",),
        "stage_goal",
        options_field="stage",
    ),
    "goals": QuestionDef(
        "field:goals",
        "What do you most want help with right now? You can pick more than one.",
        "Goals decide which analysis runs first and how the plan is prioritised.",
        ("goals",),
        "stage_goal",
        options_field="goals",
        multi=True,
    ),
    "target_customers": QuestionDef(
        "field:target_customers",
        "Who are your main target customers?",
        "Market research looks for demand signals for these customer groups.",
        ("target_customers",),
        "customers_channels",
        input_hint="For example: students, families, offices, cafes.",
    ),
    "sales_channels": QuestionDef(
        "field:sales_channels",
        "How will customers buy from you? Pick all that apply.",
        "Channels affect costs such as delivery fees, commissions and packaging.",
        ("sales_channels",),
        "customers_channels",
        options_field="sales_channels",
        multi=True,
    ),
    "business_models": QuestionDef(
        "field:business_models",
        "Who will pay you — individual consumers, businesses, or both?",
        "This classifies your business model separately from what you sell.",
        ("business_models",),
        "customers_channels",
        options_field="business_models",
        multi=True,
    ),
    "revenue_models": QuestionDef(
        "field:revenue_models",
        "How will the business earn money?",
        "The revenue model decides which financial calculations apply.",
        ("revenue_models",),
        "customers_channels",
        options_field="revenue_models",
        multi=True,
    ),
    "budget.amount": QuestionDef(
        "field:budget.amount",
        "Roughly how much money can you invest? An estimate is fine.",
        "The budget is compared with startup costs and working-capital needs.",
        ("budget.amount",),
        "budget_currency",
    ),
    "budget.currency": QuestionDef(
        "field:budget.currency",
        "Which currency is that budget in?",
        "GuidAI stores currency explicitly and never assumes it.",
        ("budget.currency",),
        "budget_currency",
        options_field="budget.currency",
    ),
    "premises.status": QuestionDef(
        "field:premises.status",
        "Do you have premises for the business?",
        "Premises affect setup costs and which registrations may apply.",
        ("premises.status",),
        "resources_constraints",
        options_field="premises.status",
    ),
    "team.size": QuestionDef(
        "field:team.size",
        "How many people will work in the business, including you?",
        "Some labour registrations depend on the number of employees.",
        ("team.size",),
        "resources_constraints",
    ),
    "premises.size_sqft": QuestionDef(
        "followup:premises.size_sqft",
        "About how big is the shop or premises, in square feet?",
        "Size affects rent, layout, equipment and some local approvals.",
        ("premises.size_sqft",),
        "resources_constraints",
    ),
    "equipment": QuestionDef(
        "followup:equipment",
        "What equipment do you already have, and what still needs to be bought?",
        "Equipment is usually a large part of startup costs.",
        ("equipment",),
        "resources_constraints",
        input_hint="For example: one oven; still need a mixer and display counter.",
    ),
    "capacity": QuestionDef(
        "followup:capacity",
        "How much can you produce or serve per day with current resources?",
        "Capacity limits the sales volume used in the financial model.",
        ("capacity",),
        "resources_constraints",
        input_hint="For example: about 100 loaves and 10 cakes a day.",
    ),
    "opening_hours": QuestionDef(
        "followup:opening_hours",
        "What opening hours are you planning?",
        "Opening hours affect staffing costs and daily sales volume.",
        ("opening_hours",),
        "resources_constraints",
    ),
    "performance.monthly_sales": QuestionDef(
        "followup:performance.monthly_sales",
        "What were your total sales last month, roughly?",
        "Actual sales are the baseline for diagnosing problems and measuring improvements.",
        ("performance.monthly_sales",),
        "performance",
    ),
    "performance.sales_trend": QuestionDef(
        "followup:performance.sales_trend",
        "Over the last few months, have sales been growing, stable or declining?",
        "The trend decides whether we diagnose a problem or plan growth.",
        ("performance.sales_trend",),
        "performance",
        options_field="performance.sales_trend",
    ),
    "performance.issue": QuestionDef(
        "followup:performance.issue",
        "What problem are you seeing? For example, which products are not selling, and since when?",
        "Separating observed facts from possible explanations needs specifics first.",
        ("performance.issue",),
        "performance",
    ),
}

UNIT_COST_QUESTION = QuestionDef(
    key="followup:unit_costs",
    text=(
        "Do you know the selling price and the variable cost per unit for your main product? "
        "For example: “bread sells for ₹40 and costs ₹20 to make”. You can answer “not yet”."
    ),
    why="Unit price and cost are needed to calculate contribution and break-even. They are saved as editable financial assumptions.",
    fields=(),
    group="budget_currency",
)


def options_for(field_key: str | None) -> list[dict[str, str]]:
    if not field_key:
        return []
    field_def = FIELD_MAP[field_key]
    return [{"value": value, "label": label} for value, label in field_def.options]
