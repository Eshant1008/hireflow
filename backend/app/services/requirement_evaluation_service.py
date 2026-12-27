from typing import List, Dict, Any, Tuple
from app.schemas.report import RequirementEvaluation, UnansweredEvaluationArea, ContradictionItem


def build_requirement_evaluations(
    requirements: List[Dict[str, Any]],
    coverage_links: List[Dict[str, Any]],
    interview_questions: List[Dict[str, Any]],
    interview_evidence: List[Dict[str, Any]] | None = None,
) -> Tuple[List[RequirementEvaluation], List[UnansweredEvaluationArea], List[ContradictionItem]]:
    """
    Computes interview requirement evaluations, unanswered areas, and contradictions deterministically.
    Keeps resume evidence status distinct from interview evaluation status:
    - Unasked resume-evidenced requirements are marked NOT_EVALUATED for interview validation,
      with their resume evidence summary preserved.
    """
    links_by_req = {link["job_requirement_id"]: link for link in coverage_links if "job_requirement_id" in link}
    qs_by_req: Dict[str, List[Dict[str, Any]]] = {}
    for q in interview_questions:
        rid = q.get("job_requirement_id")
        if rid:
            qs_by_req.setdefault(rid, []).append(q)

    intv_ev_by_req: Dict[str, List[Dict[str, Any]]] = {}
    for ev in (interview_evidence or []):
        rid = ev.get("job_requirement_id")
        if rid:
            intv_ev_by_req.setdefault(rid, []).append(ev)

    evaluations: List[RequirementEvaluation] = []
    unanswered: List[UnansweredEvaluationArea] = []
    contradictions: List[ContradictionItem] = []

    for req in requirements:
        rid = req["id"]
        rname = req.get("name", "Requirement")
        cat = req.get("category", "technical_skill")
        prio = req.get("importance", "must_have")

        link = links_by_req.get(rid)
        qs = qs_by_req.get(rid, [])
        scoped_intv_ev = intv_ev_by_req.get(rid, [])
        scoped_intv_ev_ids = [ev["id"] for ev in scoped_intv_ev if ev.get("id")]
        resume_ev_ids = link.get("evidence_ids", []) if link else []
        missing_aspects = list(link.get("missing_aspects", [])) if link else []

        # Default strictly reflects interview evaluation status (NOT resume status masquerading as VALIDATED)
        status = "NOT_EVALUATED"
        val_summary = "Not evaluated in interview yet."
        if link and link.get("status"):
            ev_summary = f"[Resume: {link['status']}] {link.get('reasoning', '')}".strip()
        else:
            ev_summary = "No evidence mapping recorded from submitted material."

        has_answered_q = False
        has_skipped_q = False
        has_conflict = False

        # Respect explicit interview_validation_status stored on the link if already recorded
        stored_intv_status = (link or {}).get("interview_validation_status")
        if stored_intv_status:
            stored_map = {
                "Validated": "VALIDATED",
                "Partially Validated": "PARTIALLY_VALIDATED",
                "Clarification Required": "CLARIFICATION_REQUIRED",
                "Unresolved": "UNRESOLVED",
                "Not Evaluated": "NOT_EVALUATED",
            }
            status = stored_map.get(stored_intv_status, status)

        for q in qs:
            q_stat = str(q.get("status") or "").upper()
            q_answers = q.get("answers") or []
            latest_answers = [a for a in q_answers if a.get("is_latest", True)] or q_answers

            if q_stat == "SKIPPED":
                has_skipped_q = True
            elif latest_answers or q_stat in {"ANSWERED", "VALIDATED", "NEEDS_FOLLOWUP"}:
                has_answered_q = True

            for ans in latest_answers:
                assessment = ans.get("assessment") or {}
                if not isinstance(assessment, dict):
                    assessment = {}
                ans_assess = str(assessment.get("answer_assessment") or "").lower()
                if assessment.get("missing_aspects"):
                    for m in assessment["missing_aspects"]:
                        if m not in missing_aspects:
                            missing_aspects.append(m)

                if assessment.get("conflict_detected") or ans_assess == "clarification_required":
                    has_conflict = True
                    status = "CLARIFICATION_REQUIRED"
                    val_summary = (
                        assessment.get("conflict_details")
                        or f"Clarification required between submitted material and interview response for {rname}."
                    )
                    contradictions.append(
                        ContradictionItem(
                            type="CLARIFICATION_REQUIRED",
                            description=val_summary,
                            resume_evidence_ids=resume_ev_ids,
                            interview_evidence_ids=scoped_intv_ev_ids,
                            clarification_question=(
                                assessment.get("suggested_follow_up")
                                or f"Could you clarify your specific role regarding {rname}?"
                            ),
                        )
                    )
                elif not has_conflict:
                    if ans_assess == "validated" or q_stat == "VALIDATED":
                        status = "VALIDATED"
                        val_summary = assessment.get("evidence_summary") or f"Validated during interview: \"{q.get('question_text', '')}\""
                        missing_aspects = []
                    elif ans_assess == "partially_validated" or q_stat == "NEEDS_FOLLOWUP":
                        if status != "VALIDATED":
                            status = "PARTIALLY_VALIDATED"
                            val_summary = assessment.get("evidence_summary") or f"Partially validated; follow-up needed for {rname}."
                    elif ans_assess in {"not_validated", "unclear"}:
                        if status not in {"VALIDATED", "PARTIALLY_VALIDATED"}:
                            status = "UNRESOLVED"
                            val_summary = assessment.get("evidence_summary") or f"Insufficient interview evidence recorded for {rname}."

        if not has_answered_q:
            reason = (
                "Question skipped by recruiter."
                if has_skipped_q
                else "Requirement was not evaluated during the interview."
            )
            val_summary = reason
            if status != "CLARIFICATION_REQUIRED":
                status = "NOT_EVALUATED"
            unanswered.append(
                UnansweredEvaluationArea(
                    requirement_id=rid,
                    requirement_name=rname,
                    reason=reason,
                    recommended_validation_method=f"Ask candidate to walk through a concrete implementation of {rname}.",
                )
            )
        elif status in {"PARTIALLY_VALIDATED", "UNRESOLVED", "CLARIFICATION_REQUIRED"}:
            unanswered.append(
                UnansweredEvaluationArea(
                    requirement_id=rid,
                    requirement_name=rname,
                    reason=f"Requirement remains {status.replace('_', ' ').title()} after interview.",
                    recommended_validation_method=(
                        f"Follow up specifically on: {', '.join(missing_aspects)}."
                        if missing_aspects
                        else f"Request additional concrete evidence regarding {rname}."
                    ),
                )
            )

        evaluations.append(
            RequirementEvaluation(
                requirement_id=rid,
                requirement_name=rname,
                category=cat,
                priority=prio,
                status=status,
                resume_evidence_ids=resume_ev_ids,
                interview_evidence_ids=scoped_intv_ev_ids,
                evidence_summary=ev_summary,
                interview_validation=val_summary,
                missing_aspects=missing_aspects,
                clarification_needed=(status == "CLARIFICATION_REQUIRED"),
                recommended_validation_method=(
                    f"Probe {rname} in follow-up session." if status != "VALIDATED" else None
                ),
            )
        )

    return evaluations, unanswered, contradictions
