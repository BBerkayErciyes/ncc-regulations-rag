import pytest

from app.ingest.documents import ParseError
from app.ingest.parse_pdf import drop_page_furniture, parse_pdf


def make_pdf(pages: list[list[str]]) -> bytes:
    """A minimal PDF with one text line per string."""
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(len(pages)))
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for index, lines in enumerate(pages):
        text = " ".join(f"({line}) Tj 0 -20 Td" for line in lines)
        stream = f"BT /F1 12 Tf 50 750 Td {text} ET"
        objects.append(
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * index} 0 R >>"
        )
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")

    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode()
    out += f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\n".encode()
    return out + f"startxref\n{xref}\n%%EOF".encode()


def test_text_layer_becomes_lines_and_thin_pages_are_reported():
    long_line = "ARTICLE 1 - This directive sets the rules for the examples."
    parsed = parse_pdf(make_pdf([["Aim", long_line], ["2"]]))

    assert parsed.format == "pdf"
    assert parsed.lines == ["Aim", long_line]
    assert parsed.warnings == ["almost no text on PDF page(s) 2"]


def test_pdf_without_text_is_an_error():
    with pytest.raises(ParseError, match="no text layer"):
        parse_pdf(make_pdf([[]]))


def test_broken_pdf_is_an_error():
    with pytest.raises(ParseError):
        parse_pdf(b"%PDF-1.4 truncated")


def test_repeated_headers_and_page_numbers_are_dropped():
    pages = [["Campus Directive", f"Text of page {n}", f"more {n}", f"{n} / 3"] for n in "123"]

    assert drop_page_furniture(pages) == [
        line for n in "123" for line in (f"Text of page {n}", f"more {n}")
    ]
