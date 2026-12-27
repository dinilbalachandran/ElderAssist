import json

WEIGHTS = {
    "age": 25.0,
    "income": 20.0,
    "status": 25.0,
    "documents": 20.0,
    "benefit": 10.0,
}

AGE_NEAR_YEARS = 2
INCOME_NEAR_RATIO = 1.10


def _parse_json_list(raw_value):
    """Safely parse a JSON array column (or Python list) into trimmed strings."""
    if not raw_value:
        return []
    if isinstance(raw_value, list):
        return [str(item).strip() for item in raw_value if str(item).strip()]
    try:
        parsed = json.loads(raw_value)
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]
    except (TypeError, ValueError):
        pass
    return []


def _format_inr(amount):
    val = float(amount)
    return f"{val:,.0f}" if val.is_integer() else f"{val:,.2f}"


def evaluate_scheme(profile, scheme, max_benefit):
    """Compute weighted match score, eligibility bucket, and explanations for one scheme."""
    age = int(profile["age"])
    annual_income = float(profile["annual_income"])
    user_gender = (profile.get("gender") or "").strip()
    is_bpl = bool(profile.get("is_bpl"))
    has_disability = bool(profile.get("has_disability"))
    is_widow = bool(profile.get("is_widow"))

    user_docs = _parse_json_list(profile.get("available_documents"))
    user_docs_lookup = {doc.lower() for doc in user_docs}

    min_age = int(scheme["min_age"])
    max_income = (
        float(scheme["max_income"]) if scheme.get("max_income") is not None else None
    )
    monthly_benefit = float(scheme.get("monthly_benefit") or 0.0)
    eligible_gender = (scheme.get("eligible_gender") or "All").strip()
    required_docs = _parse_json_list(scheme.get("required_documents"))

    reasons = []
    gaps = []

    # 1. Age Criteria (25 pts)
    if age >= min_age:
        age_score = WEIGHTS["age"]
        age_ok = True
        age_near = False
        reasons.append(f"Age {age} meets minimum requirement ({min_age}+).")
    elif 0 < (min_age - age) <= AGE_NEAR_YEARS:
        age_score = WEIGHTS["age"] * 0.5
        age_ok = False
        age_near = True
        years_left = min_age - age
        unit = "year" if years_left == 1 else "years"
        gaps.append(
            f"Age is {years_left} {unit} below the minimum ({min_age}+)."
        )
    else:
        age_score = 0.0
        age_ok = False
        age_near = False
        gaps.append(f"Age {age} is below the minimum requirement ({min_age}+).")

    # 2. Income Limit (20 pts)
    if max_income is None:
        income_score = WEIGHTS["income"]
        income_ok = True
        income_near = False
        reasons.append("No annual household income ceiling.")
    elif annual_income <= max_income:
        income_score = WEIGHTS["income"]
        income_ok = True
        income_near = False
        reasons.append(
            f"Annual income Rs. {_format_inr(annual_income)} is within limit (Rs. {_format_inr(max_income)})."
        )
    elif max_income > 0 and annual_income <= max_income * INCOME_NEAR_RATIO:
        income_score = WEIGHTS["income"] * 0.5
        income_ok = False
        income_near = True
        over_by = annual_income - max_income
        gaps.append(
            f"Annual income is Rs. {_format_inr(over_by)} above the Rs. {_format_inr(max_income)} limit (within 10%)."
        )
    else:
        income_score = 0.0
        income_ok = False
        income_near = False
        gaps.append(
            f"Annual income Rs. {_format_inr(annual_income)} exceeds limit (Rs. {_format_inr(max_income)})."
        )

    # 3. Special Status & Gender Criteria (25 pts)
    special_checks = []
    if eligible_gender != "All":
        if user_gender.lower() == eligible_gender.lower():
            special_checks.append((True, f"Gender requirement met ({eligible_gender})."))
        elif not user_gender:
            special_checks.append(
                (False, f"Gender not set in profile (scheme requires {eligible_gender}).")
            )
        else:
            special_checks.append(
                (False, f"Scheme is limited to {eligible_gender} applicants.")
            )

    if scheme.get("requires_bpl"):
        if is_bpl:
            special_checks.append((True, "BPL household requirement met."))
        else:
            special_checks.append((False, "Requires Below Poverty Line (BPL) status."))

    if scheme.get("requires_disability"):
        if has_disability:
            special_checks.append((True, "Disability status requirement met."))
        else:
            special_checks.append((False, "Requires certified disability status."))

    if scheme.get("requires_widow"):
        if is_widow:
            special_checks.append((True, "Widow / widower status requirement met."))
        else:
            special_checks.append((False, "Requires widow / widower status."))

    if not special_checks:
        status_score = WEIGHTS["status"]
        core_status_ok = True
        reasons.append("Open to all senior citizens meeting age and income rules.")
    else:
        passed_checks = sum(1 for ok, _ in special_checks if ok)
        status_score = WEIGHTS["status"] * (passed_checks / len(special_checks))
        core_status_ok = passed_checks == len(special_checks)
        for ok, msg in special_checks:
            if ok:
                reasons.append(msg)
            else:
                gaps.append(msg)

    # 4. Document Readiness (20 pts)
    matched_docs = [doc for doc in required_docs if doc.lower() in user_docs_lookup]
    missing_docs = [doc for doc in required_docs if doc.lower() not in user_docs_lookup]

    if not required_docs:
        doc_score = WEIGHTS["documents"]
        reasons.append("No specific supporting documents listed.")
    else:
        doc_score = WEIGHTS["documents"] * (len(matched_docs) / len(required_docs))
        if not missing_docs:
            reasons.append(f"All {len(required_docs)} required documents are available.")
        elif len(missing_docs) == 1:
            gaps.append(f"Missing 1 required document: {missing_docs[0]}.")
        else:
            gaps.append(
                f"Missing {len(missing_docs)} required documents: {', '.join(missing_docs)}."
            )

    # 5. Financial Benefit & Relevance Weight (10 pts)
    if max_benefit > 0:
        benefit_score = WEIGHTS["benefit"] * (monthly_benefit / max_benefit)
    else:
        benefit_score = 0.0

    match_percentage = round(
        min(
            100.0,
            max(0.0, age_score + income_score + status_score + doc_score + benefit_score),
        ),
        1,
    )

    # Classification into eligible / near_eligible / not_eligible
    near_gap_count = int(age_near) + int(income_near) + (1 if len(missing_docs) == 1 else 0)
    hard_fail = (
        (not core_status_ok)
        or (not age_ok and not age_near)
        or (not income_ok and not income_near)
        or (len(missing_docs) > 1)
    )

    if not hard_fail and age_ok and income_ok and len(missing_docs) == 0:
        status = "eligible"
        status_label = "Eligible"
    elif not hard_fail and near_gap_count >= 1:
        status = "near_eligible"
        status_label = "Near-Eligible"
    else:
        status = "not_eligible"
        status_label = "Not Eligible"

    return {
        "id": scheme["id"],
        "name": scheme["name"],
        "category": scheme["category"],
        "description": scheme["description"],
        "monthly_benefit": monthly_benefit,
        "min_age": min_age,
        "max_income": max_income,
        "eligible_gender": eligible_gender,
        "application_url": scheme.get("application_url"),
        "required_documents": required_docs,
        "matched_documents": matched_docs,
        "missing_documents": missing_docs,
        "status": status,
        "status_label": status_label,
        "match_percentage": match_percentage,
        "reasons": reasons,
        "gaps": gaps,
        "breakdown": {
            "age": round(age_score, 1),
            "income": round(income_score, 1),
            "status": round(status_score, 1),
            "documents": round(doc_score, 1),
            "benefit": round(benefit_score, 1),
        },
    }


def recommend_schemes(profile, schemes):
    """Evaluate and rank all active welfare schemes for a senior citizen profile."""
    if not schemes:
        return {
            "eligible": [],
            "near_eligible": [],
            "not_eligible": [],
            "all_results": [],
            "summary": {
                "total_schemes": 0,
                "eligible_count": 0,
                "near_eligible_count": 0,
                "not_eligible_count": 0,
                "total_eligible_monthly_benefit": 0.0,
            },
        }

    max_benefit = max(float(s.get("monthly_benefit") or 0.0) for s in schemes)
    results = [evaluate_scheme(profile, s, max_benefit) for s in schemes]

    sort_key = lambda item: (-item["match_percentage"], -item["monthly_benefit"], item["name"].lower())
    eligible = sorted([r for r in results if r["status"] == "eligible"], key=sort_key)
    near_eligible = sorted([r for r in results if r["status"] == "near_eligible"], key=sort_key)
    not_eligible = sorted([r for r in results if r["status"] == "not_eligible"], key=sort_key)

    return {
        "eligible": eligible,
        "near_eligible": near_eligible,
        "not_eligible": not_eligible,
        "all_results": eligible + near_eligible + not_eligible,
        "summary": {
            "total_schemes": len(results),
            "eligible_count": len(eligible),
            "near_eligible_count": len(near_eligible),
            "not_eligible_count": len(not_eligible),
            "total_eligible_monthly_benefit": sum(r["monthly_benefit"] for r in eligible),
        },
    }


if __name__ == "__main__":
    from database.db import get_db_connection

    conn = get_db_connection()
    try:
        profile_row = conn.execute(
            """
            SELECT p.* FROM profiles p
            JOIN users u ON u.id = p.user_id
            WHERE u.email = ?
            """,
            ("senior@elderassist.local",),
        ).fetchone()
        scheme_rows = conn.execute(
            "SELECT * FROM welfare_schemes WHERE is_active = 1"
        ).fetchall()
    finally:
        conn.close()

    if not profile_row:
        print("Demo senior profile not found. Run: python -m database.seed")
    else:
        output = recommend_schemes(dict(profile_row), [dict(r) for r in scheme_rows])
        print("Summary:", output["summary"])
        print("-" * 78)
        for item in output["all_results"]:
            print(
                f"{item['status_label']:13} | {item['match_percentage']:5.1f}% | "
                f"Rs.{item['monthly_benefit']:6,.0f} | {item['name']}"
            )
            if item["gaps"]:
                print(f"              Gaps: {' | '.join(item['gaps'])}")