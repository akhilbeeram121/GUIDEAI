"""Indian small-business loan options catalog, profile-aware eligibility evaluation, and EMI comparison."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from apps.finance.calculations import compute_emi

LOAN_SCHEMES: list[dict[str, Any]] = [
    {
        "key": "mudra_pmmy",
        "name": "Pradhan Mantri Mudra Yojana (PMMY)",
        "short_name": "Mudra (PMMY)",
        "category": "Government-backed micro loan",
        "provider_type": "PSBs, Private Banks, RRBs, SFBs, NBFC-MFIs",
        "min_amount": 10_000,
        "max_amount": 2_000_000,
        "tiers": "Shishu up to ₹50,000 · Kishore ₹50,001–₹5L · Tarun ₹5L–₹10L · Tarun Plus ₹10L–₹20L (for repeat borrowers)",
        "indicative_rate_min": "8.5",
        "indicative_rate_max": "12.5",
        "default_rate": "10.5",
        "max_tenure_months": 60,
        "collateral": "No collateral required (covered under CGFMU guarantee)",
        "subsidy": "No direct capital subsidy; lower guarantee-backed access",
        "official_url": "https://www.mudra.org.in/",
        "official_label": "mudra.org.in",
        "apply_url": "https://www.jansamarth.in/",
        "apply_label": "jansamarth.in",
        "eligibility": [
            "Indian citizen aged 18–65 years starting or running a non-farm income-generating micro/small enterprise.",
            "Business belongs to manufacturing, trading, services, or allied food/retail activities.",
            "No existing loan default with any bank or financial institution (satisfactory CIBIL/credit history).",
            "For Tarun Plus (₹10L–₹20L): entrepreneur must have previously availed and successfully repaid a Tarun loan.",
            "Udyam Registration is recommended before or during application.",
        ],
        "documents": [
            "Identity proof (Aadhaar / Voter ID / Passport / Driving Licence) and PAN card.",
            "Address proof of applicant and business premises (rental agreement / utility bill / ownership proof).",
            "Passport-size photographs of applicant / partners / directors.",
            "Business plan / simple project report with estimated sales, costs, and fund usage.",
            "Equipment, machinery, or stock supplier quotations (for items to be purchased).",
            "Last 6–12 months bank account statements (for existing businesses).",
            "Udyam Registration certificate and applicable licences (e.g. Trade Licence / GST if applicable).",
        ],
        "steps": [
            {"title": "Choose the right Mudra category", "detail": "Select Shishu (≤₹50K), Kishore (₹50K–₹5L), Tarun (₹5L–₹10L), or Tarun Plus (₹10L–₹20L) matching your funding need."},
            {"title": "Prepare business plan & quotations", "detail": "List exact startup/working capital costs, expected monthly sales, and vendor quotes for equipment or stock."},
            {"title": "Register on JanSamarth / Udyam", "detail": "Complete Udyam Registration (free) and optionally apply online through the JanSamarth portal to compare lender offers."},
            {"title": "Submit application & KYC to lender", "detail": "Visit your chosen bank branch or complete digital submission with KYC, address proof, project report, and bank statements."},
            {"title": "Verification & field inspection", "detail": "The bank verifies credit history, business premises (or proposed site), and repayment capacity."},
            {"title": "Sanction & disbursement", "detail": "Sign the loan agreement. Funds are disbursed to your business account or directly to equipment suppliers as per terms."},
        ],
    },
    {
        "key": "pmegp",
        "name": "PMEGP (Prime Minister's Employment Generation Programme)",
        "short_name": "PMEGP Subsidy Loan",
        "category": "Credit-linked subsidy scheme",
        "provider_type": "KVIC / KVIB / DIC through Public & Private Banks",
        "min_amount": 50_000,
        "max_amount": 5_000_000,
        "tiers": "Manufacturing up to ₹50L · Service/Business up to ₹20L (15%–35% margin-money subsidy)",
        "indicative_rate_min": "9.0",
        "indicative_rate_max": "12.0",
        "default_rate": "10.0",
        "max_tenure_months": 84,
        "collateral": "No collateral up to ₹10L (banks may cover higher amounts under CGTMSE)",
        "subsidy": "15%–25% (urban) or 25%–35% (rural) depending on applicant category",
        "official_url": "https://www.kviconline.gov.in/pmegpeportal/",
        "official_label": "kviconline.gov.in",
        "apply_url": "https://www.kviconline.gov.in/pmegpeportal/",
        "apply_label": "PMEGP e-Portal",
        "eligibility": [
            "New (greenfield) micro-enterprise only — existing businesses are not eligible for first-time PMEGP.",
            "Applicant must be 18+ years old. Minimum 8th-pass education required for projects above ₹10L (manufacturing) or ₹5L (service).",
            "Applicant must contribute 5% (special category) or 10% (general category) own margin money.",
            "Only one member per family can avail PMEGP financial assistance.",
            "Cannot be combined with another government capital subsidy for the same project.",
        ],
        "documents": [
            "Aadhaar card, PAN card, and passport-size photograph.",
            "Detailed Project Report (DPR) with capital cost, working capital, and 3–5 year cash-flow projections.",
            "Educational qualification certificate (8th pass or higher, if project exceeds threshold).",
            "Caste / special category certificate (SC/ST/OBC/Minority/Women/Ex-servicemen/Divyang) if claiming higher subsidy.",
            "Rural area certificate (if claiming rural subsidy rate).",
            "Premises ownership proof or valid lease/rent agreement, plus machinery/equipment quotations.",
            "Bank account details and undertaking of no prior government subsidy.",
        ],
        "steps": [
            {"title": "Prepare DPR & check eligibility", "detail": "Verify your unit is a brand-new enterprise within ₹50L (manufacturing) or ₹20L (service) project cost."},
            {"title": "Apply online on the PMEGP e-Portal", "detail": "Submit the application via kviconline.gov.in and select KVIC, KVIB, or DIC as the implementing agency."},
            {"title": "Agency screening & bank forwarding", "detail": "The implementing agency reviews your project report and forwards eligible applications to your chosen bank branch."},
            {"title": "Bank appraisal & loan sanction", "detail": "The bank evaluates viability, conducts site verification, and sanctions the term loan and working capital limit."},
            {"title": "Complete EDP training", "detail": "Attend the mandatory Entrepreneurship Development Programme (EDP) online or in-person before first disbursement."},
            {"title": "Disbursement & subsidy lock-in", "detail": "Bank disburses the loan; subsidy is kept as a Term Deposit (lock-in typically 3 years) and adjusted after successful unit operation."},
        ],
    },
    {
        "key": "pmfme",
        "name": "PMFME (PM Formalisation of Micro Food Processing Enterprises)",
        "short_name": "PMFME (Food)",
        "category": "Food-sector subsidy loan",
        "provider_type": "State Nodal Agency (MoFPI) & Partner Banks",
        "min_amount": 50_000,
        "max_amount": 3_000_000,
        "tiers": "35% credit-linked capital subsidy up to ₹10L per unit",
        "indicative_rate_min": "8.5",
        "indicative_rate_max": "11.5",
        "default_rate": "9.5",
        "max_tenure_months": 84,
        "collateral": "Typically collateral-free via CGTMSE coverage depending on bank policy",
        "subsidy": "35% of eligible project cost, capped at ₹10L per individual micro food enterprise",
        "official_url": "https://pmfme.mofpi.gov.in/",
        "official_label": "pmfme.mofpi.gov.in",
        "apply_url": "https://pmfme.mofpi.gov.in/",
        "apply_label": "PMFME Portal",
        "eligibility": [
            "Individual, proprietorship, partnership, FPO, SHG, or cooperative engaged in micro food processing.",
            "Must align with eligible food processing activities (bakery, snacks, spices, dairy processing, pickles, ready-to-eat, etc.).",
            "Applicant must be 18+ years old and contribute at least 10% own equity (rest financed via bank loan).",
            "For existing food units seeking upgradation or new units aligned with One District One Product (ODOP) / approved food categories.",
            "Purely trading/dine-only outlets may not qualify — confirm food-processing eligibility with the District Resource Person (DRP).",
        ],
        "documents": [
            "Aadhaar card, PAN card, and applicant photograph.",
            "Detailed Project Report (DPR) covering machinery, civil works, packaging, and market plan.",
            "Quotations for food-processing machinery, cold storage, or packaging equipment.",
            "Udyam Registration and FSSAI registration/licence (or application receipt).",
            "Business premises ownership deed or long-term lease/rent agreement.",
            "Last 6–12 months bank statement (if existing business).",
            "Proof of own 10% contribution and local/municipal licence where required.",
        ],
        "steps": [
            {"title": "Confirm food-processing eligibility", "detail": "Check your district's ODOP / eligible food category on pmfme.mofpi.gov.in or contact your District Resource Person (DRP)."},
            {"title": "Register & build DPR", "detail": "Create an applicant profile on the PMFME portal and prepare a DPR with machinery quotes (DRPs help prepare this)."},
            {"title": "Online application submission", "detail": "Upload KYC, DPR, FSSAI/Udyam documents, and select your preferred bank branch on the portal."},
            {"title": "District Level Committee (DLC) review", "detail": "The state/district nodal team verifies completeness and recommends the application to the bank."},
            {"title": "Bank appraisal & sanction", "detail": "The bank assesses cash flow, collateral/CGTMSE cover, and issues the loan sanction letter."},
            {"title": "Training, disbursement & subsidy release", "detail": "Complete mandatory food-processing/EDP training; bank disburses funds and claims the 35% subsidy (up to ₹10L)."},
        ],
    },
    {
        "key": "cgtmse",
        "name": "CGTMSE Collateral-Free MSE Loan",
        "short_name": "CGTMSE Guarantee",
        "category": "Collateral-free guarantee scheme",
        "provider_type": "SIDBI / CGTMSE Member Lending Institutions (MLIs)",
        "min_amount": 100_000,
        "max_amount": 50_000_000,
        "tiers": "Collateral-free term loan & working capital up to ₹5 Cr",
        "indicative_rate_min": "9.0",
        "indicative_rate_max": "13.0",
        "default_rate": "11.0",
        "max_tenure_months": 84,
        "collateral": "No third-party guarantee or collateral required (guarantee fee applies)",
        "subsidy": "No capital subsidy; guarantee cover reduces collateral barrier (up to 75%–85% cover)",
        "official_url": "https://www.cgtmse.in/",
        "official_label": "cgtmse.in",
        "apply_url": "https://www.jansamarth.in/",
        "apply_label": "jansamarth.in",
        "eligibility": [
            "New or existing Micro and Small Enterprises (MSEs) in manufacturing, service, or retail trade (registered on Udyam).",
            "Enterprise must have a viable business model with realistic projected cash flows.",
            "No pending defaults or NPA status with any lender.",
            "Must apply through a CGTMSE-registered Member Lending Institution (most PSBs, leading private banks, NBFCs).",
            "Annual guarantee fee (charged by CGTMSE, typically passed on by the bank) must be factored into cost.",
        ],
        "documents": [
            "Udyam Registration certificate.",
            "KYC documents (Aadhaar, PAN, photos) of proprietor / partners / directors.",
            "Business constitution proof (Sole Proprietorship, Partnership Deed, LLP Agreement, or Certificate of Incorporation).",
            "Project report / CMA data and 2–3 years financial projections (for larger loans).",
            "Last 12 months bank statements and GST returns (if GST-registered).",
            "ITRs for last 2–3 years (for existing enterprises) and existing loan sanction letters, if any.",
            "Machinery/vendor quotations and premises rent/ownership proof.",
        ],
        "steps": [
            {"title": "Complete Udyam Registration", "detail": "Ensure your business is officially classified as a Micro or Small Enterprise on udyamregistration.gov.in."},
            {"title": "Prepare financial pack", "detail": "Assemble your project report, expected P&L/cash flow, break-even analysis, and vendor quotations."},
            {"title": "Approach an MLI bank", "detail": "Apply to a CGTMSE Member Lending Institution (ask explicitly for credit guarantee cover without collateral)."},
            {"title": "Credit appraisal & sanction", "detail": "The bank underwrites your project viability and repayment capacity, then submits the account for CGTMSE guarantee."},
            {"title": "Pay guarantee fee & execute documents", "detail": "Pay the applicable guarantee fee (or opt for annual fee structure) and sign the loan agreement."},
            {"title": "Disbursement & ongoing reporting", "detail": "Funds are released for term capex or working capital; maintain clean GST/bank records for annual renewal."},
        ],
    },
    {
        "key": "stand_up_india",
        "name": "Stand-Up India Scheme",
        "short_name": "Stand-Up India",
        "category": "Greenfield diversity loan",
        "provider_type": "All Scheduled Commercial Banks",
        "min_amount": 1_000_000,
        "max_amount": 10_000_000,
        "tiers": "Composite loan ₹10L to ₹1 Cr (term + working capital)",
        "indicative_rate_min": "8.5",
        "indicative_rate_max": "12.0",
        "default_rate": "10.0",
        "max_tenure_months": 84,
        "collateral": "May be secured or backed by CGSSI credit guarantee as per bank policy",
        "subsidy": "No direct subsidy; structured margin requirement (at least 10% own contribution)",
        "official_url": "https://www.standupmitra.in/",
        "official_label": "standupmitra.in",
        "apply_url": "https://www.standupmitra.in/",
        "apply_label": "Stand-Up Mitra Portal",
        "eligibility": [
            "SC, ST, or Women entrepreneur aged 18+ years.",
            "Greenfield (first-time) enterprise in manufacturing, services, trading, or agri-allied sector.",
            "For non-individual entities: at least 51% shareholding and controlling stake held by SC/ST or woman entrepreneur.",
            "Borrower must not be in default with any bank or financial institution.",
            "Loan amount must be between ₹10 lakh and ₹1 crore (minimum 10% own margin money).",
        ],
        "documents": [
            "Identity, address, and PAN proof of applicant / co-applicants.",
            "Caste certificate (for SC/ST) or proof of 51%+ women/SC/ST shareholding for entities.",
            "Detailed Project Report (DPR) with financial projections and market justification.",
            "Premises ownership/lease proof and equipment/infrastructure quotations.",
            "Business registration proof (Udyam, Partnership/Incorporation docs, applicable licences).",
            "Applicant bank statements (last 6–12 months) and ITRs (if available).",
            "Proof of own margin money contribution (at least 10%).",
        ],
        "steps": [
            {"title": "Check greenfield & category criteria", "detail": "Confirm this is a first-time greenfield venture needing ₹10L–₹1 Cr and meeting the SC/ST or Women entrepreneur criteria."},
            {"title": "Register on Stand-Up Mitra portal", "detail": "Fill in your profile on standupmitra.in and request handholding support if you need DPR or training help."},
            {"title": "Submit project report & documents", "detail": "Upload KYC, shareholding/category proof, DPR, and quotations, or apply directly at your bank branch / Lead District Manager."},
            {"title": "Bank evaluation & guarantee check", "detail": "The bank appraises technical feasibility, financial viability, and whether CGSSI guarantee cover is used."},
            {"title": "Loan sanction & margin deposit", "detail": "Bring in your minimum 10% margin contribution and sign loan documentation."},
            {"title": "Composite loan disbursement", "detail": "Funds are released as a composite loan covering both capital assets (term) and working capital (OD/CC)."},
        ],
    },
    {
        "key": "bank_term_loan",
        "name": "Bank Business Term Loan / Machinery Loan",
        "short_name": "Bank Term Loan",
        "category": "Commercial bank loan",
        "provider_type": "Public Sector Banks, Private Banks & NBFCs",
        "min_amount": 50_000,
        "max_amount": 25_000_000,
        "tiers": "Fixed EMI repayment for equipment, renovation, shop fit-out, or expansion",
        "indicative_rate_min": "9.5",
        "indicative_rate_max": "15.5",
        "default_rate": "12.0",
        "max_tenure_months": 60,
        "collateral": "Hypothecation of financed asset; collateral often required for larger tickets",
        "subsidy": "None (interest paid is generally a deductible business expense — confirm with CA)",
        "official_url": "https://www.jansamarth.in/",
        "official_label": "jansamarth.in",
        "apply_url": "https://www.jansamarth.in/",
        "apply_label": "Compare lenders",
        "eligibility": [
            "Age typically 21–65 years with sound credit score (CIBIL 700+ preferred for best rates).",
            "For existing businesses: usually 1–3 years vintage with steady bank turnover (new units may need collateral/guarantor).",
            "Demonstrable repayment capacity (DSCR / operating profit covering EMI comfortably).",
            "Valid business registration (Udyam, GST if applicable, or entity incorporation docs).",
        ],
        "documents": [
            "Applicant & co-applicant KYC (Aadhaar, PAN, photos, address proof).",
            "Business registration proof (Udyam, Shop & Establishment, GST certificate, or Incorporation).",
            "Proforma invoices / quotations for machinery, equipment, or renovation.",
            "Last 12 months business bank account statements.",
            "Last 2–3 years ITRs, audited/CA-certified financial statements, and GST returns (for existing businesses).",
            "Existing loan statements (if any) and collateral property papers (for secured loans).",
        ],
        "steps": [
            {"title": "Compare lenders & total cost", "detail": "Compare interest rate type (fixed vs floating), processing fees (typically 1%–2%), and prepayment/foreclosure terms."},
            {"title": "Check credit score & EMI affordability", "detail": "Verify your CIBIL score and ensure monthly EMI stays comfortably within projected operating profit (ideally ≤30%–40%)."},
            {"title": "Gather KYC, financials & vendor quotes", "detail": "Compile bank statements, ITRs/projections, registrations, and signed quotations for equipment or fit-out."},
            {"title": "Submit formal application", "detail": "Apply online or at the bank branch where you hold your current account for faster verification."},
            {"title": "Underwriting & valuation", "detail": "The lender reviews cash flows, performs field/asset verification, and issues a sanction letter with final rate & fee terms."},
            {"title": "Execute agreement & disburse", "detail": "Sign the loan agreement and set up NACH/auto-debit; equipment loans are typically paid directly to the vendor."},
        ],
    },
    {
        "key": "working_capital_cc_od",
        "name": "Working Capital Loan (Cash Credit / Overdraft)",
        "short_name": "Working Capital CC/OD",
        "category": "Revolving credit facility",
        "provider_type": "Banks & Commercial Lenders",
        "min_amount": 50_000,
        "max_amount": 20_000_000,
        "tiers": "Revolving limit for inventory, raw materials, rent & receivables — interest only on amount used",
        "indicative_rate_min": "9.5",
        "indicative_rate_max": "14.5",
        "default_rate": "11.5",
        "max_tenure_months": 12,
        "collateral": "Hypothecation of stock & book debts (collateral/FD pledge for larger OD limits)",
        "subsidy": "None (pay interest only on daily utilised balance, not full limit)",
        "official_url": "https://www.jansamarth.in/",
        "official_label": "jansamarth.in",
        "apply_url": "https://www.jansamarth.in/",
        "apply_label": "Compare lenders",
        "eligibility": [
            "Best suited for active/operating businesses with recurring inventory, supplier, or receivable cycles.",
            "Typically 6–24 months business operating history with a current bank account (new units may get FD-backed OD).",
            "Consistent sales credits routed through the business bank account.",
            "Clean credit history and timely GST/statutory filings (if applicable).",
        ],
        "documents": [
            "KYC (Aadhaar, PAN, photos) and business address proof.",
            "Business registration (Udyam, GST certificate, Trade Licence / Shop & Establishment).",
            "Last 12 months current account bank statements.",
            "Latest stock statement, debtor/creditor ageing summary, and GST returns (if registered).",
            "Last 2 years ITRs & P&L / Balance Sheet (or projected turnover for small limits).",
            "Collateral / Fixed Deposit documents (if taking a secured OD).",
        ],
        "steps": [
            {"title": "Estimate cash-cycle gap", "detail": "Calculate how many days cash stays tied up in stock and unpaid customer bills before sales are collected."},
            {"title": "Choose CC vs OD vs FD-backed OD", "detail": "Pick Cash Credit against stock/receivables, Overdraft against turnover/property, or FD-backed OD for new businesses."},
            {"title": "Submit banking & stock records", "detail": "Provide 12 months bank statements, GST filings (if any), and current stock/receivables summary."},
            {"title": "Drawing power & limit sanction", "detail": "The bank sets your maximum limit and monthly drawing power (typically 75% of eligible stock minus margin)."},
            {"title": "Activate account & use selectively", "detail": "Withdraw only what you need for short-term operations; repay promptly as customer cash comes in to minimise interest."},
            {"title": "Annual renewal", "detail": "Submit updated stock statements monthly/quarterly and renew the facility annually with updated financials."},
        ],
    },
]


def _profile_facts_summary(profile: dict[str, Any]) -> dict[str, Any]:
    classification = profile.get("classification") or {}
    activity = classification.get("activity") or {}
    location = profile.get("location") or {}
    budget = profile.get("budget") or {}
    return {
        "activity_primary": (activity.get("primary") or "").lower(),
        "activity_detail": (activity.get("detail") or "").lower(),
        "stage": (profile.get("stage") or "").lower(),
        "state": location.get("state") or "",
        "city": location.get("city") or "",
        "budget": budget.get("amount"),
    }


def evaluate_loan_options(
    *,
    profile: dict[str, Any],
    principal: Decimal,
    annual_rate_percent: Decimal | None,
    tenure_months: int,
    moratorium_months: int = 0,
    monthly_operating_profit: Decimal | None = None,
    startup_total: Decimal | None = None,
    funding_gap: Decimal | None = None,
    currency: str = "INR",
) -> dict[str, Any]:
    """Return calculated EMI + profile-aware Indian business loan options."""
    facts = _profile_facts_summary(profile)
    effective_rate = annual_rate_percent if annual_rate_percent is not None else Decimal("10.5")
    emi_summary = compute_emi(
        principal=principal,
        annual_rate_percent=effective_rate,
        tenure_months=tenure_months,
        moratorium_months=moratorium_months,
    )

    # Affordability check against operating profit when known
    affordability: dict[str, Any]
    emi_val = Decimal(emi_summary["monthly_emi"])
    if monthly_operating_profit is None:
        affordability = {
            "status": "unknown",
            "label": "Profit not calculated yet",
            "ratio_percent": None,
            "remaining_profit": None,
            "message": "Add price, variable cost, volume, and monthly fixed costs to see whether your operating profit comfortably covers this EMI.",
        }
    elif monthly_operating_profit <= 0:
        affordability = {
            "status": "stretched",
            "label": "Not affordable at current inputs",
            "ratio_percent": None,
            "remaining_profit": str((monthly_operating_profit - emi_val).quantize(Decimal("0.01"))),
            "message": "Projected monthly operating profit is zero or negative, so repayments would need to come from reserves or higher revenue.",
        }
    else:
        ratio = (emi_val / monthly_operating_profit * Decimal("100")).quantize(Decimal("0.1"))
        remaining = (monthly_operating_profit - emi_val).quantize(Decimal("0.01"))
        if ratio <= Decimal("30"):
            st, lbl, msg = "comfortable", "Comfortable (≤30% of profit)", "EMI takes a healthy share of projected operating profit, leaving room for taxes, buffers, and growth."
        elif ratio <= Decimal("50"):
            st, lbl, msg = "manageable", "Manageable (30–50% of profit)", "EMI is workable, but a 10–20% dip in sales or prices could tighten monthly cash flow."
        else:
            st, lbl, msg = "stretched", "Stretched (>50% of profit)", "Consider a longer tenure, smaller loan amount, or lowering startup costs before borrowing."
        affordability = {
            "status": st,
            "label": lbl,
            "ratio_percent": str(ratio),
            "monthly_operating_profit": str(monthly_operating_profit.quantize(Decimal("0.01"))),
            "remaining_profit": str(remaining),
            "message": msg,
        }

    is_food = facts["activity_primary"] == "food" or any(
        w in facts["activity_detail"] for w in ("bakery", "food", "dairy", "pickle", "spice", "snack", "cafe", "restaurant", "catering")
    )
    is_new = facts["stage"] in {"idea", "pre_launch", "new", ""}
    principal_num = float(principal)

    evaluated: list[dict[str, Any]] = []
    for scheme in LOAN_SCHEMES:
        key = scheme["key"]
        in_range = scheme["min_amount"] <= principal_num <= scheme["max_amount"]
        fit_reasons: list[str] = []
        cautions: list[str] = []
        documents = list(scheme["documents"])
        if is_food and key != "pmfme":
            documents.append("FSSAI registration / licence (or application receipt) for food businesses.")

        status = "check_criteria"
        if not in_range:
            status = "out_of_range"
            if principal_num < scheme["min_amount"]:
                cautions.append(f"Minimum ticket is typically ₹{scheme['min_amount']:,}; your entered amount is lower.")
            else:
                cautions.append(f"Scheme cap is typically ₹{scheme['max_amount']:,}; you would need a split or higher-limit option for the excess.")
        else:
            fit_reasons.append(f"Your loan amount fits within the typical range (₹{scheme['min_amount']:,} – ₹{scheme['max_amount']:,}).")
            if key == "mudra_pmmy":
                status = "likely_eligible"
                fit_reasons.append("Open to new and existing non-farm micro/small enterprises without collateral.")
                if principal_num > 1_000_000:
                    cautions.append("Tarun Plus (₹10L–₹20L) applies only if you previously availed and repaid a Tarun loan.")
            elif key == "pmegp":
                if is_new:
                    status = "likely_eligible"
                    fit_reasons.append("Greenfield/new business matches PMEGP's new-unit requirement.")
                else:
                    status = "check_criteria"
                    cautions.append("First-time PMEGP is only for brand-new (greenfield) units, not existing businesses.")
            elif key == "pmfme":
                if is_food:
                    status = "likely_eligible"
                    fit_reasons.append("Matches your food business sector — offers up to 35% credit-linked subsidy (cap ₹10L).")
                    cautions.append("Confirm your specific activity qualifies as food processing (not dine-in/trading only) with the DRP.")
                else:
                    status = "out_of_range"
                    cautions.append("Sector-specific scheme restricted to micro food processing enterprises.")
            elif key == "cgtmse":
                status = "likely_eligible"
                fit_reasons.append("Collateral-free guarantee cover available for Udyam-registered Micro & Small Enterprises.")
            elif key == "stand_up_india":
                if is_new:
                    status = "check_criteria"
                    fit_reasons.append("Fits greenfield enterprise size (₹10L–₹1 Cr).")
                    cautions.append("Eligible only if applicant is SC, ST, or a Woman entrepreneur (51%+ stake).")
                else:
                    status = "check_criteria"
                    cautions.append("Restricted to greenfield (first-time) enterprises led by SC/ST or Women entrepreneurs.")
            elif key == "bank_term_loan":
                status = "check_criteria" if is_new else "likely_eligible"
                if is_new:
                    cautions.append("Banks often require collateral, guarantor, or stronger equity for brand-new businesses.")
                else:
                    fit_reasons.append("Well suited for equipment, fit-out, or expansion with established bank history.")
            elif key == "working_capital_cc_od":
                status = "check_criteria" if is_new else "likely_eligible"
                if is_new:
                    cautions.append("New businesses usually need FD-backed OD or 6–12 months of sales credits for regular CC/OD.")
                else:
                    fit_reasons.append("Ideal for inventory, raw materials, and supplier/customer cash cycles.")

        # Per-scheme EMI estimate at capped amount and scheme default rate
        capped_amount = min(principal, Decimal(str(scheme["max_amount"])))
        capped_tenure = min(tenure_months, scheme["max_tenure_months"])
        scheme_rate = Decimal(scheme["default_rate"])
        scheme_emi = compute_emi(
            principal=capped_amount,
            annual_rate_percent=scheme_rate,
            tenure_months=capped_tenure,
            moratorium_months=0,
        )

        evaluated.append(
            {
                **scheme,
                "documents": documents,
                "status": status,
                "status_label": {
                    "likely_eligible": "Likely eligible",
                    "check_criteria": "Check criteria",
                    "out_of_range": "Outside typical scope",
                }[status],
                "fit_reasons": fit_reasons,
                "cautions": cautions,
                "estimated_emi": {
                    "amount_used": str(capped_amount),
                    "rate_percent": str(scheme_rate),
                    "tenure_months": capped_tenure,
                    "monthly_emi": scheme_emi["monthly_emi"],
                    "total_interest": scheme_emi["total_interest"],
                    "capped": capped_amount < principal,
                },
            }
        )

    order = {"likely_eligible": 0, "check_criteria": 1, "out_of_range": 2}
    evaluated.sort(key=lambda item: order.get(item["status"], 9))

    return {
        "currency": currency,
        "emi": emi_summary,
        "affordability": affordability,
        "context": {
            "funding_gap": str(funding_gap) if funding_gap is not None else None,
            "startup_total": str(startup_total) if startup_total is not None else None,
            "monthly_operating_profit": str(monthly_operating_profit) if monthly_operating_profit is not None else None,
            "activity": facts["activity_detail"] or facts["activity_primary"] or None,
            "stage": facts["stage"] or None,
            "state": facts["state"] or None,
        },
        "options": evaluated,
        "disclaimer": (
            "Loan limits, indicative interest rates, subsidies, and eligibility rules are general guidance based on "
            "publicly published Indian MSME scheme guidelines and may change. Confirm exact current terms, processing fees, "
            "and documentation with the lending bank or official scheme portal before applying."
        ),
    }
