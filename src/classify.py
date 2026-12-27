"""Regex and keyword classifiers used in cleaning (rules C-05, C-06, C-07, C-08).

Everything here is plain Python + `re`, so each function can be tested on its own.
"""
from __future__ import annotations

import math
import re

# --------------------------------------------------------------------------
# C-05  Phase standardisation
# --------------------------------------------------------------------------
_ROMAN = {"IV": "4", "III": "3", "II": "2", "I": "1"}
IN_SCOPE_PHASES = ("PHASE2", "PHASE2_3", "PHASE3")


def standardize_phase(raw) -> str | None:
    """Map any spelling of a phase to PHASE2, PHASE2_3 or PHASE3.

    'Phase 2', 'Phase II', 'phase-2', 'PHASE2'        -> PHASE2
    'Phase 2/3', 'Phase II/III', 'PHASE2|PHASE3'      -> PHASE2_3
    'Phase 3', 'Phase III', 'PHASE3'                  -> PHASE3
    anything containing phase 0/1/4 (e.g. PHASE1|PHASE2) -> OUT_OF_SCOPE
    nothing recognisable (e.g. 'NA', blank)           -> None  (logged by the caller)
    """
    if raw is None or (isinstance(raw, float) and math.isnan(raw)):
        return None
    s = str(raw).upper()
    s = re.sub(r"EARLY[\s_\-]*PHASE[\s_\-]*1", "PHASE0", s)   # early phase 1 -> out of scope
    s = re.sub(r"[_\-|,/&]+", " ", s)                          # separators -> space
    s = re.sub(r"\b(IV|III|II|I)\b", lambda m: _ROMAN[m.group(1)], s)  # roman -> digit
    digits = set(re.findall(r"\d", s))
    if not digits:
        return None
    if digits - {"2", "3"}:
        return "OUT_OF_SCOPE"
    if digits == {"2", "3"}:
        return "PHASE2_3"
    return "PHASE3" if digits == {"3"} else "PHASE2"


# --------------------------------------------------------------------------
# C-06  Condition cleaning
# --------------------------------------------------------------------------
def clean_condition(raw) -> str | None:
    """Lower-case, remove punctuation, collapse whitespace."""
    if raw is None or (isinstance(raw, float) and math.isnan(raw)):
        return None
    s = str(raw).lower()
    s = re.sub(r"[^\w\s]|_", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s or None


def split_conditions(raw) -> list[str]:
    """Split a multi-condition string on '|' or '│' and clean each piece.
    (Commas are NOT split - see assumptions_log A-06.)"""
    if raw is None or (isinstance(raw, float) and math.isnan(raw)):
        return []
    parts = re.split(r"[|│]", str(raw))
    out = []
    for p in parts:
        c = clean_condition(p)
        if c and c not in out:
            out.append(c)
    return out


# --------------------------------------------------------------------------
# C-07  Therapeutic-area keyword dictionary
# --------------------------------------------------------------------------
# Order matters: the FIRST area whose pattern matches wins. Oncology is first
# so that "lung cancer" is Oncology, not Respiratory. Patterns are regexes;
# most are word-start stems ("cardi" matches cardiac, cardiology ...).
THERAPEUTIC_AREAS: dict[str, list[str]] = {
    "Oncology": [r"cancer", r"tumou?r", r"carcinom", r"lymphom", r"leuk[a]?emi", r"melanom",
                 r"neoplas", r"sarcom", r"myelom", r"gliom", r"glioblastom", r"metasta",
                 r"malignan", r"\bonco", r"blastom", r"myelodysplas", r"mesotheliom"],
    "Infectious Disease": [r"infect", r"virus", r"viral", r"\bhiv\b", r"\baids\b", r"hepatitis",
                           r"covid", r"sars", r"influenza", r"tubercul", r"malaria", r"sepsis",
                           r"bacter", r"fung", r"pneumonia", r"herpes", r"cytomegalovirus",
                           r"\bcmv\b", r"vaccin", r"papilloma", r"\bhpv\b", r"clostridi",
                           r"candid", r"syphilis", r"gonorrh", r"chlamydia", r"ebola", r"zika",
                           r"dengue", r"respiratory syncytial", r"\brsv\b", r"parasit",
                           r"helminth", r"cholera", r"typhoid", r"meningitis", r"cellulitis",
                           r"osteomyelitis", r"hemorrhagic fever"],
    "Cardiovascular": [r"heart", r"cardi", r"hypertens", r"coronary", r"myocardi", r"atrial",
                       r"angina", r"arrhythm", r"thromboemb", r"thrombosis", r"embol",
                       r"atheroscl", r"hypercholesterol", r"dyslipid", r"hyperlipid",
                       r"aneurysm", r"peripheral arter", r"peripheral vascular", r"hypotension",
                       r"cardiovascular", r"vascular disease", r"vasculitis"],
    "Neurology": [r"alzheimer", r"parkinson", r"epilep", r"seizure", r"multiple sclerosis",
                  r"migraine", r"stroke", r"neuropath", r"dementia", r"amyotrophic",
                  r"huntington", r"neuralgia", r"headache", r"spinal cord", r"cerebral",
                  r"brain", r"myasthenia", r"neuromyelitis", r"dystonia", r"tremor",
                  r"restless leg", r"narcolep", r"concussion", r"nervous system", r"neurolog",
                  r"spinal muscular", r"duchenne", r"ataxia", r"cognitive"],
    "Psychiatry": [r"depress", r"schizophren", r"bipolar", r"anxiety", r"psych",
                   r"\badhd\b", r"attention deficit", r"autis", r"\bptsd\b",
                   r"post ?traumatic stress", r"obsessive", r"substance", r"alcohol",
                   r"opioid use", r"addiction", r"dependence", r"smoking", r"nicotine",
                   r"tobacco", r"cocaine", r"mental", r"insomnia", r"sleep", r"mood"],
    "Endocrine/Metabolic": [r"diabet", r"obes", r"thyroid", r"metabol", r"growth hormone",
                            r"adrenal", r"cushing", r"acromegal", r"hypoglyc", r"insulin",
                            r"hypogonad", r"testosterone", r"overweight", r"malnutrition",
                            r"vitamin d", r"endocrine", r"hyperkal", r"hyperphosphat",
                            r"phenylketon", r"lysosomal", r"fabry", r"gaucher", r"pompe"],
    "Gastroenterology/Hepatology": [r"crohn", r"colitis", r"inflammatory bowel", r"\bibs\b",
                                    r"irritable bowel", r"gastr", r"liver", r"hepat", r"cirrho",
                                    r"\bnash\b", r"steatohepat", r"fatty liver", r"pancrea",
                                    r"celiac", r"coeliac", r"constipation", r"diarrh",
                                    r"\bgerd\b", r"reflux", r"ulcer", r"esophag", r"bowel",
                                    r"dyspepsia", r"digestive", r"nausea", r"vomiting",
                                    r"cholangitis", r"biliary"],
    "Immunology/Rheumatology": [r"rheumat", r"lupus", r"sj[oö]gren", r"spondyl", r"psoriatic",
                                r"autoimmun", r"scleroderma", r"systemic sclerosis",
                                r"transplant", r"graft", r"allerg", r"anaphyla", r"urticaria",
                                r"eosinophil", r"immunodef", r"immune system", r"sarcoidosis"],
    "Respiratory": [r"asthma", r"\bcopd\b", r"chronic obstructive", r"pulmon", r"lung",
                    r"bronch", r"respirat", r"cystic fibrosis", r"emphysema", r"apn[o]?ea",
                    r"rhinitis", r"cough", r"airway"],
    "Dermatology": [r"dermat", r"eczema", r"psoria", r"acne", r"rosacea", r"alopecia",
                    r"vitiligo", r"hidraden", r"prurit", r"\bskin", r"wound", r"burn",
                    r"scar", r"hyperhidrosis", r"connective tissue"],
    "Hematology": [r"an[a]?emi", r"hemophil", r"haemophil", r"thalassemi", r"sickle",
                   r"thrombocytopeni", r"neutropeni", r"hemolytic", r"coagulopath",
                   r"hemic and lymphatic", r"bleeding", r"hemorrhage", r"iron deficiency"],
    "Nephrology/Urology": [r"kidney", r"renal", r"nephr", r"dialysis", r"urinary", r"bladder",
                           r"prostat", r"incontinence", r"erectile", r"urolog", r"urogenital",
                           r"hemodialysis"],
    "Musculoskeletal": [r"osteoarth", r"osteopor", r"arthrit", r"fracture", r"\bbone",
                        r"muscul", r"sarcopen", r"tendin", r"fibromyalg", r"gout", r"joint",
                        r"arthroplast", r"knee", r"\bhip\b", r"back pain", r"spine"],
    "Ophthalmology": [r"\beye", r"macular", r"retin", r"glaucoma", r"ocular", r"cataract",
                      r"uveitis", r"myopia", r"conjunctiv", r"ophthalm", r"keratit", r"visual"],
    "Women's Health/Reproductive": [r"pregnan", r"preeclampsia", r"preterm", r"labou?r",
                                    r"endometri", r"contracept", r"menopaus", r"ovar",
                                    r"infertil", r"uterine", r"fibroid", r"vagin", r"postpartum",
                                    r"c[a]?esarean", r"polycystic", r"dysmenorrh", r"menstrua",
                                    r"neonat", r"obstetric", r"gestation", r"lactation"],
    "Pain/Anesthesia": [r"\bpain", r"analges", r"an[a]?esthe", r"postoperative", r"surgery",
                        r"surgical", r"nerve block", r"sedation", r"opioid"],
    "ENT/Dental": [r"hearing", r"tinnitus", r"sinusitis", r"otitis", r"tonsil", r"dental",
                   r"caries", r"periodont", r"oral ", r"nasal polyp", r"laryn"],
}
_TA_COMPILED = [(area, re.compile("|".join(pats), re.IGNORECASE))
                for area, pats in THERAPEUTIC_AREAS.items()]
OTHER_AREA = "Other"


def map_therapeutic_area(text) -> str:
    """Return the first therapeutic area whose keywords appear in `text`."""
    if text is None or (isinstance(text, float) and math.isnan(text)):
        return OTHER_AREA
    s = str(text)
    for area, rx in _TA_COMPILED:
        if rx.search(s):
            return area
    return OTHER_AREA


# --------------------------------------------------------------------------
# C-08  Termination-reason categories
# --------------------------------------------------------------------------
# Order = priority. A reason that mentions both safety and funding is "Safety".
STOP_REASON_CATEGORIES = ["Enrollment/Accrual", "Funding", "Business/Strategic",
                          "Safety", "Efficacy/Futility", "Other"]
_STOP_RULES = [
    ("Safety", r"safety|adverse|toxic|side[- ]effect|\bharm\b|\bdeaths?\b|serious adverse|"
               r"\bsaes?\b|\bdsmb\b|\bdmc\b|data monitoring"),
    ("Efficacy/Futility", r"futil|efficac|lack of (?:effect|benefit|response)|ineffective|"
                          r"no (?:clinical )?benefit|interim analysis|did not meet|"
                          r"unlikely to (?:meet|show|demonstrate)|insufficient (?:effect|response)|"
                          r"primary endpoint"),
    ("Enrollment/Accrual", r"enrol|accru|recruit|low (?:participation|patient|subject|number)|"
                           r"\bslow|few (?:patients|participants|subjects)|"
                           r"lack of (?:patients|participants|subjects|eligible)|"
                           r"insufficient (?:patients|participants|subjects|number)|participation|"
                           r"not enough (?:patients|participants|subjects)"),
    ("Funding", r"fund|financ|budget|grant|\bcosts?\b|money|resource"),
    ("Business/Strategic", r"business|strateg|sponsor|company|portfolio|commercial|priorit|"
                           r"decision|program(?:me)? (?:termin|discontinu|cancel)|"
                           r"development (?:plan|program)|acqui|merger|market|corporate|"
                           r"management|licens|pipeline"),
]
_STOP_COMPILED = [(c, re.compile(p, re.IGNORECASE)) for c, p in _STOP_RULES]


def classify_stop_reason(raw) -> str:
    """Group a free-text 'why stopped' reason into one of 6 categories."""
    if raw is None or (isinstance(raw, float) and math.isnan(raw)) or not str(raw).strip():
        return "Other"
    for category, rx in _STOP_COMPILED:
        if rx.search(str(raw)):
            return category
    return "Other"
