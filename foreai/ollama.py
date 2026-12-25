"""Client for the local Ollama server and the follow-up question helper."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

from foreai.config import MAX_HISTORY_TURNS, OLLAMA_URL
from foreai.diagnosis import shot_facts
from foreai.prompts import FOLLOWUP_SYSTEM_PROMPT


def _ollama_json(path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    url = f"{OLLAMA_URL.rstrip('/')}{path}"
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8") if body is not None else None,
        headers={"Content-Type": "application/json"} if body is not None else {},
        method="POST" if body is not None else "GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace").strip()
        raise RuntimeError(
            f"Ollama returned HTTP {exc.code}: {detail or exc.reason}"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(
            "Could not reach Ollama at "
            f"{OLLAMA_URL}. Start Ollama and make sure a model is installed."
        ) from exc
    except (TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Ollama returned an invalid response: {exc}") from exc
    if not isinstance(result, dict):
        raise RuntimeError("Ollama returned an unexpected response.")
    return result

THINKING_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL)


def strip_thinking(text: str) -> str:
    """Remove a model's <think>...</think> reasoning, leaving only the answer."""
    return THINKING_BLOCK.sub("", text).strip()


def answer_followup(context: dict[str, Any], question: str) -> str:
    history = context["followups"][-MAX_HISTORY_TURNS:]
    shot_text = json.dumps(
        {"club": context["club"], **{k: v if v is None else round(v, 1) for k, v in context["shot"].items()}},
        separators=(",", ":"),
    )
    if context["analysis"]:
        coaching_text = "Coaching already given: " + json.dumps(context["analysis"], separators=(",", ":"))
    else:
        coaching_text = "No coaching was given for this shot. Answer from the shot data alone."
    messages: list[dict[str, str]] = [
        {"role": "system", "content": FOLLOWUP_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"Shot data: {shot_text}\nFacts about this shot:\n{shot_facts(context['shot'], context['club'])}\n{coaching_text}",
        },
        {"role": "assistant", "content": "Understood. What would you like to know about this shot?"},
    ]
    for turn in history:
        messages.append({"role": "user", "content": turn["question"]})
        messages.append({"role": "assistant", "content": turn["answer"]})
    messages.append({"role": "user", "content": question})

    response = _ollama_json(
        "/api/chat",
        {
            "model": context["model"],
            "stream": False,
            "think": False,
            "options": {"temperature": 0.2, "num_predict": 400},
            "messages": messages,
        },
    )
    message = response.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        raise RuntimeError("Ollama did not return an answer.")
    text = strip_thinking(content)
    if not text:
        raise RuntimeError("Ollama returned an empty answer.")
    return text
