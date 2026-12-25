
from fastapi import FastAPI, Depends, HTTPException, status, File, Form, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select, or_, case, func, desc, delete
from sqlalchemy.orm import Session, joinedload

from backend.app.database.connection import get_db, create_tables
from backend.app.models import (
    Document,
    Section,
    Chunk,
    User,
    ResearchThread,
    Answer,
    Citation,
    PinnedSection,
    ChunkEmbedding,
)
from backend.app.services.semantic_search import semantic_search

from backend.app.services.llm_service import generate_legal_answer

import re

from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.exc import IntegrityError

from backend.app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
)

import jwt
from datetime import datetime

import time

from backend.app.models.usage_log import UsageLog

from html import escape
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import EmailStr

from pathlib import Path
from fastapi.staticfiles import StaticFiles
import uuid
from urllib.parse import urlparse

from backend.app.services.ingestion import ingest_document

from backend.app.services.llm_service import MODEL_NAME as LLM_MODEL_NAME
from backend.app.services.embedding import (
    generate_embeddings,
    MODEL_NAME as EMBEDDING_MODEL_NAME,
)

app = FastAPI(
    title="Legal Research Assistant",
    description="A source-grounded legal research assistant for Indian IT and data protection laws.",
    version="0.1.0"
)

@app.on_event("startup")
def initialize_database():
    create_tables()

STATIC_DIR = Path(__file__).resolve().parent / "static"

app.mount(
    "/static",
    StaticFiles(directory=STATIC_DIR),
    name="static"
)

class QuestionRequest(BaseModel):
    thread_id: int = Field(gt=0)
    question: str = Field(
        min_length=5,
        max_length=1000
    )


class CitationResponse(BaseModel):
    document_title: str
    section_number: str
    section_heading: str | None
    page_number: int | None
    source_url: str
    preview: str
    excerpt: str

class AnswerResponse(BaseModel):
    question: str
    answer: str
    citations: list[CitationResponse]
    message: str

class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    email: str


class UserResponse(BaseModel):
    id: int
    email: str
    is_active: bool


class ThreadCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=2000)


class ThreadResponse(BaseModel):
    id: int
    title: str
    description: str | None
    created_at: datetime
    updated_at: datetime


class ThreadAnswerResponse(BaseModel):
    id: int
    question: str
    response: str
    is_refused: bool
    created_at: datetime
    citations: list[CitationResponse] = []


class ThreadDetailResponse(ThreadResponse):
    answers: list[ThreadAnswerResponse]

class PinCreateRequest(BaseModel):
    section_id: int = Field(gt=0)
    note: str | None = Field(default=None, max_length=500)


class PinnedSectionResponse(BaseModel):
    id: int
    section_id: int
    document_title: str
    section_number: str
    section_heading: str | None
    page_number: int | None
    source_url: str
    note: str | None
    pinned_at: datetime

class UpdateProfileRequest(BaseModel):
    email: EmailStr

def make_citation_preview(
    content: str,
    max_chars: int = 500
) -> str:
    """
    Create a short display preview while preserving
    the complete original provision separately.
    """

    cleaned = " ".join(content.split())

    if len(cleaned) <= max_chars:
        return cleaned

    preview = cleaned[:max_chars].rsplit(" ", 1)[0]

    return preview + "..."

def normalize_text(text: str) -> str:
    """Normalize punctuation and whitespace for phrase matching."""
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()

def detect_document_scope(question: str) -> str | None:
    q = question.lower()

    # Explicit IT Act / digital signature questions take priority.
    it_act_terms = [
        "it act",
        "information technology act",
        "section 43a",
        "section 43",
        "unauthorized access",
        "computer resource",
        "digital signature certificate",
        "private key",
        "subscriber",
    ]

    intermediary_terms = [
        "intermediary",
        "grievance officer",
        "social media intermediary",
        "significant social media",
        "intermediary guidelines",
    ]

    dpdp_terms = [
        "dpdp",
        "data fiduciary",
        "personal data of children",
        "processing personal data",
        "digital personal data",
    ]

    spdi_terms = [
        "spdi",
        "sensitive personal data",
        "sensitive personal information",
        "reasonable security practices",
        "body corporate",
    ]

    if any(term in q for term in it_act_terms):
        return "it_act"

    if any(term in q for term in intermediary_terms):
        return "intermediary"

    if any(term in q for term in dpdp_terms):
        return "dpdp"

    if any(term in q for term in spdi_terms):
        return "spdi"

    return None

@app.get("/", include_in_schema=False)
def serve_frontend():
    return FileResponse(STATIC_DIR / "index.html")


# ==========================================
# AUTHENTICATION
# ==========================================

auth_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(auth_scheme),
    db: Session = Depends(get_db),
):
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])

    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.execute(
        select(User).where(User.id == user_id)
    ).scalar_one_or_none()

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
        )

    return user


@app.post("/api/ask", response_model=AnswerResponse)
def ask_question(
    request: QuestionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    request_started = time.perf_counter()
    thread = db.execute(
        select(ResearchThread).where(
            ResearchThread.id == request.thread_id,
            ResearchThread.user_id == current_user.id
        )
    ).scalar_one_or_none()

    if thread is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research thread not found."
        )

    question = request.question.strip()

    # Ignore common words that do not help legal retrieval.
    stop_words = {
        "what", "does", "do", "the", "a", "an", "is",
        "are", "of", "in", "on", "to", "for", "and",
        "or", "under", "about", "say", "says", "how",
        "can", "could", "would", "should", "explain",
        "tell", "me", "please"
    }

    keywords = list(dict.fromkeys(
        word.lower().strip(".,?!:;()[]{}\"'")
        for word in question.split()
        if len(word.strip(".,?!:;()[]{}\"'")) >= 3
        and word.lower().strip(".,?!:;()[]{}\"'") not in stop_words
    ))

    # Expand common word variations used in legal text.
    synonyms = {
        "children": ["child"],
        "child's": ["child"],
        "kids": ["child"],
    }

    search_terms = list(keywords)

    for keyword in keywords:
        search_terms.extend(synonyms.get(keyword, []))

    search_terms = list(dict.fromkeys(search_terms))

    if not keywords:
        raise HTTPException(
            status_code=400,
            detail="Please provide meaningful legal keywords."
        )

    
    # Search complete legal sections instead of individual chunks.
    # This prevents the top-20 chunk limit from excluding relevant sections.
    section_conditions = [
        or_(
            Section.content.ilike(f"%{keyword}%"),
            Section.heading.ilike(f"%{keyword}%")
        )
        for keyword in search_terms
    ]

    statement = (
        select(Section)
        .join(Section.document)
        .where(
            or_(*section_conditions),
            Document.is_official_source.is_(True)
        )
        .options(joinedload(Section.document))
    )

    # Restrict retrieval to the relevant legal document when identifiable.
    document_scope = detect_document_scope(question)

    document_title_patterns = {
        "spdi": ["%Sensitive Personal Data%", "%SPDI%"],
        "intermediary": ["%Intermediary%"],
        "dpdp": ["%Digital Personal Data Protection%"],
        "it_act": ["%Information Technology Act%"],
    }

    if document_scope:
        patterns = document_title_patterns[document_scope]

        statement = statement.where(
            or_(*[
                Document.title.ilike(pattern)
                for pattern in patterns
            ])
        )

    sections = db.execute(statement).unique().scalars().all()


    
    # -----------------------------------------
    # HYBRID RETRIEVAL
    # -----------------------------------------

    # 1. Calculate keyword relevance for each section.
    keyword_scores = {}

    for section in sections:
        heading_text = (section.heading or "").lower()
        content_text = (section.content or "").lower()

        heading_score = sum(
            5 for keyword in search_terms
            if keyword in heading_text
        )

        content_score = sum(
            1 for keyword in search_terms
            if keyword in content_text
        )

        score = heading_score + content_score

        # Give additional relevance to the private-key control provision.
        if (
            "private key" in question.lower()
            and "private key" in heading_text
        ):
            score += 20

        # Prefer Rule 8 for security-practice questions.
        if (
            "security" in question.lower()
            and "practices" in question.lower()
            and "reasonable security practices" in heading_text
        ):
            score += 20

        # Prefer general intermediary due diligence for general questions.
        if (
            "due diligence" in question.lower()
            and (
                "intermediary" in question.lower()
                or "intermediaries" in question.lower()
            )
            and "significant social media" not in question.lower()
            and "online gaming" not in question.lower()
            and "due diligence by an intermediary" in heading_text
        ):
            score += 20

        keyword_scores[section.id] = score

    # 2. Retrieve semantically relevant chunks.
    semantic_results = semantic_search(question, top_k=100)

    # Keep the highest chunk similarity for each section.
    semantic_scores = {}

    for result in semantic_results:
        section_id = result["section_id"]
        similarity = result["similarity"]

        semantic_scores[section_id] = max(
            semantic_scores.get(section_id, 0.0),
            similarity
        )

    # 3. Collect section IDs found by either retrieval method.
    candidate_ids = (
        set(keyword_scores.keys())
        | set(semantic_scores.keys())
    )

    if not candidate_ids:
        refusal_message = (
            "I could not find supporting text for this question "
            "in the selected legal documents."
        )

        saved_answer = Answer(
            thread_id=thread.id,
            question=question,
            response=refusal_message,
            is_refused=True
        )

        db.add(saved_answer)
        db.commit()

        return AnswerResponse(
            question=question,
            answer=refusal_message,
            citations=[],
            message="Insufficient supporting material."
        )

    # 4. Fetch all candidate sections with their documents.
    candidate_statement =(
        select(Section)
        .join(Section.document)
        .where(
            Section.id.in_(candidate_ids),
            Document.is_official_source.is_(True)
        )
        .options(joinedload(Section.document))
    )

    # Apply the same document scope to semantic candidates.
    if document_scope:
        patterns = document_title_patterns[document_scope]

        candidate_statement = candidate_statement.where(
            or_(*[
                Document.title.ilike(pattern)
                for pattern in patterns
            ])
        )

    candidate_sections = (
        db.execute(candidate_statement)
        .unique()
        .scalars()
        .all()
    )

        # 5. Combine keyword and semantic scores.
    max_keyword_score = max(
        keyword_scores.values(),
        default=0
    )

    question_normalized = normalize_text(question)

    ranked_sections = []

    for section in candidate_sections:
        keyword_score = keyword_scores.get(section.id, 0)
        semantic_score = semantic_scores.get(section.id, 0.0)

        heading_normalized = normalize_text(section.heading or "")
        content_normalized = normalize_text(section.content or "")

        # Boost sections that directly match all three legal concepts.
        concept_bonus = 0.0

        has_third_party_information = (
            "third party information" in question_normalized
            and "third party information" in content_normalized
        )

        has_due_diligence = (
            "due diligence" in question_normalized
            and "due diligence" in content_normalized
        )

        has_liability = (
            "liability" in question_normalized
            and (
                "liable" in heading_normalized
                or "liable" in content_normalized
            )
        )

        if (
            has_third_party_information
            and has_due_diligence
            and has_liability
        ):
            concept_bonus = 0.15

        # Normalize keyword scores to a 0-1 range.
        normalized_keyword_score = (
            keyword_score / max_keyword_score
            if max_keyword_score > 0
            else 0.0
        )

        # Weighted hybrid score with concept relevance bonus.
        hybrid_score = (
            0.4 * normalized_keyword_score
            + 0.6 * semantic_score
            + concept_bonus
        )

        ranked_sections.append({
            "document": section.document,
            "section": section,
            "keyword_score": keyword_score,
            "semantic_score": semantic_score,
            "concept_bonus": concept_bonus,
            "score": hybrid_score,
        })

    # 6. Rank sections from highest to lowest hybrid score.
    ranked_sections.sort(
        key=lambda item: item["score"],
        reverse=True
    )


    
    citations = []
    citation_section_ids = []
    retrieved_sections = []

    for item in ranked_sections[:5]:
        document = item["document"]
        section = item["section"]

        excerpt = section.content

        section_type = (
            "Rule"
            if "Rule" in document.title
            else "Section"
        )

        citations.append(
            CitationResponse(
                document_title=document.title,
                section_number=section.section_number,
                section_heading=section.heading,
                page_number=section.page_number,
                source_url=document.source_url,
                preview=make_citation_preview(excerpt),
                excerpt=excerpt
            )
        )
        citation_section_ids.append(section.id)

        retrieved_sections.append({
            "document_title": document.title,
            "section_type": section_type,
            "section_number": section.section_number,
            "section_heading": section.heading,
            "excerpt": excerpt
        })

    # Generate an explanation from retrieved legal provisions.
    generation_started = time.perf_counter()

    generation_result = None
    generation_status = "success"
    generation_error = None

    try:
        generation_result = generate_legal_answer(
            question=question,
            retrieved_sections=retrieved_sections
        )

        answer = generation_result["answer"]
        generation_latency_ms = generation_result["latency_ms"]

    except Exception as exc:
        generation_latency_ms = (
            time.perf_counter() - generation_started
        ) * 1000

        generation_status = "failed"

        # Do not store raw exception details, which may contain
        # sensitive request or provider information.
        generation_error = type(exc).__name__

        answer = (
            "The AI explanation service is temporarily unavailable. "
            "The following retrieved provisions are provided as "
            "original source extracts for manual review."
        )


    # Check whether the answer identifies insufficient sources.
    answer_lower = answer.lower()

    insufficient_phrases = [
        "sources are insufficient",
        "insufficient to answer",
        "do not contain sufficient information",
        "could not find sufficient supporting",
        "not enough information"
    ]

    unsupported = any(
        phrase in answer_lower
        for phrase in insufficient_phrases
    )

    
    if unsupported:
        citations = []
        citation_section_ids = []
    else:
        cited_section_numbers = set(
            re.findall(
                r"\bsection\s+(\d+[a-z]?)\b",
                answer.lower()
            )
        )

        if cited_section_numbers:
            filtered_pairs = [
                (citation, section_id)
                for citation, section_id in zip(
                    citations,
                    citation_section_ids
                )
                if citation.section_number.lower()
                in cited_section_numbers
            ]

            citations = [pair[0] for pair in filtered_pairs]
            citation_section_ids = [
                pair[1] for pair in filtered_pairs
            ]

        # Save the generated answer to the research thread.
    saved_answer = Answer(
        thread_id=thread.id,
        question=question,
        response=answer,
        is_refused=unsupported
    )

    db.add(saved_answer)
    db.flush()

    # Save each citation against its original legal section.
    for citation, section_id in zip(
        citations,
        citation_section_ids
    ):
        saved_citation = Citation(
            answer_id=saved_answer.id,
            section_id=section_id,
            supporting_text=citation.excerpt,
            relevance_score=None
        )
        db.add(saved_citation)


    # Save AI usage and performance information.
    usage_log = UsageLog(
        user_id=current_user.id,
        model_name=(
            generation_result["model_name"]
            if generation_result
            else LLM_MODEL_NAME
        ),
        provider="Google Gemini",
        operation="legal_answer_generation",
        latency_ms=round(generation_latency_ms, 2),
        input_tokens=None,
        output_tokens=None,
        status=generation_status,
        error_message=generation_error
    )

    db.add(usage_log)
    
    db.commit()
    db.refresh(saved_answer)

    # Measure total API processing time, including the first database commit.
    total_latency_ms = (
        time.perf_counter() - request_started
    ) * 1000

    # Record total API latency separately from Gemini latency.
    total_usage_log = UsageLog(
        user_id=current_user.id,
        model_name=LLM_MODEL_NAME,
        provider="Google Gemini",
        operation="total_api_request",
        latency_ms=round(total_latency_ms, 2),
        input_tokens=None,
        output_tokens=None,
        status="success",
        error_message=None
    )

    db.add(total_usage_log)
    db.commit()

    return AnswerResponse(
        question=question,
        answer=answer,
        citations=citations,
        message=(
            "Insufficient supporting material in the available corpus."
            if unsupported
            else "Answer generated using retrieved legal provisions. "
                 "Verify the cited source text before drawing a legal conclusion."
        )
    )

@app.post(
    "/api/auth/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_user(
    request: RegisterRequest,
    db: Session = Depends(get_db),
):
    email = request.email.strip().lower()

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please provide a valid email address.",
        )

    existing_user = db.execute(
        select(User).where(User.email == email)
    ).scalar_one_or_none()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=email,
        hashed_password=hash_password(request.password),
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    token = create_access_token(user.id)

    return AuthResponse(
        access_token=token,
        user_id=user.id,
        email=user.email,
    )


@app.post("/api/auth/login", response_model=AuthResponse)
def login_user(
    request: LoginRequest,
    db: Session = Depends(get_db),
):
    email = request.email.strip().lower()

    user = db.execute(
        select(User).where(User.email == email)
    ).scalar_one_or_none()

    if (
        user is None
        or not verify_password(request.password, user.hashed_password)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive.",
        )

    token = create_access_token(user.id)

    return AuthResponse(
        access_token=token,
        user_id=user.id,
        email=user.email,
    )


@app.get("/api/auth/me", response_model=UserResponse)
def get_my_profile(
    current_user: User = Depends(get_current_user),
):
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        is_active=current_user.is_active,
    )

@app.put("/api/auth/me", response_model=UserResponse)
def update_my_profile(
    request: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing_user = db.query(User).filter(
        User.email == request.email,
        User.id != current_user.id
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="Email is already registered."
        )

    current_user.email = request.email
    db.commit()
    db.refresh(current_user)

    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        is_active=current_user.is_active,
    )

@app.get("/api/usage-logs")
def get_usage_logs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(UsageLog)
        .filter(UsageLog.user_id == current_user.id)
        .order_by(UsageLog.created_at.desc())
        .limit(100)
        .all()
    )

    return [
        {
            "id": log.id,
            "model_name": log.model_name,
            "provider": log.provider,
            "operation": log.operation,
            "latency_ms": log.latency_ms,
            "status": log.status,
            "error_message": log.error_message,
            "created_at": log.created_at,
        }
        for log in logs
    ]


# ==========================================
# DOCUMENT LIBRARY AND SECTION BROWSER
# ==========================================

@app.get("/api/documents")
def list_documents(
    db: Session = Depends(get_db),
):
    documents = db.execute(
        select(Document).order_by(Document.id)
    ).scalars().all()

    return [
        {
            "id": document.id,
            "title": document.title,
            "document_type": document.document_type,
            "source_url": document.source_url,
            "is_official_source": document.is_official_source,
            "publication_date": document.publication_date,
            "effective_from": document.effective_from,
            "effective_to": document.effective_to,
            "legal_status_note": document.legal_status_note,
            "section_count": len(document.sections),
        }
        for document in documents
    ]


@app.get("/api/documents/{document_id}/sections")
def list_document_sections(
    document_id: int,
    db: Session = Depends(get_db),
):
    document = db.get(Document, document_id)

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    sections = db.execute(
        select(Section)
        .where(Section.document_id == document_id)
        .order_by(Section.id)
    ).scalars().all()

    return [
        {
            "id": section.id,
            "section_number": section.section_number,
            "heading": section.heading,
            "page_number": section.page_number,
        }
        for section in sections
    ]


@app.get("/api/sections/{section_id}")
def get_section_details(
    section_id: int,
    db: Session = Depends(get_db),
):
    section = db.execute(
        select(Section)
        .options(joinedload(Section.document))
        .where(Section.id == section_id)
    ).scalar_one_or_none()

    if not section:
        raise HTTPException(
            status_code=404,
            detail="Section not found."
        )

    document = section.document

    return {
        "id": section.id,
        "document_id": document.id,
        "document_title": document.title,
        "section_number": section.section_number,
        "heading": section.heading,
        "content": section.content,
        "page_number": section.page_number,
        "source_url": document.source_url,
        "is_official_source": document.is_official_source,
        "legal_status_note": document.legal_status_note,
    }


# ==========================================
# RESEARCH THREAD MANAGEMENT
# ==========================================

@app.post(
    "/api/threads",
    response_model=ThreadResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_thread(
    request: ThreadCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    thread = ResearchThread(
        user_id=current_user.id,
        title=request.title.strip(),
        description=request.description,
    )

    db.add(thread)
    db.commit()
    db.refresh(thread)

    return thread


@app.get(
    "/api/threads",
    response_model=list[ThreadResponse],
)
def list_threads(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    threads = db.execute(
        select(ResearchThread)
        .where(ResearchThread.user_id == current_user.id)
        .order_by(ResearchThread.updated_at.desc())
    ).scalars().all()

    return threads


@app.get(
    "/api/threads/{thread_id}",
    response_model=ThreadDetailResponse,
)
def get_thread(
    thread_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    thread = db.execute(
        select(ResearchThread)
        .where(
            ResearchThread.id == thread_id,
            ResearchThread.user_id == current_user.id,
        )
    ).scalar_one_or_none()

    if thread is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research thread not found.",
        )

    return {
        "id": thread.id,
        "title": thread.title,
        "description": thread.description,
        "created_at": thread.created_at,
        "updated_at": thread.updated_at,
        "answers": [
            {
                "id": answer.id,
                "question": answer.question,
                "response": answer.response,
                "is_refused": answer.is_refused,
                "created_at": answer.created_at,
                "citations": [
                    CitationResponse(
                        document_title=citation.section.document.title,
                        section_number=citation.section.section_number,
                        section_heading=citation.section.heading,
                        page_number=citation.section.page_number,
                        source_url=citation.section.document.source_url,
                        preview=make_citation_preview(
                            citation.supporting_text or ""
                        ),
                        excerpt=citation.supporting_text or ""
                    )
                    for citation in answer.citations
                ]
            }
            for answer in thread.answers
        ]
    }


@app.get(
    "/api/threads/{thread_id}/export",
    response_class=HTMLResponse,
)
def export_research_note(
    thread_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    thread = db.execute(
        select(ResearchThread)
        .where(
            ResearchThread.id == thread_id,
            ResearchThread.user_id == current_user.id,
        )
    ).scalar_one_or_none()

    if thread is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research thread not found.",
        )

    title = escape(thread.title or "Research Note")
    description = escape(thread.description or "")
    created_at = escape(str(thread.created_at))

    report_parts = []

    report_parts.append(f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>{title}</title>

        <style>
            body {{
                font-family: Arial, sans-serif;
                max-width: 900px;
                margin: 40px auto;
                padding: 20px;
                color: #222;
                line-height: 1.6;
            }}

            h1, h2, h3 {{
                color: #183153;
            }}

            .metadata {{
                color: #555;
                border-bottom: 1px solid #ccc;
                padding-bottom: 15px;
            }}

            .answer {{
                border-bottom: 1px solid #ddd;
                padding: 20px 0;
                page-break-inside: avoid;
            }}

            .citation {{
                background: #f5f7fa;
                padding: 12px;
                margin: 12px 0;
                border-left: 4px solid #3568a8;
                overflow-wrap: anywhere;
            }}

            .citation a {{
                overflow-wrap: anywhere;
            }}

            .answer-text {{
                white-space: pre-wrap;
                overflow-wrap: anywhere;
            }}

            .print-button {{
                padding: 10px 20px;
                background: #183153;
                color: white;
                border: none;
                cursor: pointer;
                border-radius: 5px;
            }}

            @media print {{
                body {{
                    margin: 0;
                    max-width: 100%;
                }}

                .print-button {{
                    display: none;
                }}

                .answer {{
                    page-break-inside: auto;
                }}
            }}
        </style>
    </head>

    <body>
        <button class="print-button" onclick="window.print()">
            Print / Save as PDF
        </button>

        <h1>{title}</h1>

        <div class="metadata">
            <p><strong>Description:</strong> {description or "N/A"}</p>
            <p><strong>Created:</strong> {created_at}</p>
            <p><strong>Questions:</strong> {len(thread.answers)}</p>
        </div>
    """)

    for index, answer in enumerate(thread.answers, start=1):
        question = escape(answer.question or "")
        response = escape(answer.response or "")
        answer_date = escape(str(answer.created_at))

        report_parts.append(f"""
        <section class="answer">
            <h2>Research Question {index}</h2>

            <p><strong>Question:</strong> {question}</p>
            <p><strong>Date:</strong> {answer_date}</p>

            <h3>Answer</h3>
            <div class="answer-text">{response}</div>
        """)

        if answer.is_refused:
            report_parts.append("""
            <p><strong>Note:</strong>
            This question was marked as insufficiently supported
            by the available legal sources.</p>
            """)

        report_parts.append("<h3>Supporting Legal Citations</h3>")

        if answer.citations:
            for citation in answer.citations:
                section = citation.section
                document = section.document

                doc_title = escape(document.title or "")
                section_number = escape(section.section_number or "")
                heading = escape(section.heading or "")
                page = escape(str(section.page_number or "N/A"))
                source_url = escape(document.source_url or "", quote=True)
                excerpt = escape(citation.supporting_text or "")

                report_parts.append(f"""
                <div class="citation">
                    <strong>{doc_title}</strong><br>
                    Section / Rule: {section_number}<br>
                    Heading: {heading}<br>
                    Page: {page}<br>
                    Source:
                    <a href="{source_url}">{source_url}</a>

                    <p><strong>Original provision excerpt:</strong></p>
                    <div class="answer-text">{excerpt}</div>
                </div>
                """)
        else:
            report_parts.append(
                "<p>No supporting citations were saved for this answer.</p>"
            )

        report_parts.append("</section>")

    report_parts.append("""
    </body>
    </html>
    """)

    return HTMLResponse(
        content="".join(report_parts),
        headers={
            "Content-Disposition": 'inline; filename="research_note.html"'
        },
    )


@app.delete(
    "/api/threads/{thread_id}",
    status_code=status.HTTP_200_OK,
)
def delete_thread(
    thread_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    thread = db.execute(
        select(ResearchThread)
        .where(
            ResearchThread.id == thread_id,
            ResearchThread.user_id == current_user.id,
        )
    ).scalar_one_or_none()

    if thread is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research thread not found.",
        )

    db.delete(thread)
    db.commit()

    return {"message": "Research thread deleted successfully."}

@app.post(
    "/api/threads/{thread_id}/pins",
    response_model=PinnedSectionResponse,
    status_code=status.HTTP_201_CREATED
)
def pin_section(
    thread_id: int,
    request: PinCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # Verify thread ownership.
    thread = db.execute(
        select(ResearchThread).where(
            ResearchThread.id == thread_id,
            ResearchThread.user_id == current_user.id
        )
    ).scalar_one_or_none()

    if thread is None:
        raise HTTPException(
            status_code=404,
            detail="Research thread not found."
        )

    # Verify the legal section exists and is official.
    section = db.execute(
        select(Section)
        .join(Section.document)
        .where(
            Section.id == request.section_id,
            Document.is_official_source.is_(True)
        )
        .options(joinedload(Section.document))
    ).scalar_one_or_none()

    if section is None:
        raise HTTPException(
            status_code=404,
            detail="Official legal section not found."
        )

    # Prevent duplicate pins.
    existing_pin = db.execute(
        select(PinnedSection).where(
            PinnedSection.thread_id == thread_id,
            PinnedSection.section_id == request.section_id
        )
    ).scalar_one_or_none()

    if existing_pin:
        raise HTTPException(
            status_code=409,
            detail="This section is already pinned in this thread."
        )

    pin = PinnedSection(
        thread_id=thread_id,
        section_id=request.section_id,
        note=request.note
    )

    db.add(pin)
    db.commit()
    db.refresh(pin)

    return PinnedSectionResponse(
        id=pin.id,
        section_id=section.id,
        document_title=section.document.title,
        section_number=section.section_number,
        section_heading=section.heading,
        page_number=section.page_number,
        source_url=section.document.source_url,
        note=pin.note,
        pinned_at=pin.pinned_at
    )

@app.get(
    "/api/threads/{thread_id}/pins",
    response_model=list[PinnedSectionResponse]
)
def list_pinned_sections(
    thread_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    thread = db.execute(
        select(ResearchThread).where(
            ResearchThread.id == thread_id,
            ResearchThread.user_id == current_user.id
        )
    ).scalar_one_or_none()

    if thread is None:
        raise HTTPException(
            status_code=404,
            detail="Research thread not found."
        )

    pins = db.execute(
        select(PinnedSection)
        .where(PinnedSection.thread_id == thread_id)
        .options(
            joinedload(PinnedSection.section)
            .joinedload(Section.document)
        )
        .order_by(PinnedSection.pinned_at.desc())
    ).scalars().all()

    return [
        PinnedSectionResponse(
            id=pin.id,
            section_id=pin.section.id,
            document_title=pin.section.document.title,
            section_number=pin.section.section_number,
            section_heading=pin.section.heading,
            page_number=pin.section.page_number,
            source_url=pin.section.document.source_url,
            note=pin.note,
            pinned_at=pin.pinned_at
        )
        for pin in pins
    ]

@app.delete("/api/threads/{thread_id}/pins/{section_id}")
def unpin_section(
    thread_id: int,
    section_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    thread = db.execute(
        select(ResearchThread).where(
            ResearchThread.id == thread_id,
            ResearchThread.user_id == current_user.id
        )
    ).scalar_one_or_none()

    if thread is None:
        raise HTTPException(
            status_code=404,
            detail="Research thread not found."
        )

    pin = db.execute(
        select(PinnedSection).where(
            PinnedSection.thread_id == thread_id,
            PinnedSection.section_id == section_id
        )
    ).scalar_one_or_none()

    if pin is None:
        raise HTTPException(
            status_code=404,
            detail="Pinned section not found."
        )

    db.delete(pin)
    db.commit()

    return {
        "message": "Section unpinned successfully."
    }


UPLOAD_DIR = Path(__file__).resolve().parents[2] / "data" / "uploads"
MAX_UPLOAD_SIZE = 15 * 1024 * 1024

OFFICIAL_DOMAINS = {
    "indiacode.nic.in",
    "egazette.gov.in",
    "egazette.nic.in",
    "meity.gov.in",
    "mib.gov.in",
}


@app.post("/api/documents/upload")
def upload_legal_document(
    file: UploadFile = File(...),
    title: str = Form(...),
    document_type: str = Form(...),
    source_url: str = Form(...),
    legal_status_note: str = Form(""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    saved_path = None
    document = None

    try:
        extension = Path(file.filename or "").suffix.lower()

        if extension not in {".pdf", ".html", ".htm"}:
            raise HTTPException(
                status_code=400,
                detail="Only PDF and HTML files are supported."
            )

        allowed_types = {
            "act",
            "rules",
            "amendment",
            "notification",
            "it act",
            "dpdp act",
            "intermediary rules",
            "data protection rules",
        }

        document_type = document_type.strip()

        if document_type.casefold() not in allowed_types:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid document type received: {document_type!r}"
            )

        parsed_url = urlparse(source_url.strip())
        hostname = (parsed_url.hostname or "").lower()

        if parsed_url.scheme != "https" or not any(
            hostname == domain or hostname.endswith("." + domain)
            for domain in OFFICIAL_DOMAINS
        ):
            raise HTTPException(
                status_code=400,
                detail="Use an HTTPS source URL from an approved official domain."
            )

        if not title.strip() or len(title) > 200:
            raise HTTPException(
                status_code=400,
                detail="Enter a valid document title."
            )

        # Restrict uploads to the project's legal subject area.
        normalized_title = title.casefold()

        allowed_subjects = [
            "information technology",
            "digital personal data protection",
            "dpdp",
            "intermediary",
            "sensitive personal data",
            "spdi",
        ]

        if not any(
            subject in normalized_title
            for subject in allowed_subjects
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    "This document is outside the project scope. "
                    "Upload only Indian IT and data protection legislation."
                )
            )

        content = file.file.read(MAX_UPLOAD_SIZE + 1)

        if not content or len(content) > MAX_UPLOAD_SIZE:
            raise HTTPException(
                status_code=400,
                detail="File is empty or exceeds the 15 MB limit."
            )

        if extension == ".pdf" and not content.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=400,
                detail="The uploaded file is not a valid PDF."
            )

        if extension in {".html", ".htm"}:
            html_sample = content[:50000].decode(
                "utf-8", errors="ignore"
            ).lower()

            if "<html" not in html_sample and "<!doctype html" not in html_sample:
                raise HTTPException(
                    status_code=400,
                    detail="The uploaded file does not appear to be HTML."
                )

        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

        saved_path = UPLOAD_DIR / f"{uuid.uuid4().hex}{extension}"
        saved_path.write_bytes(content)

        # The approved source domain is checked above.
        # The uploader must still verify the actual document and URL.
        document = ingest_document(
            db=db,
            file_path=str(saved_path),
            title=title.strip(),
            document_type=document_type,
            source_url=source_url.strip(),
            is_official_source=True,
            legal_status_note=legal_status_note.strip() or
                "Uploaded from an approved official source domain; "
                "document authenticity requires human verification."
        )

        # Fetch the newly ingested chunks.
        chunks = db.scalars(
            select(Chunk)
            .join(Section, Chunk.section_id == Section.id)
            .where(Section.document_id == document.id)
        ).all()

        if not chunks:
            raise ValueError("No searchable chunks were created.")

        # Generate embeddings using the existing embedding model.
        vectors = generate_embeddings([
            chunk.content for chunk in chunks
        ])

        for chunk, vector in zip(chunks, vectors):
            db.add(
                ChunkEmbedding(
                    chunk_id=chunk.id,
                    model_name=EMBEDDING_MODEL_NAME,
                    vector_data=vector
                )
            )

        db.commit()

        return {
            "message": "Legal document uploaded and indexed successfully.",
            "document_id": document.id,
            "title": document.title,
            "sections_created": len({
                chunk.section_id for chunk in chunks
            }),
            "chunks_created": len(chunks),
            "embeddings_created": len(vectors),
        }

    except HTTPException:
        if saved_path and saved_path.exists():
            saved_path.unlink()
        raise

    except Exception as exc:
        db.rollback()

        # Remove partially ingested database records if embedding fails.
        if document is not None:
            chunk_ids = db.scalars(
                select(Chunk.id)
                .join(Section, Chunk.section_id == Section.id)
                .where(Section.document_id == document.id)
            ).all()

            if chunk_ids:
                db.execute(
                    delete(ChunkEmbedding).where(
                        ChunkEmbedding.chunk_id.in_(chunk_ids)
                    )
                )
                db.execute(
                    delete(Chunk).where(Chunk.id.in_(chunk_ids))
                )

            db.execute(
                delete(Section).where(
                    Section.document_id == document.id
                )
            )
            db.execute(
                delete(Document).where(
                    Document.id == document.id
                )
            )
            db.commit()

        if saved_path and saved_path.exists():
            saved_path.unlink()

        print(f"Document upload failed: {exc}")

        raise HTTPException(
            status_code=400,
            detail="Document processing failed. Check the file and server logs."
        )

    finally:
        file.file.close()
