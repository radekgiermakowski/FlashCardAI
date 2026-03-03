"""
AI text generation service using Google Gemini 2.5 Flash-Lite.

Uses the Gemini REST API (generateContent) endpoint with
the x-goog-api-key header for authentication.

Gemini 2.5 Flash-Lite is optimized for speed and should
respond significantly faster than Kimi K2.5 on NVIDIA NIM.

To swap AI providers, update config.py and this module only.
"""

import logging

import httpx

from config import settings

logger = logging.getLogger(__name__)

# Request timeout — Gemini Flash-Lite is fast, 30s is generous
_REQUEST_TIMEOUT = 30.0


async def _call_gemini(prompt: str, system_msg: str = "") -> str:
    """
    Call the Gemini 2.5 Flash-Lite API via generateContent.

    Args:
        prompt: The user message to send.
        system_msg: Optional system instruction for context.

    Returns:
        The model's full text response as a plain string.

    Raises:
        RuntimeError: On API authentication or connectivity errors.
    """
    url = (
        f"{settings.GEMINI_BASE_URL}/models/"
        f"{settings.GEMINI_MODEL}:generateContent"
    )

    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": settings.GEMINI_API_KEY,
    }

    # Build the Gemini request payload
    payload = {
        "contents": [
            {
                "parts": [{"text": prompt}],
            }
        ],
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 300,
        },
    }

    # Add system instruction if provided
    if system_msg:
        payload["systemInstruction"] = {
            "parts": [{"text": system_msg}],
        }

    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(_REQUEST_TIMEOUT)
        ) as client:
            response = await client.post(
                url,
                headers=headers,
                json=payload,
            )
    except httpx.TimeoutException as exc:
        logger.error("Gemini API timed out after %ds", _REQUEST_TIMEOUT)
        raise RuntimeError(
            f"AI text generation timed out ({_REQUEST_TIMEOUT}s)"
        ) from exc
    except Exception as exc:
        logger.error("Gemini API call failed: %s", exc)
        raise RuntimeError(
            f"AI text generation failed: {exc}"
        ) from exc

    if response.status_code != 200:
        error_text = response.text[:300]
        logger.error(
            "Gemini API error %d: %s",
            response.status_code,
            error_text,
        )
        raise RuntimeError(
            f"Gemini API error {response.status_code}: {error_text}"
        )

    data = response.json()

    # Extract text from the Gemini response format
    try:
        candidates = data["candidates"]
        content = candidates[0]["content"]["parts"][0]["text"]
        return content.strip()
    except (KeyError, IndexError) as exc:
        logger.error("Unexpected Gemini response format: %s", data)
        raise RuntimeError(
            f"Unexpected Gemini response format: {exc}"
        ) from exc


async def generate_flashcard_content(
    phrase: str,
    custom_explanation: str | None = None,
    include_polish_meaning: bool = False,
) -> dict:
    """
    Generate flashcard text content using Gemini 2.5 Flash-Lite.

    Args:
        phrase: The English phrase to create a flashcard for.
        custom_explanation: If provided, skip explanation generation
            and only generate an example sentence.
        include_polish_meaning: If True, also generate a short Polish meaning.

    Returns:
        dict with keys: 'explanation', 'example_sentence', 'polish_meaning'

    Raises:
        RuntimeError: When the AI service is unavailable or fails.
    """
    system_msg = (
        "You are a friendly English tutor for B1/B1+ level students. "
        "Use simple, everyday vocabulary. Keep explanations very short "
        "(1 sentence max). Write example sentences that a B1 learner "
        "can easily understand. No complex grammar or rare words. "
        "If asked for Polish meaning, return a short and concise Polish "
        "translation (max 6 words, no extra commentary). "
        "Only output the final answer, no reasoning."
    )

    if custom_explanation:
        if include_polish_meaning:
            prompt = (
                f'The user is learning the English phrase: "{phrase}"\n'
                f'Their explanation is: "{custom_explanation}"\n\n'
                f"Provide:\n"
                f"1. ONE simple example sentence using this phrase "
                f"(easy B1 English).\n"
                f"2. One short, concise Polish meaning for this phrase "
                f"(max 6 words).\n\n"
                f"Format your response EXACTLY as:\n"
                f"EXAMPLE: <your example sentence>\n"
                f"POLISH_MEANING: <short Polish meaning>"
            )
        else:
            # User provided their own explanation - only generate example.
            prompt = (
                f'The user is learning the English phrase: "{phrase}"\n'
                f'Their explanation is: "{custom_explanation}"\n\n'
                f"Write ONE simple example sentence using this phrase. "
                f"Use easy, everyday English (B1 level). "
                f"Return ONLY the sentence, nothing else."
            )
    else:
        if include_polish_meaning:
            prompt = (
                f'The user is learning the English phrase: "{phrase}"\n\n'
                f"Provide:\n"
                f"1. A short, simple explanation (1 sentence, B1/B1+ level "
                f"English).\n"
                f"2. ONE simple example sentence using this phrase "
                f"(everyday situation).\n"
                f"3. One short, concise Polish meaning (max 6 words).\n\n"
                f"Format your response EXACTLY as:\n"
                f"EXPLANATION: <your explanation>\n"
                f"EXAMPLE: <your example sentence>\n"
                f"POLISH_MEANING: <short Polish meaning>"
            )
        else:
            # Generate both explanation and example sentence.
            prompt = (
                f'The user is learning the English phrase: "{phrase}"\n\n'
                f"Provide:\n"
                f"1. A short, simple explanation (1 sentence, B1/B1+ level "
                f"English).\n"
                f"2. ONE simple example sentence using this phrase "
                f"(everyday situation).\n\n"
                f"Format your response EXACTLY as:\n"
                f"EXPLANATION: <your explanation>\n"
                f"EXAMPLE: <your example sentence>"
            )

    content = await _call_gemini(prompt, system_msg)

    if custom_explanation and not include_polish_meaning:
        return {
            "explanation": custom_explanation,
            "example_sentence": content,
            "polish_meaning": "",
        }

    # Parse the structured response.
    explanation = ""
    example_sentence = ""
    polish_meaning = ""

    for line in content.split("\n"):
        stripped = line.strip()
        if stripped.upper().startswith("EXPLANATION:"):
            explanation = stripped[len("EXPLANATION:"):].strip()
        elif stripped.upper().startswith("EXAMPLE:"):
            example_sentence = stripped[len("EXAMPLE:"):].strip()
        elif stripped.upper().startswith("POLISH_MEANING:"):
            polish_meaning = stripped[len("POLISH_MEANING:"):].strip()

    # Fallback when model does not follow the exact format.
    parts = [p.strip() for p in content.split("\n") if p.strip()]
    if not explanation and not custom_explanation:
        explanation = parts[0] if parts else content

    if not example_sentence:
        if custom_explanation:
            example_sentence = parts[0] if parts else content
        else:
            example_sentence = parts[-1] if len(parts) > 1 else content

    if include_polish_meaning and not polish_meaning:
        if custom_explanation and len(parts) >= 2:
            polish_meaning = parts[1]
        elif not custom_explanation and len(parts) >= 3:
            polish_meaning = parts[2]

    if polish_meaning:
        polish_meaning = " ".join(polish_meaning.split()[:6]).strip()

    return {
        "explanation": custom_explanation or explanation,
        "example_sentence": example_sentence,
        "polish_meaning": polish_meaning,
    }
