from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, field_validator

from core.normalization import words

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Note(BaseModel):
    note_id: str = Field(pattern=r"\S")
    title: Text
    content: str
    subject: Text = "Uncategorized"
    date: str | None = None
    content_hash: str | None = None
    source: str | None = None
    filename: str | None = None
    warning: str | None = None


class Flashcard(BaseModel):
    model_config = ConfigDict(extra="forbid")
    front: Text
    back: Text
    topic: Text

    @field_validator("front", "back", "topic")
    @classmethod
    def meaningful(cls, value):
        if not words(value) or value.casefold() in {"n/a", "none", "unknown", "tbd"}:
            raise ValueError("Missing card text")
        return value


class GeneratedStudyContent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: Text
    key_concepts: list[Text] = Field(min_length=1)
    flashcards: list[Flashcard] = Field(min_length=8)

    @field_validator("flashcards")
    @classmethod
    def distinct(cls, cards):
        unique = {}
        for card in cards:
            unique.setdefault(tuple(words(card.front)), card)
        if len(unique) < 8:
            raise ValueError("Need eight distinct questions")
        return list(unique.values())


class CachedStudyContent(GeneratedStudyContent):
    # Metadata belongs to the application, never to the model's response schema.
    provider: Text | None = None
    model: Text | None = None


class StudyPack(CachedStudyContent):
    source_hash: str
    generated_at: AwareDatetime
    cache_hit: bool
    warnings: list[str] = Field(default_factory=list)
