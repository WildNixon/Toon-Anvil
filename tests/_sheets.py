"""An invented character sheet, and a PDF of it made by hand: no package is needed."""
from __future__ import annotations

SHEET = {"CharacterName": "Ilse Varrow", "CLASS  LEVEL": "Wizard 3", "RACE": "Elf", "BACKGROUND": "Sage",
         "STR": "8", "STRmod": "-1", "DEX": "14", "DEXmod ": "+2", "CON": "14", "CONmod": "+2", "INT": "17", "INTmod": "+3",
         "WIS": "12", "WISmod": "+1", "CHA": "10", "CHamod": "+0", "Arcana": "+5", "History": "+5", "Investigation": "+5", "Insight": "+3", "Medicine": "+3",
         "Stealth ": "+2", "Perception": "+1", "AC": "12", "MaxHP": "20", "Speed": "30 ft. (Walking)", "ProfBonus": "+2", "GP": "42",
         "Eq Name0": "Dagger", "Eq Qty0": "2", "Eq Name1": "Longsword, +1", "Eq Qty1": "1", "Eq Name2": "Aunt's letter", "Eq Qty2": "1",
         "spellName0": "Fire Bolt", "spellSource0": "Wizard", "spellName1": "Shield", "spellSource1": "Wizard", "spellName2": "Fireball", "spellSource2": "Odd Staff"}


def sheet_pdf(boxes: dict, *, listed: bool = True, words: str = "Character sheet") -> bytes:
    """One page with these boxes. `listed` puts them into the file's own list of boxes as well."""
    def text(s):
        return "(" + s.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)") + ")"
    first = 6
    ids = " ".join(f"{first + i} 0 R" for i in range(len(boxes)))
    draw = f"BT /F 12 Tf 40 700 Td {text(words)} Tj ET"
    objects = [f"<< /Type /Catalog /Pages 2 0 R {f'/AcroForm << /Fields [{ids}] >>' if listed and boxes else ''} >>",
               "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F 5 0 R >> >> /Annots [{ids}] >>",
               f"<< /Length {len(draw)} >>\nstream\n{draw}\nendstream",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               *(f"<< /Type /Annot /Subtype /Widget /FT /Tx /T {text(k)} /V {text(v)} /Rect [10 {10 + i} 90 {20 + i}] >>" for i, (k, v) in enumerate(boxes.items()))]
    out, at = b"%PDF-1.4\n", []
    for n, obj in enumerate(objects, 1):
        at.append(len(out))
        out += f"{n} 0 obj\n{obj}\nendobj\n".encode("latin-1")
    start = len(out)
    out += f"xref\n0 {len(at) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{n:010d} 00000 n \n".encode() for n in at)
    return out + f"trailer << /Size {len(at) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
