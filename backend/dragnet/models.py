"""What the API accepts. What it answers is described in contracts/."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, field_validator, model_validator


def _text(limit: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, max_length=limit)]


class NewItem(BaseModel):
    """The sender can't set the mark, the route, the status, or where the item came from."""
    model_config = ConfigDict(extra="forbid")

    channel: Literal["email", "document", "web", "text", "social", "phone"]
    text: _text(50_000) | None = None
    subject: _text(500) | None = None
    office: _text(50) | None = None
    language: _text(35) | None = None
    form: _text(50) | None = None
    messages: int | None = Field(default=None, ge=1, le=10_000)
    caseHint: _text(20) | None = None
    contact: _text(200) | None = None

    @field_validator("*")
    @classmethod
    def storable(cls, v):
        if isinstance(v, str):
            if "\x00" in v or any(0xD800 <= ord(c) <= 0xDFFF for c in v):
                raise ValueError("contains characters that can't be stored")
            return v or None
        return v

    @model_validator(mode="after")
    def says_something(self):
        if not self.text and not self.subject:
            raise ValueError("text or subject is needed")
        return self


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approve: StrictBool
