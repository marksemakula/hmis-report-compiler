"""EMR free-text diagnosis -> HMIS 105 code translation.

Jinja RRH's EMR exports clinical diagnosis *names* (e.g. "ESSENTIAL
HYPERTENSION") in the DiagnosisCode column rather than HMIS 105 codes
(e.g. "CV02"). This module bridges the two so the raw monthly export can be
compiled directly.

Only clinically unambiguous, high-confidence mappings live in EMR_RULES.
Names that don't match fall through to OP01 "All others" (a real HMIS 105
OPD line) so they still count, and are surfaced in the upload's review list.

POLICY-SENSITIVE categories (HIV, TB) are isolated in POLICY_RULES and
default to OP01. HMIS 105 Section OPD has no dedicated HIV or TB diagnosis
line -- those are reported through the ART/HIV and TB program forms -- so a
records officer should decide deliberately how OPD attendances with these
diagnoses are counted. Change the codes here once that decision is made.
"""
import re

# --- Policy-sensitive: set deliberately by the records officer ---
# Default OP01 = "All others". HMIS105 has no plain HIV/TB OPD diagnosis line.
HIV_CODE = "OP01"
TB_CODE = "OP01"

# Lines whose very definition names HIV or drug-resistant TB. They are checked
# BEFORE the policy rules, because here the HIV or the TB is the subject of
# the line rather than a co-morbidity: the form has "HIV related psychosis"
# (MH35), "HIV related dementia" (MH36), "HIV-Oral lesions" (OD03) and
# "Rifampicin resistant TB cases" (EP16). Sending them to the policy default
# would leave four lines the Ministry reads permanently empty.
PRE_POLICY_RULES = [
    (r"RIFAMPICIN|RIFAMPIN|(MULTI-?DRUG|EXTENSIVELY DRUG)[- ]RESISTANT (MYCOBACTERIUM )?(TUBERC|TB)|\bMDR[- ]?TB\b|\bRR[- ]?TB\b|\bXDR[- ]?TB\b", "EP16"),
    (r"(\bHIV\b|HUMAN IMMUNODEFICIENCY).*(PSYCHOS|PSYCHOTIC)|(PSYCHOS|PSYCHOTIC).*(\bHIV\b|HUMAN IMMUNODEFICIENCY)", "MH35"),
    (r"DEMENTIA DUE TO HUMAN IMMUNODEFICIENCY|(\bHIV\b|HUMAN IMMUNODEFICIENCY).*(DEMENTIA|NEUROCOGNITIVE|ENCEPHALOPATHY)", "MH36"),
    (r"(\bHIV\b|HUMAN IMMUNODEFICIENCY).*\bORAL\b|\bORAL\b.*(\bHIV\b|HUMAN IMMUNODEFICIENCY)", "OD03"),
    # CMV retinitis in advanced HIV disease is a disorder of the retina: the
    # subject is the eye, and the eye section has a line for it.
    (r"HIV RETINITIS|CYTOMEGALOVIRAL RETINITIS|CMV RETINITIS", "EC13"),
]

POLICY_RULES = [
    # The spelled-out form matters. ClinicMaster's dictionary carries both
    # "HIV DISEASE CLINICAL STAGE 1 ..." and "HUMAN IMMUNODEFICIENCY VIRUS
    # DISEASE ASSOCIATED WITH MALARIA". Matching only the abbreviation sent the
    # second down the clinical rules, where the incidental mention of malaria
    # caught it and it was reported as a confirmed malaria case. A record is
    # classified by its subject, not by a co-morbidity named in passing.
    (r"\bHIV\b|HUMAN IMMUNODEFICIENCY VIRUS|RETROVIRAL DISEASE", HIV_CODE),
    # TUBERCULOUS as well as TUBERCULOSIS: "TUBERCULOUS MENINGOENCEPHALITIS"
    # and "TUBERCULOUS PLEURISY" are tuberculosis, and the policy decides them
    # with the rest rather than letting the organ named second decide.
    (r"\bTUBERCULOSIS\b|\bTUBERCULOUS\b|\bTB\b(?! )|PULMONARY TB|\bTBM\b", TB_CODE),
]

# --- Not a condition ---------------------------------------------------------
# Names that describe a contact with the health service rather than a disease:
# a vaccine due, a screening, a history, an examination. ICD-11 keeps these in
# chapter 24 (codes QA to QF) and ClinicMaster carries local versions of
# several. Until November 2026 nothing stopped the clinical rules reading the
# disease named inside them, so "NEED FOR IMMUNIZATION AGAINST COVID-19" was a
# Covid case, "FAMILY HISTORY OF DIABETES MELLITUS" a diabetic and "SUPERVISION
# OF NORMAL PREGNANCY" a case of malaria in pregnancy. They are checked before
# the clinical rules and go to All others, where an attendance without a
# disease belongs.
NOT_A_CONDITION = [
    r"NEED FOR IMMUNI|IMMUNI[SZ]ATION AGAINST",
    r"SCREENING|\bSCREENED\b|SENSITISATION TESTS?|\bTESTING\b|\bTESTS?\b",
    r"HISTORY OF|FOLLOW[- ]?UP|EXAMINATION|OBSERVATION|RULED OUT|\bFEAR OF\b",
    r"SUPERVISION OF|NORMAL PREGNAN|PREGNANT STATE|\bCARRIER\b|CARRIAGE|COLONI[SZ]ATION",
    r"PRESENCE OF|\bFITTING\b|ADJUSTMENT OF|CONTACT WITH|EXPOSURE TO|COUNSELLING",
    r"WITHOUT INJURY OR HARM|\bREHABILITATION\b|POSTPARTUM CARE|\bROUTINE\b",
]

# Cancers. Every line of section 1.3.11 carries the cancer disaggregation (age
# 0-14 to 65+, and new against known for some), which outpatient age bands
# cannot fill, so the compiler would refuse them and they would leave the
# return altogether. A cancer that has a line elsewhere on the form with the
# ordinary age bands - the eye, ENT and renal sections - goes there; the rest
# stay in All others, counted, until the extract carries the cancer bands.
CANCER = (r"MALIGNANT(?! (OTITIS|HYPERTENS|HYPERTHERMIA|NEUROLEPTIC))|CARCINOMA|"
          r"MELANOMA|SARCOMA|LYMPHOMA|LEUKA?EMIA|MYELOMA|NEOPLASM|CANCER|TUMOU?R|"
          r"BLASTOMA|ADENOMA|FIBROID|LEIOMYOMA|LIPOMA")

# --- High-confidence clinical mappings (name substring -> HMIS105 code) ---
# Order matters: first match wins, so put specific patterns before general.
# Every line of the current 105:01 form that a diagnosis can fill has at least
# one rule here; scripts/test_diagnosis.py proves it against the dictionary.
EMR_RULES = [
    # A newborn affected by its mother's condition is the newborn's diagnosis.
    (r"FETUS OR NEWBORN AFFECTED|NEWBORN AFFECTED BY", "ND07"),
    # ------------------------------------------------- 1.3.22 maternal
    # First, because a pregnancy changes the line: malaria, hypertension and
    # diabetes in pregnancy each have a maternal line of their own.
    (r"MALARIA (IN|COMPLICATING) PREGNAN|PREGNAN.*MALARIA", "MC03"),
    (r"HIGH BLOOD PRESSURE IN PREGNAN|ECLAMPSIA|GESTATIONAL HYPERTENS|PREGNANCY[- ]INDUCED HYPERTENS|HYPERTENS.*(COMPLICATING|IN) PREGNAN", "MC04"),
    (r"DIABETES IN PREGNAN|GESTATIONAL DIABETES|DIABETES.*(COMPLICATING|IN) PREGNAN", "MC05"),
    (r"POST ?PARTUM HA?EMORRHAGE|\bPPH\b", "MC11"),
    (r"OBSTRUCTED LABOU?R", "MC06"),
    (r"PUERPERAL SEPSIS|PUERPERAL INFECTION|INFECTIONS? (IN|OF) THE PUERPERIUM|POSTPARTUM SEPSIS|MATERNAL SEPSIS|PUERPERAL ENDOMETRITIS", "MC07"),
    (r"(PSYCHOS|PSYCHOTIC).*(PUERPER|POSTPARTUM|POST-PARTUM)|(PUERPERAL|POSTPARTUM|POST-PARTUM) PSYCHOSIS", "MC08"),
    (r"POST[- ]?TRAUMATIC STRESS.*(POSTPARTUM|PUERPER)", "MC09"),
    (r"ANTEPARTUM HA?EMORRHAGE|\bAPH\b|PLACENTA[L]? PRA?EVIA WITH HA?EMORRHAGE|ABRUPTIO|PLACENTAL ABRUPTION|PREMATURE SEPARATION OF (THE )?PLACENTA", "MC10"),
    # An abortion, not a threatened one: a threatened abortion is a pregnancy
    # that continues, and the line counts pregnancies that ended.
    (r"THREATENED ABORTION", "OP01"),
    (r"ABORTION.*(GENDER|\bS?GBV\b|RAPE|DEFILEMENT)", "MC01"),
    (r"\bABORTION\b|ABORTIVE OUTCOME|MISCARRIAGE", "MC02"),

    # ----------------------------------------- cancers with a fillable line
    (r"SQUAMOUS CELL CARCINOMA OF (THE )?CONJUNCTIVA|OCULAR SURFACE SQUAMOUS", "EC20"),
    (r"RETINOBLASTOMA", "EC21"),
    (r"(MELANOMA|MALIGNANT|CARCINOMA|LYMPHOMA).*(CONJUNCTIVA|EYELID|ORBIT|\bEYE|UVEA|CHOROID|\bIRIS\b|LACRIMAL)", "EC22"),
    (r"(BENIGN|PAPILLOMA|NAEVUS|NEVUS|DERMOID|\bCYSTS?\b).*(CONJUNCTIVA|EYELID|ORBIT|\bEYE|LACRIMAL)", "EC23"),
    (r"TUMOU?R.*(CONJUNCTIVA|EYELID|ORBIT|\bEYE|LACRIMAL)", "EC17"),
    (r"RENAL CELL CARCINOMA|MALIGNANT NEOPLASMS? OF (THE )?KIDNEY", "RD07"),
    (r"(MALIGNANT|CARCINOMA|CANCER).*(NASOPHARYN|LARYN|PHARYN|NASAL|PARANASAL|TONGUE|\bLIP\b|ORAL|MOUTH|SALIVARY|PAROTID|THYROID|HEAD|NECK)", "EN16"),
    # Benign prostatic hyperplasia is CA15 on the form, but CA15 carries the
    # cancer disaggregation, so the compiler refuses it and lists it for entry
    # by hand.
    (r"BENIGN PROSTAT|HYPERPLASIA OF (THE )?PROSTATE|PROSTAT(E|IC) HYPERTROPHY|\bBPH\b", "CA15"),
    (CANCER, "OP01"),

    # --------------------------------------------- 1.3.1 epidemic-prone
    # Acute paralysis only: post-polio syndrome and the sequelae of polio are
    # old disease, and the line is surveillance for new cases.
    (r"ACUTE FLACCID|ACUTE POLIOMYELITIS", "EP02"),
    (r"\bRABIES\b", "EP03"),
    (r"\bCHOLERA\b", "EP04"),
    # Jinja's own dictionary spells it DYSENTRY (local code P1234), and that is
    # the entry its clinicians pick: thirteen diagnoses July to November 2026,
    # every one of them reported as All others while EP05 stood at nought.
    # Bloody diarrhoea is the Ministry's case definition of dysentery.
    (r"DYSENTE?RY|SHIGELL|BLOODY DIARRH|DIARRH\w* WITH (VISIBLE )?BLOOD", "EP05"),
    (r"GUINEA WORM|DRACUNCUL", "EP06"),
    # Rubella is not measles, though "German measles" says measles.
    (r"GERMAN MEASLES|RUBELLA", "OP01"),
    (r"\bMEASLES\b", "EP07"),
    (r"NEONATAL TETANUS|TETANUS NEONATORUM|TETANUS \(NEONATAL", "EP09"),
    (r"\bTETANUS\b", "CD15"),
    (r"\bPLAGUE\b", "EP10"),
    (r"YELLOW FEVER", "EP11"),
    (r"EBOLA|MARBURG|LASSA|CRIMEAN|RIFT VALLEY|HA?EMORRHAGIC FEVER", "EP12"),
    (r"SEVERE ACUTE RESPIRATORY INFECTION|\bSARI\b", "EP13"),
    (r"ADVERSE EVENTS? FOLLOWING IMMUNI[SZ]ATION|\bAEFI\b", "EP14"),
    (r"COVID", "EP18"),
    (r"(?<!PARA)INFLUENZA(?!E)|INFLUENZA[- ]LIKE|\bILI\b|ILLINESS|\bMPOX\b|MONKEYPOX|\bSARS\b|SEVERE ACUTE RESPIRATORY SYNDROME", "EP17"),
    (r"MALARIA DUE TO|CONFIRMED MALARIA|\bMALARIA\b", "EP01c"),
    (r"TYPHOID|PARATYPHOID|ENTERIC FEVER", "EP15"),

    # ------------------------------------------------ meningitis (EP08/CD10)
    (r"NEONATAL MENINGITIS|MENINGITIS (OF|IN) (THE )?NEWBORN", "ND05"),
    (r"BACTERIAL MENINGITIS|MENINGOCOCC|PNEUMOCOCCAL MENINGITIS|MENINGITIS DUE TO (STREPTOCOCC|HAEMOPHILUS|NEISSERIA|LISTERIA|STAPHYLOCOCC|OTHER BACTERIA)", "EP08"),
    (r"\bMENINGITIS\b|MENINGOENCEPHALITIS|CEREBRAL CRYPTOCOCCOSIS", "CD10"),

    # ------------------------------------------------- 1.3.3 neonatal
    # Neonatal sepsis and pneumonia are split on the form at seven days of age
    # (ND01/ND02, ND03/ND04) and outpatient bands stop at 28 days, so they stay
    # in All others until the extract carries age in days.
    (r"NEONATAL JAUNDICE|HYPERBILIRUBINA?EMIA.*(NEWBORN|NEONAT)|(NEWBORN|NEONAT).*(JAUNDICE|HYPERBILIRUBIN)|PHYSIOLOGICAL JAUNDICE", "ND06"),

    # ---------------------------------------- 1.3.2 other communicable
    (r"PERSISTENT DIARRH|CHRONIC DIARRH", "CD02"),
    (r"DIARRHOEA|DIARRHEA|GAS?T?RO[ -]?ENTERITIS|SALMONELLA ENTERITIS|INTESTINAL INFECTION", "CD01"),
    (r"URINARY TRACT INFECT|\bUTI\b|(?<!DACRYO)CYSTITIS|PYELONEPHRITIS|INFECTIONS OF GENITOURINARY TRACT IN PREGNAN", "CD07"),
    (r"PELVIC INFLAMMATOR|SALPINGITIS|OOPHORITIS|ENDOMETRITIS|TUBO-?OVARIAN ABSCESS", "CD17"),
    (r"SCHISTOSOM.*(HAEMATOBIUM|URINARY|GENITOURINARY)|URINARY SCHISTOSOM", "NT04"),
    (r"SCHISTOSOM.*(MANSONI|INTESTIN)|INTESTINAL SCHISTOSOM", "NT05"),
    (r"INTESTINAL WORM|HELMI?N?TH|ASCARI|HOOKWORM|ANCYLOSTOM|NECATOR|TAPEWORM|TAENIA|TRICHURI|STRONGYLOID|ENTEROBI|PINWORM|PARASITIC WORMS?|GIARDIA", "CD08"),
    (r"URETHRAL DISCHARGE|URETHRITIS", "CD03"),
    (r"GENITAL ULCER|CHANCROID|LYMPHOGRANULOMA VENEREUM|GENITAL HERPES|ANOGENITAL HERPES|HERPES SIMPLEX.*GENITAL", "CD04"),
    (r"CHLAMYDIA|GONORRH|GONOCOC|SYPHILIS|SEXUALLY TRANSMI|\bSTI\b|\bSTD\b|TRICHOMON|GENITAL WARTS|ANOGENITAL WARTS|CONDYLOMA", "CD06"),
    (r"SLEEPING SICKNESS|TRYPANOSOM", "CD16"),
    (r"BRUCELL", "CD18"),
    (r"SURGICAL SITE INFECTION|INFECTED (IMPLANT|SURGICAL WOUND|OPERATION WOUND)|WOUND INFECTION FOLLOWING (A )?PROCEDURE|POSTPROCEDURAL WOUND INFECTION|INFECTION FOLLOWING A PROCEDURE", "CD19"),
    (r"SEVERE PNEUMONIA", "CD13"),
    (r"NEONATAL PNEUMONIA|PNEUMONIA (OF|IN) (THE )?NEWBORN|CONGENITAL PNEUMONIA", "OP01"),
    (r"\bPNEUMONIA", "CD12"),
    # Acute bronchitis and bronchiolitis are coughs without pneumonia, not
    # chronic respiratory disease.
    (r"ACUTE BRONCHITIS|(?<!RESPIRATORY )BRONCHIOLITIS", "CD11"),
    (r"UPPER RESPIRATORY|ACUTE.*RESPIRATORY INFECT|COMMON COLD|\bCOLDS?\b|\bCOUGH\b|ACUTE NASOPHARYNGITIS", "CD11"),

    # -------------------------------------- 1.3.4 non-communicable, CV, EM
    (r"DIABETES MELLITUS|\bDIABETES\b|\bDIABETS\b|\bDIABETIS\b", "EM01"),
    (r"HYPERTENSIVE EMERGENCY", "RD14"),
    (r"HYPERTENSIVE URGENCY", "RD15"),
    (r"PULMONARY (ARTERIAL )?HYPERTENS", "CV07"),
    (r"INTRACRANIAL HYPERTENS", "NE15"),
    (r"OCULAR HYPERTENS", "EC25"),
    (r"PORTAL HYPERTENS", "OP01"),
    (r"HYPERTENS", "CV02"),
    (r"SICKLE CELL|SICKEL CELL", "NC01"),
    (r"THALASSA?EMIA|HA?EMOGLOBINOPATH|HA?EMOGLOBIN [CDE] DISEASE", "NC02"),
    (r"HA?EMOPHILIA", "NC05"),
    (r"DEEP VEIN THROMBOSIS|DEEP VENOUS THROMBOSIS|\bDVT\b", "NC06"),
    (r"\bEPILEPS", "MH33"),

    # ------------------------------------------------------ 1.3.7 eye
    # Before the neurological rules, so that optic neuritis stays with the eye.
    (r"OPHTHALMIA NEONATORUM|NEONATAL CONJUNCTIVITIS", "EC03"),
    (r"ALLERGIC CONJUNCTIVITIS|ALLERGIC CONJUCTIVITIS|VERNAL", "EC01"),
    # Jinja's dictionary spells this "BACTERIAL CONJUCTIVITIS", 44 cases in
    # July 2026, and the strict spelling sent every one of them to the general
    # eye line. The allergic rule already tolerated both spellings; this one did
    # not, which is the kind of asymmetry only a count exposes.
    (r"BACTERIAL CONJU[N]?CTIVITIS", "EC02"),
    (r"TRACHOMA", "EC09"),
    (r"XEROPHTHALMIA|VITAMIN A DEFICIENCY|BITOT", "EC10"),
    (r"FOREIGN BODY.*(CORNEA|\bEYE|CONJUNCTIVA|INTRAOCULAR|ORBIT)|INJURY (OF|TO) (THE )?(EYE|CONJUNCTIVA|CORNEA|ORBIT)|CORNEAL ABRASION|OCULAR TRAUMA|EYE INJURY|EYELID TRAUMA|HYPHA?EMA|CONTUSION OF (THE )?EYE|(BURN|CORROSION) OF (THE )?EYE|TRAUMATIC .*(ORBIT|\bEYE|OPTIC|MACULA|CORNEA|LENS|\bIRIS)|ORBITAL HA?EMORRHAGE", "EC11"),
    (r"DIABETIC RETINOPATHY|DIABETIC MACULA", "EC12"),
    (r"CORNEAL SCAR|CORNEAL OPACIT", "EC16"),
    (r"CORNEAL ULCER|KERATITIS", "EC04"),
    (r"\bCATARACT", "EC05"),
    (r"REFRACTIVE ERROR|DISORDERS? (OF|DUE).*REFRACT|MYOPIA|HYPERMETROPIA|HYPEROPIA|ASTIGMAT|PRESBYOPIA|ANISOMETROPIA", "EC07"),
    (r"\bGLAUCOMA", "EC08"),
    (r"MACULA|RETIN(A|AL|ITIS|OPATHY)|CHORIORETIN|CHOROID|VITREOUS", "EC13"),
    (r"UVEITIS|IRIDOCYCLITIS|\bIRITIS", "EC14"),
    (r"ENDOPHTHALMITIS", "EC15"),
    (r"STRABISMUS|SQUINT|ESOTROPIA|EXOTROPIA|HETEROTROPIA", "EC18"),
    (r"PTOSIS|CHALAZION|HORDEOLUM|\bSTYE\b|BLEPHARITIS|ENTROPION|ECTROPION|TRICHIASIS|EYELID|PRESEPTAL", "EC19"),
    (r"BLINDNESS", "EC24"),
    (r"CONJUNCTIVITIS|CONJUCTIVITIS", "EC25"),
    (r"DRY EYE|PTERYGIUM|PINGUECULA|\bEYES?\b|\bOPTIC\b|OCULAR|CONJUNCTIVA|PAPILLOEDEMA|LACRIMAL|DACRYO", "EC25"),

    # ---------------------------------------------- 1.3.8 mental health
    (r"INTELLECTUAL (DISABILIT|DEVELOPMENT)|MENTAL RETARDATION", "MH01"),
    (r"AUTIS", "MH02"),
    (r"ATTENTION DEFICIT|\bADHD\b|HYPERKINETIC", "MH03"),
    (r"SPECIFIC LEARNING|DEVELOPMENTAL LEARNING DISORDER|DYSLEXIA", "MH04"),
    (r"SCHIZOPHRENIFORM", "MH06"),
    (r"SCHIZOPHREN", "MH07"),
    (r"BIPOLAR|\bMANIA\b|MANIC EPISODE", "MH08"),
    (r"MAJOR DEPRESS|DEPRESSIVE|DEPRESSION", "MH09"),
    (r"SOCIAL ANXIETY|SOCIAL PHOBIA", "MH11"),
    (r"PHOBI", "MH10"),
    (r"\bPANIC", "MH12"),   # not TYMPANIC
    (r"ILLNESS ANXIETY|HYPOCHONDRI|HEALTH ANXIETY", "MH19"),
    (r"GENERAL, ?I?SED ANXIETY|GENERALIZED ANXIETY|GENERALISED ANXIETY", "MH13"),
    (r"OBSESSIVE", "MH14"),
    (r"ACUTE STRESS (DISORDER|REACTION)", "MH15"),
    (r"ADJUSTMENT DISORDER", "MH16"),
    (r"ANXIETY", "MH13"),
    (r"SOMATIC SYMPTOM|BODILY DISTRESS|SOMATI[SZ]ATION|SOMATOFORM", "MH18"),
    (r"EATING DISORDER|ANOREXIA NERVOSA|BULIMIA|BINGE EATING|\bPICA\b|AVOIDANT-RESTRICTIVE", "MH20"),
    (r"ENURESIS|ENCOPRESIS", "MH21"),
    (r"INSOMNIA", "MH22"),
    (r"SLEEP(?!ING SICKNESS)|NARCOLEPSY|HYPERSOMNOLENCE|PARASOMNIA", "MH23"),
    (r"ERECTILE|MALE SEXUAL AROUSAL", "MH24"),
    (r"CONDUCT[- ]DISSOCIAL|CONDUCT DISORDER|OPPOSITIONAL DEFIANT", "MH25"),
    (r"ALCOHOL INTOXICATION|DRUNKENNESS|EPISODE OF HARMFUL USE OF ALCOHOL|ACUTE ALCOHOL", "MH27"),
    (r"(DEMENTIA|AMNESTIC).*ALCOHOL|ALCOHOL.*(DEMENTIA|AMNESTIC|WERNICKE|KORSAKOFF)", "MH37"),
    # Alcohol harming another organ is a disease of that organ, not of use.
    (r"FETAL ALCOHOL", "OP01"),
    (r"ALCOHOL(IC|[- ]INDUCED| RELATED)? .*(CIRRHOSIS|FIBROSIS)", "LD01"),
    (r"ALCOHOL(IC|[- ]INDUCED| RELATED)? .*(FATTY LIVER|STEATOSIS)", "LD03"),
    (r"ALCOHOL(IC|[- ]INDUCED| RELATED)? .*(POLYNEUROPATHY|NEUROPATHY|MYOPATHY|CEREBELLAR)", "NE15"),
    (r"ALCOHOL(IC|[- ]INDUCED| RELATED)? .*CARDIOMYOPATHY", "CV07"),
    (r"ALCOHOL(IC|[- ]INDUCED| RELATED)? .*(PANCREATITIS|GASTRITIS)", "NC03"),
    (r"ALCOHOL(IC|[- ]INDUCED| RELATED)? .*(LIVER|HEPATITIS)", "OP01"),
    (r"ALCOHOL", "MH26"),
    (r"CANNAB", "MH28"),
    (r"TOBACCO|NICOTINE|SMOKING", "MH29"),
    (r"\bKHAT\b|CATHINONE|MIRAA", "MH30"),
    (r"GAMBLING", "MH42"),
    (r"GAMING DISORDER", "MH43"),
    (r"PSYCHOACTIVE|SUBSTANCE (USE|DEPENDENCE|ABUSE|WITHDRAWAL|INTOXICATION|INDUCED)|DRUG (USE|ABUSE|DEPENDENCE)|"
     r"(OPIOID|COCAINE|STIMULANT|SEDATIVE|HYPNOTIC|ANXIOLYTIC|HALLUCINOGEN|VOLATILE INHALANT|DISSOCIATIVE DRUG|MDMA|AMPHETAMINE).*(USE|DEPENDENCE|INTOXICATION|WITHDRAWAL|INDUCED)|"
     r"(USE OF|DEPENDENCE ON|INTOXICATION BY|WITHDRAWAL FROM).*(OPIOID|COCAINE|STIMULANT|SEDATIVE|HYPNOTIC|ANXIOLYTIC|HALLUCINOGEN|VOLATILE|DISSOCIATIVE|MDMA|AMPHETAMINE)", "MH31"),
    (r"DELIRIUM", "MH32"),
    (r"ALZHEIMER", "MH34"),
    (r"VASCULAR DEMENTIA|DEMENTIA DUE TO (CEREBROVASCULAR|STROKE)|MULTI-?INFARCT", "MH38"),
    (r"DEMENTIA", "MH39"),
    (r"ACUTE.*PSYCHOTIC|BRIEF PSYCHOTIC|PSYCHOSIS|PSYCHOTIC", "MH05"),
    (r"PERSONALITY", "MH40"),
    (r"CONVERSION|DISSOCIATIVE NEUROLOGICAL|FUNCTIONAL NEUROLOGICAL|PSYCHOGENIC NON-?EPILEPTIC", "MH41"),
    (r"SUICIDAL IDEATION", "OP01"),   # a thought, not an attempt
    (r"SUICID|SELF[- ]HARM|INTENTIONAL SELF|SELF-?INFLICTED|SELF-?POISONING|DELIBERATE SELF", "MH44"),
    # MH17 Post-Traumatic Stress Disorder is printed on the form, but DHIS2
    # attaches no element to it - only the retired MH17_2019 - so there is
    # nowhere to write it.
    (r"POST[- ]?TRAUMATIC STRESS|\bPTSD\b", "OP01"),

    # ---------------------------------------- 1.3.9 neurological disorders
    (r"PARKINSON", "NE03"),
    (r"AMYOTROPHIC|MOTOR NEU?RONE? DISEASE", "NE05"),
    (r"(APHASIA|DYSPHASIA).*(STROKE|CEREBROVASCULAR)", "NE01"),
    (r"DYSARTHRIA.*(STROKE|CEREBROVASCULAR)", "NE02"),
    (r"(SPEECH|LANGUAGE|APHASIA|DYSARTHRIA).*(HEAD INJUR|TRAUMATIC BRAIN)", "NE06"),
    (r"(?<!WITHOUT )\bCOMA\b|COMATOSE", "NE07"),
    (r"DOWN'?S? SYNDROME|TRISOMY 21", "NE08"),
    (r"CE[RL]EBRAL PALSY|\bCP\b|PERIODIC LIMB MOVEMENT|\bPLMD\b", "NE09"),
    (r"CHILD ABUSE|CHILD NEGLECT|CHILD MALTREATMENT|MALTREATMENT OF (A )?CHILD|NEGLECT OF (A )?CHILD", "NE10"),
    (r"LEARNING DISABILIT", "NE11"),
    (r"MENTAL (OR BEHAVIOURAL )?DISORDERS? (DUE TO|ASSOCIATED WITH) (DISORDERS|DISEASES|CONDITIONS)|SECONDARY (PSYCHOTIC|MOOD|ANXIETY) SYNDROME", "NE14"),
    # Stroke before the palsy rules: hemiplegia after a stroke is the stroke.
    (r"\bSTROKE|CEREBROVASCULAR|HEMIPLEGIA(?! DUE)|CEREBRAL INFARCTION|INTRACEREBRAL HA?EMORRHAGE", "CV01"),
    # Other neurological disorders. These were All others until November 2026
    # on the reasoning that the 2019 physiotherapy section had gone, which is
    # true, but it overlooked NE15 "Others" at the foot of section 1.3.9
    # Neurological Disorders. Peripheral neuropathy alone was 798 diagnoses
    # from July to November.
    (r"NEUROPATH|NEURALGIA|NEURITIS|RADICULOPATH|RADICULOPLEXO|BELL'?S? PALSY|FACIAL PALSY|FACIAL NERVE|MIGRAINE|HEADACHE|MYELOPATHY|(?<!OSTEO)MYELITIS|PARAPLEGIA|QUADRIPLEGIA|TETRAPLEGIA|SPINAL CORD|PARALYSIS|HYDROCEPHAL|ENCEPHALOPATHY|GUILLAIN|MYASTHENIA|TREMOR|DYSTONIA|ATAXIA|CARPAL TUNNEL", "NE15"),

    # --------------------------------------- 1.3.10 chronic respiratory
    (r"\bASTHMA", "CR01"),
    (r"COPD|CHRONIC OBSTRUCTIVE|EMPHYSEMA", "CR02"),
    (r"CHRONIC BRONCHITIS|BRONCHIECTASIS|PULMONARY FIBROSIS|INTERSTITIAL LUNG|PNEUMOCONIOSIS|BRONCHITIS|ALLERGIC AIRWAY", "CR03"),

    # ---------------------------------------------------- 1.3.5 oral
    (r"PULPITIS|DENTAL CARIES|\bCARIES\b|TOOTH|RETAINED DENTAL|PULP (ABSCESS|NECROSIS|POLYP|DEGENERATION)|NECROSIS OF PULP|PERIAPICAL|APICAL PERIODONTITIS|DISEASES OF PULP", "OD01"),
    (r"GINGIVITIS|GINGIVAL|PERICORONITIS", "OD02"),
    (r"PERIODONT|STOMATITIS|ORAL (CANDID|CANDIASIS|THRUSH|ULCER|MUCOS|LESION)|SIALADENITIS|SALIVARY|TEMPOROMANDIBULAR|ALVEOLITIS OF JAW|DRY SOCKET|IMPACTED TEETH|TEETHING|TONGUE[- ]TIE|ANKYLOGLOSSIA|MALOCCLUSION|CYSTS? OF ORAL|APHTHOUS|GLOSSITIS|\bEPULIS\b|LEUKOPLAKIA", "OD04"),

    # --------------------------------------------------- 1.3.6 ENT
    (r"SINUSITIS", "EN05"),
    # Order matters here: "hypertrophy of tonsils with hypertrophy of adenoids"
    # is one of Jinja's commonest ENT entries and the form has a line for each.
    # The first condition named wins, which is the convention a records officer
    # follows on paper.
    (r"TONSILLAR HYPERTROPH|HYPERTROPHY OF TONSIL", "EN14"),
    (r"ADENOID", "EN07"),
    (r"TONSILLITIS|PERITONSILLAR", "EN13"),
    (r"MASTOID ABSCESS|SUBPERIOSTEAL ABSCESS.*MASTOID", "EN11"),
    (r"MASTOIDITIS", "EN02"),
    (r"OTITIS MEDIA", "EN01"),
    # Malignant otitis externa is an infection, not a cancer.
    (r"OTITIS EXTERNA|OTOMYCOSIS|ABSCESS OF EXTERNAL EAR|EXTERNAL EAR.*(INFECT|CELLULITIS|FURUNC)", "EN10"),
    (r"PRE-?AURICULAR", "EN09"),
    (r"FOREIGN BODY (IN|ON) (THE )?(EAR|NOSE|NASAL|THROAT|PHARYNX|LARYNX|OESOPHAG|ESOPHAG|BRONCH|AIRWAY|RESPIRATORY|ALIMENTARY|DIGESTIVE)", "EN08"),
    (r"HEARING LOSS|DEAFNESS|HEARING IMPAIRMENT|PRESBYCUSIS", "EN03"),
    (r"VERTIGO|LABYRINTHITIS|MENIERE|VESTIBULAR", "EN12"),
    (r"TINNITUS", "EN15"),
    (r"EPISTAXIS", "EN06"),
    (r"IMPACTED CERUMEN|CERUMEN|EAR WAX|COMPACTED WAX", "EN17"),
    (r"RHINITIS", "EN04"),
    (r"PHARYNGITIS|LARYNGITIS|SORE THROAT|EUSTACHIAN|\bEAR\b|NASAL POLYP|DEVIATED (NASAL )?SEPTUM|SEPTAL DEVIATION|HOARSENESS", "EN17"),

    # --------------------------------------------- 1.3.15 cardiovascular
    # Myocardial infarction before the septal defect rule: ICD-11 BA60.3 is a
    # ventricular septal defect complicating an infarction, not a congenital one.
    (r"MYOCARDIAL INFARCTION|ISCHA?EMIC HEART|CORONARY|ANGINA", "CV04"),
    (r"HEART FAILURE|CARDIAC FAILURE|CONGESTIVE CARDIAC", "CV03"),
    (r"RHEUMATIC (HEART|MITRAL|AORTIC|TRICUSPID|VALV)|ACUTE RHEUMATIC FEVER WITH HEART", "CV05"),
    # Congenital heart disease was All others until November 2026, caught by a
    # catch-all for congenital conditions written for the retired PT15 line.
    # The form has a line for it.
    (r"CONGENITAL HEART|SEPTAL DEFECT|(TRICUSPID|PULMONARY|MITRAL|AORTIC) (VALVE )?ATRESIA|HYPOPLASTIC LEFT HEART|PATENT DUCTUS|TETRALOGY|TRUNCUS ARTERIOSUS|TRANSPOSITION OF THE GREAT|COARCTATION", "CV06"),
    (r"CARDIOMYOPATHY|ARRHYTHMIA|ATRIAL FIBRILLATION|TACHYCARDIA|BRADYCARDIA|HEART BLOCK|PERICARD|MYOCARDITIS|ENDOCARDITIS|VALVULAR|VALVE (DISEASE|DISORDER)|MITRAL|AORTIC (STENOSIS|REGURG|ANEURYSM)|VARICOSE|PERIPHERAL (ARTERIAL|VASCULAR)", "CV07"),

    # ----------------------------------------------- 1.3.16 renal
    (r"CHRONIC (KIDNEY|RENAL)|END[- ]STAGE (KIDNEY|RENAL)", "OP01"),   # no CKD line
    (r"ACUTE KIDNEY|KIDNEY INJURY|ACUTE RENAL FAILURE|ACUTE KIDNEY FAILURE|CONGENITAL RENAL FAILURE|POSTPARTUM ACUTE RENAL|RENAL FAILURE", "RD01"),
    (r"GLOMERULONEPHRITIS|NEPHRITIC SYNDROME", "RD02"),
    (r"NEPHROTIC", "RD03"),
    (r"AUTOSOMAL DOMINANT POLYCYSTIC|ADULT POLYCYSTIC", "RD04"),
    (r"AUTOSOMAL RECESSIVE POLYCYSTIC|INFANTILE POLYCYSTIC", "RD05"),
    (r"RENAL CYST|CYST OF KIDNEY", "RD06"),
    (r"OBSTRUCTIVE ((AND|OR) REFLUX )?(URO|NEPHRO)PATHY|HYDRONEPHROSIS|URETERIC OBSTRUCTION", "RD10"),

    # ------------------------------------------------- 1.3.17 liver
    (r"LIVER ABSC|HEPATIC ABSC|AMOEBIC LIVER", "LD02"),
    (r"CIRRHOSIS|HEPATIC FIBROSIS", "LD01"),
    (r"FATTY LIVER|HEPATIC STEATOSIS|STEATOHEPATITIS|\bNAFLD\b|\bNASH\b", "LD03"),
    (r"DRUG[- ]INDUCED (OR TOXIC )?LIVER|DRUG[- ]INDUCED HEPATITIS|TOXIC LIVER|HERBAL.*(LIVER|HEPAT)", "LD04"),
    (r"CHOLELITHIASIS|GALL ?STONE|CHOLEDOCHOLITHIASIS|CALCULUS OF (THE )?GALL", "LD05"),
    (r"HEPATITIS A\b", "LD06"),
    (r"HEPATITIS B\b", "LD07"),
    (r"HEPATITIS C\b", "LD08"),
    (r"HEPATITIS D\b|HEPATITIS DELTA", "LD09"),
    (r"HEPATITIS E\b", "LD10"),

    # ------------------------------------------ 1.3.18 endocrine, metabolic
    (r"THYROID|GOITRE|GOITER|THYROTOXICOSIS|GRAVES", "EM02"),
    (r"HORMONAL (IM|IN)BALANCE|ADRENAL|CUSHING|PITUITARY|ACROMEGALY|HYPOGLYCA?EMIA|HYPERLIPID|DYSLIPID|HYPERCHOLESTEROL|OBESITY|METABOLIC SYNDROME|HYPERURICA?EMIA|HYPOKALA?EMIA|HYPONATRA?EMIA|HYPERKALA?EMIA|HYPERCALCA?EMIA|HYPOCALCA?EMIA|PROLACTIN|ENDOCRINE", "EM03"),

    # -------------------------------------------------- 1.3.19 injuries
    (r"SNAKE ?BITE|SNAKE VENOM|VENOMOUS SNAKE", "IN05"),
    (r"INSECT BITE|INSECT STING|BEE STING|WASP|SCORPION|SPIDER BITE", "IN06"),
    (r"MONKEY BITE|WILD ANIMAL|HIPPO|CROCODILE|BITTEN BY (A )?MONKEY", "IN04b"),
    (r"ANIMAL BITE|DOG BITE|BITTEN BY (A )?DOG|CAT BITE", "IN04a"),
    (r"FRACTURE OF (THE )?(MANDIBLE|MAXILLA|ZYGOMA|JAW|MALAR)|JAW (INJURY|FRACTURE|DISLOCATION)|DISLOCATION OF (THE )?JAW|MANDIBULAR FRACTURE|MAXILLARY FRACTURE", "IN01"),
    # A muscle strain is a musculoskeletal disorder in ICD-11 (FB32.5), and it
    # was deliberately All others before November 2026; injuries proper follow.
    (r"MUSCLE (STRAIN|SPRAIN)", "OP01"),
    (r"FRACTURE|DISLOCATION|SPRAIN|INJURY|INJURIES|\bTRAUMA\b|TRAUMATIC|LACERATION|CONTUSION|\bBRUISE|\bBURNS?\b|SCALD|CONCUSSION|CRUSH|AMPUTATION|HUMAN BITE|ASSAULT|ASSUALT|ROAD TRAFFIC|OPEN WOUND", "IN03"),

    # ------------------------------------------------------ the rest
    # Any other condition of the newborn. Neonatal sepsis and pneumonia have
    # lines of their own that split at seven days, so they are not "other";
    # they wait in All others with the rest of the 0-7/8-28 question.
    (r"NEONATAL SEPSIS|SEPSIS OF (THE )?NEWBORN|BACTERIAL SEPSIS OF NEWBORN", "OP01"),
    (r"\bNEWBORN\b|\bNEONATAL\b", "ND07"),
    (r"GASTRITIS|PEPTIC ULCER|GASTRIC ULCER|DUODENAL ULCER|DUODENITIS|DYSPEPSIA|GASTRO-?INTESTINAL|GASTRO-?OESOPHAGEAL|\bGORD\b|\bGERD\b|ACID REFLUX|HA?EMORRHOID|ANAL FISSURE|ANAL FISTULA|\bHERNIA\b|CONSTIPATION|APPENDICITIS|IRRITABLE BOWEL|COLITIS|PANCREATITIS|INTESTINAL OBSTRUCTION|OESOPHAGITIS|ESOPHAGITIS", "NC03"),
    (r"FILARIA.*HYDROCELE|HYDROCELE.*FILARIA", "NT02"),
    (r"LYMPHATIC FILARIASIS|FILARIA.*(LYMPH|ELEPHANT)|ELEPHANTIASIS", "NT03"),
    (r"LEISHMANIA|KALA[- ]?AZAR", "NT01"),
    (r"ONCHOCERC|RIVER BLINDNESS", "NT06"),
    (r"EC[E]?ZEMA|\bSKIN\b|DERMATITIS|DERMATOS|TINEA|SCABIES|FUNGAL INFECTION|IMPE?I?TIGO|IMPITIGO|CELLULITIS|FURUNC|CARBUNC|\bBOILS?\b|PITYRIASIS|URTICARIA|PRURIT[UI]S|\bACNE\b|VITILIGO|ALOPECIA|PSORIASIS|KELOID|\bWARTS?\b|MOLL[UE]SCUM|FOLLICULITIS|HYPERH[IY]?DROSIS|INTERTRIGO|PARONYCHIA|ONYCHOMYCOSIS|LICHEN|CUTANEOUS|STRETCH MARKS|STRIAE|HYPERPIGMENT|MELASMA|XEROSIS", "CD14"),
    # The musculoskeletal conditions below have NO line on the current 105:01
    # form. They had one on the 2019 form - PT02 Joint dysfunction, PT15
    # Congenital abnormalities, PT16 Spine disorders - and those elements are
    # still attached to the data set, so writing to them succeeds and DHIS2
    # stores the figure. Nobody sees it: the form the Ministry reads no longer
    # has the row. In July 2026 that silently hid 717 conditions, 7.2 per cent
    # of everything Jinja recorded. All others is a worse answer clinically and
    # a better one honestly - the case is counted on a line a person can read.
    (r"LUMBAGO|LOW BACK PAIN|BACK PAIN|SCIATICA|SPONDYL", "OP01"),
    (r"MYALGIA|SOFT TISSUE|OSTEOARTHRIT|\bJOINT\b|ARTHRITIS", "OP01"),
    (r"CLUBFOOT|CONGENITAL|BIRTH DEFECT", "OP01"),
    # NC02 on the current form is "Other Haemoglobinopathies", not the 2019
    # form's "Other types of Anaemia". The code was reused for a different
    # condition, so anaemia has no line of its own any more - in or out of
    # pregnancy. (MC03 is malaria in pregnancy; it was wrongly given anaemia
    # complicating pregnancy until November 2026.)
    (r"ANAEMIA|ANEMIA", "OP01"),
    (r"BACTERAEMIA|SEPSIS|SEPTICAEMIA|SEPTICEMIA", "OP01"),
]

# --- ICD-11 block fallbacks ---------------------------------------------------
# For a genuine ICD-11 stem the name rules above did not recognise, the code's
# own place in the classification decides - but only where the form has an
# "other" line for the whole block, so nothing is forced onto a specific
# condition it is not. Order matters: the first prefix that matches wins.
#
# These apply to codes, never to free text, and never to Jinja's local codes
# (P1234, SM234, 567, ORTH033 ...), which do not have the ICD-11 shape.
ICD11_BLOCK_RULES = [
    ("9", "EC25"),                                    # ch. 9, visual system
    ("AA", "EN17"), ("AB", "EN17"), ("AC", "EN17"),   # ch. 10, ear
    ("CA0", "EN17"),            # upper respiratory tract: nose, sinus, throat
    ("DA0", "OD04"),            # oral cavity, teeth and jaws
    ("6A0", "MH45"),            # neurodevelopmental: other childhood mental
    ("6", "MH46"),              # ch. 6, mental and behavioural: other adult
    ("7A", "MH23"),             # sleep-wake disorders
    ("8", "NE15"),              # ch. 8, nervous system: neurological, others
    ("E", "CD14"),              # ch. 14, skin
    ("1B7", "CD14"),            # pyogenic bacterial infections of the skin
    ("1A0", "CD01"), ("1A2", "CD01"), ("1A40", "CD01"),   # bacterial and viral intestinal infections
    ("1F28", "CD14"), ("1F2D", "CD14"),   # dermatophytosis, pityriasis versicolor
    ("K", "ND07"),              # ch. 19, perinatal and neonatal
    ("BA", "CV07"), ("BB", "CV07"), ("BC", "CV07"),   # heart
    ("5A", "EM03"), ("5C", "EM03"),                   # endocrine, metabolic
    # Digestive system outside the mouth, liver, gall bladder and pancreas.
    ("DA2", "NC03"), ("DA4", "NC03"), ("DA5", "NC03"), ("DA6", "NC03"),
    ("DA7", "NC03"), ("DA8", "NC03"), ("DA9", "NC03"), ("DB1", "NC03"),
    ("DB2", "NC03"), ("DB3", "NC03"), ("DB5", "NC03"), ("DB6", "NC03"),
    ("DB7", "NC03"), ("DB8", "NC03"), ("DD", "NC03"), ("DE", "NC03"),
    ("N", "IN03"),              # ch. 22, injury
]

# The shape of a genuine ICD-11 MMS code: a four-character stem whose second
# character is a letter and third a digit, then an optional extension. The
# letters I and O are not used in ICD-11 codes.
ICD11_SHAPE = re.compile(r"^[0-9A-HJ-NP-Z][A-HJ-NP-Z][0-9][0-9A-HJ-NP-Z](\.[0-9A-HJ-NP-Z]{1,2})?$")

# Chapters that hold no diseases: 24 factors influencing health status (Q),
# 26 traditional medicine (S), V functioning and X extension codes. Chapter 25
# (R) is NOT among them: it is where ICD-11 put Covid-19 (RA01). A genuine
# code from one of these chapters is never a condition line, whatever disease
# its name mentions.
NON_CONDITION_CHAPTERS = ("Q", "S", "V", "X")
# The one exception the form needs: ICD-11 moved acute stress reaction out of
# the mental disorders chapter and into chapter 24 (QE84), but the form still
# has MH15 Acute Stress Disorder. Its name decides it.
CONDITIONS_OUTSIDE_DISEASE_CHAPTERS = ("QE84",)

_PRE_POLICY = [(re.compile(p), c) for p, c in PRE_POLICY_RULES]
_POLICY = [(re.compile(p), c) for p, c in POLICY_RULES]
_NOT_A_CONDITION = re.compile("|".join(f"(?:{p})" for p in NOT_A_CONDITION))
_EMR = [(re.compile(p), c) for p, c in EMR_RULES]


def classify_name(name: str):
    """The HMIS 105 code a disease NAME implies, or None when no rule speaks.

    'OP01' is a real answer - a rule decided the condition has no line of its
    own - and is distinct from None, which means nothing was recognised."""
    upper = re.sub(r"\s+", " ", str(name or "")).strip().upper()
    if not upper:
        return None
    hit = _classify_upper(upper)
    # ClinicMaster's legacy ICD-10 entries carry a trailing X - "Bacterial
    # MeningitisX", "BLUNT CHEST TRAUMAX" - which defeats a rule that wants the
    # word to end there. A second look without it costs nothing; it is only a
    # second look, so "PHARYNX" and "THORAX" are still read whole first.
    if hit is None and upper.endswith("X"):
        hit = _classify_upper(upper[:-1])
    return hit


def _classify_upper(upper: str):
    for rx, code in _PRE_POLICY:
        if rx.search(upper):
            return code
    for rx, code in _POLICY:
        if rx.search(upper):
            return code
    if _NOT_A_CONDITION.search(upper):
        return "OP01"
    for rx, code in _EMR:
        if rx.search(upper):
            return code
    return None


def classify_code(code: str):
    """The HMIS 105 "other" line a genuine ICD-11 code's block implies, or None."""
    key = normalise_code(code)
    if not ICD11_SHAPE.match(key):
        return None
    for prefix, hmis in ICD11_BLOCK_RULES:
        if key.startswith(prefix):
            return hmis
    return None


def classify(code: str, name: str):
    """What one ClinicMaster dictionary entry should be reported as, or None.

    A genuine ICD-11 code from a chapter that holds no diseases is never a
    condition, whatever its name mentions. Otherwise the name decides when a
    rule recognises it, and failing that the code's block may imply an
    "other" line. None means All others."""
    key = normalise_code(code)
    if (ICD11_SHAPE.match(key) and key[0] in NON_CONDITION_CHAPTERS
            and not key.startswith(CONDITIONS_OUTSIDE_DISEASE_CHAPTERS)):
        return "OP01"
    by_name = classify_name(name)
    if by_name is not None:
        return by_name
    return classify_code(key)


# ------------------------------------------------- elements the form dropped
# Nine elements received July 2026's data and appear nowhere on the current
# 105:01 form. Five are the 2019 physiotherapy section; four are _2019 variants
# whose codes the current form has REUSED for something else, which is the part
# that makes this worse than a blank row:
#
#     EC04_2019  Other Forms of Conjunctivitis   EC04 now: Corneal Ulcers/Keratitis
#     EC25_2019  Other Eye Disorders             EC25 now: Other eye conditions
#     MH17_2019  Substance (Drug) use Disorder   MH17 now: Post-Traumatic Stress Disorder
#     NC02_2019  Other types of Anaemia          NC02 now: Other Haemoglobinopathies
#
# A stale generated table, an old spreadsheet, or a records officer typing a
# code they learned in 2019 all arrive here. Translating on the way out means
# one table to review rather than a rule to remember in three places. Only two
# of the nine have a true equivalent on the current form; the rest become All
# others, which is a real line the Ministry reads.
RETIRED_TO_CURRENT = {
    "EC04_2019": "EC25",   # unspecified conjunctivitis: nearest current line
    "EC25_2019": "EC25",   # same condition, current element
    "MH17_2019": "MH31",   # Other Substance Use Disorders
    "NC02_2019": "OP01",   # no anaemia line on the current form
    "PT02": "OP01", "PT06": "OP01", "PT09": "OP01",
    "PT15": "OP01", "PT16": "OP01",
}


def current_code(code):
    """The current-form element for a code, translating retired ones."""
    return RETIRED_TO_CURRENT.get(code, code)


def _looks_like_code(token: str, code_index) -> bool:
    return re.sub(r"\s+", "", token) in code_index


_ICD11 = None


def icd11_map() -> dict:
    """ClinicMaster ICD-11 disease code -> HMIS 105 code.

    Generated by scripts/build_icd11_map.py from the hospital's own Diseases
    table, so it reflects what Jinja records rather than a textbook. A code
    absent from the table compiles to OP01 All others, which is a real HMIS line
    and an honest answer: the condition was seen and counted, but not against a
    line of its own.

    Missing file is not fatal. Everything falls to All others, the figures are
    incomplete rather than wrong, and that is the safer failure - the collision
    this table exists to prevent produced figures that were confidently wrong."""
    global _ICD11
    if _ICD11 is not None:
        return _ICD11
    import json
    import os
    path = os.path.join(os.path.dirname(__file__), "icd11_hmis_map.json")
    try:
        with open(path) as fh:
            _ICD11 = json.load(fh).get("map", {})
    except (OSError, ValueError):
        _ICD11 = {}
    return _ICD11


def normalise_code(code: str) -> str:
    """One normal form for a ClinicMaster disease code, used when the table is
    BUILT and when it is READ.

    Both sides matter. The table was first built from the dictionary verbatim
    and read back upper-cased, so 'k8956' (Upper respiratory tract infection,
    123 cases in July 2026) and 'nr302' (Tinea pedis) never matched and were
    reported as All others. Jinja's dictionary carries fifteen lower-case codes
    and eighteen containing a space - 'DO 970' is vaginal candidiasis - because
    local codes are typed by hand alongside the real ICD-11 stems."""
    return re.sub(r"\s+", "", str(code or "")).upper()


def icd11_to_hmis(code: str):
    """The HMIS 105 code for a ClinicMaster disease code, or None."""
    key = normalise_code(code)
    hit = icd11_map().get(key) if key else None
    return current_code(hit) if hit else None


def map_diagnosis(raw: str, code_index, source: str = "emr"):
    """Translate a raw diagnosis into an HMIS 105 code.

    `source` says which namespace `raw` belongs to, and it is not optional
    thinking. Read the warning below before changing it.

    - "emr":   free text, or an HMIS 105 code a records officer typed. An exact
               match against the HMIS index is honoured.
    - "icd11": a ClinicMaster Diseases.DiseaseCode. NEVER matched against the
               HMIS index by identity, because the two namespaces collide.

    Multi-diagnosis cells ('A, B') are split; the first segment that maps wins.
    Policy rules (HIV/TB) are checked first so they are handled deliberately.
    Unmapped-but-non-empty diagnoses return 'OP01' (All others). Empty input
    returns '' and the caller treats it as missing.

    ================================================================
    WHY `source` EXISTS: THE COLLISION OF 3 SEPTEMBER 2026
    ================================================================
    ICD-11 stems and HMIS 105 codes have the same shape - two letters and two
    digits - and they overlap. Until this was found, a ClinicMaster disease code
    was looked up directly in the HMIS index, and July 2026 compiled as:

        ClinicMaster DiseaseCode        reported to DHIS2 as
        CA01 Acute sinusitis        ->  105-CA01. Cervical Cancer
        CA02 Acute pharyngitis      ->  105-CA02. Prostate Cancer
        CA03 Acute tonsillitis      ->  105-CA03. Breast Cancer
        CA04 Acute laryngopharyngitis-> 105-CA04. Lung Cancer
        CA07 Acute URTI             ->  105-CA07. Colorectal Cancer
        NE10 Burns, multiple regions->  105-NE10. Child abuse and Neglect

    Thirty-three cancers and two child-protection cases, none of which existed.
    It surfaced only because the age and sex distribution was absurd - prostate
    cancer in a four-year-old girl, breast cancer in boys of five to nine. Had
    the colliding pairs been clinically plausible, this would have gone to the
    Ministry unnoticed and stayed in the national figures.

    The two namespaces cannot be told apart by looking at a code. Only the
    caller knows where its diagnoses came from, so only the caller can say.
    """
    if raw is None:
        return ""
    raw = str(raw).strip()
    if not raw:
        return ""

    # An ICD-11 code is never an HMIS code, however much it looks like one.
    allow_identity = source != "icd11"

    if allow_identity and _looks_like_code(raw, code_index):
        return current_code(re.sub(r"\s+", "", raw))

    if source == "icd11":
        mapped = icd11_to_hmis(raw)
        return mapped or "OP01"

    segments = [s.strip() for s in raw.split(",") if s.strip()] or [raw]
    for seg in segments:
        u = seg.upper()
        if _looks_like_code(seg, code_index):
            return current_code(re.sub(r"\s+", "", seg))
        hit = classify_name(u)
        if hit:
            return current_code(hit)
    return "OP01"
