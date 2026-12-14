# Mo Green: switch on Telegram alerts (run once). Connects your Telegram bot to your Cloudflare server.
# It downloads the latest Mo Green server code from GitHub, saves the bot's token as a Cloudflare secret
# (it never goes anywhere else), publishes the server and tells Telegram where to deliver messages.
$ErrorActionPreference = "Continue"
function Say($t) { Write-Host ""; Write-Host "  $t" -ForegroundColor Green }
function Fail($t) { Write-Host ""; Write-Host "  $t" -ForegroundColor Red; Write-Host "  Send Claude a photo of this window."; Read-Host "  Press Enter to close"; exit 1 }
$Site = "https://mogreen-api.mogreen.workers.dev"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
  Write-Host "  Node.js is not installed yet. Your browser will open its download page."
  Write-Host "  Click the big LTS button, install it (Next, Next, Install), then run this again."
  Start-Process "https://nodejs.org/"; Read-Host "  Press Enter to close"; exit 1
}

Say "Step 1 of 5: getting the latest Mo Green server code."
$work = Join-Path $env:TEMP "MoGreenTelegram"
if (Test-Path $work) { Remove-Item $work -Recurse -Force }
New-Item -ItemType Directory -Path $work | Out-Null
try {
  Invoke-WebRequest "https://codeload.github.com/mohragaay-lab/mogreen/zip/refs/heads/main" -OutFile "$work\mg.zip" -UseBasicParsing
  Expand-Archive "$work\mg.zip" -DestinationPath $work -Force
} catch { Fail "Couldn't download the code from GitHub: $($_.Exception.Message)" }
$cloud = Get-ChildItem $work -Directory | Where-Object { Test-Path (Join-Path $_.FullName "cloud\wrangler.toml") } | Select-Object -First 1
if (-not $cloud) { Fail "The downloaded code looks incomplete." }
Set-Location (Join-Path $cloud.FullName "cloud")

Say "Step 2 of 5: sign in to Cloudflare (a browser window may open: click Allow, then come back here)."
$who = (npx --yes wrangler whoami 2>&1 | Out-String)
if ($who -match "not authenticated|You are not") {
  npx --yes wrangler login
  if ($LASTEXITCODE -ne 0) { Fail "Couldn't sign in to Cloudflare." }
}

Say "Step 3 of 5: your Telegram bot."
Write-Host "  Paste the token BotFather gave you (it looks like 123456789:AAE...) and press Enter."
Write-Host "  It stays hidden while you paste. Right-click pastes in this window."
$sec = Read-Host "  Bot token" -AsSecureString
$token = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)).Trim()
if ($token -notmatch "^\d+:[A-Za-z0-9_-]{30,}$") { Fail "That doesn't look like a bot token. Copy the whole line from BotFather and try again." }
try { $me = Invoke-RestMethod "https://api.telegram.org/bot$token/getMe" } catch { Fail "Telegram didn't accept that token. Check you copied all of it." }
$bot = $me.result.username
Write-Host "  Found your bot: @$bot" -ForegroundColor Cyan

Say "Step 4 of 5: saving the secrets on Cloudflare and publishing the server."
$bytes = New-Object byte[] 24; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
$hook = -join ($bytes | ForEach-Object { $_.ToString("x2") })
$token | npx --yes wrangler secret put TELEGRAM_BOT_TOKEN | Out-Host
if ($LASTEXITCODE -ne 0) { Fail "Couldn't save the bot token on Cloudflare." }
$bot | npx --yes wrangler secret put TELEGRAM_BOT_USERNAME | Out-Host
$hook | npx --yes wrangler secret put TG_WEBHOOK_SECRET | Out-Host
npx --yes wrangler d1 execute mogreen --remote --file schema.sql --yes | Out-Host
if ($LASTEXITCODE -ne 0) { Fail "Couldn't update the database tables." }
npx --yes wrangler deploy | Out-Host
if ($LASTEXITCODE -ne 0) { Fail "Couldn't publish the server." }

Say "Step 5 of 5: telling Telegram where to send messages."
$body = @{ url = "$Site/tg/hook"; secret_token = $hook; allowed_updates = @("message"); drop_pending_updates = $true } | ConvertTo-Json
try { $r = Invoke-RestMethod "https://api.telegram.org/bot$token/setWebhook" -Method Post -ContentType "application/json" -Body $body }
catch { Fail "Telegram refused the connection: $($_.Exception.Message)" }
if (-not $r.ok) { Fail "Telegram refused the connection: $($r.description)" }
$cmds = @{ commands = @(@{ command = "status"; description = "How my robot is doing now" }, @{ command = "stop"; description = "Stop these messages" }) } | ConvertTo-Json -Depth 4
try { Invoke-RestMethod "https://api.telegram.org/bot$token/setMyCommands" -Method Post -ContentType "application/json" -Body $cmds | Out-Null } catch {}

$token = $null
Say "Done! Telegram alerts are on, with your bot @$bot."
Write-Host "  Now open Mo Green: on the home screen click Telegram alerts, then Connect Telegram."
Read-Host "  Press Enter to close"
