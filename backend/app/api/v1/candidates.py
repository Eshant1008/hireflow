import asyncio
import hashlib
import json
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, File, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy import delete, func

from app.core.database import get_db
from app.core.deps import Principal, require_recruiter_or_admin
from app.models.job import Job, JobRequirement
from app.models.candidate import Candidate, CandidateDocument
from app.models.evidence import (
    CandidateEvidence,
    RequirementEvidenceLink,
    RequirementEvidenceAssociation,
)
from app.models.interview import Interview, InterviewQuestion, InterviewAnswer
from app.models.report import Report
from app.models.audit import AuditEvent
from app.schemas.candidate import CandidateResponse
from app.schemas.evidence import CandidateEvidenceResponse, RequirementEvidenceLinkResponse
from app.schemas.grouping import JobCandidateGroupsResponse
from app.schemas.mapping_agent import CandidateRequirementMappingBundle
from app.schemas.search_agent import (
    CandidateSearchRequest,
    CandidateSearchResponse,
    SearchSuggestionResponse,
)
from app.services.doc_parser import parse_document_bytes, validate_upload_file, DocumentParsingError
from app.services.storage_service import get_storage_backend, sanitize_display_filename, StorageError
from app.agents.candidate_agent import analyze_candidate_resume
from app.agents.mapping_agent import map_candidate_to_job_requirements
from app.services.candidate_grouping_service import get_job_candidate_groups
from app.services.search_service import execute_candidate_search
from app.services.evidence_chain_service import get_candidate_evidence_chain

router = APIRouter(prefix="", tags=["Candidates"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@router.post("/jobs/{job_id}/candidates/upload", response_model=List[CandidateResponse], status_code=status.HTTP_201_CREATED)
async def upload_candidate_resumes(
    job_id: str,
    response: Response,
    files: List[UploadFile] = File(...),
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload one or more candidate resumes (.pdf, .docx, .txt).
    Validates extension, MIME type, size, and file signatures BEFORE storing with random UUID filenames.
    Isolates per-file failures so valid resumes continue processing.
    """
    job_result = await db.execute(select(Job).where(Job.id == job_id))
    if not job_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Job not found")

    storage = get_storage_backend()
    processed_candidates: List[CandidateResponse] = []
    errors: List[Dict[str, str]] = []

    for file in files:
        if not file.filename:
            continue
        safe_display = sanitize_display_filename(file.filename)

        try:
            content = await file.read()
            ext = await asyncio.to_thread(validate_upload_file, safe_display, content, file.content_type)
        except DocumentParsingError as dpe:
            errors.append({"file": safe_display, "error": str(dpe)})
            continue

        file_hash = hashlib.sha256(content).hexdigest()

        dup_query = await db.execute(
            select(CandidateDocument)
            .join(Candidate)
            .where(Candidate.job_id == job_id, CandidateDocument.file_hash == file_hash)
        )
        existing_doc = dup_query.scalar_one_or_none()
        if existing_doc:
            existing_cand_res = await db.execute(
                select(Candidate)
                .options(selectinload(Candidate.documents), selectinload(Candidate.evidence_items))
                .where(Candidate.id == existing_doc.candidate_id)
            )
            cand_obj = existing_cand_res.scalar_one()
            resp = CandidateResponse.model_validate(cand_obj)
            resp.evidence_count = len(cand_obj.evidence_items)
            processed_candidates.append(resp)
            continue

        try:
            parsed_doc = await asyncio.to_thread(parse_document_bytes, safe_display, content, file.content_type)
        except DocumentParsingError as dpe:
            errors.append({"file": safe_display, "error": str(dpe)})
            continue

        resume_text = parsed_doc.full_text
        profile_output = None
        if resume_text.strip():
            try:
                profile_output = await asyncio.to_thread(analyze_candidate_resume, resume_text)
            except Exception as exc:
                errors.append({"file": safe_display, "error": f"AI extraction failed: {str(exc)}"})
                continue

        try:
            _key, stored_path = storage.save_bytes(content, ext)
        except StorageError as se:
            errors.append({"file": safe_display, "error": f"Storage error: {str(se)}"})
            continue

        if profile_output is not None:
            raw_name = profile_output.name or "Candidate"
            name_parts = raw_name.strip().split(" ", 1)
            first_name = name_parts[0]
            last_name = name_parts[1] if len(name_parts) > 1 else ""
            candidate = Candidate(
                job_id=job_id,
                first_name=first_name,
                last_name=last_name,
                headline=profile_output.headline,
                professional_summary=profile_output.professional_summary,
                email=profile_output.email,
                phone=profile_output.phone,
                location=profile_output.location,
                status="needs_manual_review" if parsed_doc.needs_manual_review else "processed",
                skills_json=[s.model_dump() for s in profile_output.skills],
                experience_json=[e.model_dump() for e in profile_output.work_experience],
                education_json=[ed.model_dump() for ed in profile_output.education],
                projects_json=[p.model_dump() for p in profile_output.projects],
                certifications_json=profile_output.certifications,
                achievements_json=profile_output.achievements,
            )
        else:
            # Preserve the original document for manual review when OCR fails or returns empty text
            base_name = safe_display.rsplit(".", 1)[0].replace("_", " ").strip() or "Candidate"
            candidate = Candidate(
                job_id=job_id,
                first_name=base_name[:100],
                last_name="",
                headline="Manual review required — document text extraction incomplete",
                status="needs_manual_review",
            )
        db.add(candidate)
        await db.flush()

        doc = CandidateDocument(
            candidate_id=candidate.id,
            file_name=safe_display,
            file_path=stored_path,
            file_hash=file_hash,
            document_type="resume",
            raw_text=resume_text,
            extraction_method=parsed_doc.extraction_method,
            page_count=parsed_doc.page_count,
            ocr_confidence=parsed_doc.ocr_confidence,
            needs_manual_review=parsed_doc.needs_manual_review,
            extractor_version=parsed_doc.extractor_version,
            parsed_at=_utcnow(),
        )
        db.add(doc)
        await db.flush()

        evidence_count = 0
        if profile_output is not None:
            for item in profile_output.evidence:
                ev_type = item.evidence_type.value if hasattr(item.evidence_type, "value") else str(item.evidence_type)
                db.add(
                    CandidateEvidence(
                        candidate_id=candidate.id,
                        document_id=doc.id,
                        evidence_type=ev_type,
                        claim=item.claim,
                        source_text=item.source_text,
                        source_location=item.source_location or "Resume text",
                        confidence=item.confidence,
                        validation_status="Unverified",
                    )
                )
            evidence_count = len(profile_output.evidence)

        db.add(
            AuditEvent(
                candidate_id=candidate.id,
                job_id=job_id,
                actor_type="recruiter",
                actor_id=user.id,
                action="CANDIDATE_DOCUMENT_UPLOADED",
                details={
                    "file_name": safe_display,
                    "file_hash": file_hash[:16],
                    "extraction_method": parsed_doc.extraction_method,
                    "page_count": parsed_doc.page_count,
                    "ocr_confidence": parsed_doc.ocr_confidence,
                    "needs_manual_review": parsed_doc.needs_manual_review,
                    "extractor_version": parsed_doc.extractor_version,
                    "warning_count": len(parsed_doc.warnings),
                },
            )
        )
        if profile_output is not None:
            db.add(
                AuditEvent(
                    candidate_id=candidate.id,
                    job_id=job_id,
                    actor_type="system",
                    actor_id="candidate_agent",
                    action="CANDIDATE_EVIDENCE_CREATED",
                    details={"evidence_count": evidence_count},
                )
            )
        elif parsed_doc.warnings:
            db.add(
                AuditEvent(
                    candidate_id=candidate.id,
                    job_id=job_id,
                    actor_type="system",
                    actor_id="doc_parser",
                    action="DOCUMENT_MANUAL_REVIEW_FLAGGED",
                    details={"warnings": parsed_doc.warnings[:10]},
                )
            )
        await db.commit()

        cand_query = await db.execute(
            select(Candidate)
            .options(selectinload(Candidate.documents), selectinload(Candidate.evidence_items))
            .where(Candidate.id == candidate.id)
        )
        cand_loaded = cand_query.scalar_one()
        resp = CandidateResponse.model_validate(cand_loaded)
        resp.evidence_count = len(cand_loaded.evidence_items)
        if parsed_doc.warnings:
            for d_resp in resp.documents:
                if d_resp.id == doc.id:
                    d_resp.extraction_warnings = parsed_doc.warnings
        processed_candidates.append(resp)

    if errors and not processed_candidates:
        first_err = errors[0]["error"]
        status_code = 502 if "AI extraction failed" in first_err else 400
        raise HTTPException(
            status_code=status_code,
            detail="; ".join(f"{e['file']}: {e['error']}" for e in errors),
        )

    if errors:
        response.headers["X-Upload-Errors"] = json.dumps(errors)[:2000]

    return processed_candidates


@router.get("/jobs/{job_id}/candidates", response_model=List[CandidateResponse])
async def list_job_candidates(
    job_id: str,
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Candidate)
        .options(selectinload(Candidate.documents), selectinload(Candidate.evidence_items))
        .where(Candidate.job_id == job_id)
        .order_by(Candidate.created_at.desc())
    )
    candidates = result.scalars().all()
    out = []
    for c in candidates:
        resp = CandidateResponse.model_validate(c)
        resp.evidence_count = len(c.evidence_items)
        out.append(resp)
    return out


@router.get("/candidates/{candidate_id}", response_model=CandidateResponse)
async def get_candidate_details(
    candidate_id: str,
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Candidate)
        .options(selectinload(Candidate.documents), selectinload(Candidate.evidence_items))
        .where(Candidate.id == candidate_id)
    )
    candidate = result.scalar_one_or_none()
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    resp = CandidateResponse.model_validate(candidate)
    resp.evidence_count = len(candidate.evidence_items)
    return resp


@router.get("/candidates/{candidate_id}/documents/{document_id}/download")
async def download_candidate_document(
    candidate_id: str,
    document_id: str,
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    """Authorized server-side download of a candidate document from private storage."""
    doc = (
        await db.execute(
            select(CandidateDocument).where(
                CandidateDocument.id == document_id,
                CandidateDocument.candidate_id == candidate_id,
            )
        )
    ).scalar_one_or_none()
    if not doc or not doc.file_path:
        raise HTTPException(status_code=404, detail="Document not found.")

    storage = get_storage_backend()
    try:
        file_bytes = await asyncio.to_thread(storage.read_bytes, doc.file_path)
    except StorageError:
        raise HTTPException(status_code=404, detail="Document bytes are unavailable in storage.")

    safe_name = sanitize_display_filename(doc.file_name)
    ext = (safe_name.rsplit(".", 1)[-1].lower()) if "." in safe_name else ""
    media_types = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "txt": "text/plain; charset=utf-8",
    }
    return Response(
        content=file_bytes,
        media_type=media_types.get(ext, "application/octet-stream"),
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/candidates/{candidate_id}")
async def delete_candidate(
    candidate_id: str,
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    """Authorized candidate deletion removing stored documents, DB rows, and retaining only anonymized audit info."""
    res = await db.execute(
        select(Candidate)
        .options(selectinload(Candidate.documents))
        .where(Candidate.id == candidate_id)
    )
    candidate = res.scalar_one_or_none()
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    job_id = candidate.job_id
    storage = get_storage_backend()
    files_removed = 0
    for doc in (candidate.documents or []):
        if doc.file_path and storage.delete_file(doc.file_path):
            files_removed += 1

    await db.delete(candidate)
    db.add(
        AuditEvent(
            job_id=job_id,
            candidate_id=None,
            actor_type="recruiter",
            actor_id=user.id,
            action="CANDIDATE_DELETED",
            details={"deleted_candidate_id": candidate_id, "files_removed": files_removed},
        )
    )
    await db.commit()
    return {"message": "Candidate and associated files deleted.", "id": candidate_id, "files_removed": files_removed}


@router.get("/candidates/{candidate_id}/evidence", response_model=List[CandidateEvidenceResponse])
async def get_candidate_evidence(
    candidate_id: str,
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    cand = await db.execute(select(Candidate).where(Candidate.id == candidate_id))
    if not cand.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Candidate not found")

    result = await db.execute(
        select(CandidateEvidence)
        .where(CandidateEvidence.candidate_id == candidate_id)
        .order_by(CandidateEvidence.created_at.asc())
    )
    return result.scalars().all()


@router.get("/candidates/{candidate_id}/evidence-chain", response_model=Dict[str, Any])
async def get_candidate_evidence_chain_endpoint(
    candidate_id: str,
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await get_candidate_evidence_chain(db, candidate_id)
    except ValueError as err:
        raise HTTPException(status_code=404, detail=str(err))


@router.post("/jobs/{job_id}/candidates/{candidate_id}/analyze", response_model=CandidateRequirementMappingBundle)
async def analyze_candidate_against_job(
    job_id: str,
    candidate_id: str,
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    job_res = await db.execute(select(Job).where(Job.id == job_id))
    if not job_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Job not found")

    cand_res = await db.execute(select(Candidate).where(Candidate.id == candidate_id, Candidate.job_id == job_id))
    if not cand_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Candidate not found for this job")

    db.add(AuditEvent(candidate_id=candidate_id, job_id=job_id, actor_type="recruiter", actor_id=user.id, action="REQUIREMENT_MAPPING_STARTED"))
    await db.commit()

    req_res = await db.execute(select(JobRequirement).where(JobRequirement.job_id == job_id))
    requirements = list(req_res.scalars().all())

    ev_res = await db.execute(
        select(CandidateEvidence).where(
            CandidateEvidence.candidate_id == candidate_id,
            CandidateEvidence.evidence_type != "interview_answer",
        )
    )
    resume_evidences = list(ev_res.scalars().all())

    mapping_bundle = await asyncio.to_thread(
        map_candidate_to_job_requirements,
        job_id,
        candidate_id,
        requirements,
        resume_evidences,
    )

    # Preserve existing interview_validation_status values if remapping!
    existing_links_res = await db.execute(
        select(RequirementEvidenceLink).where(
            RequirementEvidenceLink.candidate_id == candidate_id,
            RequirementEvidenceLink.job_requirement_id.in_([r.id for r in requirements]),
        )
    )
    existing_intv_status = {
        l.job_requirement_id: l.interview_validation_status for l in existing_links_res.scalars().all()
    }

    await db.execute(
        delete(RequirementEvidenceLink).where(
            RequirementEvidenceLink.candidate_id == candidate_id,
            RequirementEvidenceLink.job_requirement_id.in_([r.id for r in requirements]),
        )
    )
    await db.flush()

    valid_ev_ids = {e.id for e in resume_evidences}
    for item in mapping_bundle.mappings:
        checked_ids = [eid for eid in (item.evidence_ids or []) if eid in valid_ev_ids]
        first_evidence_id = checked_ids[0] if checked_ids else None
        link = RequirementEvidenceLink(
            candidate_id=candidate_id,
            job_requirement_id=item.requirement_id,
            candidate_evidence_id=first_evidence_id,
            status=item.status,
            interview_validation_status=existing_intv_status.get(item.requirement_id),
            confidence=item.confidence,
            reasoning=item.reasoning_summary,
            missing_aspects_json=list(item.missing_aspects or []),
            validation_question=item.validation_question,
            evidence_ids_json=checked_ids,
        )
        db.add(link)
        await db.flush()

        for eid in checked_ids:
            db.add(
                RequirementEvidenceAssociation(
                    requirement_link_id=link.id,
                    candidate_evidence_id=eid,
                    source_phase="resume",
                )
            )

    db.add(
        AuditEvent(
            candidate_id=candidate_id,
            job_id=job_id,
            actor_type="system",
            actor_id="mapping_agent",
            action="REQUIREMENT_MAPPING_COMPLETED",
            details={"mapped_count": len(mapping_bundle.mappings)},
        )
    )
    await db.commit()
    return mapping_bundle


@router.get("/jobs/{job_id}/candidates/{candidate_id}/requirements", response_model=List[RequirementEvidenceLinkResponse])
async def get_candidate_requirement_mappings(
    job_id: str,
    candidate_id: str,
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(RequirementEvidenceLink)
        .options(selectinload(RequirementEvidenceLink.candidate_evidence))
        .join(JobRequirement, RequirementEvidenceLink.job_requirement_id == JobRequirement.id)
        .where(
            RequirementEvidenceLink.candidate_id == candidate_id,
            JobRequirement.job_id == job_id,
        )
        .order_by(RequirementEvidenceLink.created_at.asc())
    )
    return result.scalars().all()


@router.get("/jobs/{job_id}/coverage", response_model=List[Dict[str, Any]])
async def get_job_requirement_coverage_summary(
    job_id: str,
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    """Non-scoring requirement coverage summary across candidates (single eager-loaded query)."""
    cand_res = await db.execute(
        select(Candidate)
        .options(selectinload(Candidate.requirement_links))
        .where(Candidate.job_id == job_id)
        .order_by(Candidate.first_name, Candidate.last_name)
    )
    candidates = list(cand_res.scalars().all())

    summary_list = []
    for cand in candidates:
        counts = {
            "Evidenced": 0,
            "Partially Evidenced": 0,
            "Needs Validation": 0,
            "Not Found in Submitted Material": 0,
        }
        intv_counts = {
            "Validated": 0,
            "Partially Validated": 0,
            "Clarification Required": 0,
            "Unresolved": 0,
        }
        for link in (cand.requirement_links or []):
            if link.status in counts:
                counts[link.status] += 1
            if link.interview_validation_status in intv_counts:
                intv_counts[link.interview_validation_status] += 1

        summary_list.append({
            "candidate_id": cand.id,
            "candidate_name": f"{cand.first_name} {cand.last_name}".strip(),
            "headline": cand.headline,
            "status": cand.status,
            "evidenced_count": counts["Evidenced"],
            "partially_evidenced_count": counts["Partially Evidenced"],
            "needs_validation_count": counts["Needs Validation"],
            "not_found_count": counts["Not Found in Submitted Material"],
            "interview_validated_count": intv_counts["Validated"],
            "clarification_required_count": intv_counts["Clarification Required"],
            "total_mapped": len(cand.requirement_links or []),
        })

    return summary_list


@router.get("/jobs/{job_id}/groups", response_model=JobCandidateGroupsResponse)
async def get_job_candidate_groups_endpoint(
    job_id: str,
    group: Optional[str] = Query(None, description="Optional group filter"),
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    """MVP #5 — Evidence-based multi-label Candidate Grouping (non-scoring, non-autonomous)."""
    job_res = await db.execute(select(Job).where(Job.id == job_id))
    if not job_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Job not found")
    return await get_job_candidate_groups(db, job_id, group_filter=group)


@router.get("/jobs/{job_id}/pipeline-status", response_model=Dict[str, Any])
async def get_job_pipeline_status(
    job_id: str,
    candidate_id: Optional[str] = Query(None),
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    """Real DB-backed pipeline status for the frontend PipelineStatusBanner (zero fake flags)."""
    job_res = await db.execute(select(Job).where(Job.id == job_id))
    if not job_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Job not found")

    req_count = (await db.execute(select(func.count(JobRequirement.id)).where(JobRequirement.job_id == job_id))).scalar() or 0
    cand_count = (await db.execute(select(func.count(Candidate.id)).where(Candidate.job_id == job_id))).scalar() or 0

    if candidate_id:
        map_count = (await db.execute(select(func.count(RequirementEvidenceLink.id)).where(RequirementEvidenceLink.candidate_id == candidate_id))).scalar() or 0
        intv_count = (await db.execute(select(func.count(Interview.id)).where(Interview.candidate_id == candidate_id, Interview.job_id == job_id))).scalar() or 0
        ans_count = (
            await db.execute(
                select(func.count(InterviewAnswer.id))
                .join(InterviewQuestion, InterviewAnswer.interview_question_id == InterviewQuestion.id)
                .join(Interview, InterviewQuestion.interview_id == Interview.id)
                .where(Interview.candidate_id == candidate_id, Interview.job_id == job_id)
            )
        ).scalar() or 0
        rep_count = (await db.execute(select(func.count(Report.id)).where(Report.candidate_id == candidate_id, Report.job_id == job_id))).scalar() or 0
        decided_count = (
            await db.execute(
                select(func.count(Report.id)).where(
                    Report.candidate_id == candidate_id,
                    Report.job_id == job_id,
                    Report.recruiter_decision.is_not(None),
                    Report.recruiter_decision != "NOT_DECIDED",
                )
            )
        ).scalar() or 0
    else:
        map_count = (
            await db.execute(
                select(func.count(RequirementEvidenceLink.id))
                .join(Candidate, RequirementEvidenceLink.candidate_id == Candidate.id)
                .where(Candidate.job_id == job_id)
            )
        ).scalar() or 0
        intv_count = (await db.execute(select(func.count(Interview.id)).where(Interview.job_id == job_id))).scalar() or 0
        ans_count = (
            await db.execute(
                select(func.count(InterviewAnswer.id))
                .join(InterviewQuestion, InterviewAnswer.interview_question_id == InterviewQuestion.id)
                .join(Interview, InterviewQuestion.interview_id == Interview.id)
                .where(Interview.job_id == job_id)
            )
        ).scalar() or 0
        rep_count = (await db.execute(select(func.count(Report.id)).where(Report.job_id == job_id))).scalar() or 0
        decided_count = (
            await db.execute(
                select(func.count(Report.id)).where(
                    Report.job_id == job_id,
                    Report.recruiter_decision.is_not(None),
                    Report.recruiter_decision != "NOT_DECIDED",
                )
            )
        ).scalar() or 0

    return {
        "has_job": True,
        "has_requirements": req_count > 0,
        "has_candidate": cand_count > 0,
        "has_mapping": map_count > 0,
        "has_interview_plan": intv_count > 0,
        "has_answers": ans_count > 0,
        "has_report": rep_count > 0,
        "has_decision": decided_count > 0,
        "counts": {
            "requirements": req_count,
            "candidates": cand_count,
            "mappings": map_count,
            "interviews": intv_count,
            "answers": ans_count,
            "reports": rep_count,
        },
    }


@router.post("/candidates/search", response_model=CandidateSearchResponse)
@router.post("/search", response_model=CandidateSearchResponse)
async def search_candidates_endpoint(
    body: CandidateSearchRequest,
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    return await execute_candidate_search(
        db=db,
        query=body.query,
        page=body.page,
        page_size=body.page_size,
        source_filter=body.source_filter,
        coverage_filter=body.coverage_filter,
        job_id=body.job_id,
        actor_id=user.id,
    )


@router.get("/candidates/search/suggestions", response_model=SearchSuggestionResponse)
@router.get("/search/suggestions", response_model=SearchSuggestionResponse)
async def get_search_suggestions_endpoint(
    _user: Principal = Depends(require_recruiter_or_admin),
):
    return SearchSuggestionResponse(
        suggestions=[
            "Candidates with Python and FastAPI",
            "Who has validated AWS experience?",
            "Candidates with Python NOT Kubernetes",
            "Candidates needing Docker validation",
            "ML engineers with PyTorch or TensorFlow",
            "Candidates with interview evidence of AWS",
            "Candidates with 3+ years experience in Python",
        ]
    )
