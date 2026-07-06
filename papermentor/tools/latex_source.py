"""Fetch and parse arXiv LaTeX source (e-print) for a paper.

Most arXiv papers publish their LaTeX source at https://arxiv.org/e-print/<id>.
Parsing the .tex instead of the PDF yields equations verbatim, theorem
environments, labels, and cross-references — structure detection becomes
near-deterministic. The e-print tarball is untrusted input: extraction
validates member names (no absolute paths, no ".." components) and caps
total extracted size.
"""

import gzip
import io
import logging
import re
import tarfile
from pathlib import Path
from typing import Any, Optional

import httpx

from papermentor.tools.arxiv import validate_arxiv_id

logger = logging.getLogger(__name__)

MAX_EXTRACTED_BYTES = 50 * 1024 * 1024  # 50 MB cap on total extracted source
MAX_MEMBERS = 500
_MAX_INPUT_DEPTH = 5

_THEOREM_ENVS = ("theorem", "lemma", "proposition", "corollary")
_EQUATION_ENVS = ("equation", "align", "gather", "multline", "eqnarray")


def _validate_member(name: str) -> Path:
    """Reject tar members that would escape the extraction directory.

    Note: on Windows, Path("/abs/x").is_absolute() is False (no drive) but
    joining it to a base directory still replaces the base's root — so
    rooted and drive-prefixed names are rejected explicitly.
    """
    rel = Path(name)
    if (
        rel.is_absolute()
        or name.startswith(("/", "\\"))
        or rel.drive
        or re.match(r"^[A-Za-z]:", name)
    ):
        raise ValueError(f"Refusing absolute tar member path: {name!r}")
    if ".." in rel.parts:
        raise ValueError(f"Refusing traversal tar member path: {name!r}")
    return rel


def _safe_extract_tar(tar: tarfile.TarFile, dest: Path) -> None:
    """Extract only regular files/dirs, with validated names and a size cap."""
    total = 0
    count = 0
    for member in tar.getmembers():
        if not (member.isreg() or member.isdir()):
            continue  # skip symlinks, hardlinks, devices
        rel = _validate_member(member.name)
        count += 1
        if count > MAX_MEMBERS:
            raise ValueError("Tar archive has too many members")
        total += max(member.size, 0)
        if total > MAX_EXTRACTED_BYTES:
            raise ValueError("Tar archive exceeds extraction size cap")
        target = dest / rel
        if member.isdir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        fh = tar.extractfile(member)
        if fh is None:
            continue
        target.write_bytes(fh.read())


def fetch_latex_source(arxiv_id: str, vault_path: str) -> Optional[Path]:
    """Download and safely extract the e-print source. None if unavailable."""
    normalized = validate_arxiv_id(arxiv_id)
    source_dir = Path(vault_path) / "papers" / normalized / "source"
    if source_dir.is_dir() and any(source_dir.rglob("*.tex")):
        return source_dir  # already fetched

    url = f"https://arxiv.org/e-print/{normalized}"
    try:
        response = httpx.get(url, follow_redirects=True, timeout=60.0)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("e-print fetch failed for %s: %s", normalized, exc)
        return None

    data = response.content
    if data[:4] == b"%PDF":
        logger.info("No LaTeX source published for %s (PDF-only)", normalized)
        return None

    source_dir.mkdir(parents=True, exist_ok=True)
    try:
        if data[:2] == b"\x1f\x8b":  # gzip: either .tar.gz or a lone gzipped .tex
            try:
                with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
                    _safe_extract_tar(tar, source_dir)
            except tarfile.ReadError:
                text = gzip.decompress(data)
                if len(text) > MAX_EXTRACTED_BYTES:
                    raise ValueError("Gzipped source exceeds size cap")
                (source_dir / "main.tex").write_bytes(text)
        elif tarfile.is_tarfile(io.BytesIO(data)):
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
                _safe_extract_tar(tar, source_dir)
        elif b"\\documentclass" in data[:20000]:
            (source_dir / "main.tex").write_bytes(data)
        else:
            logger.warning("Unrecognized e-print format for %s", normalized)
            return None
    except (ValueError, tarfile.TarError, OSError) as exc:
        logger.warning("e-print extraction failed for %s: %s", normalized, exc)
        return None

    return source_dir if any(source_dir.rglob("*.tex")) else None


def resolve_main_tex(source_dir: Path) -> Optional[Path]:
    """Find the .tex file that is the document root (has \\documentclass)."""
    candidates = sorted(source_dir.rglob("*.tex"))
    with_class = []
    for path in candidates:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "\\documentclass" in text:
            with_class.append((path, "\\begin{document}" in text))
    if not with_class:
        return None
    # Prefer a root that also contains \begin{document}
    for path, has_body in with_class:
        if has_body:
            return path
    return with_class[0][0]


def _strip_comments(tex: str) -> str:
    """Remove unescaped %-comments to end of line."""
    return re.sub(r"(?<!\\)%[^\n]*", "", tex)


def flatten_tex(main_path: Path, source_dir: Optional[Path] = None, _depth: int = 0) -> str:
    """Read a .tex file, strip comments, and inline \\input/\\include recursively."""
    root = (source_dir or main_path.parent).resolve()
    try:
        tex = main_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    tex = _strip_comments(tex)
    if _depth >= _MAX_INPUT_DEPTH:
        return tex

    def _inline(match: re.Match) -> str:
        name = match.group(1).strip()
        if not name.endswith(".tex"):
            name += ".tex"
        child = (main_path.parent / name).resolve()
        try:
            if not child.is_relative_to(root):
                return ""  # refuse includes that escape the source dir
        except AttributeError:  # pragma: no cover - py<3.9
            return ""
        if not child.is_file():
            return ""
        return flatten_tex(child, source_dir=root, _depth=_depth + 1)

    return re.sub(r"\\(?:input|include)\{([^{}]+)\}", _inline, tex)


def get_latex_source(arxiv_id: str, vault_path: str) -> Optional[str]:
    """Full pipeline: fetch, resolve main file, flatten. None on any failure."""
    source_dir = fetch_latex_source(arxiv_id, vault_path)
    if source_dir is None:
        return None
    main = resolve_main_tex(source_dir)
    if main is None:
        logger.warning("No \\documentclass root found in source for %s", arxiv_id)
        return None
    tex = flatten_tex(main, source_dir=source_dir)
    if len(tex.strip()) < 500:
        logger.warning("Flattened LaTeX source suspiciously small for %s", arxiv_id)
        return None
    return tex


def _balanced_group(text: str, open_idx: int) -> tuple[str, int]:
    """Return (content, end_idx_exclusive) of the {...} group starting at open_idx."""
    depth = 0
    for i in range(open_idx, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[open_idx + 1 : i], i + 1
    return text[open_idx + 1 :], len(text)


def detect_structure_from_latex(tex: str) -> dict[str, Any]:
    """Deterministic structure detection over LaTeX environments.

    Produces the same manifest schema as the LLM path: sections, theorems,
    equations (verbatim from source), introduction_text. Prerequisite
    concepts are not derivable deterministically; callers may enrich
    `unknown_prereq_concepts` with an LLM pass.
    """
    body_match = re.search(r"\\begin\{document\}", tex)
    body = tex[body_match.end():] if body_match else tex
    end_match = re.search(r"\\end\{document\}", body)
    if end_match:
        body = body[: end_match.start()]

    # Sections
    sections: list[dict[str, Any]] = []
    section_marks = []
    for match in re.finditer(r"\\section\*?\s*(?=\{)", body):
        title, end = _balanced_group(body, match.end())
        section_marks.append((match.start(), end, title.strip()))
    for idx, (start, content_start, title) in enumerate(section_marks, start=1):
        content_end = (
            section_marks[idx][0] if idx < len(section_marks) else len(body)
        )
        sections.append(
            {
                "id": str(idx),
                "title": title,
                "raw_text": body[content_start:content_end].strip(),
                "status": "pending",
                "output": None,
            }
        )

    # Theorem-like environments, with an immediately-following proof attached
    theorems: list[dict[str, Any]] = []
    counters: dict[str, int] = {}
    env_pattern = re.compile(
        r"\\begin\{(" + "|".join(_THEOREM_ENVS) + r")\}"
        r"(?:\[(?P<name>[^\]]*)\])?(?P<body>.*?)\\end\{\1\}",
        re.S,
    )
    for match in env_pattern.finditer(body):
        env = match.group(1)
        counters[env] = counters.get(env, 0) + 1
        label = f"{env.title()} {counters[env]}"
        if match.group("name"):
            label += f" ({match.group('name').strip()})"
        raw_text = match.group("body").strip()
        tail = body[match.end():]
        proof_match = re.match(r"\s*\\begin\{proof\}(.*?)\\end\{proof\}", tail, re.S)
        if proof_match:
            raw_text += "\n\nProof.\n" + proof_match.group(1).strip()
        theorems.append(
            {
                "id": str(len(theorems) + 1),
                "label": label,
                "type": env,
                "raw_text": raw_text,
                "dependencies": [],
                "complexity": "moderate",
                "status": "pending",
                "output": None,
            }
        )

    # Equations: numbered environments, \[...\], $$...$$ — verbatim bodies
    equations: list[dict[str, Any]] = []
    seen: set[str] = set()
    eq_env_pattern = re.compile(
        r"\\begin\{((?:" + "|".join(_EQUATION_ENVS) + r")\*?)\}(.*?)\\end\{\1\}",
        re.S,
    )
    candidates = [m.group(2) for m in eq_env_pattern.finditer(body)]
    candidates += [m.group(1) for m in re.finditer(r"\\\[(.*?)\\\]", body, re.S)]
    candidates += [m.group(1) for m in re.finditer(r"\$\$(.+?)\$\$", body, re.S)]
    for latex in candidates:
        latex = latex.strip()
        key = "".join(latex.split())
        if not latex or key in seen:
            continue
        seen.add(key)
        equations.append(
            {"id": str(len(equations) + 1), "latex": latex, "description": ""}
        )

    intro = ""
    for section in sections:
        if "introduction" in section["title"].lower():
            intro = section["raw_text"][:3000]
            break
    if not intro:
        first_section_start = section_marks[0][0] if section_marks else len(body)
        intro = body[:first_section_start].strip()[:3000]

    return {
        "introduction_text": intro,
        "sections": sections,
        "theorems": theorems,
        "equations": equations,
        "unknown_prereq_concepts": [],
    }
