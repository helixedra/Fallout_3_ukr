#Requires -Version 5.1
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

# Ensure running as Administrator (needed for Program Files (x86))
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = "powershell.exe"
        $psi.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$($MyInvocation.MyCommand.Path)`""
        $psi.Verb = "runas"
        $proc = [System.Diagnostics.Process]::Start($psi)
        if ($proc) { $proc.WaitForExit() }
        exit 0
    } catch {
        [System.Windows.Forms.MessageBox]::Show(
            "Для встановлення в теку Program Files потрібні права адміністратора.",
            "Українізатор Fallout 3",
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Warning
        ) | Out-Null
    }
}

$FontMappings = [ordered]@{
    "sFontFile_1" = "Textures\Fonts\UKR_Glow_Monofonto_Large.fnt"
    "sFontFile_2" = "Textures\Fonts\UKR_Monofonto_Large.fnt"
    "sFontFile_3" = "Textures\Fonts\UKR_Glow_Monofonto_Medium.fnt"
    "sFontFile_4" = "Textures\Fonts\UKR_Monofonto_VeryLarge02_Dialogs2.fnt"
    "sFontFile_5" = "Textures\Fonts\UKR_Fixedsys_Comp_uniform_width.fnt"
    "sFontFile_6" = "Textures\Fonts\UKR_Glow_Monofonto_VL_Dialogs.fnt"
    "sFontFile_7" = "Textures\Fonts\UKR_Baked-in_Monofonto_Large.fnt"
    "sFontFile_8" = "Textures\Fonts\UKR_Glow_Futura_Caps_Large.fnt"
}

$EspName = "Fallout3_UKR_Menu.esp"

function Find-Fallout3Path {
    $candidates = New-Object System.Collections.Generic.List[string]

    # Registry keys (Steam, Bethesda, GOG)
    $regPaths = @(
        "HKLM:\SOFTWARE\WOW6432Node\Bethesda Softworks\Fallout3",
        "HKLM:\SOFTWARE\Bethesda Softworks\Fallout3",
        "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Steam App 22300",
        "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Steam App 22370",
        "HKLM:\SOFTWARE\WOW6432Node\GOG.com\Games\1454315831"
    )
    foreach ($rp in $regPaths) {
        if (Test-Path $rp) {
            $props = Get-ItemProperty $rp -ErrorAction SilentlyContinue
            foreach ($propName in @("Installed Path", "InstallLocation", "path")) {
                $val = $props.$propName
                if ($val -and (Test-Path $val)) {
                    $candidates.Add($val.TrimEnd('\'))
                }
            }
        }
    }

    # Common Steam / GOG / Epic paths across drives
    $drives = [System.IO.DriveInfo]::GetDrives() | Where-Object { $_.DriveType -eq 'Fixed' -and $_.IsReady }
    foreach ($d in $drives) {
        $root = $d.Name
        $candidates.Add("${root}Program Files (x86)\Steam\steamapps\common\Fallout 3")
        $candidates.Add("${root}Program Files (x86)\Steam\steamapps\common\Fallout 3 goty")
        $candidates.Add("${root}SteamLibrary\steamapps\common\Fallout 3")
        $candidates.Add("${root}SteamLibrary\steamapps\common\Fallout 3 goty")
        $candidates.Add("${root}Games\Fallout 3")
        $candidates.Add("${root}GOG Games\Fallout 3")
    }

    foreach ($c in $candidates) {
        if (Test-Path (Join-Path $c "Data\Fallout3.esm")) {
            return $c
        }
    }
    return ""
}

function Get-FalloutIniPath {
    $docs = [Environment]::GetFolderPath("MyDocuments")
    $ini = Join-Path $docs "My Games\Fallout3\FALLOUT.INI"
    if (Test-Path $ini) { return $ini }
    # Fallback: check OneDrive Documents and non-OneDrive Documents
    $alt1 = Join-Path $env:USERPROFILE "OneDrive\Documents\My Games\Fallout3\FALLOUT.INI"
    if (Test-Path $alt1) { return $alt1 }
    $alt2 = Join-Path $env:USERPROFILE "Documents\My Games\Fallout3\FALLOUT.INI"
    if (Test-Path $alt2) { return $alt2 }
    return $ini
}

function Get-PluginsTxtPath {
    return Join-Path $env:LOCALAPPDATA "Fallout3\plugins.txt"
}

function Update-FalloutIni {
    param([string]$IniPath, [string]$GameDir)

    $iniDir = Split-Path -Parent $IniPath
    if (-not (Test-Path $iniDir)) {
        New-Item -ItemType Directory -Path $iniDir -Force | Out-Null
    }
    if (-not (Test-Path $IniPath)) {
        $defaultIni = Join-Path $GameDir "Fallout_default.ini"
        if (Test-Path $defaultIni) {
            Copy-Item -Path $defaultIni -Destination $IniPath -Force
        } else {
            Set-Content -Path $IniPath -Value "[Fonts]`r`n" -Encoding Default
        }
    }

    $bak = "$IniPath.ukr_backup"
    if (-not (Test-Path $bak)) {
        Copy-Item -Path $IniPath -Destination $bak -Force
    }

    $lines = [System.IO.File]::ReadAllLines($IniPath, [System.Text.Encoding]::Default)
    $out = New-Object System.Collections.Generic.List[string]
    $inFonts = $false
    $fontsHandled = $false

    foreach ($line in $lines) {
        if ($line -match '^\s*\[(.+)\]\s*$') {
            $sec = $Matches[1].Trim()
            if ($inFonts) {
                $inFonts = $false
            }
            if ($sec -ieq "Fonts") {
                $inFonts = $true
                $fontsHandled = $true
                $out.Add("[Fonts]")
                foreach ($k in $FontMappings.Keys) {
                    $out.Add("$k=$($FontMappings[$k])")
                }
                continue
            }
        }
        if ($inFonts -and $line -match '^\s*sFontFile_[1-8]\s*=') {
            continue
        }
        $out.Add($line)
    }

    if (-not $fontsHandled) {
        $out.Add("")
        $out.Add("[Fonts]")
        foreach ($k in $FontMappings.Keys) {
            $out.Add("$k=$($FontMappings[$k])")
        }
    }

    [System.IO.File]::WriteAllLines($IniPath, $out.ToArray(), [System.Text.Encoding]::Default)
}

function Update-PluginsTxt {
    param([string]$PluginsPath)

    $dir = Split-Path -Parent $PluginsPath
    if (-not (Test-Path $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
    if (-not (Test-Path $PluginsPath)) {
        $init = @(
            "# This file is used by Fallout 3 to keep track of your downloaded content.",
            "# Please do not modify this file.",
            "Fallout3.esm",
            $EspName
        )
        [System.IO.File]::WriteAllLines($PluginsPath, $init, [System.Text.Encoding]::Default)
        return
    }

    $bak = "$PluginsPath.ukr_backup"
    if (-not (Test-Path $bak)) {
        Copy-Item -Path $PluginsPath -Destination $bak -Force
    }

    $lines = [System.IO.File]::ReadAllLines($PluginsPath, [System.Text.Encoding]::Default)
    $exists = $false
    foreach ($l in $lines) {
        if ($l.Trim() -ieq $EspName) { $exists = $true; break }
    }
    if (-not $exists) {
        $newLines = New-Object System.Collections.Generic.List[string]
        foreach ($l in $lines) { $newLines.Add($l) }
        $newLines.Add($EspName)
        [System.IO.File]::WriteAllLines($PluginsPath, $newLines.ToArray(), [System.Text.Encoding]::Default)
    }
}

# --- GUI ---
$bgDark    = [System.Drawing.Color]::FromArgb(20, 24, 20)
$bgPanel   = [System.Drawing.Color]::FromArgb(30, 38, 30)
$fgGreen   = [System.Drawing.Color]::FromArgb(80, 255, 130)
$fgLight   = [System.Drawing.Color]::FromArgb(220, 235, 220)
$fgMuted   = [System.Drawing.Color]::FromArgb(150, 175, 155)
$btnGreen  = [System.Drawing.Color]::FromArgb(34, 115, 58)
$btnRed    = [System.Drawing.Color]::FromArgb(125, 42, 42)
$btnGray   = [System.Drawing.Color]::FromArgb(52, 62, 54)

$form = New-Object System.Windows.Forms.Form
$form.Text = "Українізатор Fallout 3 — Встановлення"
$form.Size = New-Object System.Drawing.Size(580, 390)
$form.StartPosition = "CenterScreen"
$form.FormBorderStyle = "FixedDialog"
$form.MaximizeBox = $false
$form.BackColor = $bgDark
$form.ForeColor = $fgLight
$form.Font = New-Object System.Drawing.Font("Segoe UI", 9.5)

$lblTitle = New-Object System.Windows.Forms.Label
$lblTitle.Text = "УКРАЇНІЗАТОР FALLOUT 3 (100%)"
$lblTitle.Font = New-Object System.Drawing.Font("Segoe UI", 15, [System.Drawing.FontStyle]::Bold)
$lblTitle.ForeColor = $fgGreen
$lblTitle.Location = New-Object System.Drawing.Point(22, 18)
$lblTitle.AutoSize = $true
$form.Controls.Add($lblTitle)

$lblSub = New-Object System.Windows.Forms.Label
$lblSub.Text = "Повний переклад інтерфейсу, Піп-Боя, предметів, терміналів, квестів і всіх діалогів + HD-шрифти"
$lblSub.ForeColor = $fgMuted
$lblSub.Location = New-Object System.Drawing.Point(24, 52)
$lblSub.Size = New-Object System.Drawing.Size(530, 36)
$form.Controls.Add($lblSub)

$lblPath = New-Object System.Windows.Forms.Label
$lblPath.Text = "Тека встановленої гри Fallout 3:"
$lblPath.Location = New-Object System.Drawing.Point(24, 98)
$lblPath.AutoSize = $true
$form.Controls.Add($lblPath)

$txtPath = New-Object System.Windows.Forms.TextBox
$txtPath.Location = New-Object System.Drawing.Point(24, 122)
$txtPath.Size = New-Object System.Drawing.Size(420, 26)
$txtPath.BackColor = $bgPanel
$txtPath.ForeColor = $fgLight
$txtPath.BorderStyle = "FixedSingle"
$txtPath.Text = Find-Fallout3Path
$form.Controls.Add($txtPath)

$btnBrowse = New-Object System.Windows.Forms.Button
$btnBrowse.Text = "Огляд..."
$btnBrowse.Location = New-Object System.Drawing.Point(452, 121)
$btnBrowse.Size = New-Object System.Drawing.Size(96, 26)
$btnBrowse.FlatStyle = "Flat"
$btnBrowse.BackColor = $btnGray
$btnBrowse.ForeColor = $fgLight
$btnBrowse.FlatAppearance.BorderColor = $fgMuted
$form.Controls.Add($btnBrowse)

$txtLog = New-Object System.Windows.Forms.TextBox
$txtLog.Location = New-Object System.Drawing.Point(24, 162)
$txtLog.Size = New-Object System.Drawing.Size(524, 118)
$txtLog.Multiline = $true
$txtLog.ReadOnly = $true
$txtLog.ScrollBars = "Vertical"
$txtLog.BackColor = $bgPanel
$txtLog.ForeColor = $fgLight
$txtLog.BorderStyle = "FixedSingle"
$txtLog.Font = New-Object System.Drawing.Font("Consolas", 9)
$form.Controls.Add($txtLog)

function Write-Log {
    param([string]$Msg)
    $txtLog.AppendText("$Msg`r`n")
    $txtLog.Refresh()
}

if ($txtPath.Text) {
    Write-Log "[OK] Знайдено Fallout 3: $($txtPath.Text)"
} else {
    Write-Log "[!] Гру не знайдено автоматично. Вкажіть теку з Fallout3.exe через кнопку «Огляд...»."
}
Write-Log "Конфіг: $(Get-FalloutIniPath)"
Write-Log "Плагіни: $(Get-PluginsTxtPath)"

$btnInstall = New-Object System.Windows.Forms.Button
$btnInstall.Text = "Встановити українізатор"
$btnInstall.Location = New-Object System.Drawing.Point(24, 296)
$btnInstall.Size = New-Object System.Drawing.Size(250, 38)
$btnInstall.FlatStyle = "Flat"
$btnInstall.BackColor = $btnGreen
$btnInstall.ForeColor = [System.Drawing.Color]::White
$btnInstall.Font = New-Object System.Drawing.Font("Segoe UI", 10, [System.Drawing.FontStyle]::Bold)
$btnInstall.FlatAppearance.BorderSize = 0
$form.Controls.Add($btnInstall)

$btnUninstall = New-Object System.Windows.Forms.Button
$btnUninstall.Text = "Видалити українізатор"
$btnUninstall.Location = New-Object System.Drawing.Point(286, 296)
$btnUninstall.Size = New-Object System.Drawing.Size(172, 38)
$btnUninstall.FlatStyle = "Flat"
$btnUninstall.BackColor = $btnRed
$btnUninstall.ForeColor = [System.Drawing.Color]::White
$btnUninstall.FlatAppearance.BorderSize = 0
$form.Controls.Add($btnUninstall)

$btnClose = New-Object System.Windows.Forms.Button
$btnClose.Text = "Закрити"
$btnClose.Location = New-Object System.Drawing.Point(468, 296)
$btnClose.Size = New-Object System.Drawing.Size(80, 38)
$btnClose.FlatStyle = "Flat"
$btnClose.BackColor = $btnGray
$btnClose.ForeColor = $fgLight
$btnClose.FlatAppearance.BorderSize = 0
$form.Controls.Add($btnClose)

$btnBrowse.Add_Click({
    $fbd = New-Object System.Windows.Forms.FolderBrowserDialog
    $fbd.Description = "Оберіть теку встановленої гри Fallout 3 (де знаходиться папка Data)"
    if ($txtPath.Text -and (Test-Path $txtPath.Text)) {
        $fbd.SelectedPath = $txtPath.Text
    }
    if ($fbd.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
        $txtPath.Text = $fbd.SelectedPath
        if (Test-Path (Join-Path $fbd.SelectedPath "Data\Fallout3.esm")) {
            Write-Log "[OK] Обрано теку гри: $($fbd.SelectedPath)"
        } else {
            Write-Log "[!] Увага: у вибраній теці не знайдено Data\Fallout3.esm!"
        }
    }
})

$btnInstall.Add_Click({
    $gameDir = $txtPath.Text.Trim()
    if (-not $gameDir -or -not (Test-Path (Join-Path $gameDir "Data\Fallout3.esm"))) {
        [System.Windows.Forms.MessageBox]::Show(
            "У вказаній теці не знайдено Data\Fallout3.esm.`r`nБудь ласка, оберіть правильну теку гри Fallout 3.",
            "Помилка",
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Error
        ) | Out-Null
        return
    }

    try {
        $txtLog.Clear()
        Write-Log "Початок встановлення..."

        $dataDir = Join-Path $gameDir "Data"
        $fontsDir = Join-Path $dataDir "Textures\Fonts"
        if (-not (Test-Path $fontsDir)) {
            New-Item -ItemType Directory -Path $fontsDir -Force | Out-Null
        }

        # Copy ESP
        $srcEsp = Join-Path $ScriptDir $EspName
        Copy-Item -Path $srcEsp -Destination (Join-Path $dataDir $EspName) -Force
        Write-Log "[OK] Скопійовано $EspName"

        # Copy Fonts
        $fontFiles = Get-ChildItem -Path $ScriptDir -Filter "UKR_*"
        foreach ($ff in $fontFiles) {
            Copy-Item -Path $ff.FullName -Destination (Join-Path $fontsDir $ff.Name) -Force
        }
        Write-Log "[OK] Встановлено $($fontFiles.Count) файлів шрифтів у Data\Textures\Fonts\"

        # Update FALLOUT.INI
        $iniPath = Get-FalloutIniPath
        Update-FalloutIni -IniPath $iniPath -GameDir $gameDir
        Write-Log "[OK] Оновлено шрифти у $iniPath"

        # Update plugins.txt
        $pluginsPath = Get-PluginsTxtPath
        Update-PluginsTxt -PluginsPath $pluginsPath
        Write-Log "[OK] Підключено плагін у $pluginsPath"

        Write-Log ""
        Write-Log "=== ВСТАНОВЛЕННЯ ЗАВЕРШЕНО УСПІШНО! ==="
        [System.Windows.Forms.MessageBox]::Show(
            "Українізатор Fallout 3 успішно встановлено!`r`n`r`nМожна запускати гру.",
            "Готово",
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Information
        ) | Out-Null
    } catch {
        Write-Log "[ПОМИЛКА] $($_.Exception.Message)"
        [System.Windows.Forms.MessageBox]::Show(
            "Під час встановлення виникла помилка:`r`n$($_.Exception.Message)",
            "Помилка",
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Error
        ) | Out-Null
    }
})

$btnUninstall.Add_Click({
    $gameDir = $txtPath.Text.Trim()
    try {
        $txtLog.Clear()
        Write-Log "Видалення українізатора..."

        if ($gameDir -and (Test-Path $gameDir)) {
            $espPath = Join-Path $gameDir "Data\$EspName"
            if (Test-Path $espPath) {
                Remove-Item -Path $espPath -Force
                Write-Log "[OK] Видалено $EspName"
            }
            $fontsDir = Join-Path $gameDir "Data\Textures\Fonts"
            if (Test-Path $fontsDir) {
                Get-ChildItem -Path $fontsDir -Filter "UKR_*" | Remove-Item -Force
                Write-Log "[OK] Видалено українські шрифти"
            }
        }

        $iniPath = Get-FalloutIniPath
        $iniBak = "$iniPath.ukr_backup"
        if (Test-Path $iniBak) {
            Copy-Item -Path $iniBak -Destination $iniPath -Force
            Remove-Item -Path $iniBak -Force
            Write-Log "[OK] Відновлено FALLOUT.INI з резервної копії"
        }

        $pluginsPath = Get-PluginsTxtPath
        $plugBak = "$pluginsPath.ukr_backup"
        if (Test-Path $plugBak) {
            Copy-Item -Path $plugBak -Destination $pluginsPath -Force
            Remove-Item -Path $plugBak -Force
            Write-Log "[OK] Відновлено plugins.txt з резервної копії"
        } elseif (Test-Path $pluginsPath) {
            $lines = [System.IO.File]::ReadAllLines($pluginsPath, [System.Text.Encoding]::Default) | Where-Object { $_.Trim() -ine $EspName }
            [System.IO.File]::WriteAllLines($pluginsPath, $lines, [System.Text.Encoding]::Default)
            Write-Log "[OK] Прибрано $EspName з plugins.txt"
        }

        Write-Log ""
        Write-Log "=== УКРАЇНІЗАТОР ВИДАЛЕНО ==="
        [System.Windows.Forms.MessageBox]::Show(
            "Українізатор успішно видалено, оригінальні налаштування відновлено.",
            "Видалено",
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Information
        ) | Out-Null
    } catch {
        Write-Log "[ПОМИЛКА] $($_.Exception.Message)"
    }
})

$btnClose.Add_Click({ $form.Close() })
[void]$form.ShowDialog()
