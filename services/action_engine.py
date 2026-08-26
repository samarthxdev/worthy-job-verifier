"""
services/action_engine.py
==========================
Phase 5 "What Would Change Our Decision?" Action Engine Service for JobGuard.
Produces 1-3 highly specific, prioritized, decision-aware actionable steps based on:
- Phase 1 "Should I Apply?" Verdict (WORTH APPLYING | APPLY WITH CAUTION | DO NOT APPLY)
- Phase 2 Risk × Fit Quadrant (APPLY | EXPLORE | CHECK FIRST | AVOID)
- Phase 3 Evidence Items (Traceable signals from Stage 4-7)
- Phase 4 Job Passport Artifact

Controlled Action Categories:
- VERIFY: Employer / recruiter / portal verification.
- UPDATE: Candidate resume / skill profile update.
- CLARIFY: Salary / compensation structure clarification.
- RECHECK: Re-analyze after obtaining missing data.
- NO_ACTION: No significant blockers detected.

Strict Rules:
1. NO generic advice generators — every recommendation MUST trace to an observed signal.
2. NO blaming candidate for high-risk jobs (Distinguishes JOB-SIDE vs. CANDIDATE-SIDE vs. INFO-SIDE).
3. NO manufacturing artificial warnings for strong opportunities.
4. NO false certainty — recommendations state "Verification reduces current uncertainty", not absolute guarantees.
"""

from typing import Dict, List, Any, Optional

class ActionItem:
    """Dataclass-like dict representing a single decision-aware actionable step."""
    def __init__(
        self,
        action_type: str,     # 'VERIFY' | 'UPDATE' | 'CLARIFY' | 'RECHECK' | 'NO_ACTION'
        problem_side: str,    # 'JOB-SIDE' | 'CANDIDATE-SIDE' | 'INFO-SIDE' | 'NONE'
        title: str,
        problem_statement: str,
        action_text: str,
        traced_evidence_title: str
    ):
        self.action_type = action_type
        self.problem_side = problem_side
        self.title = title
        self.problem_statement = problem_statement
        self.action_text = action_text
        self.traced_evidence_title = traced_evidence_title

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action_type": self.action_type,
            "problem_side": self.problem_side,
            "title": self.title,
            "problem_statement": self.problem_statement,
            "action_text": self.action_text,
            "traced_evidence_title": self.traced_evidence_title
        }

class ActionEngineService:
    """Generates decision-aware actionable steps prioritized by severity."""

    def generate_actions(
        self,
        verdict: str,
        quadrant: str,
        evidence_items: List[Dict[str, Any]],
        salary_info: Dict[str, Any],
        match_result: Dict[str, Any],
        safety_info: Dict[str, Any]
    ) -> Dict[str, Any]:

        actions: List[Dict[str, Any]] = []

        is_high_risk = safety_info.get('risk_level') == 'HIGH RISK' or safety_info.get('is_fake', False)
        is_high_fit = match_result.get('candidate_match_score', 0) >= 65
        missing_skills = match_result.get('missing_skills', [])
        salary_disclosed = salary_info.get('salary_disclosed', False)

        # If job is WORTH APPLYING and safe, do NOT invent INFO-SIDE issues unless there are real warnings!
        is_worth_applying = "WORTH APPLYING" in verdict and not is_high_risk

        # --- 1. JOB-SIDE ACTIONS (CRITICAL / SAFETY VERIFICATION) ---
        for item in evidence_items:
            code = item.get('field', '')
            sev = item.get('severity', '')

            if sev == 'CRITICAL' and code == 'application_fee':
                actions.append(ActionItem(
                    action_type="VERIFY",
                    problem_side="JOB-SIDE",
                    title="Confirm Application Fee Legitimacy",
                    problem_statement="An application or processing fee was detected in the job posting.",
                    action_text="Confirm directly with the company whether any payment is actually required. Do not pay or provide financial information while the posting remains unverified.",
                    traced_evidence_title=item.get('title', 'Application Fee')
                ).to_dict())

            elif sev == 'WARNING' and code == 'email_domain':
                actions.append(ActionItem(
                    action_type="VERIFY",
                    problem_side="JOB-SIDE",
                    title="Verify Recruiter Credentials",
                    problem_statement="The recruiter contact email uses a public domain rather than an official corporate domain.",
                    action_text="Verify the recruiter's identity through the company's official corporate website or LinkedIn page before sending sensitive documents.",
                    traced_evidence_title=item.get('title', 'Public Email Domain')
                ).to_dict())

            elif sev == 'WARNING' and code == 'has_website':
                actions.append(ActionItem(
                    action_type="VERIFY",
                    problem_side="JOB-SIDE",
                    title="Check Corporate Digital Footprint",
                    problem_statement="No official corporate website URL was identified in the posting.",
                    action_text="Search for the employer on official corporate registries or corporate career portals to confirm company legitimacy.",
                    traced_evidence_title=item.get('title', 'Missing Website')
                ).to_dict())

            elif sev == 'WARNING' and code == 'salary_anomaly':
                actions.append(ActionItem(
                    action_type="CLARIFY",
                    problem_side="JOB-SIDE",
                    title="Clarify Compensation Structure",
                    problem_statement="Advertised salary is significantly above model market estimates.",
                    action_text="Clarify total compensation breakdown (base vs. performance bonuses vs. commission) during initial screening call.",
                    traced_evidence_title=item.get('title', 'Salary Anomaly')
                ).to_dict())

        # --- 2. CANDIDATE-SIDE ACTIONS (QUALIFICATION / RESUME UPDATES) ---
        # Triggered when candidate fit has gaps, BUT ONLY IF JOB IS NOT SEVERE HIGH RISK
        if not is_high_risk and missing_skills:
            top_missing = missing_skills[0]
            actions.append(ActionItem(
                action_type="UPDATE",
                problem_side="CANDIDATE-SIDE",
                title=f"Review '{top_missing}' Requirement",
                problem_statement=f"'{top_missing}' is listed as a required technical skill but was not detected in your resume.",
                action_text=f"If you possess '{top_missing}' experience that was omitted, update your resume and re-analyze to improve candidate fit score.",
                traced_evidence_title="Missing Technical Requirements"
            ).to_dict())

        # --- 3. INFORMATION-SIDE ACTIONS (MISSING DISCLOSURES) ---
        # Only suggest clarification if NOT a clear WORTH APPLYING decision without warnings
        if not salary_disclosed and not is_high_risk and not is_worth_applying:
            actions.append(ActionItem(
                action_type="CLARIFY",
                problem_side="INFO-SIDE",
                title="Confirm Salary Compensation Range",
                problem_statement="Employer did not disclose salary information in the initial job description.",
                action_text="Confirm compensation details during the recruiter screening call before investing extensive interview time.",
                traced_evidence_title="Salary Not Disclosed"
            ).to_dict())

        # --- 4. PRIORITIZE & CAP TO 1-3 ACTIONS ---
        side_rank = {'JOB-SIDE': 1, 'CANDIDATE-SIDE': 2, 'INFO-SIDE': 3, 'NONE': 4}
        sorted_actions = sorted(actions, key=lambda x: side_rank.get(x['problem_side'], 4))
        prioritized_actions = sorted_actions[:3]

        # --- 5. HANDLING STRONG OPPORTUNITIES OR UNRESOLVABLE SCAMS ---
        if (is_worth_applying and not prioritized_actions) or not prioritized_actions:
            prioritized_actions = [ActionItem(
                action_type="NO_ACTION",
                problem_side="NONE",
                title="No Significant Blockers Detected",
                problem_statement="The job listing appears safe and your candidate match is strong.",
                action_text="No major corrective actions required. Prepare your application materials and apply directly through the official company portal.",
                traced_evidence_title="Strong Opportunity Alignment"
            ).to_dict()]

        elif "DO NOT APPLY" in verdict and is_high_risk and not prioritized_actions:
            prioritized_actions = [ActionItem(
                action_type="VERIFY",
                problem_side="JOB-SIDE",
                title="Severe Safety Risk Blocker",
                problem_statement="Multiple severe security red flags prevent recommending this role.",
                action_text="At this point, we do not have enough evidence to recommend applying. Independent verification of employer credentials is strictly required.",
                traced_evidence_title="Severe Safety Concerns Identified"
            ).to_dict()]

        # Generate summary statement
        if prioritized_actions[0]['action_type'] == 'NO_ACTION':
            summary_statement = "Nothing significant currently requires action. The opportunity appears suitable based on available information."
        elif is_high_risk:
            summary_statement = "The main blockers are job safety risks. Focus on verifying employer legitimacy rather than updating qualifications."
        else:
            summary_statement = f"Resolving the {len(prioritized_actions)} prioritized action(s) below will reduce current uncertainty and improve application fit."

        return {
            "summary_statement": summary_statement,
            "action_count": len(prioritized_actions),
            "actions": prioritized_actions
        }
