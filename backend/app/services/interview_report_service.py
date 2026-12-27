from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.report import Report
from app.models.audit import AuditEvent
from app.schemas.report import InterviewEvaluationReportOutput
from app.services.evidence_aggregation_service import aggregate_interview_context
from app.services.requirement_evaluation_service import build_requirement_evaluations
from app.agents.interview_report_agent import generate_interview_report_analysis
from app.services.report_version_service import (
    create_report_version,
    get_latest_report,
    list_report_versions,
    add_recruiter_note_to_report,
    update_recruiter_decision_in_report,
)


def _reconcile_area_lists(report_output: InterviewEvaluationReportOutput) -> None:
    """Derive summary area lists consistently from reconciled requirement_evaluations."""
    report_output.validated_areas = [
        e.requirement_name for e in report_output.requirement_evaluations if e.status == "VALIDATED"
    ]
    report_output.partially_validated_areas = [
        e.requirement_name for e in report_output.requirement_evaluations if e.status == "PARTIALLY_VALIDATED"
    ]
    report_output.needs_validation_areas = [
        e.requirement_name for e in report_output.requirement_evaluations if e.status in {"NEEDS_VALIDATION", "CLARIFICATION_REQUIRED"}
    ]
    report_output.unresolved_areas = [
        e.requirement_name for e in report_output.requirement_evaluations if e.status == "UNRESOLVED"
    ]
    report_output.not_evaluated_areas = [
        e.requirement_name for e in report_output.requirement_evaluations if e.status == "NOT_EVALUATED"
    ]


async def generate_or_regenerate_report(
    db: AsyncSession,
    interview_id: str,
    actor_id: Optional[str] = None,
) -> Report:
    """
    Generates a new standardized report version reconciled strictly against persisted evidence,
    preserving prior versions, recruiter notes, and human decisions.
    """
    context = await aggregate_interview_context(db, interview_id)

    # Always compute authoritative deterministic evaluations from persisted DB records
    det_evals, det_unanswered, det_contradictions = build_requirement_evaluations(
        context.get("requirements", []),
        context.get("coverage_links", []),
        context.get("interview_questions", []),
        context.get("interview_evidence", []),
    )

    report_output: InterviewEvaluationReportOutput = generate_interview_report_analysis(context)

    # Reconcile AI output against real DB requirements & evidence IDs (prevent dropped reqs or fabricated IDs)
    ai_by_req = {e.requirement_id: e for e in report_output.requirement_evaluations if e.requirement_id}
    reconciled = []
    for det in det_evals:
        ai_ev = ai_by_req.get(det.requirement_id)
        if ai_ev:
            # Ground IDs and authoritative status strictly in deterministic evidence state;
            # keep AI prose summaries only if present and non-empty.
            det.evidence_summary = ai_ev.evidence_summary or det.evidence_summary
            det.interview_validation = ai_ev.interview_validation or det.interview_validation
            if not det.missing_aspects and ai_ev.missing_aspects:
                det.missing_aspects = ai_ev.missing_aspects
        reconciled.append(det)

    report_output.requirement_evaluations = reconciled
    report_output.unanswered_evaluation_areas = det_unanswered
    report_output.contradictions = det_contradictions if det_contradictions else report_output.contradictions
    _reconcile_area_lists(report_output)

    report_output.audit_metadata = {
        **(report_output.audit_metadata or {}),
        "reconciled_with_db": True,
        "requirement_count": len(reconciled),
        "interview_evidence_count": len(context.get("interview_evidence", [])),
    }

    report = await create_report_version(
        db=db,
        report_output=report_output,
        candidate_id=context["candidate_id"],
        job_id=context["job_id"],
        interview_id=interview_id,
        carry_forward_notes=context.get("previous_recruiter_notes"),
        carry_forward_decision=context.get("previous_recruiter_decision"),
    )

    action_name = "INTERVIEW_REPORT_REGENERATED" if report.version > 1 else "INTERVIEW_REPORT_GENERATED"
    db.add(
        AuditEvent(
            candidate_id=context["candidate_id"],
            job_id=context["job_id"],
            actor_type="recruiter" if actor_id else "system",
            actor_id=actor_id or "interview_report_agent",
            action=action_name,
            details={
                "interview_id": interview_id,
                "report_id": report.id,
                "version": report.version,
                "validated_count": len(report_output.validated_areas),
                "unresolved_count": len(report_output.unresolved_areas),
                "unanswered_count": len(report_output.unanswered_evaluation_areas),
                "contradiction_count": len(report_output.contradictions),
            },
        )
    )
    await db.commit()
    return report


async def get_interview_report(
    db: AsyncSession,
    interview_id: str,
) -> Optional[Report]:
    """Read-only fetch of latest report (no DB mutation on GET)."""
    return await get_latest_report(db, interview_id)


async def get_all_interview_reports(
    db: AsyncSession,
    interview_id: str,
) -> List[Report]:
    return await list_report_versions(db, interview_id)


async def add_report_note(
    db: AsyncSession,
    report_id: str,
    note_text: str,
    actor_id: Optional[str] = None,
) -> Report:
    report = await add_recruiter_note_to_report(db, report_id, note_text, author_label="recruiter")
    db.add(
        AuditEvent(
            candidate_id=report.candidate_id,
            job_id=report.job_id,
            actor_type="recruiter",
            actor_id=actor_id or "recruiter",
            action="RECRUITER_NOTE_ADDED",
            details={
                "report_id": report_id,
                "interview_id": report.interview_id,
                "note_length": len(note_text),
            },
        )
    )
    await db.commit()
    return report


async def update_report_decision(
    db: AsyncSession,
    report_id: str,
    decision: str,
    actor_id: Optional[str] = None,
) -> Report:
    report = await update_recruiter_decision_in_report(db, report_id, decision)
    db.add(
        AuditEvent(
            candidate_id=report.candidate_id,
            job_id=report.job_id,
            actor_type="recruiter",
            actor_id=actor_id or "recruiter",
            action="RECRUITER_DECISION_UPDATED",
            details={
                "report_id": report_id,
                "interview_id": report.interview_id,
                "decision": decision,
            },
        )
    )
    await db.commit()
    return report
