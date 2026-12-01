# Deploying StudyMate v7 on Oracle Cloud (Always Free)

What you end up with: `https://studymate.<your-domain>` → Cloudflare (HTTPS, bot protection) → a tunnel →
your free Oracle server running StudyMate in Docker. No ports are opened on the server.

You need:
- a GitHub account (the code)
- an Oracle Cloud account (the server, free)
- a Google account (sign-in setup, free)
- a Cloudflare account and **a domain** (~$10/year; Google sign-in only accepts a real https address,
  not an IP address or a temporary trycloudflare link)

Time: about 1–2 hours the first time.

---

## 1. Put v7 on GitHub

From the `v7` folder on your PC:

```
git init
git add .
git commit -m "StudyMate v7"
git branch -M main
git remote add origin https://github.com/<you>/studymate-web.git
git push -u origin main
```

A private repo is fine. `.env` (your secrets) is in `.gitignore` and never gets uploaded.

## 2. Create the Oracle server

1. **Home region**: choose it carefully at sign-up — it can't be changed. Users mostly in Ghana → UK South
   (London) or Germany Central (Frankfurt). Mostly in the US → US West (San Jose).
2. Stay on the free account (don't upgrade to Pay As You Go). In **Billing → Budgets**, add a **$1 budget alert**.
3. **Networking → Virtual Cloud Networks → Start VCN Wizard → "Create VCN with Internet Connectivity"**.
4. **Compute → Instances → Create instance**:
   - Image: **Canonical Ubuntu 24.04**
   - Shape: **VM.Standard.A1.Flex**, **2 OCPUs, 12 GB memory** (it says *Always Free-eligible*)
   - Networking: the VCN from step 3, **assign a public IPv4 address**
   - SSH keys: **Generate a key pair** and download the private key
   - Boot volume: **100 GB**
5. "Out of capacity"? Try another availability domain, or try again later. Don't settle for the Micro shape.

Log in from your PC:

```
ssh -i path/to/ssh-key.key ubuntu@<server-ip>
git clone https://github.com/<you>/studymate-web.git
cd studymate-web
bash deploy/setup_oracle.sh
```

The first run installs updates, swap and Docker, then creates `.env` and stops so you can fill it in
(steps 3–5 below).

## 3. Your address

In Cloudflare, add your domain (Cloudflare shows how to point the domain's nameservers to it). Pick the
address people will use, e.g. `studymate.yourdomain.com`. In `.env`:

```
PUBLIC_URL=https://studymate.yourdomain.com
ADMIN_EMAILS=you@gmail.com
```

**Only the emails in `ADMIN_EMAILS` see the Stats page.** Everyone else only sees their own videos.

## 4. Google sign-in

1. Open <https://console.cloud.google.com/auth/overview> and create a project ("StudyMate").
2. **Branding**: app name *StudyMate*, your support email. Under authorized domains add `yourdomain.com`.
3. **Audience**: *External*. Press **Publish app** so anyone can sign in (StudyMate only asks for the
   email address, which doesn't need Google's review).
4. **Clients → Create client → Web application**:
   - Authorized redirect URIs: `https://studymate.yourdomain.com/oauth_callback`
   - Create, then copy the **Client ID** and **Client secret** (the secret is shown once).
5. In `.env`:
   ```
   GOOGLE_CLIENT_ID=....apps.googleusercontent.com
   GOOGLE_CLIENT_SECRET=GOCSPX-....
   ```

## 5. Cloudflare Tunnel (HTTPS without opening ports)

1. Cloudflare dashboard → **Zero Trust → Networks → Tunnels → Create a tunnel** → *Cloudflared* →
   name it `studymate`.
2. Choose **Docker** as the environment and copy the long **token** (the text after `--token`).
3. **Public hostname**: subdomain `studymate`, your domain, service **HTTP** → `studymate:8550`.
4. In `.env`: `CLOUDFLARE_TUNNEL_TOKEN=<the token>`

## 6. Start it

```
bash deploy/setup_oracle.sh
```

The first build takes 10–20 minutes (Chromium, icon libraries, voice model). Then open your address,
sign in with Google, and check **Stats** in the menu.

---

## Everyday commands (on the server, in the repo folder)

| What | Command |
|---|---|
| Logs | `sudo docker compose logs -f studymate` |
| Update to newest code | `bash deploy/update.sh` |
| Backup database | `bash deploy/backup.sh` (add `--videos` for videos too) |
| Restart | `sudo docker compose --profile tunnel restart` |
| Stop | `sudo docker compose --profile tunnel down` (data is kept) |
| CPU / memory | `htop` |
| Disk | `df -h` |
| Change limits | edit `.env`, then `sudo docker compose --profile tunnel up -d` |

## Fair-use settings (`.env`)

| Setting | Default | Meaning |
|---|---|---|
| `MAX_JOBS` | 2 | lessons made at the same time; others wait in line |
| `MAX_QUEUE` | 30 | longer line → "busy, try again later" |
| `DAILY_LIMIT` | 5 | lessons per account per 24 h (admins: unlimited) |
| `MAX_PAGES` | 20 | pages per lesson (longer PDFs are cut to 20 with a note) |
| `MAX_FILES` | 3 | PDFs per Generate |
| `MAX_UPLOAD_MB` | 50 | size of one PDF |
| `JOB_TIMEOUT_MIN` | 60 | a lesson running longer is stopped |
| `KEEP_VIDEOS_DAYS` | 7 | videos are deleted after this |

## What's stored (privacy)

- No names, emails or photos. Each Google account becomes a scrambled id (`private/studymate.db`).
- Events: visit, sign-in, lesson started/finished/failed/stopped, download — with time and page count only.
- Videos are private: they're served through signed links that only work for their owner and expire.
- The database and the server secret live in `/data/private` inside the volume and are never served.

## Testing on your own PC (no Google, no Docker)

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m playwright install chromium
run_local.bat
```

Open <http://localhost:8550> and press **Continue (test mode)**. Never set `AUTH_MODE=dev` on the server.

## Troubleshooting

- **Google says `redirect_uri_mismatch`**: the redirect URI in Google must be exactly
  `PUBLIC_URL` + `/oauth_callback`.
- **Sign-in window doesn't open**: the browser blocked the pop-up; allow pop-ups for your address.
- **Cloudflare error 1033 / 502**: `sudo docker compose ps` — both `studymate` and `tunnel` must be "Up".
- **Build fails on a package**: copy the last 30 lines of the build output and fix that package
  (the server is Arm; most packages have Arm builds).
- **Everything is slow**: Stats → "Making now". Lower `MAX_JOBS` to 1 or `MAX_PAGES` in `.env`.
