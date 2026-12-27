import json
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm.attributes import flag_modified

from app.models.report import Report
from app.schemas.report import InterviewEvaluationReportOutput, RecruiterNoteItem


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def create_report_version(
    db: AsyncSession,
    report_output: InterviewEvaluationReportOutput,
    candidate_id: str,
    job_id: str,
    interview_id: str,
    carry_forward_notes: Optional[List[Dict[str, Any]]] = None,
    carry_forward_decision: Optional[str] = None,
) -> Report:
    """
    Persists a new immutable report version while preserving previous versions,
    recruiter notes, and the human recruiter decision separately from AI output.
    """
    stmt = select(func.max(Report.version)).where(Report.interview_id == interview_id)
    res = await db.execute(stmt)
    max_ver = res.scalar() or 0
    new_ver = max_ver + 1

    preserved_notes = list(carry_forward_notes or [])
    if not preserved_notes and report_output.recruiter_notes:
        preserved_notes = [n.model_dump() for n in report_output.recruiter_notes]

    preserved_decision = carry_forward_decision or report_output.recruiter_decision or "NOT_DECIDED"

    report_output.version = new_ver
    report_output.recruiter_notes = [
        RecruiterNoteItem(**n) if isinstance(n, dict) else n for n in preserved_notes
    ]
    report_output.recruiter_decision = preserved_decision

    dump = report_output.model_dump()

    report = Report(
        candidate_id=candidate_id,
        job_id=job_id,
        interview_id=interview_id,
        version=new_ver,
        executive_summary=report_output.executive_summary,
        requirements_coverage_summary={
            "validated": report_output.validated_areas,
            "partially_validated": report_output.partially_validated_areas,
            "needs_validation": report_output.needs_validation_areas,
            "unresolved": report_output.unresolved_areas,
            "not_evaluated": report_output.not_evaluated_areas,
        },
        key_strengths=report_output.validated_areas,
        key_gaps=report_output.unresolved_areas + report_output.needs_validation_areas,
        recommended_next_steps=[
            ua.recommended_validation_method for ua in report_output.unanswered_evaluation_areas
        ],
        report_json=dump,
        recruiter_notes_json=preserved_notes,
        recruiter_decision=preserved_decision,
    )

    db.add(report)
    await db.flush()

    # Reassign a fresh dict copy and explicitly mark modified so SQLAlchemy persists the DB ID
    updated_dump = dict(dump)
    updated_dump["id"] = report.id
    report.report_json = updated_dump
    flag_modified(report, "report_json")
    report_output.id = report.id

    await db.commit()
    await db.refresh(report)
    return report


async def get_latest_report(
    db: AsyncSession,
    interview_id: str,
) -> Optional[Report]:
    stmt = (
        select(Report)
        .where(Report.interview_id == interview_id)
        .order_by(Report.version.desc())
        .limit(1)
    )
    res = await db.execute(stmt)
    return res.scalar_one_or_none()


async def list_report_versions(
    db: AsyncSession,
    interview_id: str,
) -> List[Report]:
    stmt = (
        select(Report)
        .where(Report.interview_id == interview_id)
        .order_by(Report.version.desc())
    )
    res = await db.execute(stmt)
    return list(res.scalars().all())


async def add_recruiter_note_to_report(
    db: AsyncSession,
    report_id: str,
    note_text: str,
    author_label: str = "recruiter",
) -> Report:
    stmt = select(Report).where(Report.id == report_id)
    res = await db.execute(stmt)
    report = res.scalar_one_or_none()
    if not report:
        raise ValueError(f"Report {report_id} not found.")

    raw_notes = report.recruiter_notes_json or []
    if isinstance(raw_notes, str):
        raw_notes = json.loads(raw_notes)
    notes = list(raw_notes)

    new_note = RecruiterNoteItem(
        author_type=author_label,
        note=note_text.strip(),
        created_at=_utcnow_iso(),
    ).model_dump()

    notes.append(new_note)
    report.recruiter_notes_json = notes
    flag_modified(report, "recruiter_notes_json")

    if isinstance(report.report_json, dict):
        rep_json = dict(report.report_json)
        rep_notes = list(rep_json.get("recruiter_notes") or [])
        rep_notes.append(new_note)
        rep_json["recruiter_notes"] = rep_notes
        report.report_json = rep_json
        flag_modified(report, "report_json")

    await db.commit()
    await db.refresh(report)
    return report


async def update_recruiter_decision_in_report(
    db: AsyncSession,
    report_id: str,
    decision: str,
) -> Report:
    allowed = ["PROCEED", "HOLD", "DO_NOT_PROCEED", "REQUEST_ADDITIONAL_VALIDATION", "NOT_DECIDED"]
    if decision not in allowed:
        raise ValueError(f"Invalid decision '{decision}'. Allowed: {allowed}")

    stmt = select(Report).where(Report.id == report_id)
    res = await db.execute(stmt)
    report = res.scalar_one_or_none()
    if not report:
        raise ValueError(f"Report {report_id} not found.")

    report.recruiter_decision = decision
    if isinstance(report.report_json, dict):
        rep_json = dict(report.report_json)
        rep_json["recruiter_decision"] = decision
        report.report_json = rep_json
        flag_modified(report, "report_json")

    await db.commit()
    await db.refresh(report)
    return report
