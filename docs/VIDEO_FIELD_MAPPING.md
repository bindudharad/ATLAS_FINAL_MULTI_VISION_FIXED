# Video Field Mapping — MPF Form Filling Software (7.3)

Complete inventory of all **38 fields across 5 sections** observed directly in `Screen Recording 2026-12-05 213235.mp4`, reconciled against the existing `plugins/mpf/field_mapping.json`.

---

## 1. Complete 38-Field Specification Table

| # | Section | Left Source Label (Verbatim) | Right Form Label (Verbatim) | Actual Widget Type | Editable? | Observed Value Format / Example | Existing `field_mapping.json` Gap |
|---:|---|---|---|---|---|---|---|
| 1 | Member Basic Information | `App No` | `App No` | TextBox | **No (pre-filled, read-only)** | 8-digit ID | Present (should be treated as pre-filled/read-only) |
| 2 | Member Basic Information | `MBI Code` | `MBI Code` | TextBox | Yes | `MBI` + 10 digits | Present |
| 3 | Member Basic Information | `Full Name` | `Full Name` | TextBox | Yes | Uppercase full name | Present |
| 4 | Member Basic Information | **`Genlder`** *(app typo!)* | `Gender` | ComboBox | Yes | `Female` / `Male` | **Missing alias `genlder` → `Gender`** |
| 5 | Member Basic Information | `DOB` | `Date Of Birth` | **DateTimePicker** | Yes | `23 December 1988` (`DD Month YYYY`) | Present, but engine assumed 3-combo triplet |
| 6 | Member Basic Information | `Marital Status` | `Marital Status` | ComboBox | Yes | `Awaiting Divorce`, `Never Married` | Options list incomplete (`Awaiting Divorce`, `Never Married` missing) |
| 7 | Member Basic Information | `State` | `State` | ComboBox | Yes | `Telangana`, `Kerala` | Present |
| 8 | Member Basic Information | `District` | `District` | ComboBox | Yes | `Khammam`, `Palakkad` | Present (all-India list, not state-filtered) |
| 9 | Member Basic Information | `Taluk` | `Taluk` | **TextBox** | Yes | `Kallur` → `KALLUR` | **Wrong type** (declared `combobox`, actually `textbox`) |
| 10 | Member Basic Information | `Pincode` | `Pincode` | TextBox | Yes | 6 digits (`507209`, `678007`) | Present |
| 11 | Member Basic Information | `House Type` | `House Type` | ComboBox | Yes | `Own` | Present |
| 12 | Religious and Astro Information | `RAI Code` | `RAI Code` | TextBox | Yes | `RAI` + 10 digits | Present |
| 13 | Religious and Astro Information | `Mother Tongue` | `Mother Tongue` | ComboBox | Yes | `Malayalam` | Present |
| 14 | Religious and Astro Information | `Religion` | `Religion` | ComboBox | Yes | `Hindu`, `Muslim`, `Christian`, `Sikh`, `Buddhist`, `Jain`, `Other religion` | Options list missing |
| 15 | Religious and Astro Information | **`Cast`** | **`Cast`** | ComboBox | Yes | `Ezhava`, `Palaya` | **Missing alias `cast` → `Caste` / `Cast`** |
| 16 | Religious and Astro Information | **`SubCast`** | **`Sub Cast`** | ComboBox | Yes | `Thiya`, `Palaya` | **Missing aliases `subcast` / `sub cast`** |
| 17 | Religious and Astro Information | `Nakshatra` | `Nakshatra` | ComboBox | Yes | `Ashwini`, `Pushya / Pusam` | Present |
| 18 | Religious and Astro Information | `Rashi` | `Rashi` | ComboBox | Yes | `Mesha / Aries`, `Kataka / Cancer` | Present |
| 19 | Religious and Astro Information | `Pada` | `Pada` | ComboBox | Yes | `4th Pada`, `3rd Pada` | Present |
| 20 | Physical and Habits Information | `PHI Code` | `PHI Code` | TextBox | Yes | `PHI` + 10 digits | Present |
| 21 | Physical and Habits Information | **`Health Info`** | **`Health Info`** | **ComboBox** | Yes | `No Health Problems` | **MISSING from `field_mapping.json`** |
| 22 | Physical and Habits Information | **`Any Disability`** | **`Any Disability`** | **ComboBox** | Yes | `None` | **MISSING from `field_mapping.json`** |
| 23 | Physical and Habits Information | **`Diet`** | **`Diet`** | **ComboBox** | Yes | `Non-Veg` | **MISSING from `field_mapping.json`** |
| 24 | Physical and Habits Information | `Height` | `Height` | ComboBox | Yes | `6.00 / 72 in / 182.9 cm / 1.83 m` | Present |
| 25 | Physical and Habits Information | `Weight` | `Weight` | ComboBox | Yes | `112 Kgs` | Present |
| 26 | Family Information | **`FAI Code`** | **`FAI Code`** | **TextBox** | Yes | `FAI` + 10 digits | **MISSING from `field_mapping.json`** |
| 27 | Family Information | `Father Status` | `Father Status` | ComboBox | Yes | `Alive` | Present |
| 28 | Family Information | `Father Name` | `Father Name` | TextBox | Yes | Uppercase name | Present |
| 29 | Family Information | `Mother Status` | `Mother Status` | ComboBox | Yes | `Alive` | Present |
| 30 | Family Information | `Mother Name` | `Mother Name` | TextBox | Yes | Uppercase name | Present |
| 31 | Family Information | `Sister` | `Sister` | **ComboBox** | Yes | `1 Sister` | **Wrong type** (declared `textbox`, actually `combobox`) |
| 32 | Family Information | `Brother` | `Brother` | **ComboBox** | Yes | `2 Brothers` | **Wrong type** (declared `textbox`, actually `combobox`) |
| 33 | Family Information | `Children Boy` | `Children Boy` | **ComboBox** | Yes | `No Boy Baby` | **Wrong type** (declared `textbox`, actually `combobox`) |
| 34 | Family Information | `Children Girl` | `Children Girl` | **ComboBox** | Yes | `No Girl Baby` | **Wrong type** (declared `textbox`, actually `combobox`) |
| 35 | Education and Career Information | `ECI Code` | `ECI Code` | TextBox | Yes | `ECI` + 10 digits | Present |
| 36 | Education and Career Information | `Education` | `Education` | ComboBox | Yes | `D.Arch` | Present |
| 37 | Education and Career Information | `Emp Status` | `Emp Status` | ComboBox | Yes | `Government / Public Sector` | Present |
| 38 | Education and Career Information | `Annual Income` | `Annual Income` | ComboBox | Yes | `1 Lakh to 2 Lakh Annually` | Present |

---

## 2. Structured Record JSON Schema (Observed Sections)

```json
{
  "member_basic": {
    "app_no": "",
    "mbi_code": "",
    "full_name": "",
    "gender": "",
    "dob": "",
    "marital_status": "",
    "state": "",
    "district": "",
    "taluk": "",
    "pincode": "",
    "house_type": ""
  },
  "religious_astro": {
    "rai_code": "",
    "mother_tongue": "",
    "religion": "",
    "cast": "",
    "sub_cast": "",
    "nakshatra": "",
    "rashi": "",
    "pada": ""
  },
  "physical_habits": {
    "phi_code": "",
    "health_info": "",
    "any_disability": "",
    "diet": "",
    "height": "",
    "weight": ""
  },
  "family_information": {
    "fai_code": "",
    "father_status": "",
    "father_name": "",
    "mother_status": "",
    "mother_name": "",
    "sister": "",
    "brother": "",
    "children_boy": "",
    "children_girl": ""
  },
  "education_career": {
    "eci_code": "",
    "education": "",
    "emp_status": "",
    "annual_income": ""
  }
}
```

---

## 3. Non-Source Text / Noise Observed in Window (Must Be Filtered)

- **Main shell & sidebar chrome:** `MPF Form Filling Software (7.3)`, `Shift Time Left`, `Project Details`, `Pro No`, `S Date`, `E Date`, `Status`, `Total`, `Minimu`, `Finish`, `Balance`, `Start MPF`, `View Pro`, `Shift Details`, `Qty`.
- **Inner lower-left `Shift Details` panel:** `Shift Details`, `Pro No`, `Shift`, `From`, `To`, countdown timer (`03:59:53`).
- **Dialog & section headers:** `MPF (Form Filling Page)`, `Member Basic Information`, `Religious and Astro Information`, `Physical and Habits Information`, `Family Information`, `Education and Career Information`.
- **Action button & modal text:** `Upload Details`, `Upload Member Profile Confirmation`, `Would you like to upload this member's profile?`, `MPF (Uploading Form)`, `MPF (Downloading Form)`, `Take Screenshot`, `Load Another Form`, `Go To Main Page`.
