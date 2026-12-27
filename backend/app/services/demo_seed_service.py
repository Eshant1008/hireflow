import json
from datetime import datetime, timezone
from typing import Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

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
from app.schemas.enums import EvidenceStatus, InterviewEvaluationStatus


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def seed_golden_demo_environment(db: AsyncSession) -> Dict[str, Any]:
    """
    Seeds a deterministic Golden Demo dataset for the ML Engineer role featuring
    THREE intentionally distinct candidate profiles to demonstrate Grouping, Search,
    Interview Validation, Scoped Evidence Graph, Report Versioning, and Audit Trail:
      1. Aarav Sharma — Strong Relevant Evidence + AWS interview-validated
      2. Meera Nair — Partial Coverage + Needs Validation (ambiguous AWS/Docker claims)
      3. Kabir Patel — Missing Information (sparse ML evidence, NOT proof of missing skill)
    """
    existing_jobs = list(
        (await db.execute(select(Job).where(Job.title == "AI/ML Senior Engineer (Demo)"))).scalars().all()
    )
    for j in existing_jobs:
        await db.delete(j)
    await db.flush()

    job = Job(
        title="AI/ML Senior Engineer (Demo)",
        company="HireFlow Demo Corp",
        department="Artificial Intelligence",
        raw_description=(
            "Required: Python 3.11+, FastAPI microservices, production Machine Learning (PyTorch/Scikit-learn), "
            "AWS EC2/ECS deployment. Preferred: Docker multi-stage builds, Kubernetes orchestration."
        ),
        summary="AI/ML Senior Engineer focused on Python, FastAPI, ML model serving, and AWS cloud deployment.",
        status="active",
    )
    db.add(job)
    await db.flush()

    req_specs = [
        ("req_py", "Python", "5+ years of production Python 3.11+ development.", "technical_skill", "must_have"),
        ("req_fa", "FastAPI", "High-throughput async REST APIs using FastAPI.", "technical_skill", "must_have"),
        ("req_ml", "Machine Learning", "Deploying ML models (PyTorch/Scikit-learn) in production.", "technical_skill", "must_have"),
        ("req_aws", "AWS", "Deploying and scaling API services on AWS EC2/ECS.", "technical_skill", "must_have"),
        ("req_doc", "Docker", "Containerizing services using Docker and multi-stage builds.", "technical_skill", "preferred"),
        ("req_k8s", "Kubernetes", "Orchestrating containers with Kubernetes clusters.", "technical_skill", "preferred"),
    ]
    req_objects: Dict[str, JobRequirement] = {}
    for key, name, desc, cat, imp in req_specs:
        r = JobRequirement(
            job_id=job.id,
            name=name,
            description=desc,
            category=cat,
            requirement_text=desc,
            importance=imp,
            requirement_type="skill",
            weight=2 if imp == "must_have" else 1,
        )
        db.add(r)
        await db.flush()
        req_objects[key] = r

    # ── Candidate 1: Aarav Sharma (Strong Relevant Evidence + Interview Validated AWS) ──
    aarav = Candidate(
        job_id=job.id,
        first_name="Aarav",
        last_name="Sharma",
        email="aarav.sharma.demo@hireflow.example",
        location="San Francisco, CA",
        headline="Senior AI/ML Backend Engineer | Python & FastAPI",
        professional_summary="6 years building Python backend services, FastAPI inference APIs, and AWS ML pipelines.",
        status="processed",
        skills_json=[
            {"name": "Python", "category": "programming_language"},
            {"name": "FastAPI", "category": "framework"},
            {"name": "PyTorch", "category": "machine_learning"},
            {"name": "AWS", "category": "cloud"},
            {"name": "Docker", "category": "devops"},
        ],
        experience_json=[
            {"job_title": "Senior Backend Engineer", "company": "NeuralTech Inc.", "start_date": "2021", "end_date": "Present", "description": "Led FastAPI and PyTorch model server architecture.", "technologies": ["Python", "FastAPI", "PyTorch"]},
            {"job_title": "Software Engineer", "company": "CloudData Systems", "start_date": "2018", "end_date": "2021", "description": "Built REST APIs and Docker deployments on AWS.", "technologies": ["Python", "AWS", "Docker"]},
        ],
        education_json=[{"degree": "M.Tech", "field": "Computer Science", "institution": "Demo Tech Institute", "start_year": 2016, "end_year": 2018}],
        certifications_json=["AWS Certified Developer"],
    )
    db.add(aarav)
    await db.flush()

    doc1 = CandidateDocument(
        candidate_id=aarav.id,
        file_name="Aarav_Sharma_Demo_Resume.pdf",
        file_path="demo://aarav_sharma_resume.pdf",
        file_hash="demo_hash_aarav_sharma_v2",
        document_type="resume",
        raw_text="6 years Python. Built FastAPI ML inference service. Deployed Docker containers on AWS EC2.",
        parsed_at=_utcnow(),
    )
    db.add(doc1)
    await db.flush()

    ev_py = CandidateEvidence(candidate_id=aarav.id, document_id=doc1.id, evidence_type="experience", claim="6 years of production Python development leading backend microservices.", source_text="Senior Backend Engineer at NeuralTech Inc. 6 years Python experience.", source_location="Work Experience", confidence=1.0)
    ev_fa = CandidateEvidence(candidate_id=aarav.id, document_id=doc1.id, evidence_type="project", claim="Developed FastAPI ML inference API using PyTorch serving 5M daily requests.", source_text="Led Python microservice architecture using FastAPI and PyTorch model server.", source_location="Work Experience", confidence=1.0)
    ev_aws = CandidateEvidence(candidate_id=aarav.id, document_id=doc1.id, evidence_type="skill", claim="References AWS EC2 deployment experience.", source_text="Automated deployments on AWS EC2.", source_location="Work Experience", confidence=0.85)
    ev_doc = CandidateEvidence(candidate_id=aarav.id, document_id=doc1.id, evidence_type="skill", claim="Containerized services using Docker.", source_text="Automated Docker container deployments.", source_location="Work Experience", confidence=0.9)
    db.add_all([ev_py, ev_fa, ev_aws, ev_doc])
    await db.flush()

    interview = Interview(
        candidate_id=aarav.id,
        job_id=job.id,
        status="completed",
        planned_duration=45,
        focus_summary="Validate AWS deployment ownership and probe Python async architecture.",
        completed_at=_utcnow(),
    )
    db.add(interview)
    await db.flush()

    q1 = InterviewQuestion(
        interview_id=interview.id,
        job_requirement_id=req_objects["req_py"].id,
        question_text="Walk me through the async architecture and dependency injection strategy in your FastAPI service.",
        purpose="Evaluate async IO mastery and dependency injection patterns.",
        rationale="Probing architectural depth on evidenced Python/FastAPI requirement.",
        question_type="technical_deep_dive",
        priority="MEDIUM",
        coverage_state_at_generation=EvidenceStatus.EVIDENCED.value,
        expected_evidence="Async handlers, session lifecycle, FastAPI Depends().",
        status="VALIDATED",
        order_index=0,
    )
    q2 = InterviewQuestion(
        interview_id=interview.id,
        job_requirement_id=req_objects["req_aws"].id,
        question_text="How did you specifically deploy and auto-scale your ML service on AWS?",
        purpose="Validate AWS deployment ownership and architecture.",
        rationale="AWS claim lacked scaling details in resume.",
        question_type="gap_validation",
        priority="HIGH",
        coverage_state_at_generation=EvidenceStatus.NEEDS_VALIDATION.value,
        expected_evidence="EC2/ECS, ALB, Auto Scaling Groups, monitoring.",
        status="VALIDATED",
        order_index=1,
    )
    db.add_all([q1, q2])
    await db.flush()

    a1 = InterviewAnswer(
        interview_question_id=q1.id,
        revision_number=1,
        is_latest=True,
        raw_transcript="We used async def handlers with SQLAlchemy 2.0 AsyncSession and FastAPI Depends yield dependencies.",
        summary="Explained async IO handlers and DI lifecycle.",
        source="manual_notes",
        assessment_json=json.dumps({"answer_assessment": "validated", "evidence_sufficiency": "sufficient", "confidence": 0.95, "supported_aspects": ["Async handlers", "Depends()"], "missing_aspects": [], "evidence_summary": "Confirmed concrete async FastAPI design.", "follow_up_needed": False, "conflict_detected": False}),
    )
    a2 = InterviewAnswer(
        interview_question_id=q2.id,
        revision_number=1,
        is_latest=True,
        raw_transcript="I deployed the service on AWS EC2 instances behind an Application Load Balancer with Auto Scaling Groups tuned on CPU thresholds.",
        summary="Confirmed AWS EC2 ALB and Auto Scaling implementation.",
        source="manual_notes",
        assessment_json=json.dumps({"answer_assessment": "validated", "evidence_sufficiency": "sufficient", "confidence": 0.95, "supported_aspects": ["AWS EC2", "ALB", "Auto Scaling Groups"], "missing_aspects": [], "evidence_summary": "Verbally validated AWS EC2 ALB deployment ownership.", "follow_up_needed": False, "conflict_detected": False}),
    )
    db.add_all([a1, a2])
    await db.flush()

    # Properly scoped interview evidence (linked to EXACT requirement, question, and answer!)
    ev_intv_py = CandidateEvidence(
        candidate_id=aarav.id,
        job_requirement_id=req_objects["req_py"].id,
        interview_question_id=q1.id,
        interview_answer_id=a1.id,
        evidence_type="interview_answer",
        claim="Explained async def handlers and FastAPI Depends() session lifecycle.",
        source_text=a1.raw_transcript,
        source_location="Interview Q1",
        confidence=0.95,
        validation_status=InterviewEvaluationStatus.VALIDATED.value,
    )
    ev_intv_aws = CandidateEvidence(
        candidate_id=aarav.id,
        job_requirement_id=req_objects["req_aws"].id,
        interview_question_id=q2.id,
        interview_answer_id=a2.id,
        evidence_type="interview_answer",
        claim="Validated AWS EC2 Application Load Balancer and Auto Scaling Group deployment.",
        source_text=a2.raw_transcript,
        source_location="Interview Q2",
        confidence=0.95,
        validation_status=InterviewEvaluationStatus.VALIDATED.value,
    )
    db.add_all([ev_intv_py, ev_intv_aws])
    await db.flush()

    aarav_link_specs = [
        ("req_py", EvidenceStatus.EVIDENCED.value, InterviewEvaluationStatus.VALIDATED.value, "Explicit 6 years Python experience; validated async architecture in interview.", [ev_py.id], [ev_intv_py.id], []),
        ("req_fa", EvidenceStatus.EVIDENCED.value, InterviewEvaluationStatus.NOT_EVALUATED.value, "Built high-throughput FastAPI inference API.", [ev_fa.id], [], []),
        ("req_ml", EvidenceStatus.EVIDENCED.value, InterviewEvaluationStatus.NOT_EVALUATED.value, "PyTorch ML model server experience.", [ev_fa.id], [], []),
        ("req_aws", EvidenceStatus.NEEDS_VALIDATION.value, InterviewEvaluationStatus.VALIDATED.value, "Resume mentioned AWS EC2 briefly; validated deployment ownership in interview.", [ev_aws.id], [ev_intv_aws.id], []),
        ("req_doc", EvidenceStatus.PARTIALLY_EVIDENCED.value, InterviewEvaluationStatus.NOT_EVALUATED.value, "Docker mentioned; multi-stage build optimization not evidenced.", [ev_doc.id], [], ["Multi-stage builds"]),
        ("req_k8s", EvidenceStatus.NOT_FOUND.value, InterviewEvaluationStatus.NOT_EVALUATED.value, "No mention of Kubernetes in submitted material (not proof of missing skill).", [], [], ["Kubernetes orchestration"]),
    ]
    for rk, rstat, istat, reason, r_ids, i_ids, missing in aarav_link_specs:
        all_ids = r_ids + i_ids
        lnk = RequirementEvidenceLink(
            candidate_id=aarav.id,
            job_requirement_id=req_objects[rk].id,
            candidate_evidence_id=all_ids[0] if all_ids else None,
            status=rstat,
            interview_validation_status=istat,
            confidence=0.95 if r_ids else 0.9,
            reasoning=reason,
            missing_aspects_json=missing,
            evidence_ids_json=all_ids,
        )
        db.add(lnk)
        await db.flush()
        for eid in r_ids:
            db.add(RequirementEvidenceAssociation(requirement_link_id=lnk.id, candidate_evidence_id=eid, source_phase="resume"))
        for eid in i_ids:
            db.add(RequirementEvidenceAssociation(requirement_link_id=lnk.id, candidate_evidence_id=eid, source_phase="interview"))

    report = Report(
        candidate_id=aarav.id,
        job_id=job.id,
        interview_id=interview.id,
        version=1,
        executive_summary="Evidence summary for Aarav Sharma (AI/ML Senior Engineer (Demo)). Interview validated: Python, AWS. Not evaluated in interview: FastAPI, Machine Learning, Docker, Kubernetes.",
        requirements_coverage_summary={"validated": ["Python", "AWS"], "partially_validated": [], "needs_validation": [], "unresolved": [], "not_evaluated": ["FastAPI", "Machine Learning", "Docker", "Kubernetes"]},
        key_strengths=["Python", "AWS"],
        key_gaps=[],
        recommended_next_steps=["Probe Docker multi-stage builds and Kubernetes experience if required."],
        report_json={
            "interview_id": interview.id,
            "candidate_id": aarav.id,
            "job_id": job.id,
            "generated_at": _utcnow().isoformat(),
            "version": 1,
            "executive_summary": "Evidence summary for Aarav Sharma. Validated Python and AWS during interview; other requirements remain unasked or partially evidenced.",
            "requirement_evaluations": [
                {"requirement_id": req_objects["req_py"].id, "requirement_name": "Python", "category": "technical_skill", "priority": "must_have", "status": "VALIDATED", "resume_evidence_ids": [ev_py.id], "interview_evidence_ids": [ev_intv_py.id], "evidence_summary": "[Resume: Evidenced] 6 years Python development.", "interview_validation": "Validated async handlers and FastAPI Depends().", "missing_aspects": [], "clarification_needed": False},
                {"requirement_id": req_objects["req_fa"].id, "requirement_name": "FastAPI", "category": "technical_skill", "priority": "must_have", "status": "NOT_EVALUATED", "resume_evidence_ids": [ev_fa.id], "interview_evidence_ids": [], "evidence_summary": "[Resume: Evidenced] FastAPI ML inference service.", "interview_validation": "Not evaluated separately in interview.", "missing_aspects": [], "clarification_needed": False},
                {"requirement_id": req_objects["req_ml"].id, "requirement_name": "Machine Learning", "category": "technical_skill", "priority": "must_have", "status": "NOT_EVALUATED", "resume_evidence_ids": [ev_fa.id], "interview_evidence_ids": [], "evidence_summary": "[Resume: Evidenced] PyTorch model server.", "interview_validation": "Not evaluated in interview.", "missing_aspects": [], "clarification_needed": False},
                {"requirement_id": req_objects["req_aws"].id, "requirement_name": "AWS", "category": "technical_skill", "priority": "must_have", "status": "VALIDATED", "resume_evidence_ids": [ev_aws.id], "interview_evidence_ids": [ev_intv_aws.id], "evidence_summary": "[Resume: Needs Validation] Brief AWS EC2 mention.", "interview_validation": "Validated EC2 ALB Auto Scaling Group ownership.", "missing_aspects": [], "clarification_needed": False},
                {"requirement_id": req_objects["req_doc"].id, "requirement_name": "Docker", "category": "technical_skill", "priority": "preferred", "status": "NOT_EVALUATED", "resume_evidence_ids": [ev_doc.id], "interview_evidence_ids": [], "evidence_summary": "[Resume: Partially Evidenced] Docker usage without multi-stage details.", "interview_validation": "Not evaluated in interview.", "missing_aspects": ["Multi-stage builds"], "clarification_needed": False, "recommended_validation_method": "Probe Docker multi-stage build optimization."},
                {"requirement_id": req_objects["req_k8s"].id, "requirement_name": "Kubernetes", "category": "technical_skill", "priority": "preferred", "status": "NOT_EVALUATED", "resume_evidence_ids": [], "interview_evidence_ids": [], "evidence_summary": "[Resume: Not Found in Submitted Material] No mention found.", "interview_validation": "Not evaluated in interview.", "missing_aspects": ["Kubernetes orchestration"], "clarification_needed": False, "recommended_validation_method": "Ask neutrally about container orchestration experience."},
            ],
            "validated_areas": ["Python", "AWS"],
            "partially_validated_areas": [],
            "needs_validation_areas": [],
            "unresolved_areas": [],
            "not_evaluated_areas": ["FastAPI", "Machine Learning", "Docker", "Kubernetes"],
            "interview_summary": "Interview covered Python async design and AWS EC2 auto-scaling deployment.",
            "key_evidence": [
                {"claim": ev_py.claim, "source_type": "resume", "evidence_id": ev_py.id, "requirement_ids": [req_objects["req_py"].id]},
                {"claim": ev_intv_aws.claim, "source_type": "interview", "evidence_id": ev_intv_aws.id, "requirement_ids": [req_objects["req_aws"].id]},
            ],
            "clarifications_required": [],
            "contradictions": [],
            "unanswered_evaluation_areas": [
                {"requirement_id": req_objects["req_k8s"].id, "requirement_name": "Kubernetes", "reason": "Not evaluated during interview.", "recommended_validation_method": "Ask neutrally about container orchestration experience."}
            ],
            "recruiter_notes": [{"author_type": "recruiter", "note": "Clear explanation of EC2 ALB scaling strategy.", "created_at": _utcnow().isoformat()}],
            "recruiter_decision": "NOT_DECIDED",
            "audit_metadata": {"generation_mode": "seeded_demo"},
        },
        recruiter_notes_json=[{"author_type": "recruiter", "note": "Clear explanation of EC2 ALB scaling strategy.", "created_at": _utcnow().isoformat()}],
        recruiter_decision="NOT_DECIDED",
    )
    db.add(report)
    await db.flush()

    # ── Candidate 2: Meera Nair (Partial Coverage + Needs Validation on AWS/Docker) ──
    meera = Candidate(
        job_id=job.id,
        first_name="Meera",
        last_name="Nair",
        email="meera.nair.demo@hireflow.example",
        location="Bengaluru, India",
        headline="ML Engineer | PyTorch & Python",
        professional_summary="3 years developing computer vision models in PyTorch; learning cloud deployment.",
        status="processed",
        skills_json=[{"name": "Python", "category": "programming_language"}, {"name": "PyTorch", "category": "machine_learning"}, {"name": "AWS", "category": "cloud"}, {"name": "Docker", "category": "devops"}],
        experience_json=[{"job_title": "ML Engineer", "company": "VisionLabs", "start_date": "2023", "end_date": "Present", "description": "Trained image classification models in PyTorch.", "technologies": ["Python", "PyTorch"]}],
        education_json=[{"degree": "B.Tech", "field": "Computer Science", "institution": "State University", "start_year": 2019, "end_year": 2023}],
    )
    db.add(meera)
    await db.flush()

    doc2 = CandidateDocument(
        candidate_id=meera.id,
        file_name="Meera_Nair_Demo_Resume.pdf",
        file_path="demo://meera_nair_resume.pdf",
        file_hash="demo_hash_meera_nair_v2",
        document_type="resume",
        raw_text="3 years Python & PyTorch computer vision. Skills list AWS and Docker without project deployment details.",
        parsed_at=_utcnow(),
    )
    db.add(doc2)
    await db.flush()

    m_ev_ml = CandidateEvidence(candidate_id=meera.id, document_id=doc2.id, evidence_type="experience", claim="Trained computer vision models using Python and PyTorch.", source_text="Trained image classification models in PyTorch.", source_location="Work Experience", confidence=0.95)
    m_ev_aws = CandidateEvidence(candidate_id=meera.id, document_id=doc2.id, evidence_type="skill", claim="Lists AWS and Docker in skills section only.", source_text="Skills: Python, PyTorch, AWS, Docker", source_location="Skills", confidence=0.8)
    db.add_all([m_ev_ml, m_ev_aws])
    await db.flush()

    for rk, rstat, reason, evs in [
        ("req_py", EvidenceStatus.PARTIALLY_EVIDENCED.value, "3 years Python ML work; role specifies 5+ years production Python.", [m_ev_ml]),
        ("req_fa", EvidenceStatus.NOT_FOUND.value, "FastAPI not referenced in submitted resume.", []),
        ("req_ml", EvidenceStatus.EVIDENCED.value, "Concrete PyTorch computer vision experience described.", [m_ev_ml]),
        ("req_aws", EvidenceStatus.NEEDS_VALIDATION.value, "AWS listed in skills without concrete deployment context.", [m_ev_aws]),
        ("req_doc", EvidenceStatus.NEEDS_VALIDATION.value, "Docker listed in skills without containerization project details.", [m_ev_aws]),
        ("req_k8s", EvidenceStatus.NOT_FOUND.value, "No Kubernetes evidence in submitted material.", []),
    ]:
        lnk = RequirementEvidenceLink(
            candidate_id=meera.id,
            job_requirement_id=req_objects[rk].id,
            candidate_evidence_id=evs[0].id if evs else None,
            status=rstat,
            interview_validation_status=InterviewEvaluationStatus.NOT_EVALUATED.value,
            confidence=0.85,
            reasoning=reason,
            evidence_ids_json=[e.id for e in evs],
        )
        db.add(lnk)
        await db.flush()
        for e in evs:
            db.add(RequirementEvidenceAssociation(requirement_link_id=lnk.id, candidate_evidence_id=e.id, source_phase="resume"))

    # ── Candidate 3: Kabir Patel (Missing Information / Sparse Material) ──
    kabir = Candidate(
        job_id=job.id,
        first_name="Kabir",
        last_name="Patel",
        email="kabir.patel.demo@hireflow.example",
        location="Austin, TX",
        headline="Software Engineer",
        professional_summary="Backend developer with 2 years working on SQL reporting tools and Python scripts.",
        status="processed",
        skills_json=[{"name": "Python", "category": "programming_language"}, {"name": "SQL", "category": "database"}],
        experience_json=[{"job_title": "Junior Engineer", "company": "DataOps Co", "start_date": "2024", "end_date": "Present", "description": "Built SQL reports and Python automation scripts.", "technologies": ["Python", "SQL"]}],
    )
    db.add(kabir)
    await db.flush()

    doc3 = CandidateDocument(
        candidate_id=kabir.id,
        file_name="Kabir_Patel_Demo_Resume.pdf",
        file_path="demo://kabir_patel_resume.pdf",
        file_hash="demo_hash_kabir_patel_v2",
        document_type="resume",
        raw_text="2 years SQL reporting and Python automation scripts.",
        parsed_at=_utcnow(),
    )
    db.add(doc3)
    await db.flush()

    k_ev_py = CandidateEvidence(candidate_id=kabir.id, document_id=doc3.id, evidence_type="experience", claim="Built Python automation scripts.", source_text="Built SQL reports and Python automation scripts.", source_location="Work Experience", confidence=0.9)
    db.add(k_ev_py)
    await db.flush()

    for rk, rstat, reason, evs in [
        ("req_py", EvidenceStatus.NEEDS_VALIDATION.value, "Python scripting mentioned; production microservice scope unverified.", [k_ev_py]),
        ("req_fa", EvidenceStatus.NOT_FOUND.value, "No FastAPI evidence in submitted material.", []),
        ("req_ml", EvidenceStatus.NOT_FOUND.value, "No ML evidence in submitted material.", []),
        ("req_aws", EvidenceStatus.NOT_FOUND.value, "No AWS evidence in submitted material.", []),
        ("req_doc", EvidenceStatus.NOT_FOUND.value, "No Docker evidence in submitted material.", []),
        ("req_k8s", EvidenceStatus.NOT_FOUND.value, "No Kubernetes evidence in submitted material.", []),
    ]:
        lnk = RequirementEvidenceLink(
            candidate_id=kabir.id,
            job_requirement_id=req_objects[rk].id,
            candidate_evidence_id=evs[0].id if evs else None,
            status=rstat,
            interview_validation_status=InterviewEvaluationStatus.NOT_EVALUATED.value,
            confidence=0.85,
            reasoning=reason,
            evidence_ids_json=[e.id for e in evs],
        )
        db.add(lnk)
        await db.flush()
        for e in evs:
            db.add(RequirementEvidenceAssociation(requirement_link_id=lnk.id, candidate_evidence_id=e.id, source_phase="resume"))

    audit_events = [
        AuditEvent(job_id=job.id, actor_type="system", action="JOB_CREATED", details={"title": job.title}),
        AuditEvent(job_id=job.id, actor_type="system", action="JOB_ANALYZED", details={"requirements_extracted": 6}),
        AuditEvent(candidate_id=aarav.id, job_id=job.id, actor_type="recruiter", action="CANDIDATE_DOCUMENT_UPLOADED", details={"file_name": doc1.file_name}),
        AuditEvent(candidate_id=aarav.id, job_id=job.id, actor_type="system", action="REQUIREMENT_MAPPING_COMPLETED", details={"mapped_count": 6}),
        AuditEvent(candidate_id=aarav.id, job_id=job.id, actor_type="system", action="INTERVIEW_PLAN_GENERATED", details={"interview_id": interview.id, "question_count": 2}),
        AuditEvent(candidate_id=aarav.id, job_id=job.id, actor_type="recruiter", action="ANSWER_RECORDED", details={"question_id": q2.id}),
        AuditEvent(candidate_id=aarav.id, job_id=job.id, actor_type="system", action="EVIDENCE_CREATED_FROM_INTERVIEW", details={"evidence_id": ev_intv_aws.id, "job_requirement_id": req_objects["req_aws"].id}),
        AuditEvent(candidate_id=aarav.id, job_id=job.id, actor_type="system", action="REQUIREMENT_COVERAGE_UPDATED", details={"requirement": "AWS", "interview_validation_status": "Validated"}),
        AuditEvent(candidate_id=aarav.id, job_id=job.id, actor_type="system", action="INTERVIEW_REPORT_GENERATED", details={"report_id": report.id, "version": 1}),
        AuditEvent(candidate_id=meera.id, job_id=job.id, actor_type="recruiter", action="CANDIDATE_DOCUMENT_UPLOADED", details={"file_name": doc2.file_name}),
        AuditEvent(candidate_id=kabir.id, job_id=job.id, actor_type="recruiter", action="CANDIDATE_DOCUMENT_UPLOADED", details={"file_name": doc3.file_name}),
    ]
    db.add_all(audit_events)
    await db.commit()

    return {
        "status": "success",
        "message": "Golden Demo environment seeded with 3 distinct candidate profiles!",
        "job_id": job.id,
        "job_title": job.title,
        "candidate_id": aarav.id,
        "candidate_name": "Aarav Sharma",
        "candidates": [
            {"id": aarav.id, "name": "Aarav Sharma"},
            {"id": meera.id, "name": "Meera Nair"},
            {"id": kabir.id, "name": "Kabir Patel"},
        ],
        "interview_id": interview.id,
        "report_id": report.id,
        "requirements_count": 6,
        "audit_events_count": len(audit_events),
    }
