# Mo Green: how to make it live

There are three parts:

| Part | What it is | Where it runs | Cost |
|---|---|---|---|
| **The program** (`MoGreen.exe`) | The robot, screens, backtest, AI builder screen | Each user's Windows PC | Free |
| **The cloud service** | Website + sign-up + AI builder brain | Cloudflare | Free plan |
| **The AI** | Claude, used only by the AI builder | Anthropic | Pay per use, a few cents per system built |

Do it in this order. Steps 1–2 are enough for **you** to start paper trading.

---

## Step 1 · Get the program built (GitHub does it for you)

1. Make a free account at **github.com**.
2. Click **New repository** → name it `mogreen` → **Public** (so family can download the program) → Create.
3. On the new repository page click **uploading an existing file**, drag in **everything inside the `mogreen` folder** (including the hidden `.github` folder), and click **Commit changes**.
   - Windows hides folders starting with a dot. In File Explorer: View → Show → Hidden items.
4. Open the **Actions** tab. A job called "Build Mo Green for Windows" starts. After about 5 minutes it turns green.
5. Click the job → scroll down to **Artifacts** → download **MoGreen** → unzip → you have `MoGreen.exe`.

## Step 2 · Paper trade on your own PC (1–2 weeks)

1. Run `MoGreen.exe`. If Windows warns you: **More info → Run anyway**.
2. Choose English or Arabic, then sign up. (Until step 3 is done, sign-up only saves on your PC.)
3. On younit.io, create an API key. Paste your **Trading ID** and **API key**.
4. **Tick "Practice mode"**. No real orders are sent: real prices, pretend money (EGP 500,000 by default).
5. Wait for the past prices to download (about 15 minutes the first time).
6. Pick a ready system → check the backtest → set a limit → **Start**.
7. Leave the PC on from 10:00 to 14:30 and check the home screen each day.

Things to watch in these 2 weeks:
- Does the plan appear around 10:15? Do the orders match the rules?
- Does it handle the weekly key renewal smoothly?
- Anything confusing in the screens? Tell me and I'll change it.

## Step 3 · Turn on accounts, the AI builder and the website

You need: a Cloudflare account (free) and an Anthropic API key with some credit (console.anthropic.com).
On your PC, install **Node.js** (nodejs.org, the LTS button). Then open PowerShell **inside the `cloud` folder** and run, one line at a time:

```
npx wrangler login
npx wrangler d1 create mogreen
```
The second command prints a `database_id`. Open `cloud/wrangler.toml` and paste it where it says `PASTE-THE-ID-FROM-STEP-3`.
Also change `YOUR-GITHUB-NAME` to your GitHub name. Then:

```
npx wrangler d1 execute mogreen --remote --file schema.sql
npx wrangler secret put ANTHROPIC_API_KEY
npx wrangler secret put TOKEN_SECRET
npx wrangler deploy
```
- For `ANTHROPIC_API_KEY`, paste your Anthropic key.
- For `TOKEN_SECRET`, type any long random sentence. Never share it.
- `deploy` prints your address, like `https://mogreen-api.yourname.workers.dev`. That's your **website**.

Last: in GitHub, open `mogreen/app.py`, find the `CLOUD_URL = ...` line, and put your address in place of
`https://mogreen-api.YOUR-ACCOUNT.workers.dev`. Commit. GitHub builds a new `MoGreen.exe` with accounts and the AI builder switched on.

## Step 4 · Go live

1. In Mo Green's home screen, click **Switch to real money**, then connect again **without** ticking Practice mode. The practice stocks are cleared and the robot waits for you to press Start.
2. Start with a small limit. Watch for 1–2 weeks.
3. When you're happy, publish the download: in GitHub → **Releases → Create a new release** → tag `v1.0.0` → Publish.
   GitHub builds the program and attaches `MoGreen.exe`. The website's Download button now works.
4. Send your family and friends the website address.

## Good to know

- **API keys last 7 days.** Mo Green warns 2 days before, and pauses (safely) if the key stops working.
- **The first real order** asks Windows for administrator permission once (EFG's security chip setup). Click Yes.
- **Trading needs a PC with a TPM 2.0 chip** (most PCs from 2018 on). Practice mode works on any Windows PC.
- **Closing the window doesn't stop the robot.** It keeps running in the tray (bottom-right). Quit from the tray icon.
- **Mo Green starts with Windows**, so a restart doesn't stop the robot.
- Everything the robot remembers is in `%LOCALAPPDATA%\MoGreen` on each PC. The API key is in Windows Credential Manager.
- **Fundamentals:** EFG's API has prices but no company results, so "profitable companies only" can't be checked automatically. The systems filter by liquidity and price trend.

## For a programmer, later

- Run the tests: `pip install -r requirements.txt pytest && python -m pytest tests`
- Click through every screen in a normal browser with a fake broker: `python tests/ui/walk.py`
- Code map: `mogreen/robot.py` (live rules), `backtest.py`, `strategy.py`, `system.py` (system format and codes),
  `broker.py` (EFG connection), `app.py` (screens ↔ robot), `ui/index.html` (all screens), `cloud/` (website + accounts + AI).
