"""Generate the ICD-11 to HMIS 105 mapping from ClinicMaster's own dictionary.

    python scripts/build_icd11_map.py scripts/reference/clinicmaster_diseases.csv
    python scripts/build_icd11_map.py path/to/09_diseases_exportResults.xlsx

The dictionary can be the Excel file Azure Data Studio saves from
09_diseases_export.sql or a CSV with the columns DiseaseCode, DiseaseName.

WHY THIS IS GENERATED RATHER THAN WRITTEN

ClinicMaster records diagnoses as ICD-11 stem codes. HMIS 105 has its own codes.
They have the same shape - two letters, two digits - and they overlap, so until
3 September 2026 a ClinicMaster code was looked up directly in the HMIS index
and July compiled acute pharyngitis as prostate cancer. See map_diagnosis for
the full list of what that produced.

The fix needs a real translation table for 18,036 disease codes. Rather than
invent one, this derives it from the hospital's own dictionary: every disease
NAME is put through the curated clinical rules in diagnosis_map.EMR_RULES, and
the resulting code-to-element pairs are written out. That gives a mapping
grounded in what Jinja actually records, reviewable line by line, and
regenerable whenever the dictionary changes.

Codes that match no rule are deliberately absent. They compile to OP01 "All
others", which is a real HMIS 105 line and an honest answer: the condition was
seen and counted, but not against a line of its own.

Since November 2026 each entry is classified by diagnosis_map.classify, which
looks at the CODE as well as the name: a genuine ICD-11 code from a chapter
that holds no diseases (factors influencing health status, QA to QF) is never
a condition, and a genuine ICD-11 code no name rule recognises can still land
on the "other" line of its own block - Other eye conditions for chapter 9,
Neurological disorders, Others for chapter 8, and so on.
"""
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "api"))

from _lib import diagnosis_map as dm  # noqa: E402

OUT = os.path.join(HERE, "..", "api", "_lib", "icd11_hmis_map.json")


def classify(code: str, name: str):
    """The HMIS 105 code a dictionary entry implies, or None."""
    return dm.classify(code, name)


def read_dictionary(path):
    """Rows of the disease dictionary, header first, from .xlsx or .csv."""
    if path.lower().endswith(".csv"):
        import csv
        with open(path, newline="", encoding="utf-8-sig") as fh:
            return [tuple(r) for r in csv.reader(fh)]
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True)
    return list(wb.worksheets[0].iter_rows(values_only=True))


def main(path):
    rows = read_dictionary(path)
    header = [str(c or "").strip() for c in rows[0]]
    if header[:2] != ["DiseaseCode", "DiseaseName"]:
        raise SystemExit(f"Unexpected columns {header[:2]}; expected "
                         "DiseaseCode, DiseaseName from 09_diseases_export.sql")
    if not str(rows[1][0] if len(rows) > 1 else "").strip() and len(rows) < 1000:
        raise SystemExit("The dictionary looks empty or truncated; refusing to write a table from it.")

    mapping, skipped, collisions = {}, 0, {}
    for row in rows[1:]:
        code = dm.normalise_code(row[0])
        name = str(row[1] or "").strip()
        if not code or not name:
            continue
        hmis = classify(code, name)
        if not hmis or hmis == "OP01":
            skipped += 1
            continue
        # Normalising can make two dictionary rows share a key ('DO 970' and
        # 'DO970'). If they disagree the mapping is ambiguous and the operator
        # must see it rather than have one silently win.
        if code in mapping and mapping[code] != hmis:
            collisions[code] = (mapping[code], hmis)
        mapping[code] = hmis

    payload = {
        "_generated_from": os.path.basename(path),
        "_source": "ClinicMasterMOH.dbo.Diseases, exported by scripts/sql/09_diseases_export.sql",
        "_method": "diagnosis_map.classify: non-disease ICD-11 chapters excluded, "
                   "then the disease NAME against the rules, then the ICD-11 block",
        "_codes_mapped": len(mapping),
        "_codes_to_all_others": skipped,
        "map": dict(sorted(mapping.items())),
    }
    with open(OUT, "w") as fh:
        json.dump(payload, fh, indent=1, sort_keys=False)

    print(f"wrote {OUT}")
    print(f"  {len(mapping)} ICD-11 codes mapped to {len(set(mapping.values()))} HMIS elements")
    print(f"  {skipped} codes left to OP01 All others")
    if collisions:
        print(f"  {len(collisions)} duplicate codes disagreed; last wins:")
        for c, (a, b) in list(collisions.items())[:10]:
            print(f"    {c}: {a} then {b}")
    print()
    for code, n in Counter(mapping.values()).most_common(12):
        print(f"  {code:12s} {n:5d} codes")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
