# Production Reference Video Analysis — MRJ Associates MPF Form Filling Software (7.3)

**Source Recording:** `C:\Projects\ATLAS AI\Original Video\Screen Recording 2026-12-05 213235.mp4` (`125,411,678` bytes / `119.6 MB`)  
**Verified Metadata:** `1918 × 1078 px`, `30.00 fps`, `11,818` frames, **`393.93 s` (`06:34`)**  
**Inspection Method:** Direct visual inspection of 28 extracted keyframes (`t=5s` through `t=392s`) covering initial download, all 5 form sections, dropdown/date/scroll mechanics, upload confirmation, server upload, post-upload success, next-form download, and Record 2 load.

> Privacy notice: Real operator/member personal identifiers visible in the screen recording are generalized to format descriptions where appropriate; all UI captions, control types, scroll mechanics, and measured timings are exact.

---

## 1. Exact Application Layout (`1918 × 1078` Desktop Frame)

1. **Outer Shell (`00:00` – `06:34`):**
   - Top bar (`y ≈ 0..85`): MRJ Associates logo, `MPF Form Filling Software (7.3)`, `Shift Time Left` (`04:00:36` → `03:54:10`), toolbar icons + exit button.
   - Far-left chrome sidebar (`x ≈ 0..355`, **STRICTLY EXCLUDED**): Operator card, `Project Details` (`Pro No`, `S Date`, `E Date`, `Status`, `Total/Minimu/Finish/Balance`, `Start MPF`, `View Pro`), outer `Shift Details` (`Pro No`, `S Date`, `E Date`, `Qty`, `Status`).
2. **Centered Green-Bordered Modal — `MPF (Form Filling Page)` (`x ≈ 630..1645, y ≈ 235..930`):**
   - **Left Source Panel (`x ≈ 640..1065, y ≈ 280..695`):** White scrollable serif text viewport (`~425 × 415 px`) with an independent right-edge vertical scrollbar. Displays `Label:Value` lines (no space after colon) across 5 sections spanning ~3 vertical scroll bands.
   - **Inner Lower-Left `Shift Details` Card (`x ≈ 640..1065, y ≈ 695..920`, STRICTLY EXCLUDED):** Teal header `Shift Details` + `Pro No`, `Shift`, `From`, `To` + red countdown banner (`04:00:21` → `03:54:10`).
   - **Right Destination Form (`x ≈ 1075..1635, y ≈ 280..920`):** Independently scrollable WinForms `Panel` (`~560 × 640 px`) with its own right-edge vertical scrollbar, 5 teal section headers, **38 controls** (1 read-only pre-filled textbox, 10 editable textboxes, 1 WinForms `DateTimePicker`, 26 WinForms `DropDownList` ComboBoxes), and a full-width beige **`Upload Details`** button at the bottom.

---

## 2. All 5 Sections & 38 Fields (Verified Directly Against Video Frames)

| # | Section | Left Label (Verbatim) | Right Label (Verbatim) | Widget Type | Special Behavior Observed |
|---:|---|---|---|---|---|
| 1 | Member Basic Information | `App No` | `App No` | TextBox (Read-Only) | Pre-filled & greyed out; **never overwrite** |
| 2 | Member Basic Information | `MBI Code` | `MBI Code` | TextBox | Initial cursor focus on form load (`MBI` + 10 digits) |
| 3 | Member Basic Information | `Full Name` | `Full Name` | TextBox | Uppercase text |
| 4 | Member Basic Information | **`Genlder`** *(typo)* | `Gender` | ComboBox | Standard short list (`Male`, `Female`) |
| 5 | Member Basic Information | `DOB` | `Date Of Birth` | **DateTimePicker** | Custom `DD Month YYYY` (`05 December 2026` → `23 December 1988`) |
| 6 | Member Basic Information | `Marital Status` | `Marital Status` | ComboBox | Includes `Awaiting Divorce`, `Never Married` |
| 7 | Member Basic Information | `State` | `State` | ComboBox | Alphabetical Indian states (`Andaman & Nicobar Islands`..`Telangana`) |
| 8 | Member Basic Information | `District` | `District` | **Giant ComboBox** | All-India alphabetical (`~600–700+` items; tiny scrollbar thumb: `Barpeta..Betul..Khammam..Palakkad`) |
| 9 | Member Basic Information | `Taluk` | `Taluk` | TextBox | Typed lowercase (`Kallur`), normalized uppercase on submit/blur |
| 10 | Member Basic Information | `Pincode` | `Pincode` | TextBox | 6-digit numeric string |
| 11 | Member Basic Information | `House Type` | `House Type` | ComboBox | Short list (`Own`, etc.) |
| 12 | Religious and Astro Information | `RAI Code` | `RAI Code` | TextBox | Typed lowercase (`rai78` observed at `t=136s`), uppercase code |
| 13 | Religious and Astro Information | `Mother Tongue` | `Mother Tongue` | ComboBox | Medium alphabetical list (`Malayalam`, etc.) |
| 14 | Religious and Astro Information | `Religion` | `Religion` | ComboBox | Short list (`Hindu`, etc.) |
| 15 | Religious and Astro Information | **`Cast`** | **`Cast`** | **Giant ComboBox** | Hundreds of caste entries (`Ezhava`, `Palaya`, etc.) |
| 16 | Religious and Astro Information | **`SubCast`** *(no space)* | **`Sub Cast`** | **Giant ComboBox** | Hundreds of alphabetical entries (`Yerukala..Yogi..Zade` seen at `t=175s`; NOT just 5 items!) |
| 17 | Religious and Astro Information | `Nakshatra` | `Nakshatra` | ComboBox | 27 nakshatras (`Ashwini`, `Pushya / Pusam`) |
| 18 | Religious and Astro Information | `Rashi` | `Rashi` | ComboBox | 12 rashis (`Mesha / Aries`, `Kataka / Cancer`) |
| 19 | Religious and Astro Information | `Pada` | `Pada` | ComboBox | `1st Pada` .. `4th Pada` |
| 20 | Physical and Habits Information | `PHI Code` | `PHI Code` | TextBox | `PHI` + 10 digits |
| 21 | Physical and Habits Information | `Health Info` | `Health Info` | ComboBox | `No Health Problems`, etc. |
| 22 | Physical and Habits Information | `Any Disability` | `Any Disability` | ComboBox | `None`, etc. |
| 23 | Physical and Habits Information | `Diet` | `Diet` | ComboBox | `Non-Veg`, `Veg`, etc. |
| 24 | Physical and Habits Information | `Height` | `Height` | ComboBox | Composite format `6.00 / 72 in / 182.9 cm / 1.83 m` |
| 25 | Physical and Habits Information | `Weight` | `Weight` | **Upward-Opening ComboBox** | Opens **UPWARDS** over `PHI Code..Height` (`94 Kgs..101 Kgs`, `t=236s`) |
| 26 | Family Information | `FAI Code` | `FAI Code` | TextBox | `FAI` + 10 digits |
| 27 | Family Information | `Father Status` | `Father Status` | ComboBox | `Alive`, etc. |
| 28 | Family Information | `Father Name` | `Father Name` | TextBox | Uppercase full name |
| 29 | Family Information | `Mother Status` | `Mother Status` | ComboBox | `Alive`, etc. |
| 30 | Family Information | `Mother Name` | `Mother Name` | TextBox | Uppercase full name |
| 31 | Family Information | `Sister` | `Sister` | ComboBox | `1 Sister`, `No Sister`, etc. |
| 32 | Family Information | `Brother` | `Brother` | ComboBox | `2 Brothers`, etc. |
| 33 | Family Information | `Children Boy` | `Children Boy` | ComboBox | `No Boy Baby`, etc. |
| 34 | Family Information | `Children Girl` | `Children Girl` | ComboBox | `No Girl Baby`, etc. |
| 35 | Education and Career Information | `ECI Code` | `ECI Code` | TextBox | `ECI` + 10 digits |
| 36 | Education and Career Information | `Education` | `Education` | **Large ComboBox** | Long alphabetical degree list (`BLSc..BPE..D.Arch..`, `t=308s`) |
| 37 | Education and Career Information | `Emp Status` | `Emp Status` | ComboBox | `Government / Public Sector`, etc. |
| 38 | Education and Career Information | `Annual Income` | `Annual Income` | **1-Row Clipped ComboBox** | Positioned directly above `Upload Details`; popup clips to **1 visible row** (`t=317s`) |

---

## 3. Observed Lifecycle Timings & Critical Failure Points

| Stage | Observed Timestamps | Duration | Key Automation Requirement |
| :--- | :--- | :---: | :--- |
| Initial Form Download | `00:00` → `00:18` | `18 s` | Wait for `MPF (Downloading Form)` marquee to close and Record 1 to populate |
| Active Form Entry (37 editable fields + 2 panel scrolls) | `00:18` → `05:18` | `300 s` | Human took `28 s` on DOB calendar alone; segment entry + fast keyboard dropdown selection cuts this drastically |
| Confirmation Dialog (`Upload Member Profile Confirmation`) | `05:18` → `05:21` | `3 s` | Standard Win32 `#32770` MessageBox owned by MPF PID; buttons carry Win32 `&` mnemonics (`&Yes` / `&No`) |
| Server Upload (`MPF (Uploading Form)`) | `05:22` → `05:56` | **`34 s`** | Text changes from `Kindly wait, we are Uploading the form (<AppNo>) to the server.` to `The form (<AppNo>) upload has been completed successfully.` |
| Post-Upload Success Actions | `05:56` → `06:00` | `4 s` | 3 buttons appear (`Take Screenshot`, **`Load Another Form`**, `Go To Main Page`); sidebar `Finish` increments (`0→1`), `Balance` decrements (`2500→2499`), `Qty` increments (`0→1`) |
| Next-Form Download (`MPF (Downloading Form)`) | `06:00` → `06:32` | **`32 s`** | Total upload+download cycle is **`~66 s`** — fixed `10 s` download deadlines WILL fail; must use generous configurable deadline (`>= 90 s`) |

### Top 6 Potential Automation Failure Points Derived Directly from Video
1. **Linear arrow walking (`max_steps=140`) fails on 600–1,000+ item lists** (`District`, `Cast`, `Sub Cast`, `Education`). Must use `Home` → first-letter jump → prefix sweep + `PageDown` seek.
2. **Win32 `&Yes` / `&No` mnemonics & owned `#32770` MessageBox:** Checking exact `"yes"` without stripping `&` or ignoring same-PID top-level dialogs misses `Upload Member Profile Confirmation`.
3. **1-row clipped `Annual Income` & upward-opening `Weight` popups:** Naive downward-only OCR/click fails on both; verified keyboard navigation + upward/downward `VisualDropdownNavigator` handles both.
4. **Post-`Load Another Form` 10 s timeout cap:** Fails every real `~32 s` server download.
5. **Visual/manual row-shift errors:** Operator briefly typed `App No` into `MBI Code` and `MBI Code` into `Full Name` (`t=66s`..`t=104s`), proving strict canonical label mapping + read-only `App No` protection are mandatory.
6. **Left vs. Right independent scrolling & chrome exclusion:** Lower-left `Shift Details` and far-left `Project Details` must never contaminate source records, and scrolling the right panel must never hijack ComboBox focus.
