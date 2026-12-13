@echo off
cd /d "%~dp0"
echo Publishing Mo Green (website, accounts, admin)...
if not exist admin-password.txt powershell -NoProfile -Command "$c='abcdefghjkmnpqrstuvwxyz23456789'.ToCharArray(); -join (1..14 | %%{ $c | Get-Random }) | Set-Content -NoNewline -Encoding ascii admin-password.txt"
call npx --yes wrangler d1 execute mogreen --remote --file schema.sql --yes > publish-log.txt 2>&1
if not exist admin-password.done (
  type admin-password.txt | npx --yes wrangler secret put ADMIN_PASSWORD >> publish-log.txt 2>&1 && echo done> admin-password.done
)
call npx --yes wrangler deploy >> publish-log.txt 2>&1
type publish-log.txt
echo.
echo Admin page: https://mogreen-api.mogreen.workers.dev/admin
echo Your admin password is in admin-password.txt (opening it now).
start "" notepad admin-password.txt
echo Finished. This window closes by itself.
timeout /t 20
