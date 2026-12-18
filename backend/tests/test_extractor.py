"""FR-004/FR-006: rule-based extraction keeps unknowns unknown and classifies dimensions separately."""

from apps.agents.business_understanding.extractor import extract_facts
from apps.finance.parsing import parse_unit_economics
from tests.conftest import BAKERY_FIRST_ANSWER


def values(result):
    return {c.key: c.value for c in result.candidates}


def test_bakery_multi_fact_answer():
    v = values(extract_facts(BAKERY_FIRST_ANSWER))
    assert v["activity.primary"] == "food"
    assert v["activity.detail"] == "bakery"
    assert v["products"] == ["bread", "cakes", "puffs"]
    assert v["location.city"] == "Vijayawada"
    assert v["location.state"] == "Andhra Pradesh"
    assert v["premises.status"] == "available"
    assert v["team.size"] == 2
    assert v["budget.amount"] == "200000"
    assert v["budget.currency"] == "INR"
    assert v["revenue_models"] == ["product_sales"]
    # Never invented: stage, customers, channels were not stated.
    assert "stage" not in v and "target_customers" not in v and "sales_channels" not in v


def test_each_candidate_has_supporting_quote():
    result = extract_facts(BAKERY_FIRST_ANSWER)
    for candidate in result.candidates:
        assert candidate.quote, candidate.key


def test_unknown_answer_marks_pending_fields():
    result = extract_facts("Not sure yet", pending_fields=["location.city", "location.state"])
    assert result.unknown_keys == ["location.city", "location.state"]
    assert result.candidates == []


def test_conflicting_budgets_in_one_message():
    result = extract_facts("My budget is 2 lakh, but maybe my budget could be 3 lakh")
    assert result.conflicts and result.conflicts[0]["key"] == "budget.amount"
    assert set(result.conflicts[0]["values"]) == {"200000", "300000"}


def test_classification_dimensions_are_separate():
    v = values(extract_facts("I run an online D2C skincare brand selling soaps and lotions on Amazon and my own website to working women."))
    assert v["activity.primary"] == "retail"
    assert "D2C" in v["business_models"]
    assert "marketplace" in v["sales_channels"] and "own_website" in v["sales_channels"]
    assert v["target_customers"] == ["working women"]


def test_home_based_handmade():
    v = values(extract_facts("I make handmade candles from home and sell them on Instagram. Just me."))
    assert v["activity.primary"] == "manufacturing"
    assert v["premises.status"] == "home_based"
    assert v["sales_channels"] == ["social_commerce"]
    assert v["team.size"] == 1


def test_existing_declining_service():
    v = values(extract_facts("We have been running a salon for 3 years and sales dropped last month. Monthly sales were ₹1,20,000."))
    assert v["activity.primary"] == "services"
    assert v["stage"] == "existing"
    assert v["performance.sales_trend"] == "declining"
    assert v["performance.monthly_sales"] == "120000"
    assert "budget.amount" not in v


def test_correction_detection():
    result = extract_facts("Actually my budget is ₹1,80,000")
    assert result.is_correction
    assert values(result)["budget.amount"] == "180000"


def test_pending_location_free_text():
    v = values(extract_facts("Tenkasi", pending_fields=["location.city", "location.state"]))
    assert v["location.city"] == "Tenkasi"
    assert "location.state" not in v or v["location.state"] == "Tenkasi" == False


def test_unit_economics_parser():
    parsed = parse_unit_economics("At ₹40 selling price and ₹20 variable cost, what is my contribution per loaf?")
    assert parsed.price == 40 and parsed.variable_cost == 20 and parsed.unit_label == "loaf"
    parsed = parse_unit_economics("If I sell 50 loaves and fixed costs are ₹805 in the same day")
    assert parsed.units == 50 and parsed.fixed_costs == 805 and parsed.period == "day"
    parsed = parse_unit_economics("bread sells for ₹40 and costs ₹20 to make")
    assert parsed.price == 40 and parsed.variable_cost == 20


def test_budget_not_confused_with_unit_costs():
    v = values(extract_facts("My budget is ₹2,00,000. Bread sells for ₹40 and costs ₹20."))
    assert v["budget.amount"] == "200000"


def test_price_sentences_are_not_read_as_products():
    # Found by the end-to-end briefing: "sells for ₹40" put money fragments into the product list.
    v = values(extract_facts("Bread sells for ₹40 a loaf and the variable cost is ₹20 per loaf."))
    assert "products" not in v
    v = values(extract_facts("We make cookies and brownies, priced at Rs 30 each."))
    assert v["products"] == ["cookies", "brownies"]
