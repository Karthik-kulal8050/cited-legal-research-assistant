
import os

from dotenv import load_dotenv
from google import genai

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

if not API_KEY:
    raise RuntimeError(
        "GEMINI_API_KEY is missing. Add it to your project-root .env file."
    )

client = genai.Client(api_key=API_KEY)



import time


def generate_legal_answer(
    question: str,
    retrieved_sections: list[dict]
) -> dict:
    """
    Generate a grounded legal answer and return usage metadata.
    """

    if not retrieved_sections:
        return {
            "answer": (
                "I could not find sufficient supporting provisions "
                "in the available legal documents."
            ),
            "latency_ms": 0.0,
            "model_name": MODEL_NAME,
            "provider": "Google Gemini",
        }

    context_parts = []

    for item in retrieved_sections:
        context_parts.append(
            f"""
Document: {item['document_title']}
Provision: {item['section_type']} {item['section_number']}
Heading: {item['section_heading'] or 'Untitled'}
Source text:
{item['excerpt']}
"""
        )

    context = "\n\n---\n\n".join(context_parts)

    prompt = f"""
You are a legal research assistant for Indian IT and data protection law.

STRICT RULES:
1. Answer only using the supplied legal source text.
2. Do not invent legal provisions, obligations, exceptions or penalties.
3. Do not use outside knowledge or case law.
4. Cite every substantive legal statement using the exact document
   name and section/rule number supplied in the context.
5. If the supplied sources do not adequately answer the question,
   explicitly say that the available sources are insufficient.
6. Distinguish general obligations from conditional obligations.
7. Do not provide personal legal advice.

USER QUESTION:
{question}

RETRIEVED OFFICIAL LEGAL PROVISIONS:
{context}

Write a clear, structured research answer.
"""

    last_error = None

    for attempt in range(3):
        start_time = time.perf_counter()

        try:
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=prompt
            )

            latency_ms = (
                time.perf_counter() - start_time
            ) * 1000

            answer = (response.text or "").strip()

            if not answer:
                raise RuntimeError(
                    "Gemini returned an empty response."
                )

            return {
                "answer": answer,
                "latency_ms": round(latency_ms, 2),
                "model_name": MODEL_NAME,
                "provider": "Google Gemini",
            }

        except Exception as exc:
            last_error = exc
            error_text = str(exc)

            if "503" in error_text or "429" in error_text:
                if attempt < 2:
                    time.sleep(2 ** attempt)
                    continue

            raise RuntimeError(
                f"Legal answer generation failed: {exc}"
            ) from exc

    raise RuntimeError(
        f"Gemini unavailable after retries: {last_error}"
    )
