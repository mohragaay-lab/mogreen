# Mo Green: update your Cloudflare server to the latest code (the AI system builder, website, Telegram).
# Downloads the latest server code from GitHub and publishes it. Your secrets (Telegram, AI key) stay as they are.
$ErrorActionPreference = "Continue"
function Say($t) { Write-Host ""; Write-Host "  $t" -ForegroundColor Green }
function Fail($t) { Write-Host ""; Write-Host "  $t" -ForegroundColor Red; Write-Host "  Send Claude a photo of this window."; Read-Host "  Press Enter to close"; exit 1 }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
  Write-Host "  Node.js is not installed yet. Your browser will open its download page."
  Write-Host "  Click the big LTS button, install it (Next, Next, Install), then run this again."
  Start-Process "https://nodejs.org/"; Read-Host "  Press Enter to close"; exit 1
}

Say "Step 1 of 3: getting the latest Mo Green server code."
$work = Join-Path $env:TEMP "MoGreenServer"
if (Test-Path $work) { Remove-Item $work -Recurse -Force }
New-Item -ItemType Directory -Path $work | Out-Null
try {
  Invoke-WebRequest "https://codeload.github.com/mohragaay-lab/mogreen/zip/refs/heads/main" -OutFile "$work\mg.zip" -UseBasicParsing
  Expand-Archive "$work\mg.zip" -DestinationPath $work -Force
} catch { Fail "Couldn't download the code from GitHub: $($_.Exception.Message)" }
$cloud = Get-ChildItem $work -Directory | Where-Object { Test-Path (Join-Path $_.FullName "cloud\wrangler.toml") } | Select-Object -First 1
if (-not $cloud) { Fail "The downloaded code looks incomplete." }
Set-Location (Join-Path $cloud.FullName "cloud")

Say "Step 2 of 3: sign in to Cloudflare (a browser window may open: click Allow, then come back here)."
$who = (npx --yes wrangler whoami 2>&1 | Out-String)
if ($who -match "not authenticated|You are not") {
  npx --yes wrangler login
  if ($LASTEXITCODE -ne 0) { Fail "Couldn't sign in to Cloudflare." }
}

Say "Step 3 of 3: updating the database tables and publishing the server."
npx --yes wrangler d1 execute mogreen --remote --file schema.sql --yes | Out-Host
if ($LASTEXITCODE -ne 0) { Fail "Couldn't update the database tables." }
npx --yes wrangler deploy | Out-Host
if ($LASTEXITCODE -ne 0) { Fail "Couldn't publish the server." }

# The Claude API key powers the AI system builder and "Ask AI" on the admin page. Ask for it only if it's missing.
$have = (npx --yes wrangler secret list 2>&1 | Out-String)
if ($have -notmatch "ANTHROPIC_API_KEY") {
  Say "Optional: your Claude API key (for the AI system builder)."
  Write-Host "  Paste the key from console.anthropic.com (it starts with sk-ant-) and press Enter."
  Write-Host "  What you paste stays hidden. No key yet? Just press Enter to skip."
  $sec = Read-Host "  Claude API key" -AsSecureString
  $key = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
  if ($key.Trim()) {
    $key.Trim() | npx --yes wrangler secret put ANTHROPIC_API_KEY | Out-Host
    if ($LASTEXITCODE -ne 0) { Fail "Couldn't save the Claude key." }
    Write-Host "  Claude key saved on your server." -ForegroundColor Green
  }
  $key = $null
} else { Write-Host "  Your Claude API key is already set." }

Say "Done! Your Mo Green server is up to date."
Read-Host "  Press Enter to close"
