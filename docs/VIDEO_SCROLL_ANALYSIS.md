# Video Scroll Analysis — MPF Form Filling Software (7.3)

Analysis of independent panel scrolling observed in `Screen Recording 2026-12-05 213235.mp4`.

---

## 1. Scrollable Containers Observed

The outer `MPF Form Filling Software (7.3)` window **never scrolls**. Inside the centered `MPF (Form Filling Page)` dialog, there are **two completely independent vertical scrollbars**:

| Panel | Position inside Dialog | Content | Scroll Behaviour Observed |
|---|---|---|---|
| **LEFT Source Panel** | Upper-left white pane (stops above the inner `Shift Details` box) | Plain `Label:Value` lines for all 5 sections (~43 lines total including 5 section headers) | Has its own native Win32 vertical scrollbar. Needs only **2 downward scroll steps** (`02:10` and `04:02`) to view all 5 sections from top to bottom. |
| **RIGHT Destination Form Panel** | Full-height right pane inside dialog | 5 section headers + 38 form rows + `Upload Details` button at the very bottom | Has its own native Win32 vertical scrollbar. Needs **2–3 downward scroll steps** (`02:10`, `04:02`, `04:04`) to expose all 5 sections and the `Upload Details` button. |

---

## 2. Observed Scroll Transitions & Viewports

### Left Source Panel Viewports
1. **Viewport L1 (`00:18`–`02:08`):** `Member Basic Information` (11 fields) + `Religious and Astro Information` (8 fields, down to `Pada:4th Pada`).
2. **Viewport L2 (`02:10`–`04:02`):** Scrolls down past `State` to show `District..House Type`, full `Religious and Astro Information`, and full `Physical and Habits Information` (down to `Weight:112 Kgs`).
3. **Viewport L3 (`04:04`–`05:18`):** Scrolls to the bottom to show `Physical and Habits Information` (from `Health Info`), full `Family Information` (9 fields), and full `Education and Career Information` (4 fields, down to `Annual Income`).

### Right Destination Form Viewports
1. **Viewport R1 (`00:18`–`02:08`):** Full `Member Basic Information` (11 fields) + top of `Religious and Astro Information` (`RAI Code`, `Mother Tongue`, `Religion`, `Cast` partially visible at bottom).
2. **Viewport R2 (`02:10`–`04:00`):** Full `Religious and Astro Information` (8 fields) + full `Physical and Habits Information` (6 fields down to `Weight`). Note: `Weight` sits right at the bottom edge, causing its dropdown to open **upward**.
3. **Viewport R3 (`04:02`–`05:18`):** Brief intermediate frame at `04:02` (from `Diet` down to `Emp Status`), then bottom position at `04:04`: full `Family Information` (9 fields) + full `Education and Career Information` (4 fields) + full **`Upload Details`** button.

---

## 3. Automation Implications for Independent Scrolling

1. **Read & Cache Left Source Once per Record:**
   - If the left panel exposes its full text through UIA (`ValuePattern` / `TextPattern` / static text descendants), all 5 sections can be read **without scrolling the left panel at all**.
   - If only visible lines are exposed (or OCR fallback is required), scroll **only the left panel** top-to-bottom (`L1 → L2 → L3`) while merging `Label:Value` pairs until the left panel stops changing (stall detection) or `Education and Career Information` / `Annual Income` is captured — then **never scroll the left panel again** for that record.
2. **Scroll Right Panel Independently to Reach Fields:**
   - Right panel scrolling must be driven purely by the target form control's vertical position relative to the right container's visible viewport (with bottom clearance so bottom-edge controls like `Weight` and `Upload Details` are cleanly accessible).
   - Never couple left and right scrolling in lockstep once the source record is cached.
3. **Scroll Container Filtering:**
   - Exclude the inner `Shift Details` card and outer window wrappers (`area >= 90%` of client rect or `vertical_scroll_percent == -1.0`).
   - Support both native WinForms UIA `ScrollPattern` / vertical `ScrollBar` AND Chrome overflow containers so both the real WinForms MPF v7.3 app and legacy/test Chrome forms remain compatible.
4. **Bottom & Stall Detection + Focus Resilience:**
   - Track container scroll percent + target `y` delta; stop scrolling when no progress occurs across bounded attempts rather than looping indefinitely.
   - Wait for transient focus loss to resume before consuming a scroll retry.
