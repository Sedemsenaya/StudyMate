# StudyMate v7 — web version

Turn PDFs into narrated, hand-drawn lesson videos, in the browser. v7 is v6 made for a public server:

- **Sign in with Google**, keeping no personal data (accounts are scrambled ids; the email is only
  checked against `ADMIN_EMAILS`, never stored)
- **A fair line for everyone**: a fixed number of lessons at a time (`MAX_JOBS`), a visible place in line,
  Stop / Leave the line, per-account daily limit, page / file / size limits, a time limit per lesson
- **Private videos**: signed, expiring links; **Download** and **Delete** in My videos; old videos,
  uploads and cache are cleaned up automatically
- **Stats** page for admins only: users (new, active, returning), lessons made, success rate, downloads,
  average time, the line right now, disk space, last 14 days
- **Ready for Oracle Cloud Always Free**: Docker, Cloudflare Tunnel (HTTPS, no open ports), setup /
  update / backup scripts

Deploying: see **[DEPLOY.md](DEPLOY.md)**. Testing on your PC: `run_local.bat` (Windows) or
`bash deploy/run_local.sh`.

```
app/
  main.py          web server: Flet app at /, signed videos at /media, /healthz
  config.py        every setting (from .env)
  auth.py          Google sign-in, "stay signed in", admins
  db.py            SQLite: scrambled accounts, sessions, events, the numbers for Stats
  job.py           the line: slots, limits, timeouts, Stop
  media.py         signed video links (watch and download)
  cleanup.py       deletes old videos / uploads / cache
  ai.py            Kaggle GPU or no AI (checks pasted addresses are public)
  session.py       what each browser tab remembers
  pages/           signin, home, lesson, videos, about, admin (Stats)
engine/            the v6 engine, unchanged
kaggle/            the free-GPU notebook
deploy/            setup_oracle.sh, update.sh, backup.sh, run_local.sh
Dockerfile, docker-compose.yml, .env.example
```
