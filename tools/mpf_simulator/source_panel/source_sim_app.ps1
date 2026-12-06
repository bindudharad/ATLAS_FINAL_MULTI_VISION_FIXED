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
$renderMode = if ($cfg.render_mode) { [string]$cfg.render_mode } else { "uia_richtext" } # uia_richtext | visual_ocr_only | uia_labels

$script:recordIndex = 0
$script:currentText = ""
$script:leftMouseWheels = 0
$script:rightMouseWheels = 0
$script:rightControlsTouched = 0
$script:sourceLines = @()

# ---------------------------------------------------------------------------
# Main Window replicating MPF v7.3 Left Source Panel + Chrome + Decoy Right Form
# ---------------------------------------------------------------------------
$form = New-Object System.Windows.Forms.Form
$form.Text = "MPF Form Filling Software (7.3) - [SOURCE_SIMULATOR:$renderMode]"
$form.Size = New-Object System.Drawing.Size(1160, 720)
$form.StartPosition = [System.Windows.Forms.FormStartPosition]::Manual
$form.Location = New-Object System.Drawing.Point(50, 50)
$form.BackColor = [System.Drawing.Color]::FromArgb(132, 132, 132)
$form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::FixedSingle
$form.MaximizeBox = $false

# Header chrome
$header = New-Object System.Windows.Forms.Panel
$header.Location = New-Object System.Drawing.Point(0, 0)
$header.Size = New-Object System.Drawing.Size(1160, 42)
$header.BackColor = [System.Drawing.Color]::FromArgb(118, 118, 118)
$lblHdr = New-Object System.Windows.Forms.Label
$lblHdr.Text = "MPF Form Filling Software (7.3)   Shift Time Left: 03:59:53"
$lblHdr.Location = New-Object System.Drawing.Point(14, 10)
$lblHdr.AutoSize = $true
$lblHdr.Font = New-Object System.Drawing.Font("Segoe UI", 11, [System.Drawing.FontStyle]::Bold)
$header.Controls.Add($lblHdr)
$form.Controls.Add($header)

# Far-left sidebar chrome (Project Details — MUST BE EXCLUDED)
$sidebar = New-Object System.Windows.Forms.Panel
$sidebar.Location = New-Object System.Drawing.Point(4, 48)
$sidebar.Size = New-Object System.Drawing.Size(180, 626)
$sidebar.BackColor = [System.Drawing.Color]::FromArgb(124, 124, 124)
$sidebar.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle
$lblProj = New-Object System.Windows.Forms.Label
$lblProj.Text = "Project Details"
$lblProj.BackColor = [System.Drawing.Color]::FromArgb(74, 232, 198)
$lblProj.Location = New-Object System.Drawing.Point(2, 2)
$lblProj.Size = New-Object System.Drawing.Size(174, 24)
$lblProj.TextAlign = [System.Drawing.ContentAlignment]::MiddleCenter
$lblProjBody = New-Object System.Windows.Forms.Label
$lblProjBody.Text = "Pro No: MPFSIM99`r`nStatus: OPEN`r`nFinish: 12  Balance: 2488"
$lblProjBody.Location = New-Object System.Drawing.Point(6, 32)
$lblProjBody.Size = New-Object System.Drawing.Size(166, 68)
$btnStart = New-Object System.Windows.Forms.Button
$btnStart.Text = "Start MPF"; $btnStart.Location = New-Object System.Drawing.Point(6, 108); $btnStart.Size = New-Object System.Drawing.Size(78, 26)
$btnView = New-Object System.Windows.Forms.Button
$btnView.Text = "View Pro"; $btnView.Location = New-Object System.Drawing.Point(90, 108); $btnView.Size = New-Object System.Drawing.Size(78, 26)
$sidebar.Controls.AddRange(@($lblProj, $lblProjBody, $btnStart, $btnView))
$form.Controls.Add($sidebar)

# Centered Dialog Frame
$dialog = New-Object System.Windows.Forms.Panel
$dialog.Location = New-Object System.Drawing.Point(194, 48)
$dialog.Size = New-Object System.Drawing.Size(942, 626)
$dialog.BackColor = [System.Drawing.Color]::White
$dialog.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle
$form.Controls.Add($dialog)

$banner = New-Object System.Windows.Forms.Label
$banner.Text = "MPF (Form Filling Page)"
$banner.Dock = [System.Windows.Forms.DockStyle]::Top
$banner.Height = 30
$banner.BackColor = [System.Drawing.Color]::FromArgb(120, 120, 120)
$banner.ForeColor = [System.Drawing.Color]::White
$banner.TextAlign = [System.Drawing.ContentAlignment]::MiddleCenter
$dialog.Controls.Add($banner)

# LEFT SOURCE PANEL (upper-left inside dialog, stops above Shift Details)
$leftRich = $null
$leftScrollPanel = $null
$paintCanvas = $null
$labelContainer = $null

if ($renderMode -eq "uia_richtext") {
    $leftRich = New-Object System.Windows.Forms.RichTextBox
    $leftRich.Name = "txtSourcePanel"
    $leftRich.AccessibleName = "Record summary"
    $leftRich.Location = New-Object System.Drawing.Point(8, 38)
    $leftRich.Size = New-Object System.Drawing.Size(452, 430)
    $leftRich.ReadOnly = $true
    $leftRich.BackColor = [System.Drawing.Color]::White
    $leftRich.ScrollBars = [System.Windows.Forms.RichTextBoxScrollBars]::Vertical
    $leftRich.WordWrap = $false
    $leftRich.Font = New-Object System.Drawing.Font("Segoe UI", 10, [System.Drawing.FontStyle]::Regular)
    $leftRich.Add_MouseWheel({ $script:leftMouseWheels += 1 })
    $dialog.Controls.Add($leftRich)
} elseif ($renderMode -eq "visual_ocr_only") {
    # Owner-drawn scrollable Panel: ZERO UIA text nodes / ZERO WM_GETTEXT!
    # Forces real mouse-wheel scrolling + real screenshots + real PaddleOCR!
    $leftScrollPanel = New-Object System.Windows.Forms.Panel
    $leftScrollPanel.Name = "pnlVisualSource"
    $leftScrollPanel.Location = New-Object System.Drawing.Point(8, 38)
    $leftScrollPanel.Size = New-Object System.Drawing.Size(452, 430)
    $leftScrollPanel.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle
    $leftScrollPanel.BackColor = [System.Drawing.Color]::White
    $leftScrollPanel.AutoScroll = $true
    $leftScrollPanel.Add_MouseWheel({ $script:leftMouseWheels += 1 })

    $paintCanvas = New-Object System.Windows.Forms.PictureBox
    $paintCanvas.Location = New-Object System.Drawing.Point(0, 0)
    $paintCanvas.Size = New-Object System.Drawing.Size(426, 1200)
    $paintCanvas.BackColor = [System.Drawing.Color]::White
    $paintCanvas.Add_MouseWheel({ $script:leftMouseWheels += 1 })
    $paintCanvas.Add_Paint({
        param($sender, $e)
        $g = $e.Graphics
        $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::ClearTypeGridFit
        $fontNormal = New-Object System.Drawing.Font("Segoe UI", 11, [System.Drawing.FontStyle]::Regular)
        $fontHdr = New-Object System.Drawing.Font("Segoe UI", 11, [System.Drawing.FontStyle]::Bold)
        $brushTxt = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::Black)
        $brushHdr = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(15, 70, 95))
        $y = 8
        foreach ($ln in $script:sourceLines) {
            if ($ln -match "Information$") {
                $g.DrawString($ln, $fontHdr, $brushHdr, 10, $y)
                $y += 28
            } else {
                $g.DrawString($ln, $fontNormal, $brushTxt, 10, $y)
                $y += 26
            }
        }
        $fontNormal.Dispose(); $fontHdr.Dispose(); $brushTxt.Dispose(); $brushHdr.Dispose()
    })
    $leftScrollPanel.Controls.Add($paintCanvas)
    $dialog.Controls.Add($leftScrollPanel)
} else {
    # uia_labels: individual static Label rows inside scrollable Panel (tests Channel 2)
    $leftScrollPanel = New-Object System.Windows.Forms.Panel
    $leftScrollPanel.Name = "pnlLabelSource"
    $leftScrollPanel.Location = New-Object System.Drawing.Point(8, 38)
    $leftScrollPanel.Size = New-Object System.Drawing.Size(452, 430)
    $leftScrollPanel.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle
    $leftScrollPanel.BackColor = [System.Drawing.Color]::White
    $leftScrollPanel.AutoScroll = $true
    $leftScrollPanel.Add_MouseWheel({ $script:leftMouseWheels += 1 })
    $dialog.Controls.Add($leftScrollPanel)
}

# Lower-left Shift Details noise card (MUST BE EXCLUDED)
$shiftCard = New-Object System.Windows.Forms.Panel
$shiftCard.Location = New-Object System.Drawing.Point(8, 476)
$shiftCard.Size = New-Object System.Drawing.Size(452, 140)
$shiftCard.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle
$lblShiftHdr = New-Object System.Windows.Forms.Label
$lblShiftHdr.Text = "Shift Details"
$lblShiftHdr.BackColor = [System.Drawing.Color]::FromArgb(74, 232, 198)
$lblShiftHdr.Dock = [System.Windows.Forms.DockStyle]::Top
$lblShiftHdr.Height = 24
$lblShiftHdr.TextAlign = [System.Drawing.ContentAlignment]::MiddleCenter
$lblShiftInfo = New-Object System.Windows.Forms.Label
$lblShiftInfo.Text = "Pro No: MPFNOISE999`r`nShift: 1   From: 09:00   To: 13:00"
$lblShiftInfo.Location = New-Object System.Drawing.Point(10, 32)
$lblShiftInfo.Size = New-Object System.Drawing.Size(420, 56)
$lblRedTimer = New-Object System.Windows.Forms.Label
$lblRedTimer.Text = "03:59:53"
$lblRedTimer.BackColor = [System.Drawing.Color]::FromArgb(204, 0, 0)
$lblRedTimer.ForeColor = [System.Drawing.Color]::White
$lblRedTimer.Dock = [System.Windows.Forms.DockStyle]::Bottom
$lblRedTimer.Height = 30
$lblRedTimer.TextAlign = [System.Drawing.ContentAlignment]::MiddleCenter
$shiftCard.Controls.AddRange(@($lblShiftInfo, $lblShiftHdr, $lblRedTimer))
$dialog.Controls.Add($shiftCard)

# DECOY RIGHT DESTINATION FORM (contains POISON values — MUST NEVER BE READ OR TOUCHED!)
$rightPanel = New-Object System.Windows.Forms.Panel
$rightPanel.Name = "pnlRightFormDecoy"
$rightPanel.Location = New-Object System.Drawing.Point(470, 38)
$rightPanel.Size = New-Object System.Drawing.Size(462, 578)
$rightPanel.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle
$rightPanel.AutoScroll = $true
$rightPanel.BackColor = [System.Drawing.Color]::White
$rightPanel.Add_MouseWheel({ $script:rightMouseWheels += 1 })
$dialog.Controls.Add($rightPanel)

$decoyFields = @(
    @("App No", "99999999"),
    @("Full Name", "DECOY_RIGHT_SIDE_NAME"),
    @("State", "DECOY_RIGHT_STATE"),
    @("Cast", "DECOY_RIGHT_CAST"),
    @("Education", "DECOY_RIGHT_EDUCATION")
)
$ry = 14
foreach ($pair in $decoyFields) {
    $dl = New-Object System.Windows.Forms.Label
    $dl.Text = $pair[0]
    $dl.Location = New-Object System.Drawing.Point(10, ($ry + 4))
    $dl.Size = New-Object System.Drawing.Size(110, 20)
    $tb = New-Object System.Windows.Forms.TextBox
    $tb.Text = $pair[1]
    $tb.Location = New-Object System.Drawing.Point(130, $ry)
    $tb.Size = New-Object System.Drawing.Size(300, 24)
    $tb.Add_MouseDown({ $script:rightControlsTouched += 1 })
    $tb.Add_KeyDown({ $script:rightControlsTouched += 1 })
    $rightPanel.Controls.AddRange(@($dl, $tb))
    $ry += 38
}
$btnUploadDecoy = New-Object System.Windows.Forms.Button
$btnUploadDecoy.Text = "Upload Details"
$btnUploadDecoy.Location = New-Object System.Drawing.Point(10, 510)
$btnUploadDecoy.Size = New-Object System.Drawing.Size(420, 40)
$btnUploadDecoy.Add_MouseDown({ $script:rightControlsTouched += 1 })
$btnUploadDecoy.Add_Click({ $script:rightControlsTouched += 1 })
$rightPanel.Controls.Add($btnUploadDecoy)

function Write-SimState {
    $leftScrollY = 0
    if ($null -ne $leftRich) {
        $leftScrollY = [int](-$leftRich.GetPositionFromCharIndex(0).Y)
    } elseif ($null -ne $leftScrollPanel) {
        $leftScrollY = [int](-$leftScrollPanel.AutoScrollPosition.Y)
    }
    $curApp = if ($script:recordIndex -lt $records.Count) { [string]$records[$script:recordIndex].app_no } else { "" }
    $payload = [ordered]@{
        pid                    = $PID
        hwnd                   = [int64]$form.Handle
        title                  = $form.Text
        render_mode            = $renderMode
        record_index           = $script:recordIndex
        record_count           = $records.Count
        current_app            = $curApp
        left_scroll_y          = $leftScrollY
        right_scroll_y         = [int](-$rightPanel.AutoScrollPosition.Y)
        left_mouse_wheels      = $script:leftMouseWheels
        right_mouse_wheels     = $script:rightMouseWheels
        right_controls_touched = $script:rightControlsTouched
    }
    $tmp = "$StatePath.tmp"
    [System.IO.File]::WriteAllText($tmp, ($payload | ConvertTo-Json -Depth 6), [System.Text.Encoding]::UTF8)
    Move-Item -Force $tmp $StatePath
}

function Apply-SourceText([string]$text) {
    $script:currentText = $text
    $script:sourceLines = @($text -split "`r?`n" | Where-Object { $_ -ne "" })
    if ($null -ne $leftRich) {
        $leftRich.Text = $text
        $leftRich.SelectionStart = 0
        $leftRich.ScrollToCaret()
    } elseif ($renderMode -eq "visual_ocr_only" -and $null -ne $paintCanvas) {
        $leftScrollPanel.AutoScrollPosition = New-Object System.Drawing.Point(0, 0)
        $neededH = [Math]::Max(440, ($script:sourceLines.Count * 28) + 40)
        $paintCanvas.Size = New-Object System.Drawing.Size(426, $neededH)
        $paintCanvas.Invalidate()
        $paintCanvas.Update()
    } elseif ($renderMode -eq "uia_labels" -and $null -ne $leftScrollPanel) {
        $leftScrollPanel.AutoScrollPosition = New-Object System.Drawing.Point(0, 0)
        $leftScrollPanel.Controls.Clear()
        $ly = 8
        foreach ($ln in $script:sourceLines) {
            $rowLbl = New-Object System.Windows.Forms.Label
            $rowLbl.Text = $ln
            $rowLbl.Location = New-Object System.Drawing.Point(8, $ly)
            $rowLbl.Size = New-Object System.Drawing.Size(415, 22)
            $rowLbl.Font = New-Object System.Drawing.Font("Segoe UI", 9.5)
            $leftScrollPanel.Controls.Add($rowLbl)
            $ly += 24
        }
    }
    Write-SimState
}

function Load-Record([int]$idx) {
    $script:recordIndex = $idx
    if ($idx -ge 0 -and $idx -lt $records.Count) {
        Apply-SourceText ([string]$records[$idx].source_text)
    } else {
        Apply-SourceText "No more records."
    }
}

$cmdTimer = New-Object System.Windows.Forms.Timer
$cmdTimer.Interval = 40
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
            } elseif ($cmd.action -eq "load_record") {
                Load-Record ([int]$cmd.index)
            } elseif ($cmd.action -eq "update_text") {
                Apply-SourceText ([string]$cmd.text)
            }
        } catch {
        }
    }
})
$cmdTimer.Start()

$form.Add_Shown({ Load-Record 0 })
[System.Windows.Forms.Application]::Run($form)
