"""Adapter for Member 4's existing LLMQuizClient protocol."""
import os

from core.llm_client import TemporaryFailure, request_content
from modules.member4.validator import QuizPayload


class QuizClient:
    def generate_json(self, *, system_prompt, user_prompt, timeout_sec=25.0):
        for provider in ("gemini", "groq"):
            try:
                return request_content(
                    user_prompt, system_prompt=system_prompt,
                    provider=provider, model=os.getenv(provider.upper() + "_MODEL"),
                    schema=QuizPayload, timeout=timeout_sec,
                )
            except TemporaryFailure:
                if provider == "groq":
                    raise
