<# : batch part - runs first in cmd, then hands the rest to PowerShell
@echo off
title Mo Green - PC check
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Asking Windows for administrator rights... click Yes.
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex ([IO.File]::ReadAllText('%~f0'))"
exit /b
: end of batch part #>
$ErrorActionPreference = 'Continue'
$script:report = New-Object System.Collections.Generic.List[string]
$script:problems = New-Object System.Collections.Generic.List[string]
$script:notes = New-Object System.Collections.Generic.List[string]

function Say([string]$text, [string]$color = 'Gray') {
    Write-Host $text -ForegroundColor $color
    $script:report.Add($text)
}
function Section([string]$title) { Say ''; Say "== $title ==" 'Cyan' }
function Ok([string]$text)   { Say "  [OK]   $text" 'Green' }
function Bad([string]$text)  { Say "  [FAIL] $text" 'Red' }
function Warn([string]$text) { Say "  [!]    $text" 'Yellow' }
function Info([string]$text) { Say "         $text" 'Gray' }

function Hex([long]$code) { '0x{0:X8}' -f ($code -band 0xFFFFFFFFL) }
function ErrText([int]$code) {
    $h = Hex $code
    $extra = ''
    switch ($h) {
        '0x80280084' { $extra = ' (TPM_RC_VALUE: the chip refused a setting it was asked to use, typical of old chip firmware)' }
        '0x802800A6' { $extra = ' (TPM_RC_CURVE: the chip does not support this elliptic curve)' }
        '0x80280081' { $extra = ' (TPM_RC_ASYMMETRIC: the chip does not support this key type)' }
        '0x80280921' { $extra = ' (TPM_RC_LOCKOUT: the chip is locked out after too many failed attempts)' }
    }
    $msg = ''
    try { $msg = (New-Object System.ComponentModel.Win32Exception($code)).Message } catch {}
    "$h $msg$extra".Trim()
}

Clear-Host
Say 'Mo Green - PC check for trading' 'Green'
Say ('Checked: ' + (Get-Date -Format 'yyyy-MM-dd HH:mm'))
Say 'This only reads information and creates temporary test keys, which it deletes again.'

# ---------------------------------------------------------------- Computer
Section 'Computer'
try {
    $os  = Get-CimInstance Win32_OperatingSystem
    $cs  = Get-CimInstance Win32_ComputerSystem
    $cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
    Info "Model:     $($cs.Manufacturer) $($cs.Model)"
    Info "Windows:   $($os.Caption) $($os.Version) (build $($os.BuildNumber))"
    Info "Processor: $($cpu.Name.Trim())"
    if ([int]$os.BuildNumber -lt 22000) { $script:notes.Add('Windows 10: Microsoft no longer updates it. Windows 11 PCs always have a modern security chip.') }
} catch { Warn "Could not read computer details: $($_.Exception.Message)" }

# ---------------------------------------------------------------- TPM basics
Section 'Security chip (TPM)'
$vendor = ''; $fw = ''; $spec = ''
$tpm = $null
try { $tpm = Get-CimInstance -Namespace 'root\cimv2\Security\MicrosoftTpm' -ClassName Win32_Tpm -ErrorAction Stop } catch {}
if (-not $tpm) {
    Bad 'No security chip (TPM) found, or it is turned off in the PC setup screen.'
    $script:problems.Add('No security chip was found. This PC cannot place orders through younit.')
} else {
    $id = [uint32]$tpm.ManufacturerId
    $chars = @((($id -shr 24) -band 0xFF), (($id -shr 16) -band 0xFF), (($id -shr 8) -band 0xFF), ($id -band 0xFF)) |
        Where-Object { $_ -ge 32 -and $_ -lt 127 } | ForEach-Object { [char]$_ }
    $vendor = (-join $chars).Trim()
    if (-not $vendor) { try { $vendor = ([string](Get-Tpm).ManufacturerIdTxt).Trim() } catch {} }
    $fw = [string]$tpm.ManufacturerVersion
    $spec = ([string]$tpm.SpecVersion).Split(',')[0].Trim()
    $names = @{
        'IFX' = 'Infineon (separate chip)'; 'INTC' = 'Intel (firmware chip inside the processor, "PTT")';
        'AMD' = 'AMD (firmware chip inside the processor)'; 'NTC' = 'Nuvoton (separate chip)';
        'STM' = 'STMicroelectronics (separate chip)'; 'MSFT' = 'Microsoft (Pluton or virtual chip)';
        'ATML' = 'Atmel (separate chip)'; 'NTZ' = 'Nationz (separate chip)'; 'QCOM' = 'Qualcomm (firmware chip)'
    }
    $vname = $names[$vendor]; if (-not $vname) { $vname = 'unknown maker' }
    Info "Maker:     $vendor - $vname"
    Info "Firmware:  $fw"
    Info "Version:   TPM $spec"
    if ($spec -notlike '2*') {
        Bad "This is a TPM $spec chip. Trading needs TPM 2.0."
        $script:problems.Add("The chip is TPM $spec, but trading needs TPM 2.0.")
    } else { Ok 'TPM 2.0' }

    if (@('INTC','AMD','MSFT','QCOM') -contains $vendor) {
        Bad 'This is a firmware chip (built into the processor). younit does not accept firmware chips.'
        $script:problems.Add('younit refuses firmware chips (Intel, AMD, Microsoft Pluton, Qualcomm): "the chip''s EK certificate is not stored on the chip (firmware TPMs are not supported)". Use a PC with a separate chip (maker IFX, NTC or STM), common in business laptops.')
    } else { Ok 'Separate security chip (not a firmware chip)' }
    if ($vendor -eq 'IFX' -and $fw -match '^(\d+)\.(\d+)') {
        $major = [int]$Matches[1]; $minor = [int]$Matches[2]
        if ($major -lt 7 -and ($major -lt 5 -or ($major -eq 5 -and $minor -lt 62))) {
            Warn "Old Infineon firmware ($fw). Your Surface Pro 3 had this exact version and failed."
            $script:notes.Add("Old Infineon chip firmware ($fw). Updating it to 5.62 or later may help.")
        }
    }
}

try {
    $gt = Get-Tpm -ErrorAction Stop
    if ($gt.TpmReady) { Ok 'Chip is ready for use' } else { Bad 'Chip is not ready (Windows has not finished setting it up)'; $script:problems.Add('Windows says the chip is not ready. Open tpm.msc to see what it needs.') }
    if ($gt.LockedOut) { Bad 'Chip is LOCKED OUT after too many failed attempts'; $script:problems.Add('The chip is locked out. It unlocks by itself after some time (often hours).') }
} catch { Warn "Could not read chip status: $($_.Exception.Message)" }

# ---------------------------------------------------------------- tpmtool
$attReady = $null; $attCap = $null
try {
    $tt = & tpmtool.exe getdeviceinformation 2>$null
    if ($tt) {
        foreach ($line in $tt) {
            if ($line -match 'Ready For Attestation:\s*(\w+)')      { $attReady = ($Matches[1] -eq 'True') }
            if ($line -match 'Is Capable For Attestation:\s*(\w+)') { $attCap = ($Matches[1] -eq 'True') }
        }
        if ($attCap -eq $false) { Bad 'Chip is NOT capable of attestation (proving it is genuine)'; $script:problems.Add('Windows says this chip cannot prove it is genuine (attestation). younit needs this.') }
        elseif ($attReady -eq $true) { Ok 'Chip is ready to prove it is genuine (attestation)' }
        elseif ($attReady -eq $false) { Warn 'Chip can prove it is genuine, but is not ready yet (attestation not ready)'; $script:notes.Add('Attestation is not ready. Windows usually finishes this by itself after a restart and an internet connection.') }
    }
} catch {}

# ---------------------------------------------------------------- EK certificate
Section "Chip's manufacturer certificate (proof it is genuine)"
$ekCount = 0
try {
    $ek = Get-TpmEndorsementKeyInfo -HashAlgorithm sha256 -ErrorAction Stop
    $certs = @($ek.ManufacturerCertificates) + @($ek.AdditionalCertificates) | Where-Object { $_ }
    $ekCount = @($certs).Count
    if ($ekCount -gt 0) {
        Ok "$ekCount certificate(s) found"
        foreach ($c in $certs) { Info ("Issued by: " + $c.Issuer + "  (valid until " + $c.NotAfter.ToString('yyyy-MM-dd') + ")") }
    } else {
        Bad 'No manufacturer certificate is stored for this chip'
        $script:problems.Add('The chip has no manufacturer certificate on this PC, so younit cannot check it is genuine. This is a likely cause of "chip not trusted".')
        if ($vendor -eq 'INTC' -or $vendor -eq 'AMD') {
            Info 'Intel and AMD firmware chips get this certificate from the internet through Windows.'
            $ans = Read-Host '         Type Y and press Enter to ask Windows to download it now (or just press Enter to skip)'
            if ($ans -match '^[Yy]') {
                try {
                    Start-ScheduledTask -TaskPath '\Microsoft\Windows\TPM\' -TaskName 'Tpm-Maintenance' -ErrorAction Stop
                    Info 'Asked Windows to fetch it. Wait 2 minutes, then run this check again.'
                } catch { Warn "Could not start the Windows task: $($_.Exception.Message)" }
            }
        }
    }
} catch { Warn "Could not read the certificate: $($_.Exception.Message)" }

# ---------------------------------------------------------------- Key tests
Section 'Test: can the chip make the keys younit needs?'
$csCode = @'
using System;
using System.Runtime.InteropServices;
public static class MgNcrypt {
  [DllImport("ncrypt.dll", CharSet = CharSet.Unicode)] public static extern int NCryptOpenStorageProvider(out IntPtr phProvider, string pszProviderName, int dwFlags);
  [DllImport("ncrypt.dll", CharSet = CharSet.Unicode)] public static extern int NCryptCreatePersistedKey(IntPtr hProvider, out IntPtr phKey, string pszAlgId, string pszKeyName, int dwLegacyKeySpec, int dwFlags);
  [DllImport("ncrypt.dll", CharSet = CharSet.Unicode)] public static extern int NCryptSetProperty(IntPtr hObject, string pszProperty, byte[] pbInput, int cbInput, int dwFlags);
  [DllImport("ncrypt.dll")] public static extern int NCryptFinalizeKey(IntPtr hKey, int dwFlags);
  [DllImport("ncrypt.dll")] public static extern int NCryptSignHash(IntPtr hKey, IntPtr pPaddingInfo, byte[] pbHashValue, int cbHashValue, byte[] pbSignature, int cbSignature, out int pcbResult, int dwFlags);
  [DllImport("ncrypt.dll")] public static extern int NCryptDeleteKey(IntPtr hKey, int dwFlags);
  [DllImport("ncrypt.dll")] public static extern int NCryptFreeObject(IntPtr hObject);
}
'@
$haveNcrypt = $false
try { Add-Type -TypeDefinition $csCode -ErrorAction Stop; $haveNcrypt = $true } catch {
    if ('MgNcrypt' -as [type]) { $haveNcrypt = $true } else { Warn "Could not load the test code: $($_.Exception.Message)" }
}

function Test-ChipKey([string]$label, [string]$alg, [int]$length, [int]$usage, [bool]$machine, [bool]$sign) {
    $flags = 0x80                     # NCRYPT_OVERWRITE_KEY_FLAG
    if ($machine) { $flags = $flags -bor 0x20 }   # NCRYPT_MACHINE_KEY_FLAG
    $name = 'MoGreenCheck-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
    $prov = [IntPtr]::Zero; $key = [IntPtr]::Zero; $persisted = $false
    try {
        $r = [MgNcrypt]::NCryptOpenStorageProvider([ref]$prov, 'Microsoft Platform Crypto Provider', 0)
        if ($r -ne 0) { Bad "$label - could not open the chip's key service: $(ErrText $r)"; return $false }
        $r = [MgNcrypt]::NCryptCreatePersistedKey($prov, [ref]$key, $alg, $name, 0, $flags)
        if ($r -ne 0) { Bad "$label - failed at NCryptCreatePersistedKey: $(ErrText $r)"; return $false }
        if ($length -gt 0) {
            $b = [BitConverter]::GetBytes([int]$length)
            $r = [MgNcrypt]::NCryptSetProperty($key, 'Length', $b, $b.Length, 0)
            if ($r -ne 0) { Bad "$label - failed setting key length: $(ErrText $r)"; return $false }
        }
        if ($usage -gt 0) {
            $b = [BitConverter]::GetBytes([int]$usage)
            $r = [MgNcrypt]::NCryptSetProperty($key, 'PCP_KEY_USAGE_POLICY', $b, $b.Length, 0)
            if ($r -ne 0) { Bad "$label - failed setting key usage: $(ErrText $r)"; return $false }
        }
        $r = [MgNcrypt]::NCryptFinalizeKey($key, 0)
        if ($r -ne 0) { Bad "$label - failed at NCryptFinalizeKey: $(ErrText $r)"; return $false }
        $persisted = $true
        if ($sign) {
            $hash = New-Object byte[] 32
            (New-Object System.Random).NextBytes($hash)
            $sig = New-Object byte[] 512; $len = 0
            $r = [MgNcrypt]::NCryptSignHash($key, [IntPtr]::Zero, $hash, 32, $sig, 512, [ref]$len, 0)
            if ($r -ne 0) { Bad "$label - key made, but signing failed: $(ErrText $r)"; return $false }
            Ok "$label - created and signed a test order"
        } else { Ok "$label - created" }
        return $true
    } catch {
        Bad "$label - unexpected error: $($_.Exception.Message)"; return $false
    } finally {
        if ($key -ne [IntPtr]::Zero) {
            if ($persisted) { [void][MgNcrypt]::NCryptDeleteKey($key, 0) } else { [void][MgNcrypt]::NCryptFreeObject($key) }
        }
        if ($prov -ne [IntPtr]::Zero) { [void][MgNcrypt]::NCryptFreeObject($prov) }
    }
}

$keyResults = @{}
if ($tpm -and $haveNcrypt) {
    Info '(Each test takes a few seconds; old chips can take up to a minute.)'
    $keyResults['sign']    = Test-ChipKey 'Order-signing key (ECDSA P-256)'          'ECDSA_P256' 0    0   $false $true
    $keyResults['signM']   = Test-ChipKey 'Order-signing key, computer-wide'          'ECDSA_P256' 0    0   $true  $true
    $keyResults['ak']      = Test-ChipKey 'Proof-of-genuine key (RSA 2048 attestation)' 'RSA'      2048 8   $false $false
    $keyResults['rsa']     = Test-ChipKey 'Plain RSA 2048 key (for comparison)'       'RSA'        2048 0   $false $false
    if (-not $keyResults['sign'] -and -not $keyResults['signM']) {
        $script:problems.Add('The chip cannot create the order-signing key (ECDSA P-256). younit needs this for every order.')
    }
    if (-not $keyResults['ak']) {
        $script:problems.Add('The chip cannot create the attestation key that proves it is genuine. younit needs this to register the PC.')
    }
}

# ---------------------------------------------------------------- Verdict
Section 'RESULT'
if ($script:problems.Count -eq 0) {
    Say '  This PC looks compatible with younit trading.' 'Green'
    Say '  The chip made every key younit needs. If registration still fails, it is a younit-side rule.' 'Green'
} else {
    Say '  This PC will probably NOT work for trading yet:' 'Red'
    foreach ($p in $script:problems) { Say "   - $p" 'Red' }
}
if ($script:notes.Count -gt 0) {
    Say ''
    Say '  Also worth knowing:' 'Yellow'
    foreach ($n in $script:notes) { Say "   - $n" 'Yellow' }
}

# ---------------------------------------------------------------- Save report
$desk = [Environment]::GetFolderPath('Desktop')
if (-not $desk -or -not (Test-Path $desk)) { $desk = $env:USERPROFILE }
$file = Join-Path $desk ("Mo Green PC check - " + $env:COMPUTERNAME + ".txt")
try {
    $script:report | Set-Content -LiteralPath $file -Encoding UTF8
    Say ''
    Say "Saved this report to: $file" 'Cyan'
    Say 'Send it to Claude, or to support@younit.io with your question.' 'Cyan'
} catch { Warn "Could not save the report: $($_.Exception.Message)" }

Say ''
[void](Read-Host 'Press Enter to close')
