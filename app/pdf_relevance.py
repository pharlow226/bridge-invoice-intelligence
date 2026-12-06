"""Local PDF text screening. Text stays inside a bounded subprocess."""

import subprocess
import sys

SCRIPT = r"""
import re, sys
from pypdfium2 import PdfDocument
with PdfDocument(sys.stdin.buffer.read()) as pdf:
    text = ""
    for page in pdf:
        layer = page.get_textpage()
        try:
            length = min(4000, layer.count_chars())
            if length:
                text += " " + layer.get_text_range(0, length, errors="ignore")
        finally:
            layer.close()
            page.close()
        if len(text) >= 16000:
            break
text = re.sub(r"\s+", " ", text).casefold()
invoice = bool(re.search(r"\b(?:tax invoice|supplier invoice|invoice (?:no|number|date)|invoice\b)", text))
amount = bool(re.search(r"\b(?:subtotal|amount due|balance due|vat|unit price|total)\b", text))
noise = bool(re.search(r"\b(?:company brochure|product catalogue|delivery note|packing list|marketing brochure)\b", text))
references = {code for code in re.findall(
    r"\binvoice\s+(?:(?:number\b|no\b\.?|#)\s*[:#-]?\s*)?([a-z0-9][a-z0-9/_-]*)", text
) if any(character.isdigit() for character in code)}
print("multiple" if len(references) > 1 else "likely" if invoice and amount else
      "irrelevant" if noise and not invoice else "uncertain")
"""


def screen_pdf(document):
    try:
        reply = subprocess.run([sys.executable, "-c", SCRIPT], input=document, capture_output=True,
                               timeout=8, check=False)
    except subprocess.TimeoutExpired:
        return "uncertain"
    value = reply.stdout.strip()
    return value.decode("ascii") if reply.returncode == 0 and value in (
        b"likely", b"irrelevant", b"uncertain", b"multiple",
    ) else "uncertain"
