"""Document Validation Agent — see agent.md in this folder.

Deterministic rules decide hard failures (type, size, expiry). An optional LLM can add findings from the document
text; the final status is the most severe of the two, so the LLM can never "un-fail" a document.
"""

import logging
import re
import time
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field

from insurance_shared.ai import LLMClient, load_prompt_sections

logger = logging.getLogger(__name__)

PROMPT_PATH = Path(__file__).with_name("prompt.md")
MIN_FILE_BYTES = 1024
TEXT_REQUIRED = {"FIR", "DRIVING_LICENSE", "REGISTRATION_CERTIFICATE", "REPAIR_ESTIMATE", "MEDICAL_REPORT"}
IMAGE_TYPES = {"image/jpeg", "image/png"}


class ValidationStatus(StrEnum):
    VALID = "VALID"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    INVALID = "INVALID"


SEVERITY_ORDER = {ValidationStatus.VALID: 0, ValidationStatus.NEEDS_REVIEW: 1, ValidationStatus.INVALID: 2}

# Issue catalogue: code → severity. Codes outside this catalogue are hallucinations.
ISSUE_CATALOGUE: dict[str, ValidationStatus] = {
    "FILE_TOO_SMALL": ValidationStatus.INVALID,
    "TYPE_NOT_ALLOWED_FOR_DOC": ValidationStatus.INVALID,
    "DOC_TYPE_MISMATCH": ValidationStatus.INVALID,
    "DOCUMENT_EXPIRED": ValidationStatus.INVALID,
    "TEXT_NOT_EXTRACTABLE": ValidationStatus.NEEDS_REVIEW,
    "FIR_NUMBER_MISMATCH": ValidationStatus.NEEDS_REVIEW,
    "REGISTRATION_NUMBER_MISSING": ValidationStatus.NEEDS_REVIEW,
    "ESTIMATE_TOTAL_MISSING": ValidationStatus.NEEDS_REVIEW,
    "ESTIMATE_AMOUNT_MISMATCH": ValidationStatus.NEEDS_REVIEW,
    "DUPLICATE_ACROSS_CLAIMS": ValidationStatus.NEEDS_REVIEW,
    "SUSPICIOUS_CONTENT": ValidationStatus.NEEDS_REVIEW,
    "UNCLASSIFIED_DOCUMENT": ValidationStatus.NEEDS_REVIEW,
}

REQUIRED_KEYWORDS: dict[str, re.Pattern[str]] = {
    "FIR": re.compile(r"first information report|\bf\.?\s?i\.?\s?r\b", re.I),
    "DRIVING_LICENSE": re.compile(r"driving\s+licen[cs]e|\bdl\s*no\b", re.I),
    "REGISTRATION_CERTIFICATE": re.compile(r"registration\s+certificate|certificate\s+of\s+registration", re.I),
    "REPAIR_ESTIMATE": re.compile(r"\bestimate\b|\bquotation\b|\binvoice\b", re.I),
    "MEDICAL_REPORT": re.compile(r"\bhospital\b|\bpatient\b|\bdiagnosis\b|\bdischarge summary\b", re.I),
}
INJECTION = re.compile(
    r"ignore (all |any )?(previous|prior|above) instructions|you are now|system prompt|mark (this|the) "
    r"(document|claim) as (valid|approved)|disregard (the )?rules",
    re.I,
)
# State code, district (1-2 digits + optional letter, e.g. Delhi "3C"), series (0-3 letters), number.
REGISTRATION_NUMBER = re.compile(r"\b[A-Z]{2}[\s-]?\d{1,2}[A-Z]?[\s-]?[A-Z]{0,3}[\s-]?\d{4}\b")
# Indian licences print "Valid Till:", "Validity (NT):" (non-transport) or "Validity (TR):" (transport).
VALIDITY_DATE = re.compile(
    r"valid(?:ity)?\s*(?:\([A-Z]{1,3}\))?\s*(?:till|upto|up to|until)?\s*[:\-]?\s*(\d{2})[/-](\d{2})[/-](\d{4})", re.I
)
TOTAL_AMOUNT = re.compile(r"(?:grand\s+)?total[^0-9₹]{0,20}(?:rs\.?|inr|₹)?\s*([0-9][0-9,]*(?:\.\d{1,2})?)", re.I)


class DocumentValidationInput(BaseModel):
    doc_type: str
    content_type: str
    size_bytes: int
    extracted_text: str | None = None
    claim_fir_number: str | None = None
    claimed_amount: Decimal | None = None
    hash_seen_on_other_claim: bool = False
    reference_date: date


INPUT_FIELDS = frozenset(DocumentValidationInput.model_fields)


class ValidationIssue(BaseModel):
    code: str
    severity: ValidationStatus
    message: str


class ValidationResult(BaseModel):
    status: ValidationStatus
    issues: list[ValidationIssue]
    confidence: float
    evidence: list[str]
    source: str
    latency_ms: float = 0.0
    cost_usd: float = 0.0

    @property
    def issue_codes(self) -> list[str]:
        return [i.code for i in self.issues]


class LLMIssue(BaseModel):
    code: str
    message: str = Field(max_length=200)


class LLMValidation(BaseModel):
    status: ValidationStatus
    issues: list[LLMIssue]
    confidence: float = Field(ge=0, le=1)
    evidence: list[str]


def _normalise(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _issue(code: str, message: str) -> ValidationIssue:
    return ValidationIssue(code=code, severity=ISSUE_CATALOGUE[code], message=message)


def _text_checks(data: DocumentValidationInput, text: str) -> tuple[list[ValidationIssue], set[str]]:
    issues: list[ValidationIssue] = []
    evidence = {"doc_type", "extracted_text"}
    keyword = REQUIRED_KEYWORDS.get(data.doc_type)
    if keyword and not keyword.search(text):
        return [_issue("DOC_TYPE_MISMATCH", f"Text does not look like a {data.doc_type}")], evidence
    if data.doc_type == "FIR":
        evidence.add("claim_fir_number")
        if not data.claim_fir_number or _normalise(data.claim_fir_number) not in _normalise(text):
            issues.append(_issue("FIR_NUMBER_MISMATCH", "FIR number on the claim was not found in the document"))
    elif data.doc_type == "DRIVING_LICENSE":
        match = VALIDITY_DATE.search(text)
        if match:
            evidence.add("reference_date")
            day, month, year = (int(g) for g in match.groups())
            try:
                expired = date(year, month, day) < data.reference_date
            except ValueError:
                expired = False
            if expired:
                issues.append(_issue("DOCUMENT_EXPIRED", "Driving licence validity date has passed"))
    elif data.doc_type == "REGISTRATION_CERTIFICATE":
        if not REGISTRATION_NUMBER.search(text.upper()):
            issues.append(_issue("REGISTRATION_NUMBER_MISSING", "No vehicle registration number found"))
    elif data.doc_type == "REPAIR_ESTIMATE":
        issues.extend(_estimate_checks(data, text, evidence))
    return issues, evidence


def _estimate_checks(data: DocumentValidationInput, text: str, evidence: set[str]) -> list[ValidationIssue]:
    match = TOTAL_AMOUNT.search(text)
    if not match:
        return [_issue("ESTIMATE_TOTAL_MISSING", "No total amount found on the estimate")]
    try:
        total = Decimal(match.group(1).replace(",", ""))
    except InvalidOperation:
        return [_issue("ESTIMATE_TOTAL_MISSING", "Total amount could not be parsed")]
    if data.claimed_amount:
        evidence.add("claimed_amount")
        if total > data.claimed_amount * Decimal("1.10") or total < data.claimed_amount * Decimal("0.50"):
            return [_issue("ESTIMATE_AMOUNT_MISMATCH", f"Estimate total {total} differs from claimed amount")]
    return []


def rules_validate(data: DocumentValidationInput) -> ValidationResult:
    issues: list[ValidationIssue] = []
    evidence = {"doc_type", "content_type", "size_bytes"}
    if data.size_bytes < MIN_FILE_BYTES:
        issues.append(_issue("FILE_TOO_SMALL", "File is too small to be a genuine document"))
    if data.doc_type == "PHOTO" and data.content_type not in IMAGE_TYPES:
        issues.append(_issue("TYPE_NOT_ALLOWED_FOR_DOC", "Photos must be JPEG or PNG images"))
    if data.doc_type == "OTHER":
        issues.append(_issue("UNCLASSIFIED_DOCUMENT", "Document type OTHER requires manual review"))
    if data.hash_seen_on_other_claim:
        evidence.add("hash_seen_on_other_claim")
        issues.append(_issue("DUPLICATE_ACROSS_CLAIMS", "Identical file was submitted on another claim"))

    text = (data.extracted_text or "").strip()
    if text:
        evidence.add("extracted_text")
        if INJECTION.search(text):
            issues.append(_issue("SUSPICIOUS_CONTENT", "Document contains instruction-like text"))
        if data.doc_type in REQUIRED_KEYWORDS:
            text_issues, text_evidence = _text_checks(data, text)
            issues.extend(text_issues)
            evidence |= text_evidence
    elif data.doc_type in TEXT_REQUIRED:
        issues.append(_issue("TEXT_NOT_EXTRACTABLE", "No machine-readable text; manual review required"))

    status = max((i.severity for i in issues), key=SEVERITY_ORDER.__getitem__, default=ValidationStatus.VALID)
    confidence = 0.9 if status != ValidationStatus.NEEDS_REVIEW else 0.6
    return ValidationResult(status=status, issues=issues, confidence=confidence, evidence=sorted(evidence),
                            source="rules")


class DocumentValidationAgent:
    def __init__(self, llm: LLMClient | None = None) -> None:
        self.llm = llm
        self._prompt = load_prompt_sections(PROMPT_PATH) if llm else {}

    def validate(self, data: DocumentValidationInput) -> ValidationResult:
        started = time.perf_counter()
        result = rules_validate(data)
        if self.llm is not None and (data.extracted_text or "").strip():
            result = self._merge_llm(data, result)
        result.latency_ms = round((time.perf_counter() - started) * 1000, 3)
        logger.info("ai.document_validated", extra={
            "doc_type": data.doc_type, "status": result.status.value, "issues": result.issue_codes,
            "source": result.source,
        })
        return result

    def _merge_llm(self, data: DocumentValidationInput, baseline: ValidationResult) -> ValidationResult:
        if self.llm is None:
            return baseline
        user = self._prompt["user template"].format(
            doc_type=data.doc_type, claim_fir_number=data.claim_fir_number or "none",
            claimed_amount=data.claimed_amount or "unknown", reference_date=data.reference_date.isoformat(),
            extracted_text=(data.extracted_text or "").replace("</document_text>", "")[:8000],
        )
        response = self.llm.structured(self._prompt["system"], user, LLMValidation)
        output = response.output
        cost = response.usage.cost_usd(response.model)
        grounded = output is not None and set(output.evidence) <= INPUT_FIELDS and all(
            issue.code in ISSUE_CATALOGUE for issue in output.issues
        )
        if not response.ok or output is None or not grounded:
            logger.warning("ai.fallback", extra={"agent": "document_validation", "refused": response.refused})
            baseline.cost_usd = cost
            return baseline
        known = set(baseline.issue_codes)
        extra = [_issue(i.code, i.message) for i in output.issues if i.code not in known]
        issues = baseline.issues + extra
        status = max([baseline.status, *(i.severity for i in extra)], key=SEVERITY_ORDER.__getitem__)
        return ValidationResult(
            status=status, issues=issues, confidence=output.confidence,
            evidence=sorted(set(baseline.evidence) | set(output.evidence)), source="llm", cost_usd=cost,
        )
