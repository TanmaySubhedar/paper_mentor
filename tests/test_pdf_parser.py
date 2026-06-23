import tempfile
from pathlib import Path
import fitz

from papermentor.tools.pdf_parser import extract_text_pymupdf, score_extraction_quality


def test_extract_text_pymupdf_truncates_references():
    with tempfile.TemporaryDirectory() as tempdir:
        pdf_path = Path(tempdir) / "test.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((72, 72), "This is a test page.\nReferences\nShould be removed.")
        doc.save(str(pdf_path))
        doc.close()

        result = extract_text_pymupdf(str(pdf_path))
        assert "This is a test page." in result["text"]
        assert "References" not in result["text"]
        assert result["page_count"] == 1
        assert result["char_count"] == len(result["text"])


def test_score_extraction_quality_handles_clean_text():
    text = "Theorem 1: proof uses \n\\alpha and \sum notation."
    score = score_extraction_quality(text)
    assert 0.0 <= score <= 1.0
    assert score > 0.5


def test_score_extraction_quality_penalizes_corruption():
    text = "Some text with � and ï¬ï¬‚ corruption."
    score = score_extraction_quality(text)
    assert score < 0.5
