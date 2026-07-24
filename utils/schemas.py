from pydantic import BaseModel, Field
from typing import List, Dict, Any


class QuestionInput(BaseModel):
    question: str = Field(..., min_length=3)


class RetrievedContext(BaseModel):
    score: float
    text: str
    metadata: Dict[str, Any]


class RagEvaluationRow(BaseModel):
    question: str
    answer: str
    contexts: List[str]
    ground_truth: str
    category: str