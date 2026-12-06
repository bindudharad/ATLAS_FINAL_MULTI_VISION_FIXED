"""Deterministic synthetic MPF v7.3 record generator (Part 4).

Generates 100% synthetic (zero real PII) records covering all 38 fields across
all 5 sections of MRJ Associates - MPF Form Filling Software (7.3), including:
- Normal batch records with varied locations, religions, castes/sub-castes,
  dates, physical attributes, family structures, and careers;
- Difficult adversarial edge cases: long names, empty optional fields,
  missing required fields, confusable similar options (Ezhava vs Ezhuthachan,
  Fakir vs Faqir, D.Arch vs DBT/DCA/DipSc, 111 Kgs vs 112 Kgs), leap-year
  dates, normalization cases, and unavailable dropdown options.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

# ---------------------------------------------------------------------------
# Realistic MPF v7.3 option catalogs (exact formats observed in reference video)
# ---------------------------------------------------------------------------

GENDERS = ["Male", "Female", "Other"]

MARITAL_STATUSES = [
    "Never Married",
    "Married",
    "Divorced",
    "Awaiting Divorce",
    "Widowed",
]

STATES = [
    "Andaman & Nicobar Islands", "Andhra Pradesh", "Arunachal Pradesh", "Assam",
    "Bihar", "Chandigarh", "Chattisgarh", "Dadra Nagar Haveli", "Daman & Diu",
    "Delhi", "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jammu & Kashmir",
    "Jharkhand", "Karnataka", "Kerala", "Ladakh", "Lakshadweep",
    "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram",
    "Nagaland", "Odisha", "Puducherry", "Punjab", "Rajasthan", "Sikkim",
    "Tamil Nadu", "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
]

# Long alphabetically sorted all-India district list (reproduces MPF v7.3 scroll list)
DISTRICTS = sorted([
    "Adilabad", "Agra", "Ahmedabad", "Aizawl", "Ajmer", "Akola", "Alappuzha",
    "Aligarh", "Alirajpur", "Allahabad", "Almora", "Alwar", "Ambala", "Amravati",
    "Amritsar", "Anantapur", "Anantnag", "Araria", "Ariyalur", "Aurangabad",
    "Ballari", "Bangalore Rural", "Bangalore Urban", "Banka", "Baramulla",
    "Belagavi", "Bhadradri", "Bhopal", "Bidar", "Bikaner", "Bilaspur",
    "Chamoli", "Chandrapur", "Chennai", "Chikkamagaluru", "Chittoor", "Coimbatore",
    "Cuddalore", "Cuttack", "Darjeeling", "Davanagere", "Dehradun", "Dhanbad",
    "Dharwad", "Dindigul", "Ernakulam", "Erode", "Faridabad", "Firozabad",
    "Gadag", "Gandhinagar", "Gaya", "Ghaziabad", "Guntur", "Gurugram", "Guwahati",
    "Gwalior", "Hassan", "Haveri", "Hisar", "Hooghly", "Howrah", "Hubballi",
    "Hyderabad", "Idukki", "Imphal", "Indore", "Jabalpur", "Jaipur", "Jalandhar",
    "Jammu", "Jamnagar", "Jamshedpur", "Jodhpur", "Junagadh", "Kadapa", "Kalaburagi",
    "Kanchipuram", "Kannur", "Kanpur", "Kanyakumari", "Karimnagar", "Karnal",
    "Kasaragod", "Khammam", "Kochi", "Kodagu", "Kolar", "Kolhapur", "Kolkata",
    "Kollam", "Koppal", "Kota", "Kottayam", "Kozhikode", "Krishna", "Kurnool",
    "Lucknow", "Ludhiana", "Madurai", "Malappuram", "Mandya", "Mangaluru", "Meerut",
    "Mumbai", "Mysuru", "Nagpur", "Nalgonda", "Nashik", "Nellore", "Nizamabad",
    "Noida", "Palakkad", "Patna", "Puducherry", "Pune", "Raichur", "Raipur",
    "Rajkot", "Ranchi", "Rangareddy", "Salem", "Shimla", "Shivamogga", "Solapur",
    "Srinagar", "Surat", "Thanjavur", "Thiruvananthapuram", "Thrissur", "Tiruchirappalli",
    "Tirunelveli", "Tirupati", "Tumakuru", "Udaipur", "Udupi", "Vadodara", "Varanasi",
    "Vellore", "Vijayapura", "Visakhapatnam", "Warangal", "Wayanad",
])

HOUSE_TYPES = ["Own", "Rented", "Lease", "Ancestral", "Company Provided"]

MOTHER_TONGUES = [
    "Assamese", "Bengali", "Bodo", "Dogri", "English", "Gujarati", "Hindi",
    "Kannada", "Kashmiri", "Konkani", "Maithili", "Malayalam", "Manipuri",
    "Marathi", "Nepali", "Odia", "Punjabi", "Sanskrit", "Santali", "Sindhi",
    "Tamil", "Telugu", "Tulu", "Urdu",
]

RELIGIONS = [
    "Hindu", "Muslim", "Christian", "Sikh", "Buddhist", "Jain", "Other religion",
]

# Long confusable caste list matching the real video screenshot (Ezhava vs Ezhuthachan, Fakir vs Faqir)
CASTES = sorted([
    "Adi Dravida", "Agarwal", "Agri", "Ahir", "Ambalavasi", "Arora", "Arya Vysya",
    "Balija", "Baniya", "Billava", "Boyer", "Brahmin", "Bunt", "Chambhar",
    "Chettiar", "Christian Catholic", "Christian Orthodox", "Devanga", "Dheevara",
    "Ekaradorabiddalu", "Ekili", "Elakula", "Elems", "Ezhava", "Ezhuthachan",
    "Fakir", "Faqir", "Gavara", "Goud", "Gounder", "Gowda", "Gupta", "Iyengar",
    "Iyer", "Jat", "Kamma", "Kammalar", "Kapu", "Kayastha", "Khatri", "Kongu Vellalar",
    "Kshatriya", "Kudumbi", "Kulala", "Kurmi", "Kuruba", "Lingayat", "Madiga",
    "Mala", "Mapila", "Maratha", "Marwari", "Menon", "Mudaliar", "Munnuru Kapu",
    "Nadar", "Naidu", "Nair", "Namdev", "Niyogi", "Padmashali", "Palaya", "Pallan",
    "Patel", "Pillai", "Prajapati", "Rajput", "Reddiar", "Reddy", "SC", "ST",
    "Sahu", "Saini", "Shetty", "Shia", "Sunni", "Syrian Christian", "Telaga",
    "Thevar", "Thiya", "Vanniyar", "Velama", "Vellalar", "Vishwakarma", "Vokkaliga", "Yadav",
])

SUB_CASTES_BY_CASTE: dict[str, list[str]] = {
    "Ezhava": ["Thiya", "Chovan", "Illathu", "Ezhava General"],
    "Palaya": ["Palaya", "Pulaya", "Cheramar"],
    "Brahmin": ["Iyer", "Iyengar", "Smartha", "Madhwa", "Niyogi", "Vaidiki"],
    "Nair": ["Menon", "Pillai", "Kurup", "Panicker", "Nair General"],
    "Reddy": ["Motati", "Panta", "Kapu Reddy", "Desur"],
    "Gowda": ["Vokkaliga", "Gangadikara", "Morasu", "Hallikar"],
    "Lingayat": ["Banajiga", "Panchamasali", "Jangama", "Sadar"],
    "Fakir": ["Fakir Sunni", "Fakir General"],
    "Faqir": ["Faqir General"],
}
DEFAULT_SUB_CASTES = ["General", "Thiya", "Palaya", "Iyer", "Menon", "Not Specified"]

NAKSHATRAS = [
    "Ashwini", "Bharani", "Krittika", "Rohini", "Mrigashira", "Ardra",
    "Punarvasu", "Pushya / Pusam", "Ashlesha", "Magha", "Purva Phalguni",
    "Uttara Phalguni", "Hasta", "Chitra", "Swati", "Vishakha", "Anuradha",
    "Jyeshtha", "Mula", "Purva Ashadha", "Uttara Ashadha", "Shravana",
    "Dhanishta", "Shatabhisha", "Purva Bhadrapada", "Uttara Bhadrapada", "Revati",
]

RASHIS = [
    "Mesha / Aries", "Vrishabha / Taurus", "Mithuna / Gemini",
    "Kataka / Cancer", "Simha / Leo", "Kanya / Virgo",
    "Tula / Libra", "Vrishchika / Scorpio", "Dhanu / Sagittarius",
    "Makara / Capricorn", "Kumbha / Aquarius", "Meena / Pisces",
]

PADAS = ["1st Pada", "2nd Pada", "3rd Pada", "4th Pada"]

HEALTH_INFOS = [
    "No Health Problems", "Minor Allergies", "Diabetes", "Blood Pressure",
    "Asthma", "Thyroid", "Other Health Issues",
]

DISABILITIES = ["None", "Physical Disability", "Visual Impairment", "Hearing Impairment", "Other"]

DIETS = ["Veg", "Non-Veg", "Eggetarian", "Jain Veg", "Occasionally Non-Veg"]

# Exact format from video: "4.00 / 48 in / 121.9 cm / 1.22 m" .. "6.11 / 83 in / 210.8 cm / 2.11 m"
HEIGHTS = [
    f"{ft}.{inch:02d} / {ft * 12 + inch} in / {(ft * 12 + inch) * 2.54:.1f} cm / {(ft * 12 + inch) * 0.0254:.2f} m"
    for ft in range(4, 7)
    for inch in range(0, 12)
]

# Exact format from video: "40 Kgs" .. "130 Kgs"
WEIGHTS = [f"{kg} Kgs" for kg in range(40, 131)]

PARENT_STATUSES = ["Alive", "Late", "Retired", "Working", "Homemaker"]
SISTERS = ["No Sister", "1 Sister", "2 Sisters", "3 Sisters", "4 Sisters", "5+ Sisters"]
BROTHERS = ["No Brother", "1 Brother", "2 Brothers", "3 Brothers", "4 Brothers", "5+ Brothers"]
CHILDREN_BOYS = ["No Boy Baby", "1 Boy", "2 Boys", "3 Boys"]
CHILDREN_GIRLS = ["No Girl Baby", "1 Girl", "2 Girls", "3 Girls"]

# Confusable degree abbreviations seen in video (DBT, DCA, DEB, DFA, Diploma, DipSc, DLO, DM, D.Arch)
EDUCATIONS = sorted([
    "10th Pass", "12th Pass", "B.Arch", "B.A", "B.Com", "B.E", "B.Ed", "B.Pharm",
    "B.Sc", "B.Tech", "BBA", "BCA", "BDS", "BHM", "CA", "CS", "D.Arch", "DBT",
    "DCA", "DEB", "DFA", "DLO", "DM", "DipSc", "Diploma", "ICWA", "ITI", "LLB",
    "LLM", "M.A", "M.Arch", "M.Com", "M.E", "M.Ed", "M.Pharm", "M.Sc", "M.Tech",
    "MBA", "MBBS", "MCA", "MD", "MS", "MPhil", "PGDCA", "Ph.D",
])

EMP_STATUSES = [
    "Government / Public Sector", "Private Sector", "Business / Self Employed",
    "Defence", "Civil Services", "Not Working", "Student", "Retired",
]

ANNUAL_INCOMES = [
    "No Income",
    "Below 1 Lakh Annually",
    "1 Lakh to 2 Lakh Annually",
    "2 Lakh to 4 Lakh Annually",
    "4 Lakh to 6 Lakh Annually",
    "6 Lakh to 10 Lakh Annually",
    "10 Lakh to 15 Lakh Annually",
    "15 Lakh to 25 Lakh Annually",
    "Above 25 Lakh Annually",
]

MPF_CATALOGS: dict[str, Any] = {
    "Gender": GENDERS,
    "Marital Status": MARITAL_STATUSES,
    "State": STATES,
    "District": DISTRICTS,
    "House Type": HOUSE_TYPES,
    "Mother Tongue": MOTHER_TONGUES,
    "Religion": RELIGIONS,
    "Cast": CASTES,
    "Sub Cast": DEFAULT_SUB_CASTES,
    "Sub Cast By Cast": SUB_CASTES_BY_CASTE,
    "Nakshatra": NAKSHATRAS,
    "Rashi": RASHIS,
    "Pada": PADAS,
    "Health Info": HEALTH_INFOS,
    "Any Disability": DISABILITIES,
    "Diet": DIETS,
    "Height": HEIGHTS,
    "Weight": WEIGHTS,
    "Father Status": PARENT_STATUSES,
    "Mother Status": PARENT_STATUSES,
    "Sister": SISTERS,
    "Brother": BROTHERS,
    "Children Boy": CHILDREN_BOYS,
    "Children Girl": CHILDREN_GIRLS,
    "Education": EDUCATIONS,
    "Emp Status": EMP_STATUSES,
    "Annual Income": ANNUAL_INCOMES,
}

# Ordered (section, left_label, right_label, schema_key, widget_type) for all 38 fields
MPF_FIELD_SPECS: list[tuple[str, str, str, str, str]] = [
    ("member_basic", "App No", "App No", "app_no", "readonly_textbox"),
    ("member_basic", "MBI Code", "MBI Code", "mbi_code", "textbox"),
    ("member_basic", "Full Name", "Full Name", "full_name", "textbox"),
    ("member_basic", "Genlder", "Gender", "gender", "combobox"),
    ("member_basic", "DOB", "Date Of Birth", "dob", "date_picker"),
    ("member_basic", "Marital Status", "Marital Status", "marital_status", "combobox"),
    ("member_basic", "State", "State", "state", "combobox"),
    ("member_basic", "District", "District", "district", "combobox"),
    ("member_basic", "Taluk", "Taluk", "taluk", "textbox"),
    ("member_basic", "Pincode", "Pincode", "pincode", "textbox"),
    ("member_basic", "House Type", "House Type", "house_type", "combobox"),
    ("religious_astro", "RAI Code", "RAI Code", "rai_code", "textbox"),
    ("religious_astro", "Mother Tongue", "Mother Tongue", "mother_tongue", "combobox"),
    ("religious_astro", "Religion", "Religion", "religion", "combobox"),
    ("religious_astro", "Cast", "Cast", "cast", "combobox"),
    ("religious_astro", "SubCast", "Sub Cast", "sub_cast", "combobox"),
    ("religious_astro", "Nakshatra", "Nakshatra", "nakshatra", "combobox"),
    ("religious_astro", "Rashi", "Rashi", "rashi", "combobox"),
    ("religious_astro", "Pada", "Pada", "pada", "combobox"),
    ("physical_habits", "PHI Code", "PHI Code", "phi_code", "textbox"),
    ("physical_habits", "Health Info", "Health Info", "health_info", "combobox"),
    ("physical_habits", "Any Disability", "Any Disability", "any_disability", "combobox"),
    ("physical_habits", "Diet", "Diet", "diet", "combobox"),
    ("physical_habits", "Height", "Height", "height", "combobox"),
    ("physical_habits", "Weight", "Weight", "weight", "combobox"),
    ("family_information", "FAI Code", "FAI Code", "fai_code", "textbox"),
    ("family_information", "Father Status", "Father Status", "father_status", "combobox"),
    ("family_information", "Father Name", "Father Name", "father_name", "textbox"),
    ("family_information", "Mother Status", "Mother Status", "mother_status", "combobox"),
    ("family_information", "Mother Name", "Mother Name", "mother_name", "textbox"),
    ("family_information", "Sister", "Sister", "sister", "combobox"),
    ("family_information", "Brother", "Brother", "brother", "combobox"),
    ("family_information", "Children Boy", "Children Boy", "children_boy", "combobox"),
    ("family_information", "Children Girl", "Children Girl", "children_girl", "combobox"),
    ("education_career", "ECI Code", "ECI Code", "eci_code", "textbox"),
    ("education_career", "Education", "Education", "education", "combobox"),
    ("education_career", "Emp Status", "Emp Status", "emp_status", "combobox"),
    ("education_career", "Annual Income", "Annual Income", "annual_income", "combobox"),
]

_SECTION_HEADERS = {
    "member_basic": "Member Basic Information",
    "religious_astro": "Religious and Astro Information",
    "physical_habits": "Physical and Habits Information",
    "family_information": "Family Information",
    "education_career": "Education and Career Information",
}

_FIRST_NAMES = [
    "ARJUN", "ANANYA", "KARTHIK", "PRIYA", "VIKRAM", "MEERA", "ROHAN", "DIVYA",
    "SIDDHARTH", "KAVITHA", "NAVEEN", "LAKSHMI", "DEEPAK", "SNEHA", "PRANAV", "NANDINI",
]
_LAST_NAMES = [
    "SHARMA", "NAIR", "REDDY", "KUMAR", "PATEL", "GOWDA", "IYER", "MENON",
    "RAO", "VERMA", "PILLAI", "SHETTY", "DESAI", "JOSHI", "BHAT", "VARMA",
]
_TALUKS = [
    "KALLUR", "PALAKKAD", "HOSUR", "DEVANAHALLI", "ALUVA", "MANGALAGIRI",
    "POLLACHI", "KUNDAPURA", "PONNANI", "TENALI", "MADHIRA", "ATTINGAL",
]
_MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


@dataclass
class SyntheticRecord:
    """One deterministic synthetic MPF v7.3 test record with authoritative expectations."""

    case_name: str
    values: dict[str, str] = field(default_factory=dict)  # keyed by RIGHT form label
    source_overrides: dict[str, str] = field(default_factory=dict)  # optional raw left formatting overrides

    @property
    def app_no(self) -> str:
        return self.values.get("App No", "")

    def to_source_lines(self) -> list[str]:
        """Exact left-panel text lines as displayed in MPF v7.3."""
        lines: list[str] = []
        last_section = ""
        for section, left_label, right_label, _key, _wtype in MPF_FIELD_SPECS:
            if section != last_section:
                if lines:
                    lines.append("")
                lines.append(_SECTION_HEADERS[section])
                last_section = section
            val = self.source_overrides.get(left_label, self.values.get(right_label, ""))
            lines.append(f"{left_label}:{val}")
        return lines

    def to_source_text(self) -> str:
        return "\r\n".join(self.to_source_lines())

    def to_expected_json(self) -> dict[str, dict[str, str]]:
        """Authoritative 5-section structured JSON expectation."""
        out: dict[str, dict[str, str]] = {sec: {} for sec in _SECTION_HEADERS}
        for section, _left_label, right_label, key, _wtype in MPF_FIELD_SPECS:
            out[section][key] = self.values.get(right_label, "")
        return out

    def to_flat_expected(self) -> dict[str, str]:
        """Authoritative mapping of RIGHT label -> expected normalized value."""
        return {right_label: self.values.get(right_label, "") for _, _, right_label, _, _ in MPF_FIELD_SPECS}

    def to_simulator_payload(self) -> dict[str, Any]:
        return {
            "case_name": self.case_name,
            "app_no": self.app_no,
            "source_text": self.to_source_text(),
            "expected_flat": self.to_flat_expected(),
            "expected_structured": self.to_expected_json(),
        }


def _make_record(rng: random.Random, idx: int, case_name: str = "standard") -> SyntheticRecord:
    app_no = str(50000000 + idx * 1013 + rng.randint(10, 999))
    mbi = f"MBI{1000000000 + rng.randint(1000000, 999999999)}"
    rai = f"RAI{2000000000 + rng.randint(1000000, 999999999)}"
    phi = f"PHI{3000000000 + rng.randint(1000000, 999999999)}"
    fai = f"FAI{4000000000 + rng.randint(1000000, 999999999)}"
    eci = f"ECI{5000000000 + rng.randint(1000000, 999999999)}"

    caste = rng.choice(list(SUB_CASTES_BY_CASTE.keys()))
    sub_caste = rng.choice(SUB_CASTES_BY_CASTE[caste])
    year = rng.randint(1975, 2002)
    month = rng.choice(_MONTHS)
    day = rng.randint(1, 28)

    values = {
        "App No": app_no,
        "MBI Code": mbi,
        "Full Name": f"{rng.choice(_FIRST_NAMES)} {rng.choice(_LAST_NAMES)}",
        "Gender": rng.choice(GENDERS[:2]),
        "Date Of Birth": f"{day:02d} {month} {year}",
        "Marital Status": rng.choice(MARITAL_STATUSES),
        "State": rng.choice(STATES),
        "District": rng.choice(DISTRICTS),
        "Taluk": rng.choice(_TALUKS),
        "Pincode": str(rng.randint(110001, 695585)),
        "House Type": rng.choice(HOUSE_TYPES),
        "RAI Code": rai,
        "Mother Tongue": rng.choice(MOTHER_TONGUES),
        "Religion": rng.choice(RELIGIONS),
        "Cast": caste,
        "Sub Cast": sub_caste,
        "Nakshatra": rng.choice(NAKSHATRAS),
        "Rashi": rng.choice(RASHIS),
        "Pada": rng.choice(PADAS),
        "PHI Code": phi,
        "Health Info": rng.choice(HEALTH_INFOS),
        "Any Disability": rng.choice(DISABILITIES),
        "Diet": rng.choice(DIETS),
        "Height": rng.choice(HEIGHTS),
        "Weight": rng.choice(WEIGHTS),
        "FAI Code": fai,
        "Father Status": rng.choice(PARENT_STATUSES),
        "Father Name": f"{rng.choice(_FIRST_NAMES)} {rng.choice(_LAST_NAMES)}",
        "Mother Status": rng.choice(PARENT_STATUSES),
        "Mother Name": f"{rng.choice(_FIRST_NAMES)} {rng.choice(_LAST_NAMES)}",
        "Sister": rng.choice(SISTERS),
        "Brother": rng.choice(BROTHERS),
        "Children Boy": rng.choice(CHILDREN_BOYS),
        "Children Girl": rng.choice(CHILDREN_GIRLS),
        "ECI Code": eci,
        "Education": rng.choice(EDUCATIONS),
        "Emp Status": rng.choice(EMP_STATUSES),
        "Annual Income": rng.choice(ANNUAL_INCOMES),
    }
    return SyntheticRecord(case_name=case_name, values=values)


def generate_batch(count: int = 5, seed: int = 20260812) -> list[SyntheticRecord]:
    """Generate ``count`` deterministic synthetic MPF v7.3 records."""
    rng = random.Random(seed)
    return [_make_record(rng, i + 1, case_name=f"batch_{i + 1}") for i in range(count)]


def generate_difficult_records(seed: int = 99901) -> dict[str, SyntheticRecord]:
    """Generate deterministic difficult/adversarial edge-case records."""
    rng = random.Random(seed)
    cases: dict[str, SyntheticRecord] = {}

    # 1. Long names
    r_long = _make_record(rng, 101, "long_name")
    r_long.values["Full Name"] = "THIRUVENKATACHARIAR SUBRAMANIAN BALASUBRAMANIAN"
    r_long.values["Father Name"] = "VENKATARAMANA KRISHNAMURTHY SUBRAMANIAN"
    r_long.values["Mother Name"] = "LAKSHMINARAYANAMMA PADMAVATHI DEVI"
    cases["long_name"] = r_long

    # 2. Empty optional fields (must stay empty, never invented!)
    r_opt = _make_record(rng, 102, "empty_optional")
    r_opt.values["Taluk"] = ""
    r_opt.values["Mother Name"] = ""
    cases["empty_optional"] = r_opt

    # 3. Missing required field (Full Name empty -> must block submit)
    r_req = _make_record(rng, 103, "missing_required")
    r_req.values["Full Name"] = ""
    cases["missing_required"] = r_req

    # 4. Similar-looking dropdown options (Ezhava near Ezhuthachan, D.Arch near DBT/DCA/DipSc, 112 Kgs near 111 Kgs)
    r_sim = _make_record(rng, 104, "similar_options")
    r_sim.values["Cast"] = "Ezhava"
    r_sim.values["Sub Cast"] = "Thiya"
    r_sim.values["Education"] = "D.Arch"
    r_sim.values["Height"] = "6.00 / 72 in / 182.9 cm / 1.83 m"
    r_sim.values["Weight"] = "112 Kgs"
    r_sim.values["Rashi"] = "Mesha / Aries"
    r_sim.values["Nakshatra"] = "Ashwini"
    cases["similar_options"] = r_sim

    # 5. Unusual leap-year date
    r_date = _make_record(rng, 105, "unusual_date")
    r_date.values["Date Of Birth"] = "29 February 1992"
    cases["unusual_date"] = r_date

    # 6. Unavailable / invalid sensitive dropdown option (must trigger manual review, never guess)
    r_bad = _make_record(rng, 106, "unavailable_option")
    r_bad.values["Cast"] = "NonExistentCasteXYZ"
    cases["unavailable_option"] = r_bad

    # 7. Values requiring normalization (lowercase taluk, spaced pincode, unspaced slash)
    r_norm = _make_record(rng, 107, "normalization_needed")
    r_norm.values["Taluk"] = "KALLUR"
    r_norm.values["Pincode"] = "507209"
    r_norm.values["Rashi"] = "Kataka / Cancer"
    r_norm.source_overrides = {
        "Taluk": "kallur",
        "Pincode": "507 209",
        "Rashi": "Kataka/Cancer",
    }
    cases["normalization_needed"] = r_norm

    return cases
