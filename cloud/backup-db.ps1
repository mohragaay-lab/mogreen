# Backs up the Mo Green database (Cloudflare D1 "mogreen") to a .sql file on this PC.
# Saves into Downloads\MoGreen backups, one file per run, named with the date and time.
# Read-only: it never changes anything on Cloudflare.
$ErrorActionPreference = "Stop"
$out = Join-Path $env:USERPROFILE "Downloads\MoGreen backups"
New-Item -ItemType Directory -Force -Path $out | Out-Null
$stamp = Get-Date -Format "yyyy-MM-dd_HHmm"
$file = Join-Path $out "mogreen-database_$stamp.sql"

$work = Join-Path $env:TEMP "mg-backup"
New-Item -ItemType Directory -Force -Path $work | Out-Null
Set-Location $work
@"
name = "mogreen-api"
[[d1_databases]]
binding = "DB"
database_name = "mogreen"
database_id = "26ab827b-e732-4ad1-a7aa-48b340bbcbec"
"@ | Set-Content -Encoding UTF8 wrangler.toml

Write-Host "Backing up the Mo Green database..." -ForegroundColor Green
$who = (npx --yes wrangler whoami 2>&1 | Out-String)
if ($who -notmatch "logged in") { npx --yes wrangler login }
npx --yes wrangler d1 export mogreen --remote --output "$file" | Out-Host

if ((Test-Path $file) -and ((Get-Item $file).Length -gt 0)) {
  $kb = [math]::Round((Get-Item $file).Length / 1KB)
  Write-Host ""
  Write-Host "Done. Saved $kb KB to:" -ForegroundColor Green
  Write-Host "  $file"
  # also note which secrets the server has (names only, never the values)
  (npx --yes wrangler secret list --name mogreen-api 2>&1 | Out-String) | Set-Content -Encoding UTF8 (Join-Path $out "secret-names_$stamp.txt")
} else {
  Write-Host "Backup FAILED - no file was saved. Send Claude a screenshot of this window." -ForegroundColor Red
}
Write-Host ""
Read-Host "Press Enter to close"
