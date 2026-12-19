"""Find crash, freeze and fatal-error reports in errors.log, with anything secret removed, so the
admin hears about problems without asking the user for their log. Never sends the API key: keys,
tokens and passwords are cut out, and Windows user names are hidden from file paths."""

from __future__ import annotations

import re

HEADERS = ("--- ", "Timeout (", "Fatal Python error", "Windows fatal exception")
BENIGN = "Windows fatal exception: code 0x8001010d"  # the window's harmless COM notice on every start
MAX_TEXT = 6000


def scrub(text: str) -> str:
    text = re.sub(r"(api[_-]?key|token|secret|password|authorization)([\"']?\s*[:=]\s*)[\"']?[^\s\"',}]+",
                  r"\1\2[hidden]", text, flags=re.I)
    text = re.sub(r"Bearer\s+[A-Za-z0-9._-]+", "Bearer [hidden]", text)
    text = re.sub(r"\b[A-Za-z0-9_\-]{32,}\b", "[hidden]", text)
    return re.sub(r"(?i)([A-Z]:\\Users\\)[^\\\s]+", r"\1…", text)


def _segments(text: str):
    seg: list[str] = []
    for line in text.splitlines():
        if line.startswith(HEADERS) and seg:
            yield seg
            seg = []
        seg.append(line)
    if seg:
        yield seg


def _where(lines: list[str]) -> str:
    """The innermost Mo Green place in a traceback or thread dump: 'broker.py:120 in _call'."""
    frames = []
    for ln in lines:
        m = re.search(r'File "([^"]+)", line (\d+)(?:, in | in )(\S+)', ln)
        if m:
            frames.append((m.group(1), m.group(2), m.group(3)))
    if not frames:
        return ""
    ours = [f for f in frames if "mogreen" in f[0].replace("\\", "/").lower()] or frames
    path, line, fn = ours[-1] if "Traceback" in "\n".join(lines) else ours[0]
    return f"{path.replace(chr(92), '/').split('/')[-1]}:{line} in {fn}"


def find_reports(text: str) -> list[dict]:
    """Reports in a piece of errors.log: [{kind, summary, text}] with kind crash / hang / fatal / startup."""
    out = []
    for seg in _segments(text):
        head = seg[0]
        body = "\n".join(seg)
        if head.startswith(BENIGN):
            continue
        if head.startswith("Timeout ("):
            # The watchdog: one check took over 3 minutes; the first thread listed is where it was stuck.
            first = []
            for ln in seg[1:]:
                if ln.startswith("Thread ") or ln.startswith("Current thread"):
                    if first:
                        break
                    continue
                first.append(ln)
            kind, summary = "hang", f"Froze for over 3 minutes at {_where(first) or 'an unknown place'}"
        elif head.startswith(("Fatal Python error", "Windows fatal exception")):
            kind, summary = "fatal", head.strip()[:160]
        elif "Traceback (most recent call last)" in body:
            last = next((ln.strip() for ln in reversed(seg) if ln.strip()), "")
            kind = "startup" if "closed because of an error" in head else "crash"
            where = _where(seg)
            summary = f"{last[:140]}" + (f" ({where})" if where else "")
        else:
            continue  # notes Mo Green writes for itself (account list differences, starts, recordings)
        out.append({"kind": kind, "summary": scrub(summary)[:200], "text": scrub(body)[:MAX_TEXT]})
    return out
