# Mo Green: switch on the online part (website, accounts, AI builder) on Cloudflare.
Set-Location $PSScriptRoot
function Say($t) { Write-Host ""; Write-Host "  $t" -ForegroundColor Green }
function Fail($t) { Write-Host ""; Write-Host "  $t" -ForegroundColor Red; Write-Host "  Send Claude a photo of this window."; Read-Host "  Press Enter to close"; exit 1 }

if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
  Write-Host "  Node.js is not installed yet. Your browser will open its download page."
  Write-Host "  Click the big LTS button, install it (Next, Next, Install), then run this again."
  Start-Process "https://nodejs.org/"
  Read-Host "  Press Enter to close"; exit 1
}

Say "Step 1 of 6: sign in to Cloudflare. A browser window opens: click Allow, then come back here."
npx --yes wrangler login
if ($LASTEXITCODE -ne 0) { Fail "Couldn't sign in to Cloudflare." }

$toml = Get-Content wrangler.toml -Raw
if ($toml -match "PASTE-THE-ID") {
  Say "Step 2 of 6: making the accounts database."
  Write-Host "  If it asks whether to add it to your config for you, answer N (no)."
  npx --yes wrangler d1 create mogreen 2>&1 | Tee-Object -Variable t | Out-Host
  $out = $t | Out-String
  $m = [regex]::Match($out, "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
  if (-not $m.Success) {
    # It may exist from an earlier run: look up its id instead.
    $info = (npx --yes wrangler d1 list --json 2>&1 | Out-String)
    $m = [regex]::Match($info, '"uuid":\s*"([0-9a-f-]{36})"[^}]*"name":\s*"mogreen"')
    if (-not $m.Success) { $m = [regex]::Match($info, '"name":\s*"mogreen"[^}]*"uuid":\s*"([0-9a-f-]{36})"') }
    if (-not $m.Success) { Fail "Couldn't create or find the database." }
    $m = $m.Groups[1]
  }
  $toml = $toml -replace "PASTE-THE-ID-FROM-STEP-3", $m.Value
  Set-Content wrangler.toml $toml -NoNewline
} else { Say "Step 2 of 6: the database already exists. Skipping." }

Say "Step 3 of 6: setting up the database tables."
npx --yes wrangler d1 execute mogreen --remote --file schema.sql --yes
if ($LASTEXITCODE -ne 0) { Fail "Couldn't set up the database tables." }

Say "Step 4 of 6: putting it online."
npx --yes wrangler deploy 2>&1 | Tee-Object -Variable t | Out-Host
$out = $t | Out-String
if ($out -match "subdomain") { Write-Host "  Cloudflare wants you to pick a workers.dev name first. Your browser opens it: pick any name, then run this again."; Start-Process "https://dash.cloudflare.com/?to=/:account/workers-and-pages" }
$u = [regex]::Match($out, "https://[a-z0-9.-]+\.workers\.dev")
if (-not $u.Success) { Fail "Couldn't put it online." }

Say "Step 5 of 6: secret keys."
$have = (npx --yes wrangler secret list 2>&1 | Out-String)
if ($have -notmatch "TOKEN_SECRET") {
  $bytes = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  $secret = [Convert]::ToBase64String($bytes)
  $secret | npx --yes wrangler secret put TOKEN_SECRET
  if ($LASTEXITCODE -ne 0) { Fail "Couldn't save the secret key." }
}
Write-Host ""
Write-Host "  Paste your Anthropic API key (from console.anthropic.com) and press Enter."
Write-Host "  No key yet? Just press Enter: everything works except the AI builder. Run this again later to add it."
$key = Read-Host "  Anthropic key"
if ($key.Trim()) { $key.Trim() | npx --yes wrangler secret put ANTHROPIC_API_KEY }

$app = Join-Path $PSScriptRoot "..\mogreen\app.py"
(Get-Content $app -Raw) -replace 'https://mogreen-api\.YOUR-ACCOUNT\.workers\.dev', $u.Value | Set-Content $app -NoNewline

Say "Step 6 of 6: making the download for your website."
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$tmp = Join-Path $env:TEMP "MoGreenPkg"
if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
$dest = Join-Path $tmp "Mo Green"
New-Item -ItemType Directory -Path $dest | Out-Null
Get-ChildItem $root -Force | Where-Object { $_.Name -notin @("cloud", "tests", ".github", ".git", "build", "dist") } | ForEach-Object { Copy-Item $_.FullName -Destination $dest -Recurse -Force }
Copy-Item (Join-Path $PSScriptRoot "READ ME FIRST.txt") $dest -Force
Get-ChildItem $dest -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
$zip = Join-Path $PSScriptRoot "public\MoGreen.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path $dest -DestinationPath $zip
npx --yes wrangler deploy | Out-Host
if ($LASTEXITCODE -ne 0) { Fail "Couldn't upload the download file." }

Say "Done! Your website: $($u.Value)"
Write-Host "  Send this link to friends. The Download button gives them Mo Green."
Write-Host "  Mo Green now uses it. Quit Mo Green from the tray icon and open it again."
Start-Process $u.Value
Read-Host "  Press Enter to close"
