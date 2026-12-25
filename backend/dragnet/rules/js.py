"""Compiles the JavaScript rules' patterns so that they mean the same thing in Python.

In JavaScript, \\b, \\w and \\d are ASCII, \\s covers all Unicode spaces, and . stops at four kinds of line end.
"""
import re

_SPACE = "\\t\\n\\x0b\\x0c\\r \\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000\\ufeff"
SPACES = re.compile(f"[{_SPACE}]+")


def js(pattern: str, ignore_case: bool = True) -> re.Pattern[str]:
    out, i = [], 0
    while i < len(pattern):
        c = pattern[i]
        if c == "\\":
            pair = pattern[i : i + 2]
            out.append(f"[{_SPACE}]" if pair == "\\s" else pair)
            i += 2
            continue
        out.append("[^\\n\\r\\u2028\\u2029]" if c == "." else c)
        i += 1
    return re.compile("".join(out), re.ASCII | (re.IGNORECASE if ignore_case else 0))
