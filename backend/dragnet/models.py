"""What the API accepts. What it answers is described in contracts/."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, field_validator, model_validator

from .texting import is_phone


def _text(limit: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, max_length=limit)]


def _storable(v):
    if isinstance(v, str):
        if "\x00" in v or any(0xD800 <= ord(c) <= 0xDFFF for c in v):
            raise ValueError("contains characters that can't be stored")
        return v or None
    return v


def _reachable(v):
    if v.followUp and not is_phone(v.contact):
        raise ValueError("followUp needs a phone number in contact")
    return v


class NewItem(BaseModel):
    """The sender can't set the mark, the route, the status, or where the item came from."""
    model_config = ConfigDict(extra="forbid")

    channel: Literal["email", "document", "web", "text", "social", "phone"]
    text: _text(50_000) | None = None
    subject: _text(500) | None = None
    office: _text(50) | None = None
    language: _text(35) | None = None
    form: _text(50) | None = None
    messages: int | None = Field(default=None, ge=1, le=10_000, strict=True)
    caseHint: _text(20) | None = None
    contact: _text(200) | None = None
    followUp: StrictBool = False

    storable = field_validator("*")(_storable)
    reachable = model_validator(mode="after")(_reachable)

    @model_validator(mode="after")
    def says_something(self):
        if not self.text and not self.subject:
            raise ValueError("text or subject is needed")
        return self


class Look(BaseModel):
    """An invented character, for drawing only. The same choices as LOOK in frontend/rules/subject.js. Null: the signal didn't say."""
    model_config = ConfigDict(extra="forbid")

    sex: Literal["f", "m"] | None = None
    age: int | None = Field(default=None, ge=18, le=95, strict=True)
    build: Literal["thin", "average", "heavy", "muscular"] | None = None
    height: Literal["short", "average", "tall"] | None = None
    skin: Literal["pale", "fair", "olive", "tan", "brown", "deep"] | None = None
    hair: Literal["black", "dark", "brown", "red", "blond", "gray", "white"] | None = None
    style: Literal["short", "long", "slick", "curly", "bun", "buzz", "bald", "hood"] | None = None
    beard: Literal["none", "stubble", "short", "full", "mustache"] | None = None
    eyes: Literal["Blue", "Green", "Brown", "Gray", "Hazel"] | None = None


class NewSubject(BaseModel):
    model_config = ConfigDict(extra="forbid")
    itemId: Annotated[str, StringConstraints(pattern=r"^itm_[0-9a-f]{24}$")]
    look: Look


class NewArrest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    caseId: Annotated[str, StringConstraints(pattern=r"^DN-[0-9]{3,6}$")]


class Wipe(BaseModel):
    """Typed out in full, so that nobody wipes the database by mistake."""
    model_config = ConfigDict(extra="forbid")
    confirm: Literal["delete everything"]


class NewRecording(BaseModel):
    """What comes with the sound. The draft is what the browser heard, perhaps corrected by the sender."""
    model_config = ConfigDict(extra="forbid")

    caseHint: _text(20) | None = None
    contact: _text(200) | None = None
    draft: _text(600) | None = None
    followUp: bool = False

    storable = field_validator("*")(_storable)
    reachable = model_validator(mode="after")(_reachable)


class ReviewDecision(BaseModel):
    """What a person decided about something an agent could not. The reason is optional, and the agents learn from it."""
    model_config = ConfigDict(extra="forbid")
    decision: Literal["again", "go_on", "file", "seen"]
    why: _text(300) | None = None

    storable = field_validator("why")(_storable)


class NewReply(BaseModel):
    """What the tipper texts back."""
    model_config = ConfigDict(extra="forbid")
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]

    storable = field_validator("text")(_storable)


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approve: StrictBool
