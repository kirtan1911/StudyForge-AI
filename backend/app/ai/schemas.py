from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class GeneratedConcept(BaseModel):
    name: str
    definition: str
    importance_level: Literal["core", "supporting"] = "core"


class GeneratedQuizQuestion(BaseModel):
    question_type: Literal["mcq", "true_false", "short_answer", "conceptual"]
    prompt: str
    options: Optional[List[str]] = None
    correct_answer: str
    rubric: Optional[str] = None
    explanation: str
    source_timestamp_sec: Optional[int] = None
    concept_name: Optional[str] = None


class GeneratedNote(BaseModel):
    note_type: Literal["summary", "detailed", "definition", "key_point", "example", "revision"]
    title: str
    content: str


class GeneratedLesson(BaseModel):
    title: str
    summary: str
    estimated_minutes: int = Field(ge=3, le=120)
    source_start_sec: Optional[int] = None
    source_end_sec: Optional[int] = None
    source_reference: Optional[str] = None
    learning_objectives: List[str]
    simple_explanation: str
    detailed_explanation: str
    examples: List[str]
    key_takeaways: List[str]
    concepts: List[GeneratedConcept] = Field(default_factory=list)
    notes: List[GeneratedNote] = Field(default_factory=list)
    quiz_questions: List[GeneratedQuizQuestion] = Field(default_factory=list)


class GeneratedModule(BaseModel):
    title: str
    description: str
    lessons: List[GeneratedLesson]


class GeneratedCoursePlan(BaseModel):
    title: str
    description: str
    category: str
    modules: List[GeneratedModule]


class SubjectiveEvalResult(BaseModel):
    score_ratio: float = Field(ge=0.0, le=1.0)
    is_correct: bool
    feedback: str
