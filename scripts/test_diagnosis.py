"""Does every mapping point at a line the Ministry can actually see?

July 2026 was submitted three times before anyone asked that question. The
figures were right, the import reported success, and 1,174 of the month's
10,004 conditions - 11.7 per cent - were filed against nine elements that no
longer appear on the 105:01 form:

    PT09   311   Facial palsy              2019 physiotherapy section
    EC25_2019 255 Other Eye Disorders      superseded by EC25
    PT16   199   Spine disorders           2019 physiotherapy section
    EC04_2019 164 Other Forms of Conjunctivitis  code REUSED: EC04 is now
                                           Corneal Ulcers/Keratitis
    PT02   154   Joint dysfunction         2019 physiotherapy section
    PT15    53   Congenital abnormalities  2019 physiotherapy section
    MH17_2019 25 Substance use Disorder    code REUSED: MH17 is now PTSD
    NC02_2019 12 Other types of Anaemia    code REUSED: NC02 is now Other
                                           Haemoglobinopathies
    PT06     1   Paralysis                 2019 physiotherapy section

Those elements are still attached to the data set, so every write succeeded.
DHIS2 has no reason to object: the element exists, the value is valid, the
period is open. Only the form knows the row is gone.

Four of the nine are worse than a blank row. The current form reuses the code
for a different condition, so a reader comparing years sees conjunctivitis
counted as corneal ulcers and substance use counted as post-traumatic stress.

    python scripts/test_diagnosis.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "api"))

from _lib import diagnosis_map as dm            # noqa: E402
from _lib.form_codes import FORM_CODES          # noqa: E402

FORM = set(FORM_CODES)
INDEX = {c: "de_" + c for c in FORM_CODES}      # membership is all mapping needs

failures = []


def check(label, got, want):
    if got != want:
        failures.append(f"{label}\n     expected: {want!r}\n     actual:   {got!r}")
        print(f"  FAIL  {label}")
    else:
        print(f"  ok    {label}")


def maps_to(name, code):
    check(f"{name[:44]} -> {code}", dm.map_diagnosis(name, INDEX, source="emr"), code)


print("\n-- every rule targets a line on the current form --")
off = sorted({c for _, c in dm.EMR_RULES if c not in FORM})
check("no EMR rule aims at a retired element", off, [])
off_policy = sorted({c for _, c in dm.POLICY_RULES if c not in FORM})
check("no policy rule aims at a retired element", off_policy, [])
off_retired = sorted({c for c in dm.RETIRED_TO_CURRENT.values() if c not in FORM})
check("every retired code is translated to one that exists", off_retired, [])
check("the form list is the 326 codes drawn on the DHIS2 form", len(FORM), 326)

print("\n-- the generated ICD-11 table cannot reintroduce them --")
bad = sorted({v for v in dm.icd11_map().values() if v not in FORM})
check("no generated mapping aims at a retired element", bad, [])
check("the table is not empty", len(dm.icd11_map()) > 1500, True)

print("\n-- a retired code arriving from anywhere is translated --")
for old, new in sorted(dm.RETIRED_TO_CURRENT.items()):
    check(f"{old} -> {new}", dm.current_code(old), new)
# A records officer typing the code they learned in 2019, and a stale table.
check("typed into the DiagnosisCode column",
      dm.map_diagnosis("EC25_2019", {**INDEX, "EC25_2019": "de_old"}, source="emr"), "EC25")
check("a current code passes through untouched", dm.current_code("CV02"), "CV02")

print("\n-- the July 2026 conditions that had no home --")
# Every figure below is the count from the hospital's own July extract.
maps_to("ANTERIOR UVEITIS", "EC14")                       # 35, was EC25_2019
maps_to("PTERYGIUM", "EC25")                              # 60, was EC25_2019
maps_to("DRY EYE SYNDROME", "EC25")                       # 86, was EC25_2019
maps_to("PINGUECULAE", "EC25")                            # 43, was EC25_2019
maps_to("CONJUNCTIVITIS", "EC25")                         # 95, was EC04_2019
maps_to("BACTERIAL CONJUCTIVITIS", "EC02")                # 44, Jinja's own spelling
maps_to("BACTERIAL CONJUNCTIVITIS", "EC02")               # and the dictionary one
maps_to("HYPERTROPHY OF TONSILS WITH HYPERTROPHY OF ADENOIDS", "EN14")   # 31
maps_to("HYPERTROPHY OF ADENOIDS", "EN07")                # 22
maps_to("COUGH", "CD11")                                  # 19, was All others
maps_to("ALCOHOL USE DISORDER", "MH26")                   # was MH17_2019
maps_to("HARMFUL PATTERN OF USE OF PSYCHOACTIVE SUBSTANCE", "MH31")      # was MH17_2019

print("\n-- and the ones that genuinely have no line, which must say so --")
# The current form dropped the physiotherapy section outright. All others is
# the honest answer; a retired element is a hidden one.
maps_to("LUMBAGO WITH SCIATICA", "OP01")                  # 122
maps_to("OSTEOARTHRITIS OF KNEE", "OP01")                 # 23
maps_to("MYALGIA", "OP01")                                # 24
maps_to("IRON DEFICIENCY ANAEMIA", "OP01")                # NC02 is not anaemia
maps_to("BACTERAEMIA", "OP01")                            # 138

print("\n-- conditions that already worked must not have moved --")
maps_to("ESSENTIAL HYPERTENSION", "CV02")
maps_to("TYPE 2 DIABETES MELLITUS", "EM01")
maps_to("SICKLE CELL DISEASE WITHOUT CRISIS", "NC01")
maps_to("EPILEPSY", "MH33")
maps_to("PULPITIS", "OD01")
maps_to("GASTRITIS", "NC03")
maps_to("SCHIZOPHRENIA", "MH07")
maps_to("BIPOLAR TYPE I DISORDER", "MH08")
maps_to("GENERALIZED ANXIETY DISORDER", "MH13")
maps_to("CORNEAL ULCER", "EC04")
maps_to("ALLERGIC CONJUNCTIVITIS", "EC01")
maps_to("TONSILLITIS", "EN13")
maps_to("IMPACTED CERUMEN", "EN17")
maps_to("HEPATITIS B", "LD07")
# The collision that started all of this: an ICD-11 stem is never an HMIS code.
check("an ICD-11 stem is not read as an HMIS code",
      dm.map_diagnosis("CA02", INDEX, source="icd11") == "CA02", False)


# =====================================================================
# 27 November 2026: EP05 Dysentery reported nought while ClinicMaster held
# four dysentery diagnoses for October. There was no dysentery rule at all,
# and the hospital's own entry is spelt DYSENTRY. Auditing every line of the
# form against the hospital's dictionary found 38 more lines in the same
# state, and a set of mappings that were confidently wrong.
# =====================================================================
import csv                                       # noqa: E402
import json                                      # noqa: E402

REF = os.path.join(HERE, "reference", "clinicmaster_diseases.csv")
TABLE = os.path.join(HERE, "..", "api", "_lib", "icd11_hmis_map.json")

print("\n-- dysentery, which stood at nought --")
# Local code P1234, DYSENTRY: 3, 1, 2, 4 and 3 diagnoses July to November.
check("P1234 DYSENTRY is classified EP05", dm.classify("P1234", "DYSENTRY"), "EP05")
check("...and the generated table carries it", dm.icd11_to_hmis("P1234"), "EP05")
check("...and the compiler's own path reads it",
      dm.map_diagnosis("P1234", INDEX, source="icd11"), "EP05")
check("1A02 shigella is EP05", dm.icd11_to_hmis("1A02"), "EP05")
check("legacy A06-0 'Amoebic DysentryX' is EP05", dm.icd11_to_hmis("A06-0"), "EP05")
maps_to("DYSENTERY", "EP05")
maps_to("BLOODY DIARRHOEA, DYSENTRY", "EP05")

print("\n-- lines that were empty although the hospital records the condition --")
for code, name, want in [
    ("1F03", "MEASLES", "EP07"),                                  # 22 Jul-Nov
    ("777", "Influenza like illiness", "EP17"),                   # 51
    ("NC004", "PATENT DUCTUS ARTERIOSUSX", "CV06"),               # 44
    ("LA88.4", "VENTRICULAR SEPTAL DEFECT", "CV06"),
    ("JA24", "PRE-ECLAMPSIA", "MC04"),                            # 35
    ("JA00", "ABORTION", "MC02"),                                 # 18
    ("JB40.0", "PUERPERAL SEPSIS", "MC07"),                       # 10
    ("8D20", "SPASTIC CEREBRAL PALSY", "NE09"),                   # 36
    ("M79-2", "Peripheral Neuropathy", "NE15"),                   # 798
    ("8A80", "MIGRAINE", "NE15"),
    ("BD71", "DEEP VEIN THROMBOSIS", "NC06"),                     # 18
    ("GB41", "NEPHROTIC SYNDROME", "RD03"),
    ("GB40", "NEPHRITIC SYNDROME", "RD02"),
    ("DB93.1", "HEPATIC CIRRHOSIS", "LD01"),
    ("DC11", "CHOLELITHIASIS", "LD05"),
    ("5A01", "NONTOXIC GOITRE", "EM02"),
    ("NA02.7", "FRACTURE OF MANDIBLE", "IN01"),                   # 45
    ("NC72", "FRACTURE OF FEMUR", "IN03"),
    ("ND71", "FOREIGN BODY IN EAR", "EN08"),
    ("NE81.2", "SURGICAL SITE INFECTION", "CD19"),
    ("1A70", "GONOCOCCAL GENITOURINARY INFECTION", "CD06"),       # 50
    ("GC02.1", "NONSPECIFIC URETHRITIS", "CD03"),
    ("9D00.3", "PRESBYOPIA", "EC07"),                             # 94
    ("9A77", "CORNEAL SCARS OR OPACITIES", "EC16"),
    ("9B71.0", "DIABETIC RETINOPATHY", "EC12"),
    ("2D00.2", "SQUAMOUS CELL CARCINOMA OF CONJUNCTIVA", "EC20"),
    ("6A02", "AUTISM SPECTRUM DISORDER", "MH02"),
    ("6D80", "DEMENTIA DUE TO ALZHEIMER DISEASE", "MH34"),
    ("HA01.1", "MALE ERECTILE DYSFUNCTION", "MH24"),
    ("DA09.2", "PULP ABSCESS", "OD01"),
    ("DA0C", "PERIODONTAL DISEASE", "OD04"),
    ("AA03", "OTOMYCOSIS", "EN10"),
    ("KA65.0", "NEONATAL CONJUNCTIVITIS OR DACRYOCYSTITIS", "EC03"),
    ("QE84", "ACUTE STRESS REACTION", "MH15"),
    ("MG52.00", "MULTI-DRUG RESISTANT MYCOBACTERIUM TUBERCULOSIS", "EP16"),
    ("9B72.01", "HIV RETINITIS", "EC13"),
    ("D022", "Abortion (due to Gender Based Violence)X", "MC01"),
]:
    check(f"{code} {name[:36]} -> {want}", dm.classify(code, name), want)

print("\n-- mappings that were confidently wrong --")
# MC03 is malaria in pregnancy. It was given normal pregnancies (164 + 38 +
# 10 diagnoses Jul-Nov) and anaemia in pregnancy; malaria complicating a
# pregnancy went to the general malaria chain instead.
for code, name, want in [
    ("QA42", "SUPERVISION OF NORMAL PREGNANCY", "OP01"),
    ("JB64.0", "ANAEMIA COMPLICATING PREGNANCY, CHILDBIRTH OR THE PUERPERIUM", "OP01"),
    ("JB63.60", "MALARIA COMPLICATING PREGNANCY, CHILDBIRTH, OR THE PUERPERIUM", "MC03"),
    # A vaccine due, a history or a test is not a case of the disease.
    ("QC01.9", "NEED FOR IMMUNIZATION AGAINST COVID-19", "OP01"),
    ("QC00.1", "NEED FOR IMMUNIZATION AGAINST TYPHOID-PARATYPHOID ALONE", "OP01"),
    ("QC64.0", "FAMILY HISTORY OF DIABETES MELLITUS", "OP01"),
    ("QC69", "FAMILY HISTORY OF STROKE", "OP01"),
    ("QA04.0", "BLOOD-ALCOHOL OR BLOOD-DRUG TEST", "OP01"),
    ("QC44.3", "PERSONAL HISTORY OF ALLERGY, OTHER THAN TO DRUGS OR BIOLOGICAL SUBSTANCES", "OP01"),
    # "HEPATITIS C" was read inside "HEPATITIS COMPLICATING".
    ("JB63.4", "VIRAL HEPATITIS COMPLICATING PREGNANCY, CHILDBIRTH OR THE PUERPERIUM", "OP01"),
    # Chronic renal failure is not acute kidney injury.
    ("N18-9", "CHRONIC RENAL FAILUREX", "OP01"),
    # Hypertension in pregnancy has a maternal line.
    ("JA23", "GESTATIONAL HYPERTENSION", "MC04"),
    ("BB01.0", "PULMONARY ARTERIAL HYPERTENSION", "CV07"),
    ("9C61.01", "OCULAR HYPERTENSION", "EC25"),
    # PANIC inside TYMPANIC, CYSTITIS inside DACRYOCYSTITIS, polio sequelae.
    ("AB13", "PERFORATION OF TYMPANIC MEMBRANE", "EN17"),
    ("8B62", "POST POLIO PROGRESSIVE MUSCULAR ATROPHY", "NE15"),
    ("5A22.0", "DIABETIC KETOACIDOSIS WITHOUT COMA", "EM03"),
    ("6D81", "DEMENTIA DUE TO CEREBROVASCULAR DISEASE", "MH38"),
]:
    check(f"{code} {name[:36]} -> {want}", dm.classify(code, name) or "OP01", want)

print("\n-- policy lines are untouched --")
check("HIV stage 1 stays with the HIV policy",
      dm.classify("1C62.0", "HIV DISEASE CLINICAL STAGE 1 WITHOUT MENTION OF TUBERCULOSIS OR MALARIA"),
      dm.HIV_CODE)
check("TB stays with the TB policy",
      dm.classify("1B10", "TUBERCULOSIS OF THE RESPIRATORY SYSTEM"), dm.TB_CODE)
check("tuberculous meningitis is TB, not CD10",
      dm.classify("1B11.1", "TUBERCULOUS MENINGOENCEPHALITIS"), dm.TB_CODE)

print("\n-- a local code is never read as an ICD-11 block --")
check("P1234 has no ICD-11 shape", dm.ICD11_SHAPE.match("P1234") is None, True)
check("SM234 has no ICD-11 shape", dm.ICD11_SHAPE.match("SM234") is None, True)
check("8A80 has one", dm.ICD11_SHAPE.match("8A80") is not None, True)
check("a local code with no recognised name is All others",
      dm.classify("ZZ999", "SOMETHING NOBODY HAS NAMED"), None)

print("\n-- the table is exactly what the rules make of the dictionary --")
with open(REF, newline="", encoding="utf-8-sig") as fh:
    rows = list(csv.reader(fh))
check("the reference dictionary is whole", len(rows) - 1 >= 18000, True)
check("...and has the two columns the builder reads", rows[0][:2], ["DiseaseCode", "DiseaseName"])
rebuilt = {}
for code, name in rows[1:]:
    key = dm.normalise_code(code)
    hit = dm.classify(code, name) if key and name.strip() else None
    if hit and hit != "OP01":
        rebuilt[key] = hit
with open(TABLE) as fh:
    table = json.load(fh)["map"]
drift = sorted(k for k in set(rebuilt) | set(table) if rebuilt.get(k) != table.get(k))
check("no code differs between the rules and the committed table", drift[:10], [])

print("\n-- every line a diagnosis can fill receives one --")
# Lines that are not diagnoses (attendance, referrals, emergency unit, TB
# screening, nutrition, palliative care, minor operations, functioning, the
# malaria chain) are filled elsewhere. The cancer section carries a
# disaggregation outpatient bands cannot fill. Of the rest, these receive
# nothing from the dictionary, each for a stated reason:
NO_DICTIONARY_ENTRY = {
    "CD02": "no persistent-diarrhoea entry; reachable from free text",
    "CD05": "an STI is not recorded with its cause",
    "CD09": "no entry the Ministry's 'haematological meningitis' can mean",
    "CD13": "no severe-pneumonia entry; reachable from free text",
    "EC06": "operable against inoperable depends on visual acuity; all cataract is EC05",
    "EC17": "no eye-tumour entry that is not more specific",
    "EN11": "no mastoid-abscess entry",
    "EP13": "no SARI entry", "EP14": "no AEFI entry", "EP18": "no Covid-19 entry",
    "IN02": "an injury is not recorded with its cause",
    "IN04": "a heading, not an element", "IN04b": "no wild-animal bite entry",
    "MC08": "no postpartum psychosis entry", "MC09": "no postpartum PTSD entry",
    "MH06": "ICD-11 has no schizophreniform disorder",
    "MH17": "printed on the form but DHIS2 attaches no element to it",
    "NC04": "pain requiring palliative care is a care need, not a diagnosis",
    "ND01": "neonatal sepsis splits at seven days; outpatient bands stop at 28",
    "ND02": "neonatal sepsis splits at seven days; outpatient bands stop at 28",
    "ND03": "neonatal pneumonia splits at seven days; outpatient bands stop at 28",
    "ND04": "neonatal pneumonia splits at seven days; outpatient bands stop at 28",
    "NE01": "no aphasia-after-stroke entry", "NE02": "no dysarthria-after-stroke entry",
    "NE04": "dementia goes to the mental health lines, which name its cause",
    "NE06": "no speech-after-head-injury entry", "NE10": "no child abuse entry",
    "NE11": "learning disorders go to MH04", "NE12": "eating disorders go to MH20",
    "NE13": "somatoform disorders go to MH18", "OD03": "no HIV oral lesion entry",
    "RD05": "no recessive polycystic kidney entry", "RD08": "UTI goes to CD07",
    "RD09": "UTI goes to CD07", "RD11": "no transplant at JRRH",
    "RD12": "no transplant at JRRH", "RD13": "no transplant at JRRH",
    "RD14": "no hypertensive emergency entry", "RD15": "no hypertensive urgency entry",
}
import re as _re                                 # noqa: E402
NOT_A_DIAGNOSIS = _re.compile(r"^(OA|OR|ES|TP|NA|PC|MN|DT|DF|CA|MC1[23]$|EP01$|EP01[abde]$|OP01$)")
filled = set(table.values())
silent = [c for c in FORM_CODES
          if not NOT_A_DIAGNOSIS.match(c) and c not in filled and c not in NO_DICTIONARY_ENTRY]
check("no diagnosis line is empty without a stated reason", silent, [])
stale = sorted(c for c in NO_DICTIONARY_ENTRY if c in filled)
check("no stated reason has gone stale", stale, [])

print(f"\n{len(failures)} failed")
for f in failures:
    print(" ", f)
sys.exit(1 if failures else 0)
