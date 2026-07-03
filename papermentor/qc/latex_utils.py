from dataclasses import dataclass


@dataclass
class LatexExpr:
    raw: str        # exact matched text including delimiters, e.g. "$x^2$"
    content: str    # inner content without delimiters, e.g. "x^2"
    is_display: bool  # True for $$...$$, False for $...$
    start: int      # char offset in source text
    end: int        # char offset (exclusive) in source text


def extract_latex(text: str) -> list[LatexExpr]:
    """Detect $$...$$ (display) and $...$ (inline) expressions.

    Does not double-count inner $...$ adjacent to $$...$$.
    Does not match escaped \\$ as a delimiter.
    Returns expressions in document order.
    """
    results: list[LatexExpr] = []
    i = 0
    n = len(text)

    while i < n:
        # Skip escaped dollar signs
        if text[i] == "\\" and i + 1 < n and text[i + 1] == "$":
            i += 2
            continue

        # Display math: $$...$$
        if text[i] == "$" and i + 1 < n and text[i + 1] == "$":
            start = i
            i += 2  # skip opening $$
            content_start = i
            closed = False
            while i < n:
                if text[i] == "\\" and i + 1 < n and text[i + 1] == "$":
                    i += 2
                    continue
                if text[i] == "$" and i + 1 < n and text[i + 1] == "$":
                    content = text[content_start:i]
                    i += 2  # skip closing $$
                    results.append(
                        LatexExpr(
                            raw=text[start:i],
                            content=content,
                            is_display=True,
                            start=start,
                            end=i,
                        )
                    )
                    closed = True
                    break
                i += 1
            if not closed:
                # Unclosed display — include as malformed and stop scanning
                results.append(
                    LatexExpr(
                        raw=text[start:],
                        content=text[content_start:],
                        is_display=True,
                        start=start,
                        end=n,
                    )
                )
                break
            continue

        # Inline math: $...$
        if text[i] == "$":
            start = i
            i += 1  # skip opening $
            content_start = i
            closed = False
            while i < n:
                if text[i] == "\\" and i + 1 < n and text[i + 1] == "$":
                    i += 2
                    continue
                if text[i] == "$":
                    content = text[content_start:i]
                    i += 1  # skip closing $
                    results.append(
                        LatexExpr(
                            raw=text[start:i],
                            content=content,
                            is_display=False,
                            start=start,
                            end=i,
                        )
                    )
                    closed = True
                    break
                i += 1
            if not closed:
                # Unclosed inline — include as malformed and stop scanning
                results.append(
                    LatexExpr(
                        raw=text[start:],
                        content=text[content_start:],
                        is_display=False,
                        start=start,
                        end=n,
                    )
                )
                break
            continue

        i += 1

    return results
