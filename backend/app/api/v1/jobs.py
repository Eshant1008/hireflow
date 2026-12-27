import asyncio
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy import delete

from app.core.database import get_db
from app.core.deps import Principal, require_recruiter_or_admin
from app.models.job import Job, JobRequirement
from app.models.candidate import Candidate
from app.models.audit import AuditEvent
from app.schemas.job import (
    JobCreate,
    JobResponse,
    JobRequirementResponse,
    JobAnalyzeRequest,
)
from app.services.doc_parser import parse_document_bytes, DocumentParsingError
from app.services.storage_service import get_storage_backend
from app.agents.job_agent import analyze_job_description
from app.services.gemini_service import AIServiceError

router = APIRouter(prefix="/jobs", tags=["Jobs"])


@router.post("", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
async def create_job(
    payload: JobCreate,
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    job = Job(
        title=payload.title.strip(),
        company=payload.company,
        department=payload.department,
        raw_description=payload.raw_description,
        summary=payload.summary,
        status=payload.status,
    )
    db.add(job)
    await db.flush()

    if payload.requirements:
        for req in payload.requirements:
            job_req = JobRequirement(
                job_id=job.id,
                name=req.name or req.requirement_text[:50],
                description=req.description or req.requirement_text,
                category=req.category.value if hasattr(req.category, "value") else str(req.category),
                requirement_text=req.requirement_text or f"{req.name}: {req.description}",
                importance=req.importance,
                requirement_type=req.requirement_type.value if hasattr(req.requirement_type, "value") else str(req.requirement_type),
                weight=req.weight,
            )
            db.add(job_req)

    db.add(
        AuditEvent(
            job_id=job.id,
            actor_type="recruiter",
            actor_id=user.id,
            action="JOB_CREATED",
            details={"title": job.title},
        )
    )
    await db.commit()

    result = await db.execute(
        select(Job).options(selectinload(Job.requirements)).where(Job.id == job.id)
    )
    return result.scalar_one()


@router.get("", response_model=List[JobResponse])
async def list_jobs(
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Job).options(selectinload(Job.requirements)).order_by(Job.created_at.desc())
    )
    return result.scalars().all()


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(
    job_id: str,
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Job).options(selectinload(Job.requirements)).where(Job.id == job_id)
    )
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.delete("/{job_id}")
async def delete_job(
    job_id: str,
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    """Authorized deletion of a job, all associated candidate files, and cascaded DB records."""
    res = await db.execute(
        select(Job)
        .options(selectinload(Job.candidates).selectinload(Candidate.documents))
        .where(Job.id == job_id)
    )
    job = res.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    storage = get_storage_backend()
    deleted_files = 0
    cand_count = len(job.candidates or [])
    for cand in (job.candidates or []):
        for doc in (cand.documents or []):
            if doc.file_path and storage.delete_file(doc.file_path):
                deleted_files += 1

    await db.delete(job)
    # Anonymized audit record (no PII retained)
    db.add(
        AuditEvent(
            job_id=None,
            candidate_id=None,
            actor_type="recruiter",
            actor_id=user.id,
            action="JOB_DELETED",
            details={"deleted_job_id": job_id, "candidates_removed": cand_count, "files_removed": deleted_files},
        )
    )
    await db.commit()
    return {"message": "Job deleted successfully.", "id": job_id, "files_removed": deleted_files}


@router.get("/{job_id}/requirements", response_model=List[JobRequirementResponse])
async def get_job_requirements(
    job_id: str,
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Job).where(Job.id == job_id))
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Job not found")

    req_result = await db.execute(
        select(JobRequirement)
        .where(JobRequirement.job_id == job_id)
        .order_by(JobRequirement.created_at.asc())
    )
    return req_result.scalars().all()


@router.post("/{job_id}/analyze", response_model=JobResponse)
async def analyze_job(
    job_id: str,
    payload: Optional[JobAnalyzeRequest] = None,
    file: Optional[UploadFile] = File(None),
    raw_description_form: Optional[str] = Form(None),
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    Executes the Job Intelligence Agent on raw text or uploaded PDF/DOCX/TXT.
    Replaces existing requirements idempotently without blocking the async event loop.
    """
    result = await db.execute(select(Job).where(Job.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    jd_text = ""
    jd_extraction_meta = None
    if file and file.filename:
        try:
            content = await file.read()
            parsed_jd = await asyncio.to_thread(
                parse_document_bytes, file.filename, content, file.content_type
            )
        except DocumentParsingError as dpe:
            raise HTTPException(status_code=400, detail=str(dpe))
        if not parsed_jd.full_text.strip():
            detail = "; ".join(parsed_jd.warnings) if parsed_jd.warnings else "No readable text found in job description document."
            raise HTTPException(status_code=400, detail=detail)
        jd_text = parsed_jd.full_text
        jd_extraction_meta = {
            "extraction_method": parsed_jd.extraction_method,
            "page_count": parsed_jd.page_count,
            "ocr_confidence": parsed_jd.ocr_confidence,
            "needs_manual_review": parsed_jd.needs_manual_review,
            "extractor_version": parsed_jd.extractor_version,
        }
    elif raw_description_form and raw_description_form.strip():
        jd_text = raw_description_form.strip()
    elif payload and payload.raw_description and payload.raw_description.strip():
        jd_text = payload.raw_description.strip()
    elif job.raw_description and job.raw_description.strip():
        jd_text = job.raw_description.strip()
    else:
        raise HTTPException(status_code=400, detail="No job description text or document file provided.")

    try:
        analysis_result = await asyncio.to_thread(analyze_job_description, jd_text)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except AIServiceError as ase:
        raise HTTPException(status_code=502, detail=f"Job Intelligence AI Agent error: {str(ase)}")

    job.raw_description = jd_text
    if analysis_result.job_title and (not job.title or job.title in {"Untitled Job", "Analyzing Job..."}):
        job.title = analysis_result.job_title
    job.summary = analysis_result.summary

    await db.execute(delete(JobRequirement).where(JobRequirement.job_id == job_id))

    for req in analysis_result.requirements:
        req_category = req.category.value if hasattr(req.category, "value") else str(req.category)
        req_priority = req.priority.value if hasattr(req.priority, "value") else str(req.priority)
        req_type = req.requirement_type.value if hasattr(req.requirement_type, "value") else str(req.requirement_type)
        req_text = f"{req.name}: {req.description}" if req.description else req.name

        db.add(
            JobRequirement(
                job_id=job_id,
                name=req.name,
                description=req.description,
                category=req_category,
                requirement_text=req_text,
                importance=req_priority,
                requirement_type=req_type,
                weight=2 if req_priority == "must_have" else 1,
            )
        )

    db.add(
        AuditEvent(
            job_id=job_id,
            actor_type="recruiter",
            actor_id=user.id,
            action="JOB_ANALYZED",
            details={
                "agent": "JobIntelligenceAgent",
                "extracted_count": len(analysis_result.requirements),
                "job_title": analysis_result.job_title,
                **({"document_extraction": jd_extraction_meta} if jd_extraction_meta else {}),
            },
        )
    )
    await db.commit()

    res = await db.execute(
        select(Job).options(selectinload(Job.requirements)).where(Job.id == job_id)
    )
    return res.scalar_one()
