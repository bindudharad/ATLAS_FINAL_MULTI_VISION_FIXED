param(
    [Parameter(Mandatory=$true)][string]$ConfigPath,
    [Parameter(Mandatory=$true)][string]$StatePath,
    [Parameter(Mandatory=$true)][string]$CommandPath
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$cfg = Get-Content -Raw -Encoding UTF8 $ConfigPath | ConvertFrom-Json
$records = @($cfg.records)
$catalogs = $cfg.catalogs

# Fault injection / timing configuration (modifiable live via CommandPath)
$script:faults = @{
    confirm_delay_ms       = [int]($cfg.confirm_delay_ms)
    upload_delay_ms        = [int]($cfg.upload_delay_ms)
    download_delay_ms      = [int]($cfg.download_delay_ms)
    upload_error           = [bool]($cfg.upload_error)
    stick_previous_record  = [bool]($cfg.stick_previous_record)
    dependent_delay_ms     = [int]($cfg.dependent_delay_ms)
}

$script:recordIndex = 0
$script:uploads = New-Object System.Collections.ArrayList
$script:modalState = "form"  # form | confirm | uploading | uploaded | downloading | error
$script:finishCount = 0
$script:balanceCount = 2500
$script:fieldControls = @{}
$script:fieldSpecs = @($cfg.field_specs)
$script:touchedSet = New-Object 'System.Collections.Generic.HashSet[string]'
$script:inputTelemetry = @{
    textbox_mouse_downs       = 0
    textbox_key_downs         = 0
    combobox_mouse_downs      = 0
    combobox_key_downs        = 0
    combobox_dropdown_opens   = 0
    dtp_mouse_downs           = 0
    dtp_key_downs             = 0
    right_panel_mouse_wheels  = 0
    left_panel_mouse_wheels   = 0
    upload_button_mouse_downs = 0
    yes_button_mouse_downs    = 0
    no_button_mouse_downs     = 0
    load_button_mouse_downs   = 0
}

function Write-SimState {
    $vals = [ordered]@{}
    foreach ($spec in $script:fieldSpecs) {
        $lbl = $spec.right_label
        $ctrl = $script:fieldControls[$lbl]
        if ($null -eq $ctrl) {
            $vals[$lbl] = ""
        } elseif ($ctrl -is [System.Windows.Forms.DateTimePicker]) {
            $vals[$lbl] = $ctrl.Value.ToString("dd MMMM yyyy", [System.Globalization.CultureInfo]::InvariantCulture)
        } elseif ($ctrl -is [System.Windows.Forms.ComboBox]) {
            $vals[$lbl] = if ($null -ne $ctrl.SelectedItem) { [string]$ctrl.SelectedItem } else { [string]$ctrl.Text }
        } else {
            $vals[$lbl] = [string]$ctrl.Text
        }
    }
    $curApp = if ($script:recordIndex -lt $records.Count) { [string]$records[$script:recordIndex].app_no } else { "" }
    $payload = [ordered]@{
        pid           = $PID
        hwnd          = [int64]$form.Handle
        title         = $form.Text
        modal_state   = $script:modalState
        record_index  = $script:recordIndex
        record_count  = $records.Count
        current_app   = $curApp
        finish_count  = $script:finishCount
        balance_count = $script:balanceCount
        values        = $vals
        uploads       = @($script:uploads)
        faults        = $script:faults
        left_scroll_y = [int]($leftSourceBox.GetPositionFromCharIndex(0).Y)
        right_scroll_y = [int](-$rightPanel.AutoScrollPosition.Y)
        input_telemetry = [ordered]@{
            textbox_mouse_downs       = $script:inputTelemetry.textbox_mouse_downs
            textbox_key_downs         = $script:inputTelemetry.textbox_key_downs
            combobox_mouse_downs      = $script:inputTelemetry.combobox_mouse_downs
            combobox_key_downs        = $script:inputTelemetry.combobox_key_downs
            combobox_dropdown_opens   = $script:inputTelemetry.combobox_dropdown_opens
            dtp_mouse_downs           = $script:inputTelemetry.dtp_mouse_downs
            dtp_key_downs             = $script:inputTelemetry.dtp_key_downs
            right_panel_mouse_wheels  = $script:inputTelemetry.right_panel_mouse_wheels
            left_panel_mouse_wheels   = $script:inputTelemetry.left_panel_mouse_wheels
            upload_button_mouse_downs = $script:inputTelemetry.upload_button_mouse_downs
            yes_button_mouse_downs    = $script:inputTelemetry.yes_button_mouse_downs
            no_button_mouse_downs     = $script:inputTelemetry.no_button_mouse_downs
            load_button_mouse_downs   = $script:inputTelemetry.load_button_mouse_downs
            controls_touched_count    = $script:touchedSet.Count
        }
    }
    $tmp = "$StatePath.tmp"
    $json = $payload | ConvertTo-Json -Depth 8
    [System.IO.File]::WriteAllText($tmp, $json, [System.Text.Encoding]::UTF8)
    Move-Item -Force $tmp $StatePath
}

# ---------------------------------------------------------------------------
# Main Application Form (reproduces MRJ Associates - MPF Form Filling 7.3)
# ---------------------------------------------------------------------------
$form = New-Object System.Windows.Forms.Form
$form.Text = "MPF Form Filling Software (7.3) - [SIMULATOR]"
$form.Size = New-Object System.Drawing.Size(1280, 760)
$form.StartPosition = [System.Windows.Forms.FormStartPosition]::Manual
$form.Location = New-Object System.Drawing.Point(40, 40)
$form.BackColor = [System.Drawing.Color]::FromArgb(132, 132, 132)
$form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::FixedSingle
$form.MaximizeBox = $false

# Top header bar (chrome)
$headerBar = New-Object System.Windows.Forms.Panel
$headerBar.Location = New-Object System.Drawing.Point(0, 0)
$headerBar.Size = New-Object System.Drawing.Size(1280, 46)
$headerBar.BackColor = [System.Drawing.Color]::FromArgb(118, 118, 118)
$lblTitle = New-Object System.Windows.Forms.Label
$lblTitle.Text = "MPF Form Filling Software (7.3)"
$lblTitle.Font = New-Object System.Drawing.Font("Segoe UI", 13, [System.Drawing.FontStyle]::Bold)
$lblTitle.ForeColor = [System.Drawing.Color]::FromArgb(24, 32, 110)
$lblTitle.Location = New-Object System.Drawing.Point(16, 10)
$lblTitle.AutoSize = $true
$lblShiftTime = New-Object System.Windows.Forms.Label
$lblShiftTime.Text = "Shift Time Left: 03:59:50"
$lblShiftTime.Location = New-Object System.Drawing.Point(820, 14)
$lblShiftTime.AutoSize = $true
$headerBar.Controls.AddRange(@($lblTitle, $lblShiftTime))
$form.Controls.Add($headerBar)

# Far-left sidebar chrome (Project Details & Shift Details — noise that ATLAS must filter)
$sidebar = New-Object System.Windows.Forms.Panel
$sidebar.Location = New-Object System.Drawing.Point(4, 52)
$sidebar.Size = New-Object System.Drawing.Size(210, 660)
$sidebar.BackColor = [System.Drawing.Color]::FromArgb(124, 124, 124)
$sidebar.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle

$lblProjHdr = New-Object System.Windows.Forms.Label
$lblProjHdr.Text = "Project Details"
$lblProjHdr.BackColor = [System.Drawing.Color]::FromArgb(74, 232, 198)
$lblProjHdr.Location = New-Object System.Drawing.Point(2, 2)
$lblProjHdr.Size = New-Object System.Drawing.Size(204, 24)
$lblProjHdr.TextAlign = [System.Drawing.ContentAlignment]::MiddleCenter

$lblProjInfo = New-Object System.Windows.Forms.Label
$lblProjInfo.Text = "Pro No: MPFSIM001`r`nStatus: OPEN`r`nTotal: 2500  Finish: 0  Balance: 2500"
$lblProjInfo.Location = New-Object System.Drawing.Point(6, 34)
$lblProjInfo.Size = New-Object System.Drawing.Size(196, 70)

$btnStartMpf = New-Object System.Windows.Forms.Button
$btnStartMpf.Text = "Start MPF"
$btnStartMpf.Location = New-Object System.Drawing.Point(6, 110)
$btnStartMpf.Size = New-Object System.Drawing.Size(92, 28)
$btnStartMpf.BackColor = [System.Drawing.Color]::White

$btnViewPro = New-Object System.Windows.Forms.Button
$btnViewPro.Text = "View Pro"
$btnViewPro.Location = New-Object System.Drawing.Point(104, 110)
$btnViewPro.Size = New-Object System.Drawing.Size(92, 28)
$btnViewPro.BackColor = [System.Drawing.Color]::White

$sidebar.Controls.AddRange(@($lblProjHdr, $lblProjInfo, $btnStartMpf, $btnViewPro))
$form.Controls.Add($sidebar)

# ---------------------------------------------------------------------------
# Centered Green-Bordered MPF (Form Filling Page) Dialog Container
# ---------------------------------------------------------------------------
$dialogFrame = New-Object System.Windows.Forms.Panel
$dialogFrame.Location = New-Object System.Drawing.Point(230, 56)
$dialogFrame.Size = New-Object System.Drawing.Size(1010, 650)
$dialogFrame.BackColor = [System.Drawing.Color]::FromArgb(46, 204, 113)  # green border
$dialogFrame.Padding = New-Object System.Windows.Forms.Padding(3)
$form.Controls.Add($dialogFrame)

$dialogInner = New-Object System.Windows.Forms.Panel
$dialogInner.Dock = [System.Windows.Forms.DockStyle]::Fill
$dialogInner.BackColor = [System.Drawing.Color]::White
$dialogFrame.Controls.Add($dialogInner)

$dialogBanner = New-Object System.Windows.Forms.Label
$dialogBanner.Text = "MPF (Form Filling Page)"
$dialogBanner.Dock = [System.Windows.Forms.DockStyle]::Top
$dialogBanner.Height = 32
$dialogBanner.BackColor = [System.Drawing.Color]::FromArgb(120, 120, 120)
$dialogBanner.ForeColor = [System.Drawing.Color]::White
$dialogBanner.Font = New-Object System.Drawing.Font("Georgia", 11, [System.Drawing.FontStyle]::Bold)
$dialogBanner.TextAlign = [System.Drawing.ContentAlignment]::MiddleCenter
$dialogInner.Controls.Add($dialogBanner)

# Form body container (swapped with status modal during Uploading / Downloading)
$formBody = New-Object System.Windows.Forms.Panel
$formBody.Location = New-Object System.Drawing.Point(0, 32)
$formBody.Size = New-Object System.Drawing.Size(1004, 612)
$formBody.BackColor = [System.Drawing.Color]::White
$dialogInner.Controls.Add($formBody)

# LEFT SOURCE PANEL (scrollable RichTextBox) + inner Shift Details noise card
$leftSourceBox = New-Object System.Windows.Forms.RichTextBox
$leftSourceBox.Name = "txtSourcePanel"
$leftSourceBox.AccessibleName = "Record summary"
$leftSourceBox.Location = New-Object System.Drawing.Point(8, 8)
$leftSourceBox.Size = New-Object System.Drawing.Size(400, 440)
$leftSourceBox.ReadOnly = $true
$leftSourceBox.BackColor = [System.Drawing.Color]::White
$leftSourceBox.ScrollBars = [System.Windows.Forms.RichTextBoxScrollBars]::Vertical
$leftSourceBox.WordWrap = $false
$leftSourceBox.Font = New-Object System.Drawing.Font("Georgia", 9.5, [System.Drawing.FontStyle]::Bold)
$leftSourceBox.Add_MouseWheel({ $script:inputTelemetry.left_panel_mouse_wheels += 1 })
$formBody.Controls.Add($leftSourceBox)

$shiftNoisePanel = New-Object System.Windows.Forms.Panel
$shiftNoisePanel.Location = New-Object System.Drawing.Point(8, 456)
$shiftNoisePanel.Size = New-Object System.Drawing.Size(400, 148)
$shiftNoisePanel.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle
$lblInnerShiftHdr = New-Object System.Windows.Forms.Label
$lblInnerShiftHdr.Text = "Shift Details"
$lblInnerShiftHdr.BackColor = [System.Drawing.Color]::FromArgb(74, 232, 198)
$lblInnerShiftHdr.Dock = [System.Windows.Forms.DockStyle]::Top
$lblInnerShiftHdr.Height = 24
$lblInnerShiftHdr.TextAlign = [System.Drawing.ContentAlignment]::MiddleCenter
$lblInnerShiftBody = New-Object System.Windows.Forms.Label
$lblInnerShiftBody.Text = "Pro No   MPFSIM001`r`nShift    0`r`nFrom     0`r`nTo       0"
$lblInnerShiftBody.Location = New-Object System.Drawing.Point(10, 30)
$lblInnerShiftBody.Size = New-Object System.Drawing.Size(370, 74)
$lblRedTimer = New-Object System.Windows.Forms.Label
$lblRedTimer.Text = "03:59:50"
$lblRedTimer.BackColor = [System.Drawing.Color]::FromArgb(204, 0, 0)
$lblRedTimer.ForeColor = [System.Drawing.Color]::White
$lblRedTimer.Font = New-Object System.Drawing.Font("Segoe UI", 11, [System.Drawing.FontStyle]::Bold)
$lblRedTimer.Dock = [System.Windows.Forms.DockStyle]::Bottom
$lblRedTimer.Height = 32
$lblRedTimer.TextAlign = [System.Drawing.ContentAlignment]::MiddleCenter
$shiftNoisePanel.Controls.AddRange(@($lblInnerShiftBody, $lblInnerShiftHdr, $lblRedTimer))
$formBody.Controls.Add($shiftNoisePanel)

# RIGHT DESTINATION FORM PANEL (AutoScroll = True)
$rightPanel = New-Object System.Windows.Forms.Panel
$rightPanel.Name = "pnlRightForm"
$rightPanel.AccessibleName = "Entry Form"
$rightPanel.Location = New-Object System.Drawing.Point(418, 8)
$rightPanel.Size = New-Object System.Drawing.Size(578, 596)
$rightPanel.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle
$rightPanel.AutoScroll = $true
$rightPanel.BackColor = [System.Drawing.Color]::White
$rightPanel.Add_MouseWheel({ $script:inputTelemetry.right_panel_mouse_wheels += 1 })
$formBody.Controls.Add($rightPanel)

$sectionTitles = @{
    "member_basic"       = "Member Basic Information"
    "religious_astro"    = "Religious and Astro Information"
    "physical_habits"    = "Physical and Habits Information"
    "family_information" = "Family Information"
    "education_career"   = "Education and Career Information"
}

$y = 8
$lastSec = ""
foreach ($spec in $script:fieldSpecs) {
    $sec = $spec.section
    if ($sec -ne $lastSec) {
        $hdr = New-Object System.Windows.Forms.Label
        $hdr.Text = $sectionTitles[$sec]
        $hdr.BackColor = [System.Drawing.Color]::FromArgb(74, 232, 198)
        $hdr.Font = New-Object System.Drawing.Font("Georgia", 10, [System.Drawing.FontStyle]::Bold)
        $hdr.Location = New-Object System.Drawing.Point(8, $y)
        $hdr.Size = New-Object System.Drawing.Size(534, 26)
        $hdr.TextAlign = [System.Drawing.ContentAlignment]::MiddleCenter
        $rightPanel.Controls.Add($hdr)
        $y += 32
        $lastSec = $sec
    }

    $rightLabel = $spec.right_label
    $key = $spec.schema_key
    $wtype = $spec.widget_type

    $lbl = New-Object System.Windows.Forms.Label
    $lbl.Text = $rightLabel
    $lbl.Font = New-Object System.Drawing.Font("Georgia", 9, [System.Drawing.FontStyle]::Bold)
    $lbl.Location = New-Object System.Drawing.Point(10, ($y + 4))
    $lbl.Size = New-Object System.Drawing.Size(150, 20)
    $rightPanel.Controls.Add($lbl)

    if ($wtype -eq "readonly_textbox") {
        $ctrl = New-Object System.Windows.Forms.TextBox
        $ctrl.Name = "txt_$key"
        $ctrl.AccessibleName = $rightLabel
        $ctrl.Location = New-Object System.Drawing.Point(168, $y)
        $ctrl.Size = New-Object System.Drawing.Size(366, 24)
        $ctrl.Enabled = $false
        $ctrl.ReadOnly = $true
        $ctrl.BackColor = [System.Drawing.Color]::FromArgb(240, 240, 240)
    } elseif ($wtype -eq "textbox") {
        $ctrl = New-Object System.Windows.Forms.TextBox
        $ctrl.Name = "txt_$key"
        $ctrl.AccessibleName = $rightLabel
        $ctrl.Location = New-Object System.Drawing.Point(168, $y)
        $ctrl.Size = New-Object System.Drawing.Size(366, 24)
        $ctrl.CharacterCasing = [System.Windows.Forms.CharacterCasing]::Upper
    } elseif ($wtype -eq "date_picker") {
        $ctrl = New-Object System.Windows.Forms.DateTimePicker
        $ctrl.Name = "dtp_$key"
        $ctrl.AccessibleName = $rightLabel
        $ctrl.Location = New-Object System.Drawing.Point(168, $y)
        $ctrl.Size = New-Object System.Drawing.Size(366, 24)
        $ctrl.Format = [System.Windows.Forms.DateTimePickerFormat]::Custom
        $ctrl.CustomFormat = "dd MMMM yyyy"
        $ctrl.Value = [DateTime]::new(2026, 12, 5)
    } else {
        $ctrl = New-Object System.Windows.Forms.ComboBox
        $ctrl.Name = "cmb_$key"
        $ctrl.AccessibleName = $rightLabel
        $ctrl.Location = New-Object System.Drawing.Point(168, $y)
        $ctrl.Size = New-Object System.Drawing.Size(366, 24)
        $ctrl.DropDownStyle = [System.Windows.Forms.ComboBoxStyle]::DropDownList
        $ctrl.MaxDropDownItems = 8
        $items = $catalogs.$rightLabel
        if ($null -ne $items) {
            foreach ($it in $items) { [void]$ctrl.Items.Add([string]$it) }
        }
    }

    $ctrl.Tag = $rightLabel
    if ($wtype -eq "textbox") {
        $ctrl.Add_MouseDown({ $script:inputTelemetry.textbox_mouse_downs += 1; [void]$script:touchedSet.Add([string]$this.Tag) })
        $ctrl.Add_KeyDown({ $script:inputTelemetry.textbox_key_downs += 1; [void]$script:touchedSet.Add([string]$this.Tag) })
    } elseif ($wtype -eq "date_picker") {
        $ctrl.Add_MouseDown({ $script:inputTelemetry.dtp_mouse_downs += 1; [void]$script:touchedSet.Add([string]$this.Tag) })
        $ctrl.Add_KeyDown({ $script:inputTelemetry.dtp_key_downs += 1; [void]$script:touchedSet.Add([string]$this.Tag) })
    } elseif ($wtype -ne "readonly_textbox") {
        $ctrl.Add_MouseDown({ $script:inputTelemetry.combobox_mouse_downs += 1; [void]$script:touchedSet.Add([string]$this.Tag) })
        $ctrl.Add_KeyDown({ $script:inputTelemetry.combobox_key_downs += 1; [void]$script:touchedSet.Add([string]$this.Tag) })
        $ctrl.Add_DropDown({ $script:inputTelemetry.combobox_dropdown_opens += 1; [void]$script:touchedSet.Add([string]$this.Tag) })
    }
    $rightPanel.Controls.Add($ctrl)
    $script:fieldControls[$rightLabel] = $ctrl
    $y += 30
}

# Dependent dropdown wiring: selecting Cast repopulates Sub Cast!
$castCombo = $script:fieldControls["Cast"]
$subCastCombo = $script:fieldControls["Sub Cast"]
$subCastByCast = $catalogs."Sub Cast By Cast"
if ($null -ne $castCombo -and $null -ne $subCastCombo) {
    $castCombo.Add_SelectedIndexChanged({
        $script:pendingCast = [string]$castCombo.SelectedItem
        $delayMs = [int]$script:faults.dependent_delay_ms
        if ($delayMs -gt 0) {
            $subCastCombo.Enabled = $false
            $depTimer = New-Object System.Windows.Forms.Timer
            $depTimer.Interval = $delayMs
            $depTimer.Add_Tick({
                $this.Stop()
                $this.Dispose()
                $subCastCombo.Items.Clear()
                $opts = $subCastByCast.($script:pendingCast)
                if ($null -eq $opts) { $opts = $catalogs."Sub Cast" }
                foreach ($o in $opts) { [void]$subCastCombo.Items.Add([string]$o) }
                $subCastCombo.Enabled = $true
                Write-SimState
            })
            $depTimer.Start()
        } else {
            $subCastCombo.Items.Clear()
            $opts = $subCastByCast.($script:pendingCast)
            if ($null -eq $opts) { $opts = $catalogs."Sub Cast" }
            foreach ($o in $opts) { [void]$subCastCombo.Items.Add([string]$o) }
            Write-SimState
        }
    })
}

# Upload Details button at the very bottom of the right panel
$y += 10
$btnUpload = New-Object System.Windows.Forms.Button
$btnUpload.Name = "btnUploadDetails"
$btnUpload.Text = "Upload Details"
$btnUpload.AccessibleName = "Upload Details"
$btnUpload.Location = New-Object System.Drawing.Point(8, $y)
$btnUpload.Size = New-Object System.Drawing.Size(534, 44)
$btnUpload.BackColor = [System.Drawing.Color]::FromArgb(247, 236, 224)
$btnUpload.Font = New-Object System.Drawing.Font("Georgia", 13, [System.Drawing.FontStyle]::Regular)
$rightPanel.Controls.Add($btnUpload)

# ---------------------------------------------------------------------------
# Upload / Download Status Modal Panel (replaces formBody during server waits)
# ---------------------------------------------------------------------------
$statusBody = New-Object System.Windows.Forms.Panel
$statusBody.Location = New-Object System.Drawing.Point(0, 32)
$statusBody.Size = New-Object System.Drawing.Size(1004, 612)
$statusBody.BackColor = [System.Drawing.Color]::White
$statusBody.Visible = $false
$dialogInner.Controls.Add($statusBody)

$lblStatusMsg = New-Object System.Windows.Forms.Label
$lblStatusMsg.Location = New-Object System.Drawing.Point(100, 180)
$lblStatusMsg.Size = New-Object System.Drawing.Size(800, 40)
$lblStatusMsg.Font = New-Object System.Drawing.Font("Georgia", 13)
$lblStatusMsg.TextAlign = [System.Drawing.ContentAlignment]::MiddleCenter
$statusBody.Controls.Add($lblStatusMsg)

$progressBar = New-Object System.Windows.Forms.ProgressBar
$progressBar.Location = New-Object System.Drawing.Point(180, 235)
$progressBar.Size = New-Object System.Drawing.Size(640, 28)
$progressBar.Style = [System.Windows.Forms.ProgressBarStyle]::Marquee
$statusBody.Controls.Add($progressBar)

$btnTakeShot = New-Object System.Windows.Forms.Button
$btnTakeShot.Text = "Take Screenshot"
$btnTakeShot.Location = New-Object System.Drawing.Point(200, 240)
$btnTakeShot.Size = New-Object System.Drawing.Size(180, 34)
$btnTakeShot.BackColor = [System.Drawing.Color]::FromArgb(247, 236, 224)
$btnTakeShot.Visible = $false

$btnLoadAnother = New-Object System.Windows.Forms.Button
$btnLoadAnother.Name = "btnLoadAnother"
$btnLoadAnother.Text = "Load Another Form"
$btnLoadAnother.AccessibleName = "Load Another Form"
$btnLoadAnother.Location = New-Object System.Drawing.Point(410, 240)
$btnLoadAnother.Size = New-Object System.Drawing.Size(180, 34)
$btnLoadAnother.BackColor = [System.Drawing.Color]::FromArgb(247, 236, 224)
$btnLoadAnother.Visible = $false

$btnMainPage = New-Object System.Windows.Forms.Button
$btnMainPage.Text = "Go To Main Page"
$btnMainPage.Location = New-Object System.Drawing.Point(620, 240)
$btnMainPage.Size = New-Object System.Drawing.Size(180, 34)
$btnMainPage.BackColor = [System.Drawing.Color]::FromArgb(247, 236, 224)
$btnMainPage.Visible = $false

$statusBody.Controls.AddRange(@($btnTakeShot, $btnLoadAnother, $btnMainPage))

# ---------------------------------------------------------------------------
# Confirmation Overlay Panel (real WinForms child dialog: Yes / No)
# ---------------------------------------------------------------------------
$confirmPanel = New-Object System.Windows.Forms.Panel
$confirmPanel.Name = "pnlUploadConfirm"
$confirmPanel.Location = New-Object System.Drawing.Point(310, 210)
$confirmPanel.Size = New-Object System.Drawing.Size(380, 150)
$confirmPanel.BackColor = [System.Drawing.Color]::White
$confirmPanel.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle
$confirmPanel.Visible = $false

$lblConfirmHdr = New-Object System.Windows.Forms.Label
$lblConfirmHdr.Text = "Upload Member Profile Confirmation"
$lblConfirmHdr.Dock = [System.Windows.Forms.DockStyle]::Top
$lblConfirmHdr.Height = 28
$lblConfirmHdr.BackColor = [System.Drawing.Color]::FromArgb(235, 235, 235)
$lblConfirmHdr.TextAlign = [System.Drawing.ContentAlignment]::MiddleLeft

$lblConfirmMsg = New-Object System.Windows.Forms.Label
$lblConfirmMsg.Text = "Would you like to upload this member's profile?"
$lblConfirmMsg.Location = New-Object System.Drawing.Point(20, 48)
$lblConfirmMsg.Size = New-Object System.Drawing.Size(340, 34)

$btnConfirmYes = New-Object System.Windows.Forms.Button
$btnConfirmYes.Name = "btnConfirmYes"
$btnConfirmYes.Text = "Yes"
$btnConfirmYes.AccessibleName = "Yes"
$btnConfirmYes.Location = New-Object System.Drawing.Point(170, 100)
$btnConfirmYes.Size = New-Object System.Drawing.Size(84, 30)

$btnConfirmNo = New-Object System.Windows.Forms.Button
$btnConfirmNo.Name = "btnConfirmNo"
$btnConfirmNo.Text = "No"
$btnConfirmNo.AccessibleName = "No"
$btnConfirmNo.Location = New-Object System.Drawing.Point(268, 100)
$btnConfirmNo.Size = New-Object System.Drawing.Size(84, 30)

$confirmPanel.Controls.AddRange(@($lblConfirmMsg, $lblConfirmHdr, $btnConfirmYes, $btnConfirmNo))
$dialogInner.Controls.Add($confirmPanel)
$confirmPanel.BringToFront()

# ---------------------------------------------------------------------------
# Record Loading & Upload Lifecycle Logic
# ---------------------------------------------------------------------------
function Load-CurrentRecord {
    $confirmPanel.Visible = $false
    $statusBody.Visible = $false
    $formBody.Visible = $true
    $dialogBanner.Text = "MPF (Form Filling Page)"
    $script:modalState = "form"

    # Reset scroll positions to top
    $rightPanel.AutoScrollPosition = New-Object System.Drawing.Point(0, 0)

    # Clear all right controls
    foreach ($spec in $script:fieldSpecs) {
        $ctrl = $script:fieldControls[$spec.right_label]
        if ($ctrl -is [System.Windows.Forms.DateTimePicker]) {
            $ctrl.Value = [DateTime]::new(2026, 12, 5)
        } elseif ($ctrl -is [System.Windows.Forms.ComboBox]) {
            $ctrl.SelectedIndex = -1
        } elseif ($ctrl -is [System.Windows.Forms.TextBox]) {
            $ctrl.Text = ""
        }
    }

    if ($script:recordIndex -lt $records.Count) {
        $rec = $records[$script:recordIndex]
        $leftSourceBox.Text = [string]$rec.source_text
        $leftSourceBox.SelectionStart = 0
        $leftSourceBox.ScrollToCaret()
        $script:fieldControls["App No"].Text = [string]$rec.app_no
    } else {
        $leftSourceBox.Text = "No more records."
    }
    $lblProjInfo.Text = "Pro No: MPFSIM001`r`nStatus: OPEN`r`nTotal: 2500  Finish: $($script:finishCount)  Balance: $($script:balanceCount)"
    Write-SimState
}

$btnUpload.Add_MouseDown({ $script:inputTelemetry.upload_button_mouse_downs += 1 })
$btnUpload.Add_Click({
    if ($script:modalState -ne "form") { return }
    $delay = [int]$script:faults.confirm_delay_ms
    if ($delay -gt 0) {
        $t = New-Object System.Windows.Forms.Timer
        $t.Interval = $delay
        $t.Add_Tick({
            $this.Stop(); $this.Dispose()
            $script:modalState = "confirm"
            $confirmPanel.Visible = $true
            $confirmPanel.BringToFront()
            Write-SimState
        })
        $t.Start()
    } else {
        $script:modalState = "confirm"
        $confirmPanel.Visible = $true
        $confirmPanel.BringToFront()
        Write-SimState
    }
})

$btnConfirmNo.Add_MouseDown({ $script:inputTelemetry.no_button_mouse_downs += 1 })
$btnConfirmNo.Add_Click({
    $confirmPanel.Visible = $false
    $script:modalState = "form"
    Write-SimState
})

$btnConfirmYes.Add_MouseDown({ $script:inputTelemetry.yes_button_mouse_downs += 1 })
$btnConfirmYes.Add_Click({
    if ($script:modalState -ne "confirm") { return }
    $confirmPanel.Visible = $false
    $formBody.Visible = $false
    $statusBody.Visible = $true
    $progressBar.Visible = $true
    $btnTakeShot.Visible = $false
    $btnLoadAnother.Visible = $false
    $btnMainPage.Visible = $false
    $script:curApp = [string]$script:fieldControls["App No"].Text
    $dialogBanner.Text = "MPF (Uploading Form)"
    $lblStatusMsg.Text = "Kindly wait, we are Uploading the form ($($script:curApp)) to the server."
    $script:modalState = "uploading"
    Write-SimState

    $delay = [Math]::Max(50, [int]$script:faults.upload_delay_ms)
    $upTimer = New-Object System.Windows.Forms.Timer
    $upTimer.Interval = $delay
    $upTimer.Add_Tick({
        $this.Stop(); $this.Dispose()
        $appId = $script:curApp
        if ($script:faults.upload_error) {
            $progressBar.Visible = $false
            $lblStatusMsg.Text = "Error: Server validation failed for form ($appId)."
            $script:modalState = "error"
            Write-SimState
            return
        }
        # Capture authoritative submitted control values
        $submitted = [ordered]@{}
        foreach ($spec in $script:fieldSpecs) {
            $lbl = $spec.right_label
            $ctrl = $script:fieldControls[$lbl]
            if ($ctrl -is [System.Windows.Forms.DateTimePicker]) {
                $submitted[$lbl] = $ctrl.Value.ToString("dd MMMM yyyy", [System.Globalization.CultureInfo]::InvariantCulture)
            } elseif ($ctrl -is [System.Windows.Forms.ComboBox]) {
                $submitted[$lbl] = if ($null -ne $ctrl.SelectedItem) { [string]$ctrl.SelectedItem } else { "" }
            } else {
                $submitted[$lbl] = [string]$ctrl.Text
            }
        }
        [void]$script:uploads.Add([ordered]@{
            record_index = $script:recordIndex
            app_no       = $appId
            values       = $submitted
        })
        $script:finishCount += 1
        $script:balanceCount -= 1
        $lblProjInfo.Text = "Pro No: MPFSIM001`r`nStatus: OPEN`r`nTotal: 2500  Finish: $($script:finishCount)  Balance: $($script:balanceCount)"

        $progressBar.Visible = $false
        $lblStatusMsg.Text = "The form ($appId) upload has been completed successfully."
        $btnTakeShot.Visible = $true
        $btnLoadAnother.Visible = $true
        $btnMainPage.Visible = $true
        $script:modalState = "uploaded"
        Write-SimState
    })
    $upTimer.Start()
})

$btnLoadAnother.Add_MouseDown({ $script:inputTelemetry.load_button_mouse_downs += 1 })
$btnLoadAnother.Add_Click({
    if ($script:modalState -ne "uploaded") { return }
    $dialogBanner.Text = "MPF (Downloading Form)"
    $lblStatusMsg.Text = "Kindly wait, we are downloading the form from the server."
    $progressBar.Visible = $true
    $btnTakeShot.Visible = $false
    $btnLoadAnother.Visible = $false
    $btnMainPage.Visible = $false
    $script:modalState = "downloading"
    Write-SimState

    $delay = [Math]::Max(50, [int]$script:faults.download_delay_ms)
    $dlTimer = New-Object System.Windows.Forms.Timer
    $dlTimer.Interval = $delay
    $dlTimer.Add_Tick({
        $this.Stop(); $this.Dispose()
        if (-not $script:faults.stick_previous_record) {
            $script:recordIndex += 1
        }
        Load-CurrentRecord
    })
    $dlTimer.Start()
})

# Command polling timer (50 ms) — handles live test commands & state sync on STA UI thread
$cmdTimer = New-Object System.Windows.Forms.Timer
$cmdTimer.Interval = 50
$cmdTimer.Add_Tick({
    if (Test-Path $CommandPath) {
        try {
            $raw = Get-Content -Raw -Encoding UTF8 $CommandPath
            Remove-Item -Force $CommandPath -ErrorAction SilentlyContinue
            $cmd = $raw | ConvertFrom-Json
            if ($cmd.action -eq "close") {
                $form.Close()
                return
            } elseif ($cmd.action -eq "snapshot") {
                Write-SimState
            } elseif ($cmd.action -eq "set_faults") {
                foreach ($p in $cmd.faults.PSObject.Properties) {
                    $script:faults[$p.Name] = $p.Value
                }
                Write-SimState
            } elseif ($cmd.action -eq "load_record") {
                $script:recordIndex = [int]$cmd.index
                Load-CurrentRecord
            } elseif ($cmd.action -eq "steal_focus") {
                $script:focusPopup = New-Object System.Windows.Forms.Form
                $script:focusPopup.Text = "Simulated Focus Interrupter"
                $script:focusPopup.Size = New-Object System.Drawing.Size(260, 110)
                $script:focusPopup.TopMost = $true
                $pt = New-Object System.Windows.Forms.Timer
                $pt.Interval = [Math]::Max(150, [int]$cmd.duration_ms)
                $pt.Add_Tick({ $this.Stop(); $this.Dispose(); if ($null -ne $script:focusPopup) { $script:focusPopup.Close(); $script:focusPopup = $null }; $form.Activate() })
                $pt.Start()
                $script:focusPopup.Show()
                Write-SimState
            }
        } catch {
            # Ignore transient read collisions
        }
    }
})
$cmdTimer.Start()

$form.Add_Shown({
    Load-CurrentRecord
})

[System.Windows.Forms.Application]::Run($form)
