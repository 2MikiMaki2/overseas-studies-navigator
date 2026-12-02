"""Output contract of the generator: pydantic models, status rules, and JSON parsing."""
import json
import re
from typing import Literal, Optional

from pydantic import BaseModel, ValidationError, model_validator


class Citation(BaseModel):
    chunk_id: str
    quote: str  # words copied from the chunk; checked by code in Phase 3, only recorded now


class Claim(BaseModel):
    text: str
    citations: list[Citation]

    @model_validator(mode="after")
    def needs_citation(self):
        if not self.citations:
            raise ValueError("every claim needs at least one citation")
        return self


class RelatedCourse(BaseModel):
    usc_course: str
    usc_chunk_id: str
    host_course: str
    host_chunk_id: str


class Conflict(BaseModel):
    topic: str
    chunk_ids: list[str]


class Response(BaseModel):
    status: Literal["answer", "abstain", "clarify", "decline"]
    claims: list[Claim] = []
    related_courses: list[RelatedCourse] = []
    conflicts: list[Conflict] = []
    gaps: list[str] = []
    clarifying_question: Optional[str] = None
    declined: Optional[str] = None

    @model_validator(mode="after")
    def status_rules(self):
        if self.status == "answer" and not self.claims:
            raise ValueError("status 'answer' needs at least one claim")
        if self.status == "abstain" and (self.claims or not self.gaps):
            raise ValueError("status 'abstain' needs 0 claims and at least one gap")
        if self.status == "clarify" and not self.clarifying_question:
            raise ValueError("status 'clarify' needs clarifying_question")
        if self.status == "decline" and not self.declined:
            raise ValueError("status 'decline' needs declined")
        return self


FENCE = re.compile(r"^\s*```[a-zA-Z]*\s*\n?(.*?)\n?```\s*$", re.DOTALL)


def strip_fences(raw):
    m = FENCE.match(raw)
    return m.group(1) if m else raw.strip()


def parse_output(raw):
    """(Response, None) on success, (None, error message) on bad JSON or a schema/status-rule failure."""
    try:
        data = json.loads(strip_fences(raw))
    except json.JSONDecodeError as e:
        return None, f"invalid JSON: {e}"
    try:
        return Response.model_validate(data), None
    except ValidationError as e:
        return None, str(e)
