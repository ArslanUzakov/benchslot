"""Run the bounded Ollama function-calling loop and validate every transition."""
import json
import sqlite3
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

from .catalog import ACTIVITIES, DATA, ToolError, check_slot, find_policy
from .guards import SLOT, check_input, check_output
from .ledger import ApprovalError, is_reserved, stage

MODEL = "qwen2.5:3b"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
TEMPERATURE = 0
MAX_TURNS = 2
CONTEXT_TOKENS = 2_048
OUTPUT_TOKENS = 96
PROMPT_BYTE_LIMIT = 1_700
CALL_TIMEOUT = 50
SOUL = Path(__file__).resolve().parents[1] / "SOUL.md"

POLICY_TOOL = {
    "type": "function", "function": {
        "name": "find_policy",
        "description": "Classify the item. Textiles covers fabric repairs. Cycles covers pedal bikes. Housewares covers non-electric household items. Use unknown for unclear or unrelated work.",
        "parameters": {
            "type": "object", "properties": {
                "activity": {"type": "string", "enum": [*ACTIVITIES, "unknown"]}
            }, "required": ["activity"], "additionalProperties": False,
        },
    },
}
SLOT_TOOL = {
    "type": "function", "function": {
        "name": "check_slot",
        "description": "Look up the exact B-code the user stated.",
        "parameters": {
            "type": "object", "properties": {
                "slot": {"type": "string", "description": "The stated B-code, such as B101"}
            }, "required": ["slot"], "additionalProperties": False,
        },
    },
}


class ModelError(Exception):
    """A local model call is unavailable or unusable."""


class BudgetError(Exception):
    """A context or step limit was reached."""


@dataclass
class Result:
    status: str = "error"
    message: str = ""
    proposal_id: str | None = None
    citations: list = field(default_factory=list)
    tools: list = field(default_factory=list)
    model_calls: list = field(default_factory=list)
    elapsed_seconds: float = 0.0


def ollama_chat(payload):
    """Send JSON to the loopback Ollama API without using environment proxies."""
    request = Request(OLLAMA_URL, data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    opener = build_opener(ProxyHandler({}))
    try:
        with opener.open(request, timeout=CALL_TIMEOUT) as response:
            return json.loads(response.read(32_768))
    except (OSError, URLError, ValueError) as exc:
        raise ModelError("Local Ollama call failed. Check that Ollama is running and the model is installed.") from exc


def choose_argument(chat, soul, result, tool, data, key, allowed, max_turns):
    """Send the constitution and bounded data. Accept only the offered function and argument."""
    if len(result.model_calls) >= max_turns:
        raise BudgetError("Step limit reached. No reservation was made.")
    messages = [
        {"role": "system", "content": soul},
        {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
    ]
    prompt = {"messages": messages, "tools": [tool]}
    if len(json.dumps(prompt, ensure_ascii=False).encode()) > PROMPT_BYTE_LIMIT:
        raise BudgetError("Context budget reached before the model call. No reservation was made.")
    payload = {
        **prompt, "model": MODEL, "stream": False,
        "options": {
            "temperature": TEMPERATURE, "seed": 19, "num_ctx": CONTEXT_TOKENS,
            "num_predict": OUTPUT_TOKENS, "num_thread": 4,
        },
    }
    call = {"input_tokens": None, "output_tokens": None}
    result.model_calls.append(call)
    response = chat(payload)
    if not isinstance(response, dict):
        raise ModelError("Ollama returned an invalid response.")
    call.update(input_tokens=response.get("prompt_eval_count"), output_tokens=response.get("eval_count"))
    if (
        response.get("done_reason") == "length"
        or (type(call["input_tokens"]) is int and call["input_tokens"] >= CONTEXT_TOKENS - OUTPUT_TOKENS)
        or (type(call["output_tokens"]) is int and call["output_tokens"] >= OUTPUT_TOKENS)
    ):
        raise BudgetError("Model context or output limit reached. No reservation was made.")
    try:
        [entry] = response["message"]["tool_calls"]
        function = entry["function"]
        arguments = function["arguments"]
        argument = arguments[key]
        if (
            function["name"] != tool["function"]["name"] or set(arguments) != {key}
            or not isinstance(argument, str) or argument not in allowed
        ):
            raise ValueError
    except (KeyError, TypeError, ValueError) as exc:
        raise ModelError("The model did not return a valid function call. No reservation was made.") from exc
    return argument


def request(text, db_path, *, propose=False, root=DATA, chat=ollama_chat, max_turns=MAX_TURNS):
    """Validate input, retrieve grounding, check availability, and optionally stage."""
    started = time.perf_counter()
    result = Result()
    active_tool = None
    try:
        text, reason = check_input(text)
        if reason:
            result.status, result.message = "blocked", reason
            return result
        if not 0 <= max_turns <= MAX_TURNS:
            raise ValueError("Invalid step limit")
        match = SLOT.search(text)
        slot_code = match[0].upper() if match else None
        if propose and slot_code is None:
            result.status, result.message = "blocked", "Include one slot code, such as B101, to propose a reservation."
            return result
        with SOUL.open(encoding="utf-8") as stream:
            soul = stream.read(PROMPT_BYTE_LIMIT + 1)
        activity = choose_argument(chat, soul, result, POLICY_TOOL, {"request": text},
                                   "activity", (*ACTIVITIES, "unknown"), max_turns)
        if activity == "unknown":
            result.status, result.message = "unclear", "Name the item you want to repair."
            return result

        active_tool = {"name": "find_policy", "outcome": "error"}
        result.tools.append(active_tool)
        source, guidance = find_policy(root, activity)
        active_tool["outcome"] = "ok"
        result.citations.append(source)
        summary = f"{activity.title()} policy [{source}]: {guidance}"
        if slot_code is None:
            result.status, result.message = "policy", summary
            return result

        choose_argument(chat, soul, result, SLOT_TOOL,
                        {"request": text, "handbook": {"activity": activity, "source": source}},
                        "slot", (slot_code,), max_turns)
        active_tool = {"name": "check_slot", "outcome": "error"}
        result.tools.append(active_tool)
        slot = check_slot(root, slot_code)
        if slot is None:
            active_tool["outcome"] = "missing"
            result.status, result.message = "unavailable", f"{summary} Slot {slot_code} does not exist."
            return result

        result.citations.append(slot["source"])
        summary += f" Slot {slot_code} ({slot['label']}) [{slot['source']}]"
        available = slot["open"] and slot["activity"] == activity and not is_reserved(db_path, slot_code)
        active_tool["outcome"] = "ok"
        if not available:
            result.status, result.message = "unavailable", f"{summary} is unavailable for {activity}."
            return result
        if not check_output(summary):
            raise ToolError("The assembled result failed the output guard.")
        if propose:
            result.proposal_id = stage(db_path, slot_code, activity, slot["label"])
            result.status, result.message = "pending", f"{summary} is available. Awaiting human approval."
        else:
            result.status, result.message = "available", f"{summary} is available."
        return result
    except BudgetError as exc:
        result.status, result.message = "budget", str(exc)
    except (ModelError, ApprovalError) as exc:
        result.message = str(exc)
    except ToolError as exc:
        name = active_tool["name"] if active_tool else "tool"
        result.message = f"{name} failed. {exc}"
    except (OSError, sqlite3.Error):
        result.message = "Local constitution or ledger operation failed. No reservation was made."
    finally:
        if not check_output(result.message):
            result.status, result.message = "error", "The result failed the output guard."
        result.elapsed_seconds = round(time.perf_counter() - started, 6)
    return result


def as_json(result):
    return json.dumps(asdict(result), indent=2, ensure_ascii=False)
