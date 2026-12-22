"""Checks that every number in a text comes from the results it describes."""

from __future__ import annotations

import json
import re
from typing import Any

NAMES = re.compile(r"\b(?:[A-Z]{1,3}\d+(?:/\d+)?|CP-SAT)\b")
CLOCK = re.compile(r"\b\d{1,2}:\d{2}\b")
NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
WORDS = {
    word: number
    for number, words in {
        2: "two zwei", 3: "three drei", 4: "four vier", 5: "five fünf", 6: "six sechs",
        7: "seven sieben", 8: "eight acht", 9: "nine neun", 10: "ten zehn", 11: "eleven elf",
        12: "twelve zwölf",
    }.items()
    for word in words.split()
}  # fmt: skip


def numbers_in(text: str) -> set[str]:
    text = NAMES.sub(" ", text)
    found = set(CLOCK.findall(text))
    text = CLOCK.sub(" ", text)
    found |= {f"{float(n.replace(',', '.')):g}" for n in NUMBER.findall(text)}
    return found | {str(WORDS[w]) for w in re.findall(r"\w+", text.lower()) if w in WORDS}


def names_in(text: str) -> set[str]:
    return set(NAMES.findall(text)) - {"CP-SAT"}


def unsupported(text: str, facts: dict[str, Any]) -> list[str]:
    """Numbers and names in the text that are not in the facts."""
    source = json.dumps(facts, ensure_ascii=False)
    numbers = numbers_in(text) - numbers_in(source)
    return sorted(numbers) + sorted(names_in(text) - names_in(source))
