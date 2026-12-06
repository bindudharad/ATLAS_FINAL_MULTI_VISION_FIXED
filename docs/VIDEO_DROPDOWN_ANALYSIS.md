# Video Dropdown Analysis — MPF Form Filling Software (7.3)

Analysis of all **26 dropdown (`ComboBox`) controls** observed in `Screen Recording 2026-12-05 213235.mp4`.

---

## 1. Dropdown Control Characteristics Observed

1. **Control Technology:** Native Windows WinForms `ComboBox` (`DropDownList` style — non-editable text area, no embedded search input).
2. **Popup Layout:**
   - Displays **~8 visible rows** at a time in a bordered `ComboLBox` popup window with a classic Win32 vertical scrollbar when the list exceeds 8 items.
   - **Directional opening:** Usually opens **downward** below the ComboBox (`State` at `01:36`, `District` at `01:42`, `Religion` at `02:30`, `Cast` at `02:48`, `Height` at `03:46`, `Education` at `05:12`), **BUT opens UPWARD** when the control is near the bottom of the visible viewport (`Weight` at `03:58` renders `105 Kgs`–`112 Kgs` directly *above* the control).
   - **Implication:** Any visual/OCR option scanner must inspect the actual popup rect (or search both below and above `field_bbox`), never hardcoding "below only".
3. **No Search Box:** Operators cannot type a multi-character search filter inside a search bar. Standard Win32 `ComboBox` controls either support UIA `SelectionItemPattern` / Win32 `CB_FINDSTRINGEXACT` + `CB_SETCURSEL`, single-letter/typeahead jump, or arrow-key / scrollbar navigation.

---

## 2. Classification of the 26 MPF Dropdowns

| Category | Fields | List Length | Observed Behaviour |
|---|---|---:|---|
| **Short static lists (≤ 8 items, no scroll needed)** | `Gender`, `Marital Status`, `House Type`, `Religion` (`Hindu`, `Muslim`, `Christian`, `Sikh`, `Buddhist`, `Jain`, `Other religion`), `Pada` (`1st`–`4th Pada`), `Health Info`, `Any Disability`, `Diet`, `Father Status`, `Mother Status`, `Sister`, `Brother`, `Children Boy`, `Children Girl`, `Emp Status` | 2–10 | All or nearly all items visible immediately upon open. |
| **Medium scrollable lists (10–40 items)** | `State` (~36), `Mother Tongue`, `Nakshatra` (27), `Rashi` (12), `Annual Income` | 12–40 | Requires scrollbar/arrow navigation; alphabetical or structured order. |
| **Long scrollable lists (50–1000+ items)** | `District` (all-India list, e.g. `Ahmedabad`..`Khammam`..`Z`), `Cast` (`Ekaradorabiddalu`, `Ekili`, `Elakula`, `Elems`, `Ezhava`, `Ezhuthachan`, `Fakir`, `Faqir`, ...), `Sub Cast`, `Height` (`4.00 / 48 in / 121.9 cm / 1.22 m` through `7.xx`), `Weight` (`... 105 Kgs`–`112 Kgs ...`), `Education` (`... DBT, DCA, DEB, DFA, Diploma, DipSc, DLO, DM ...`) | 50–1000+ | Tiny scrollbar thumb; scrolling manually costs 5–15 seconds per field. |

---

## 3. Critical Domain & Safety Observations

1. **Similar-Looking Options (Zero Tolerance for Fuzzy Mis-Selection):**
   - Look at `Cast` at `02:48`: `Ezhava` sits directly next to `Ezhuthachan`, and `Fakir` next to `Faqir`.
   - Look at `Education` at `05:12`: `DBT`, `DCA`, `DEB`, `DFA`, `Diploma`, `DipSc`, `DLO`, `DM` — single-character differences completely change the qualification!
   - Look at `Height` at `03:46`: `4.00 / 48 in / 121.9 cm / 1.22 m` vs `4.01 / 49 in / 124.5 cm / 1.24 m` — numeric precision matters!
   - Look at `Weight` at `03:58`: `111 Kgs` vs `112 Kgs`.
   - **Rule:** High-sensitivity dropdowns (`Cast`, `Sub Cast`, `Religion`, `Mother Tongue`, `Nakshatra`, `Rashi`, `Pada`, `Health Info`, `Any Disability`, `Education`, `Height`, `Weight`, `District`, `State`) MUST use **exact normalized matching** (case/whitespace/slash-spacing insensitive, NEVER loose fuzzy matching). If no exact match exists, mark the field for manual review instead of picking a nearby option.

2. **District Is NOT Cascaded-Only:**
   - At `01:42`, after `State = Telangana` was selected, `District` opened at `Ahmedabad`, `Aizawl`, `Ajmer`, `Akola`, `Alappuzha`, `Aligarh`, `Alirajpur`, `Allahabad`, `Almora`, `Alwar` — proving `District` contains an all-India list in MPF v7.3 (though `Sub Cast` or other fields may still update dynamically after `Cast`/`Religion`, so bounded dependent-enable waits remain useful and harmless when already enabled).

3. **Option Caching Opportunity:**
   - Static lists (`State`, `District`, `Religion`, `Mother Tongue`, `Nakshatra`, `Rashi`, `Pada`, `Height`, `Weight`, `Education`, `Emp Status`, `Annual Income`, `Health Info`, `Any Disability`, `Diet`, `Marital Status`, `Gender`, `House Type`, `Father/Mother Status`, `Sister/Brother/Children`) do not change between records — caching discovered options per session (and invalidating on parent-field change for dependent combos like `Cast`/`Sub Cast`) avoids re-scanning hundreds of items on every record.

4. **Required 4-Tier Selection Strategy:**
   - **Method 1 (Direct UIA):** `SelectionItemPattern.Select()` / `ExpandCollapsePattern` (or native Win32 ComboBox item discovery) — instant (<50 ms), zero scrolling.
   - **Method 2 (Cached Option Discovery):** Open once, harvest option list, cache per field/session, select exact match, verify committed value, confirm popup closed.
   - **Method 3 (Verified Keyboard Navigation):** Focus + open + `Home` + incremental arrow/prefix navigation while **reading back the highlighted/current value** before pressing `Enter` (never blind `Down × N`).
   - **Method 4 (Visual Scrolling Fallback):** Open popup, locate popup rect (above or below control), run local OCR on visible rows, compare exact normalized target; if absent, scroll dropdown popup down (bounded max steps + stall detection when OCR lines stop changing), click exact matching option row, verify committed value.
