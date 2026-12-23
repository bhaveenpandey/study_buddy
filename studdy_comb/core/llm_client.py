import os

from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI, OpenAIError

from core.schemas import GeneratedStudyContent

PROVIDERS = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "groq": "https://api.groq.com/openai/v1",
    "openai": "https://api.openai.com/v1",
}


class StudyError(Exception):
    """Only user-safe messages belong here."""


class TemporaryFailure(StudyError):
    """A different provider may be able to serve this request."""


def request_content(prompt: str, *, provider=None, model=None, timeout=30,
                    schema=GeneratedStudyContent, system_prompt=None) -> str:
    # Preserve the legacy single-provider entry point for other callers.
    if provider is None:
        provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
        model = os.getenv("LLM_MODEL") or os.getenv(provider.upper() + "_MODEL")
    if provider not in PROVIDERS:
        raise StudyError("Unsupported LLM provider. Check LLM_PROVIDER.")
    variable = provider.upper() + "_API_KEY"
    key = os.getenv(variable, "").strip()
    if not key:
        raise StudyError(f"Set {variable} to generate study packs.")
    if not model or not model.strip():
        raise StudyError(f"Set {provider.upper()}_MODEL to a model supporting structured output.")
    name = provider.capitalize()
    messages = [{"role": "user", "content": prompt}]
    if system_prompt:
        messages.insert(0, {"role": "system", "content": system_prompt})
    try:
        # The generator owns the retry budget, including the switch to Groq.
        with OpenAI(api_key=key, base_url=PROVIDERS[provider], timeout=timeout, max_retries=0) as client:
            response = client.chat.completions.create(
                model=model.strip(),
                messages=messages,
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": "study_pack" if schema is GeneratedStudyContent else "quiz",
                        "schema": schema.model_json_schema(),
                    },
                },
            )
            return (response.choices[0].message.content or "") if response.choices else ""
    except APITimeoutError:
        raise TemporaryFailure(f"{name} timed out.") from None
    except APIConnectionError:
        raise TemporaryFailure(f"Cannot reach {name}.") from None
    except APIStatusError as exc:
        status = exc.status_code
        if status == 429:
            raise TemporaryFailure(f"{name}: Rate limit reached.") from None
        if status == 408 or 500 <= status < 600:
            raise TemporaryFailure(f"{name} is unavailable (HTTP {status}).") from None
        # Gemini can also report invalid API keys as a 400.
        if status in (401, 403) or "API_KEY_INVALID" in str(exc.body):
            raise StudyError(f"{name} rejected access. Check {variable} and model permissions.") from None
        raise StudyError(
            f"{name} rejected the request (HTTP {status}). Check {provider.upper()}_MODEL, "
            f"{variable}, note length and JSON schema support."
        ) from None
    except OpenAIError:
        raise StudyError(f"Check {name} client settings and structured output support.") from None
