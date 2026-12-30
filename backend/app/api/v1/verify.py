from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.llm.verifier import verify_claim
from app.ml.predictor import predict_text
from app.models.orm import VerificationReport
from app.rag.retriever import retrieve
from app.schemas import VerificationReportOut, VerifyRequest
from app.scraper.fetcher import FetchError, SSRFError
from app.scraper.service import fetch_and_extract_url_async

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/verify", tags=["verify"])


@router.post("", response_model=VerificationReportOut)
async def verify_submission(
    payload: VerifyRequest,
    db: Session = Depends(get_db),
) -> VerificationReportOut:
    """Verify arbitrary claim text and/or an SSRF-checked article URL via ML + RAG + LLM."""
    extracted_title: str | None = None
    extracted_text: str = ""
    source_name: str | None = None
    final_url: str | None = None

    if payload.url:
        try:
            extracted = await fetch_and_extract_url_async(payload.url)
        except SSRFError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"URL rejected by safety check: {exc}",
            ) from exc
        except FetchError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to fetch URL content: {exc}",
            ) from exc

        final_url = str(extracted.get("url") or payload.url)
        extracted_title = (extracted.get("title") or "").strip() or None
        extracted_text = (extracted.get("text") or "").strip()
        source_name = (extracted.get("source_name") or "").strip() or None

    parts: list[str] = []
    if payload.text:
        parts.append(payload.text.strip())
    if extracted_title and not (payload.text and extracted_title.lower() in payload.text.lower()):
        parts.append(extracted_title)
    if extracted_text:
        parts.append(extracted_text)

    combined_text = "\n\n".join(p for p in parts if p).strip()
    if not combined_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not extract any verifiable text from the provided input.",
        )

    ml_raw = predict_text(combined_text)

    retrieval_query = combined_text[:1200]
    try:
        evidence = retrieve(query=retrieval_query, top_k=6, exclude_url=final_url)
    except Exception as exc:
        logger.warning("RAG retrieval failed during /verify: %s", exc)
        evidence = []

    report_raw = await verify_claim(
        text=combined_text,
        title=extracted_title,
        source_url=final_url,
        source_name=source_name,
        evidence=evidence,
        ml_result=ml_raw,
    )
    report = VerificationReportOut.model_validate(report_raw)

    record = VerificationReport(
        input_text=(payload.text or combined_text)[:20000],
        input_url=final_url,
        input_title=extracted_title[:500] if extracted_title else None,
        ml_label=ml_raw.get("label"),
        ml_credibility_score=(
            float(ml_raw["credibility_score"])
            if ml_raw.get("credibility_score") is not None
            else None
        ),
        verdict=str(report.verdict),
        confidence=int(report.confidence),
        provider_used=report.provider_used,
        report_json=report.model_dump_json(),
    )
    db.add(record)
    db.commit()

    return report
