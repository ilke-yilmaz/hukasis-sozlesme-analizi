import os
import re

try:
    import pymupdf as fitz  # PyMuPDF >= 1.24
except ImportError:
    import fitz  # type: ignore PDF ise PyMuPDF (fitz), Word ise python-docx kütüphanesi ham metni çıkarır.

from docx import Document


def extract_text_from_pdf(file_path: str) -> str:
    """PDF dosyasından sayfa düzenini koruyarak temiz metin çıkarır."""
    text_blocks = []
    with fitz.open(file_path) as doc:
        for page in doc:
            page_text = page.get_text("text")
            if page_text.strip():
                text_blocks.append(page_text.strip())
    return "\n".join(text_blocks)


def extract_text_from_docx(file_path: str) -> str:
    """Word (.docx) dosyasından paragrafları ve tablo içeriklerini çıkarır."""
    doc = Document(file_path)
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]

    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(
                cell.text.strip() for cell in row.cells if cell.text.strip()
            )
            if row_text:
                paragraphs.append(row_text)

    return "\n".join(paragraphs)


def parse_document(file_path: str) -> str:
    """Dosya uzantısına göre ilgili okuyucuyu çağırır ve temel temizlik yapar."""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Dosya bulunamadı: {file_path}")

    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        raw_text = extract_text_from_pdf(file_path)
    elif ext == ".docx":
        raw_text = extract_text_from_docx(file_path)
    else:
        raise ValueError(
            f"Desteklenmeyen dosya formatı: {ext}. Sadece .pdf ve .docx desteklenir."
        )

    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in raw_text.splitlines()]
    cleaned_text = "\n".join(lines)
    cleaned_text = re.sub(r"\n{3,}", "\n\n", cleaned_text)
    return cleaned_text.strip()


def _is_valid_numbered_heading(line: str) -> bool:
    """
    '1. TARAFLAR', '14. CEZAİ ŞART', '15. DİĞER KOŞULLAR', '1- Taraflar', '2) Konu'
    gibi numaralı madde başlıklarını uzun gövde cümlelerinden ayırt eder.
    """
    stripped = line.strip()
    # Başlık kısmını ayır
    m = re.match(r"^\d{1,2}\s*[\.\-\)]\s*(.+)$", stripped)
    if not m:
        return False

    heading_body = m.group(1).strip()
    if len(heading_body) < 3:
        return False

    # Büyük harfli kısa/orta başlıklar (örn. "1. TARAFLAR", "14. CEZAİ ŞART", "15. DİĞER KOŞULLAR:")
    alpha_chars = [ch for ch in heading_body if ch.isalpha()]
    if not alpha_chars:
        return False
    upper_ratio = sum(1 for ch in alpha_chars if ch.isupper()) / len(alpha_chars)

    if upper_ratio >= 0.75 and len(heading_body) <= 110:
        return True

    # Karma/Title Case başlıklar (örn. "1. Taraflar", "14- Cezai Şart ve Sorumluluk")
    # Nokta ile biten uzun cümleleri (gövde maddesi alt bendi) başlık olarak bölme
    if len(heading_body) <= 80 and not heading_body.endswith(".") and "," not in heading_body:
        return True

    return False


def split_into_clauses(text: str) -> list[dict]:
    """
    Metni aşağıdaki hukuki madde başlığı kalıplarına göre böler:
    - 'MADDE 1', 'MADDE 1 - TARAFLAR', 'Madde 1-', 'Madde 1:'
    - '1. TARAFLAR', '14. CEZAİ ŞART', '15. DİĞER KOŞULLAR'
    - '1- Taraflar', '1) Taraflar'
    - Aynı satırda '1. TARAFLAR: İşbu sözleşme...' biçimi
    """
    madde_pattern = re.compile(
        r"^(?:MADDE|Madde|madde)\s+\d+\s*[\.\-:\)]*.*$"
    )
    numbered_pattern = re.compile(
        r"^\d{1,2}\s*[\.\-\)]\s*[A-ZÇĞİÖŞÜa-zçğıöşü].{2,}$"
    )
    inline_heading_pattern = re.compile(
        r"^(\d{1,2}\s*[\.\-\)]\s*[A-ZÇĞİÖŞÜ][A-ZÇĞİÖŞÜ\s/\(\)&]{2,55})\s*[:\-]\s+(.+)$"
    )

    lines = text.splitlines()
    raw_clauses: list[dict] = []
    current_title: str | None = None
    current_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            if current_title is not None and current_lines and current_lines[-1] != "":
                current_lines.append("")
            continue

        # 1. 'MADDE 1 ...' / 'Madde 1- ...'
        if madde_pattern.match(stripped):
            if current_title is not None:
                raw_clauses.append(
                    {"title": current_title, "content": "\n".join(current_lines).strip()}
                )
            current_title = stripped
            current_lines = []
            continue

        # 2. Aynı satırda büyük harfli numaralı başlık + açıklama ('1. TARAFLAR: İşbu sözleşme...')
        inline_match = inline_heading_pattern.match(stripped)
        if inline_match:
            if current_title is not None:
                raw_clauses.append(
                    {"title": current_title, "content": "\n".join(current_lines).strip()}
                )
            current_title = inline_match.group(1).strip()
            current_lines = [inline_match.group(2).strip()]
            continue

        # 3. Kendi satırında numaralı başlık ('1. TARAFLAR', '14. CEZAİ ŞART', '1- Taraflar', '1) Konu')
        if numbered_pattern.match(stripped) and _is_valid_numbered_heading(stripped):
            if current_title is not None:
                raw_clauses.append(
                    {"title": current_title, "content": "\n".join(current_lines).strip()}
                )
            current_title = stripped.rstrip(":").strip()
            current_lines = []
            continue

        # Madde içeriğine ekle
        if current_title is not None:
            current_lines.append(stripped)

    if current_title is not None:
        raw_clauses.append(
            {"title": current_title, "content": "\n".join(current_lines).strip()}
        )

    if not raw_clauses:
        return [{"clause_id": 1, "title": "Genel Metin", "content": text}]

    clauses = []
    for idx, item in enumerate(raw_clauses, start=1):
        clauses.append(
            {
                "clause_id": idx,
                "title": item["title"],
                "content": item["content"],
            }
        )
    return clauses


if __name__ == "__main__":
    sample_file = "data/raw/ornek_is_sozlesmesi.docx"
    try:
        full_text = parse_document(sample_file)
        clauses = split_into_clauses(full_text)
        print(f"Toplam tespit edilen madde sayısı: {len(clauses)}\n")
        for c in clauses:
            print(f"--- {c['title']} ---")
            print(f"{c['content']}\n")
    except Exception as e:
        print(f"Hata: {e}")
