"""Small text helpers: size budgeting for the AI and tolerant parsing of its answers."""
import re

from ..config import get_settings

_STOP = {
    "this", "that", "with", "from", "have", "will", "your", "their", "they", "them", "then", "than",
    "into", "such", "also", "when", "what", "which", "where", "should", "would", "could", "about",
    "there", "these", "those", "each", "more", "most", "some", "only", "very", "able", "allow", "allows",
    "user", "users", "system", "feature", "features", "manage", "management", "module", "view", "page",
}


def scale() -> float:
    """1.0 for today's 4096-token gateway; larger when a bigger model is configured."""
    return max(0.5, min(get_settings().llm_context_tokens / 4096, 8.0))


def lim(chars: int) -> int:
    return int(chars * scale())


def est_tokens(text: str) -> int:
    return len(text) // 3 + 1  # deliberately pessimistic


def clip(text: str, n: int) -> str:
    text = (text or "").strip()
    if len(text) <= n:
        return text
    cut = text[:n].rsplit(" ", 1)[0]
    return cut.rstrip(",;:.- ") + " …"


def _stem(w: str) -> str:
    return w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w


def keywords(text: str) -> set[str]:
    words = (_stem(w) for w in re.findall(r"[a-z0-9]+", (text or "").lower()))
    return {w for w in words if len(w) > 3 and w not in _STOP}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-") or "module"


_BULLET = re.compile(r"^\s*(?:[-*\u2022]+|\d+[.)])\s*")


def strip_md(text: str) -> str:
    return re.sub(r"[*_`#]+", "", text or "").strip()


def parse_pipe_lines(text: str) -> list[list[str]]:
    """Lines like 'Module | Feature | Description' -> list of cell lists. Ignores prose and headers."""
    rows: list[list[str]] = []
    for line in (text or "").splitlines():
        if "|" not in line:
            continue
        line = _BULLET.sub("", line).strip().strip("|")
        cells = [strip_md(c) for c in line.split("|")]
        cells = [c for c in cells if c is not None]
        if len(cells) < 2 or all(set(c) <= set("-: ") for c in cells):
            continue
        if cells[0].lower() in {"module", "feature", "scenario", "name", "feature name", "module name"}:
            continue
        rows.append(cells)
    return rows


def parse_labeled(text: str, labels: list[str]) -> dict[str, str]:
    """Reads 'Label: value' lines (values may continue on following lines)."""
    out: dict[str, str] = {}
    current = None
    wanted = {l.lower(): l for l in labels}
    for raw in (text or "").splitlines():
        line = strip_md(_BULLET.sub("", raw))
        m = re.match(r"^([A-Za-z ]{3,25}):\s*(.*)$", line)
        if m and m.group(1).strip().lower() in wanted:
            current = wanted[m.group(1).strip().lower()]
            out[current] = m.group(2).strip()
        elif current and line:
            out[current] = (out[current] + " " + line).strip()
    return out


def bullets(text: str, limit: int = 8) -> list[str]:
    items = []
    for line in (text or "").splitlines():
        if _BULLET.match(line):
            items.append(strip_md(_BULLET.sub("", line)))
    if not items:
        items = [strip_md(l) for l in (text or "").splitlines() if strip_md(l)]
    return [i for i in items if i][:limit]


_PREAMBLE = re.compile(r"^(here (is|are)|sure|certainly|below|the following|based on)\b.*[:.]?$", re.I)


def tidy_list(text: str) -> str:
    """Removes an opening sentence such as 'Here are the users:' that small models put before a list."""
    lines = (text or "").strip().splitlines()
    while len(lines) > 1 and (lines[0].rstrip().endswith(":") or _PREAMBLE.match(lines[0].strip())) and not _BULLET.match(lines[0]):
        lines.pop(0)
    return "\n".join(lines).strip()
