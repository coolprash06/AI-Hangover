"""All LLM code for AI-Hangover: fact extraction with Groq first, Gemini as fallback."""

import json
import sys
import time

import groq
from google import genai
from google.genai import types

import config

# Instructions sent to the LLM. It must reply with JSON: {"facts": [...]}.
EXTRACTION_PROMPT = """You extract facts from text as (subject, relation, object) triples.
Rules:
- Only include facts that are explicitly stated in the text. Do not guess or add outside knowledge.
- Relations must be short snake_case verbs or phrases, e.g. uses, has_deadline, built_with.
- Describe the current state with the plain relation, even if the text says something changed:
  "the deadline moved to Jan 9" -> (project, has_deadline, Jan 9), not deadline_moved_to.
- Reply with JSON only, in this shape:
  {"facts": [{"subject": "...", "relation": "...", "object": "..."}]}
- If there are no facts, reply with {"facts": []}."""

# Instructions for improve(): decide if facts with the same subject + relation contradict each other.
CONFLICT_PROMPT = """You check a knowledge graph for contradictions.
You get facts that share the same subject and relation but have different objects.
Decide whether they CONFLICT: they cannot all be true at the same time, so one must have replaced the other
(e.g. "project has_deadline Dec 20" vs "project has_deadline Dec 22").
They do NOT conflict if they can all be true together
(e.g. "project built_with Svelte" and "project built_with Go").
Reply with JSON only, in this shape: {"conflict": true or false, "reason": "short reason"}"""

# Wait times (seconds) between Groq retries when no retry-after header is given.
RETRY_WAITS = [2, 4]


def _call_groq(text: str, system_prompt: str = EXTRACTION_PROMPT) -> str:
    """Ask Groq (JSON mode) with the given system prompt. Retries up to 2 times on a 429 rate limit."""
    # max_retries=0 turns off the SDK's own retries so we control them ourselves.
    client = groq.Groq(api_key=config.GROQ_API_KEY, max_retries=0)
    for attempt in range(len(RETRY_WAITS) + 1):
        try:
            response = client.chat.completions.create(
                model=config.GROQ_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": text},
                ],
                response_format={"type": "json_object"},  # JSON mode: reply is always valid JSON
                temperature=0,  # same input -> same facts
            )
            return response.choices[0].message.content
        except groq.RateLimitError as error:
            if attempt == len(RETRY_WAITS):
                raise  # out of retries: let the caller fall back to Gemini
            # Use the server's retry-after header if it sent one, else our default wait.
            retry_after = error.response.headers.get("retry-after")
            wait = float(retry_after) if retry_after else RETRY_WAITS[attempt]
            print(f"[llm] Groq rate-limited, waiting {wait}s...", file=sys.stderr)
            time.sleep(wait)


def _call_gemini(text: str, system_prompt: str = EXTRACTION_PROMPT) -> str:
    """Ask Gemini (the fallback provider) with the given system prompt, with JSON output."""
    if not config.GEMINI_API_KEY or not config.GEMINI_MODEL:
        raise RuntimeError(
            "Groq failed and the Gemini fallback isn't configured: "
            "set GEMINI_API_KEY and GEMINI_MODEL in .env."
        )
    client = genai.Client(api_key=config.GEMINI_API_KEY)
    response = client.models.generate_content(
        model=config.GEMINI_MODEL,
        contents=text,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",  # Gemini's JSON mode
            temperature=0,
        ),
    )
    return response.text


def _ask_llm(text: str, system_prompt: str = EXTRACTION_PROMPT) -> str:
    """Try Groq first; if it fails for any reason, fall back to Gemini."""
    try:
        reply = _call_groq(text, system_prompt)
        print("[llm] answered by Groq", file=sys.stderr)
    except Exception as error:
        print(f"[llm] Groq failed ({type(error).__name__}), falling back to Gemini", file=sys.stderr)
        reply = _call_gemini(text, system_prompt)
        print("[llm] answered by Gemini", file=sys.stderr)
    return reply


def extract_facts(text: str) -> list[dict]:
    """Extract facts from text as a list of {"subject", "relation", "object"} dicts."""
    reply = _ask_llm(text)
    data = json.loads(reply)

    facts = []
    for item in data.get("facts", []):
        # Strip whitespace from each field (missing fields become "").
        fact = {key: str(item.get(key, "")).strip() for key in ("subject", "relation", "object")}
        # Drop any fact that is missing a field.
        if all(fact.values()):
            facts.append(fact)
    return facts


def facts_conflict(subject: str, relation: str, objects: list[str]) -> bool:
    """Ask the LLM whether "subject relation object" facts with different objects contradict each other."""
    lines = "\n".join(f"- {subject} {relation} {obj}" for obj in objects)
    data = json.loads(_ask_llm(f"Facts:\n{lines}", CONFLICT_PROMPT))
    print(f"[llm] conflict check: {data}", file=sys.stderr)
    return data.get("conflict") is True


if __name__ == "__main__":
    # Quick manual test: python llm.py
    sample = "Ahead is a tutoring app built with FastAPI and Postgres, and its deadline is December 20."
    for fact in extract_facts(sample):
        print(f"({fact['subject']}, {fact['relation']}, {fact['object']})")
