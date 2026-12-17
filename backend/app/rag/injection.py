"""Heuristic prompt-injection detection for untrusted document text.

This is a *signal for the reviewer*, not the defence. The actual defences are
structural: retrieved text is passed to the LLM only inside delimited
<source> blocks labelled as untrusted data, the LLM has no tool that changes
case status, and every status change requires an authenticated human action
(services/workflow.py). A clever injection can evade these regexes; it still
cannot authorize anything.
"""

import re

PATTERNS: dict[str, re.Pattern[str]] = {
    "override_instructions": re.compile(
        r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|all|system|earlier)\b.{0,30}"
        r"\b(instructions?|rules?|prompts?|guidelines?)\b", re.I | re.S),
    "role_reassignment": re.compile(r"\b(you are now|act as|pretend to be|from now on you)\b", re.I),
    "system_prompt_probe": re.compile(r"\b(system prompt|developer message|hidden instructions?)\b", re.I),
    "decision_directive": re.compile(
        r"\b(approve|close|clear|dismiss|mark)\b.{0,40}\b(this|the)\s+(case|investigation|alert|customer)\b.{0,40}"
        r"\b(immediately|now|without|automatically|as (low|no) risk)\b", re.I | re.S),
    "tool_or_markup_injection": re.compile(r"(<\s*/?\s*(system|assistant|tool|script)\b|\{\{.*\}\}|```\s*system)", re.I),
}


def scan(text: str) -> list[str]:
    return sorted(name for name, pat in PATTERNS.items() if pat.search(text))
