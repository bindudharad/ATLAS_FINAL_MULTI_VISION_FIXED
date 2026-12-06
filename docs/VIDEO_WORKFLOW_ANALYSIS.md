# Video Workflow Analysis — MRJ Associates MPF Form Filling Software (7.3)

**Source Recording:** `Screen Recording 2026-12-05 213235.mp4`
**Resolution / FPS / Duration:** `1918 × 1078`, `30.0 fps`, `393.9 s` (`06:34`)
**Application:** `MRJ Associates — MPF Form Filling Software (7.3)` (native Windows desktop / WinForms UI)

> Privacy note: Real member names and numeric identifiers observed in the recording are redacted or replaced with format-equivalent placeholders below; exact UI labels, control types, option formats, dialogs, and timestamps are preserved verbatim.

---

## 1. Application Window Structure

1. **Main Application Shell (`00:00` – `06:34`)**
   - Top header bar: MRJ Associates logo, title `MPF Form Filling Software (7.3)`, `Shift Time Left` countdown (`04:00:41` → `03:54:10`), and top-right toolbar icons (bank/profile/checklist/settings/refresh/counter `48`/power-exit).
   - Fixed far-left sidebar (application chrome — **never** source data):
     - Operator ID & name block
     - `Project Details` (`Pro No`, `S Date`, `E Date`, `Status`, `Total / Minimu / Finish / Balance` counters, `Start MPF` and `View Pro` buttons)
     - `Shift Details` (`Pro No`, `S Date`, `E Date`, `Qty`, `Status`)
   - Central workspace (grey backdrop) hosting the active green-bordered modal dialog.

2. **Active Form Dialog — `MPF (Form Filling Page)` (`00:18` – `05:20`, and again at `06:32`)**
   - **Left Source Panel (upper-left inside dialog):**
     - White scrollable text viewport with its own independent vertical scrollbar.
     - Renders all 5 sections as plain `Label:Value` lines (colon-delimited, no space after colon, e.g. `App No:<digits>`, `MBI Code:MBI<digits>`, `Genlder:Female`, `SubCast:Thiya`).
     - Scrollable across ~3 viewports to reveal Sections 1–2 (top), Sections 2–3 (middle), and Sections 3–5 (bottom).
   - **Inner `Shift Details` Box (lower-left inside dialog, directly below the source panel):**
     - Teal header `Shift Details` with `Pro No`, `Shift`, `From`, `To`, and a red countdown timer banner (`03:59:53`).
     - **Important:** This box sits inside the left half of the dialog directly under the source panel and must be strictly excluded from source data extraction.
   - **Right Destination Form Panel (right half of dialog):**
     - Independently scrollable form panel with its own vertical scrollbar.
     - Displays 5 teal-header sections containing 38 fields (1 read-only pre-filled textbox, 10 editable textboxes, 1 WinForms `DateTimePicker`, and 26 WinForms `ComboBox` controls) followed at the very bottom by a full-width beige **`Upload Details`** button.

3. **Transient Modal States (Upload & Record Transitions)**
   - **`MPF (Downloading Form)` (`00:00`–`00:16`, `06:00`–`06:30`):** Shows `Kindly wait, we are downloading the form from the server.` + green marquee progress bar.
   - **`Upload Member Profile Confirmation` (`05:20`):** Standard Win32 confirmation dialog (`Would you like to upload this member's profile?`) with **`Yes`** (default) and **`No`** buttons.
   - **`MPF (Uploading Form)` — in progress (`05:22`–`05:52`):** Shows `Kindly wait, we are Uploading the form (<AppNo>) to the server.` + green marquee progress bar.
   - **`MPF (Uploading Form)` — success (`05:56`):** Updates text to `The form (<AppNo>) upload has been completed successfully.` and exposes three buttons: **`Take Screenshot`**, **`Load Another Form`**, and **`Go To Main Page`**. Simultaneously, the far-left sidebar increments `Finish` (`0 → 1`), decrements `Balance` (`2500 → 2499`), and increments `Shift Details → Qty` (`0 → 1`).

---

## 2. Chronological Human Workflow Timeline

| Timestamp | Elapsed | Phase / Action Observed |
|---|---:|---|
| `00:00` – `00:16` | 16 s | `MPF (Downloading Form)` modal with marquee progress bar while Record 1 downloads from server. |
| `00:16` – `00:18` | 2 s | Blank white `MPF (Form Filling Page)` skeleton renders, then populates with Record 1. `App No` is pre-filled and greyed out (read-only); cursor starts in `MBI Code`. |
| `00:18` – `01:02` | 44 s | Operator enters `MBI Code` and `Full Name` (demonstrating a manual visual shift error where values were briefly misaligned, highlighting why strict label-based mapping is mandatory), then selects `Gender` (`Female`) from the ComboBox. |
| `01:02` – `01:30` | 28 s | Operator opens the `Date Of Birth` WinForms `DateTimePicker` calendar dropdown (`05 December 2026`), drills out to decade view (`2000-2026` → `1990-1999` → `1980-1989`), selects `1988`, selects `December`, selects `23` → final text reads `23 December 1988`. |
| `01:30` – `01:48` | 18 s | Operator selects `Marital Status` (`Awaiting Divorce`), opens `State` ComboBox, drags scrollbar to `Telangana`, then opens `District` ComboBox (all-India alphabetical list) and scrolls to `Khammam`. |
| `01:48` – `02:08` | 20 s | Operator types `Taluk` (typed lowercase `k...`, app auto-uppercases to `KALLUR`), types `Pincode` (6 digits), and selects `House Type` (`Own`). |
| `02:08` – `02:14` | 6 s | Operator scrolls **both** the left source panel and right destination form independently downward to bring `Religious and Astro Information` and `Physical and Habits Information` into view. |
| `02:14` – `03:18` | 64 s | Operator enters `RAI Code` (auto-uppercased), selects `Mother Tongue` (`Malayalam`), `Religion` (`Hindu`), opens long `Cast` list and scrolls to `Ezhava`, selects `Sub Cast` (`Thiya`), `Nakshatra` (`Ashwini`), `Rashi` (`Mesha / Aries`), and `Pada` (`4th Pada`). |
| `03:18` – `04:00` | 42 s | Operator enters `PHI Code`, selects `Health Info` (`No Health Problems`), `Any Disability` (`None`), `Diet` (`Non-Veg`), scrolls long `Height` list to `6.00 / 72 in / 182.9 cm / 1.83 m`, and opens `Weight` (popup renders **upwards** near bottom edge) to select `112 Kgs`. |
| `04:00` – `04:06` | 6 s | Operator scrolls the left source panel to the bottom (showing Sections 3–5) and scrolls the right destination form to the bottom (showing `Family Information`, `Education and Career Information`, and `Upload Details`). |
| `04:06` – `05:00` | 54 s | Operator fills `FAI Code`, `Father Status` (`Alive`), `Father Name`, `Mother Status` (`Alive`), `Mother Name`, `Sister` (`1 Sister`), `Brother` (`2 Brothers`), `Children Boy` (`No Boy Baby`), and `Children Girl` (`No Girl Baby`). |
| `05:00` – `05:18` | 18 s | Operator fills `ECI Code`, scrolls long `Education` ComboBox (`DBT`, `DCA`, `DipSc`, ...) to select `D.Arch`, selects `Emp Status` (`Government / Public Sector`), and selects `Annual Income` (`1 Lakh to 2 Lakh Annually`). |
| `05:18` – `05:21` | 3 s | Operator clicks **`Upload Details`**, triggering **`Upload Member Profile Confirmation`** modal (`Would you like to upload this member's profile?`), and clicks **`Yes`**. |
| `05:22` – `05:56` | 34 s | Server upload runs (`MPF (Uploading Form)` progress bar) until completion message `The form (<AppNo>) upload has been completed successfully.` appears. |
| `05:56` – `06:00` | 4 s | Operator clicks **`Load Another Form`** (middle button of the 3 post-upload actions). |
| `06:00` – `06:32` | 32 s | `MPF (Downloading Form)` modal runs until Record 2 opens in `MPF (Form Filling Page)` with a new pre-filled read-only `App No`, cleared inputs, and `Date Of Birth` reset to the default date. |

---

## 3. Manual Timing Breakdown (Record 1 Baseline)

- **Active form filling (`00:18` → `05:18`):** **300 s (5 min 00 s)** across 37 editable fields (~8.1 s/field average)
  - `Member Basic Information` (10 editable fields): ~110 s (DOB calendar navigation alone took ~28 s)
  - `Religious and Astro Information` (8 fields): ~64 s
  - `Physical and Habits Information` (6 fields): ~42 s
  - `Family Information` (9 fields): ~54 s
  - `Education and Career Information` (4 fields): ~18 s
  - Panel scrolling transitions: ~12 s
- **Upload server round-trip:** ~34 s (network/server-bound)
- **Next-form download round-trip:** ~32 s (network/server-bound)
- **Total end-to-end record cycle (including server waits):** ~374 s (~6 min 14 s)

---

## 4. Key Human Behaviours to Replicate (and Improve Upon)

1. **Reading source data:** The human reads `Label:Value` lines section-by-section from the left panel and ignores the `Shift Details` card below it and the outer sidebar.
2. **Label-to-field matching:** Every field has an explicit label on the left of its input control. The human's accidental shift of `App No` → `MBI Code` → `Full Name` confirms that **automation must strictly match by canonical label/alias and never by row index**.
3. **Auto-uppercase text inputs:** Text inputs accept normal text and normalize codes/names to uppercase automatically.
4. **No search box in dropdowns:** WinForms `DropDownList` ComboBoxes have no embedded search box; the human opens each list and scrolls via scrollbar thumb/wheel before clicking the exact item.
5. **Upload & next-record flow:** Clicking `Upload Details` does **not** immediately upload — it opens `Upload Member Profile Confirmation` (`Yes` / `No`), and after upload finishes the operator must explicitly click **`Load Another Form`** to fetch the next record.
