import io
import tarfile

import pytest

from papermentor.tools.arxiv import validate_arxiv_id
from papermentor.tools.latex_source import (
    _safe_extract_tar,
    detect_structure_from_latex,
    flatten_tex,
    resolve_main_tex,
)


def _make_tar(members: dict[str, bytes]) -> tarfile.TarFile:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    buffer.seek(0)
    return tarfile.open(fileobj=buffer, mode="r:")


def test_validate_arxiv_id_accepts_real_ids():
    assert validate_arxiv_id("2301.01234") == "2301.01234"
    assert validate_arxiv_id("arXiv:2301.01234v2") == "2301.01234v2"
    assert validate_arxiv_id("math.GT/0309136") == "math.GT/0309136"


def test_validate_arxiv_id_rejects_traversal():
    for bad in ("../../etc/passwd", "..\\..\\target", "2301.01234/../x", ""):
        with pytest.raises(ValueError):
            validate_arxiv_id(bad)


def test_safe_extract_rejects_traversal_member(tmp_path):
    tar = _make_tar({"../evil.tex": b"\\documentclass{article}"})
    with pytest.raises(ValueError):
        _safe_extract_tar(tar, tmp_path)
    assert not (tmp_path.parent / "evil.tex").exists()


def test_safe_extract_rejects_absolute_member(tmp_path):
    tar = _make_tar({"/abs/evil.tex": b"x"})
    with pytest.raises(ValueError):
        _safe_extract_tar(tar, tmp_path)


def test_safe_extract_writes_normal_members(tmp_path):
    tar = _make_tar({"main.tex": b"\\documentclass{article}", "sub/aux.tex": b"aux"})
    _safe_extract_tar(tar, tmp_path)
    assert (tmp_path / "main.tex").read_bytes() == b"\\documentclass{article}"
    assert (tmp_path / "sub" / "aux.tex").read_bytes() == b"aux"


def test_resolve_main_tex_prefers_document_body(tmp_path):
    (tmp_path / "macros.tex").write_text("\\documentclass{article}", encoding="utf-8")
    (tmp_path / "paper.tex").write_text(
        "\\documentclass{article}\\begin{document}hi\\end{document}", encoding="utf-8"
    )
    assert resolve_main_tex(tmp_path).name == "paper.tex"


def test_flatten_tex_inlines_input_and_strips_comments(tmp_path):
    (tmp_path / "main.tex").write_text(
        "before % comment gone\n\\input{child}\nafter", encoding="utf-8"
    )
    (tmp_path / "child.tex").write_text("CHILD 100\\% kept", encoding="utf-8")
    flat = flatten_tex(tmp_path / "main.tex", source_dir=tmp_path)
    assert "CHILD" in flat
    assert "comment gone" not in flat
    assert "100\\%" in flat  # escaped percent is not a comment
    assert "after" in flat


def test_flatten_tex_refuses_escaping_input(tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    (tmp_path / "outside.tex").write_text("SECRET", encoding="utf-8")
    (source / "main.tex").write_text("\\input{../outside}", encoding="utf-8")
    flat = flatten_tex(source / "main.tex", source_dir=source)
    assert "SECRET" not in flat


TEX = r"""
\documentclass{article}
\begin{document}
Preamble prose.
\section{Introduction}
We study things.
\section{Analysis}
\begin{theorem}[Main result]
For all $t$, $f(t) \le C/t$.
\end{theorem}
\begin{proof}
By induction on $t$.
\end{proof}
\begin{equation}
f(t) = \frac{1}{t^2} + \lambda \|w\|^2
\end{equation}
\end{document}
"""


def test_detect_structure_from_latex_sections_and_theorems():
    manifest = detect_structure_from_latex(TEX)
    titles = [s["title"] for s in manifest["sections"]]
    assert titles == ["Introduction", "Analysis"]
    assert "Introduction" not in manifest["sections"][0]["raw_text"]

    assert len(manifest["theorems"]) == 1
    theorem = manifest["theorems"][0]
    assert theorem["label"] == "Theorem 1 (Main result)"
    assert "$f(t) \\le C/t$" in theorem["raw_text"]
    assert "By induction" in theorem["raw_text"]  # proof attached


def test_detect_structure_from_latex_equations_verbatim():
    manifest = detect_structure_from_latex(TEX)
    assert len(manifest["equations"]) == 1
    latex = manifest["equations"][0]["latex"]
    # byte-for-byte modulo surrounding whitespace
    assert latex == r"f(t) = \frac{1}{t^2} + \lambda \|w\|^2"


def test_detect_structure_from_latex_intro_detection():
    manifest = detect_structure_from_latex(TEX)
    assert "We study things." in manifest["introduction_text"]
