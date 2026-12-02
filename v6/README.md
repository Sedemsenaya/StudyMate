# StudyMate v6

Turns a PDF into a narrated, hand-drawn, animated lesson video.
Made by Collins and Louis.

The AI runs in one of two places, and both are just **Ollama**:

| Choice in the app | Where the AI runs | What the user needs |
|---|---|---|
| **My PC** | Ollama on this computer | Ollama installed, `ollama pull qwen3:8b` and `ollama pull qwen2.5vl:7b` |
| **Kaggle GPU** | Ollama on the user's own Kaggle notebook | A free Kaggle account. They run `kaggle/StudyMate_kaggle_ollama.ipynb` and paste its address |
| **No AI** | nowhere | nothing (fastest, simpler lessons) |

## The code, file by file

```
v6/
  app/                     the window / web page (Flet)
    main.py                starts the app: desktop, or web with --web
    session.py             what each window or browser tab remembers (user id, settings)
    ai.py                  the 3 AI choices, "Test connection", the engine options for each
    job.py                 runs the engine in the background, reads its progress, lists videos
    pages/home.py          Home page
    pages/lesson.py        Make a lesson: pick PDFs, settings, Generate
    pages/videos.py        My videos: list + player
    pages/about.py         About page
  engine/                  turns PDFs into videos (the v4 engine, cleaned)
    run.py                 start here:  python engine/run.py my.pdf
    paths.py               EVERY folder StudyMate uses (nothing is tied to one computer)
    batch.py               the pipeline: read -> plan -> voice -> draw -> MP4
    pagetutor.py           teaches every page, item by item
    illustrate.py          FastAI: the only place that talks to Ollama
    drawlib*.py, latex*.py, molecule2d.py ...   the drawings
    web/                   the Excalidraw page Chromium draws in
    assets/                downloaded by setup: icon libraries, voice model
  kaggle/StudyMate_kaggle_ollama.ipynb   the free-GPU notebook
  setup_windows.bat / setup.sh           install everything once
  run_desktop.bat / run_web.bat / run.sh start the app
  Dockerfile                              the web app in one container
```

How a lesson is made: `pages/lesson.py` -> `job.run()` starts `engine/run.py my.pdf --ollama-host ...`
as a separate process -> `job.py` reads its log lines (`[pages] 3/10`, `[render] 5/20 scenes`) to move the
progress bar -> the finished MP4 shows up in **My videos**.

## CCNA labs

Make a lesson from a Cisco lab PDF (lesson style "Every page, in order") and StudyMate adds:

- **The network drawing**: the lab's Addressing Table (Device | Interface | IP | Mask | Gateway) drawn with
  Cisco-style icons; links come from devices that share a subnet.
- **CLI walkthroughs**: command listings (`R1(config)# interface g0/0/0` ...) typed one command at a time,
  with the prompt and mode changing and what each command does.
- **Show output explained**: `show ip interface brief`, `show ip route`, `show vlan brief`,
  `show interfaces trunk`, `show ip ospf neighbor`, `show mac address-table`, line by line.
- **Subnetting in plain numbers**: block size, network, broadcast, usable hosts; "N subnets" and
  "N hosts" questions too (every answer checked with Python's `ipaddress`).

**Check my lab** (menu): choose the lab PDF, paste a device's `show running-config`, press Check:
what's done, what's missing, and the commands that fix it. Same thing from the command line:

```
python engine/ccna_check.py LAB.pdf R1.txt S1.txt
```

Code: `engine/ccna.py` (rules, drawings, checker), `engine/ccna_check.py`, `app/pages/labcheck.py`.
No AI and no extra packages needed.

## LeetCode math

**LeetCode math** (menu): point it at `LeetCode_train.parquet` and `LeetCode_test.parquet`, pick a NeetCode 150
category or one problem, then **Math sheet only** (seconds, shown in the app) or **Generate videos**
(about 1 to 3 minutes each; they appear in My videos). Files go to `~/StudyMate/leetcode`.

Each lesson teaches the math with plain numbers: the rule, the example drawn and worked step by step, a pause
to predict, the check, why it works, how fast it is, the takeaway, then a new example for you to try. Every
problem also gets a one-page math sheet picture (`NNN_slug.png`). Pick an AI under "AI for the worked steps" to
have Ollama write number-by-number steps for problems without a hand-written walkthrough (kept only if they
reach the right answer).

Command line:

```
python engine/leetcode.py --parquet LeetCode_train.parquet --parquet LeetCode_test.parquet --category "Binary Search"
python engine/run.py ~/StudyMate/leetcode --ai off
```

Code: `engine/leetcode.py` (lessons + sheets), `engine/lc_math.py` (number walkthroughs),
`engine/lc_notes.py` (the math of each problem), `engine/lc_draw.py` (video drawings),
`engine/lc_sheet.py` (math sheet pictures), `engine/neetcode150.py`, `app/pages/leetcode.py`.

## Where files go (any user, any computer)

Everything a user makes is kept in **their own** StudyMate folder:

- Windows: `C:\Users\<name>\StudyMate`   macOS/Linux: `~/StudyMate`
- or wherever `STUDYMATE_HOME` points (the web server uses `/data`)

Inside: `uploads/` (PDFs), `Output/` (videos), `cache/` (re-runs are faster).
On the web app each browser gets its own folder `users/<id>/Output`, so people never see each other's videos.

## Run it on your PC

Windows: double-click `setup_windows.bat` once, then use the **StudyMate** shortcut on the Desktop
(or `run_desktop.bat`). `run_web.bat` opens it in the browser at http://localhost:8550; your phone or
iPad on the same Wi-Fi can open `http://<your PC's IP>:8550`.

macOS / Linux: `bash setup.sh`, then `bash run.sh` (desktop) or `bash run.sh --web`.

Engine only, no app: `.venv\Scripts\python engine\run.py my.pdf --mode pages --ai off`

## Publish

### 1. The Kaggle notebook (do this first)
Open your notebook on Kaggle -> **Share** -> **Public**. Its address must be
`https://www.kaggle.com/code/collinssed/studymate-kaggle-ollama` (the app links there). If yours differs,
change `KAGGLE_NOTEBOOK` in `app/ai.py`, or set the environment variable `STUDYMATE_KAGGLE_NOTEBOOK`.

### 2. The code on GitHub
```
cd v6
git init && git add . && git commit -m "StudyMate v6"
gh repo create studymate --public --source . --push
```
People then download it (Code -> Download ZIP, or a Release), run `setup_windows.bat` and they have the
desktop app.

### 3. The web app (anyone with a browser)
The `Dockerfile` builds the whole thing. Any host that runs Docker works:

- **Hugging Face Spaces** (free): New Space -> Docker -> push this folder. Add to the top of this README:
  ```
  ---
  title: StudyMate
  sdk: docker
  app_port: 8550
  ---
  ```
- **Render / Railway / Fly.io**: New Web Service from the GitHub repo, it finds the Dockerfile.
  Add a disk mounted at `/data` so videos survive restarts.
- **Your own server**: `docker build -t studymate . && docker run -d -p 8550:8550 -v studymate-data:/data studymate`

The web server has no GPU, so the Dockerfile sets `STUDYMATE_LOCAL_AI=0`: users pick **Kaggle GPU** or
**No AI**. It makes one lesson at a time and others wait in line.

Note: on the web app, uploads and videos are served from the app's own address under a random id. That keeps
them private enough for a study tool, but don't upload anything secret to a public server.

## Why not `flet build`?
`flet build windows/web` packs only Flet's part. StudyMate's engine needs Chromium, ffmpeg, RDKit and an
ONNX voice model, which `flet build` can't bundle. So the desktop app is "setup once + shortcut", and the
web app runs as a normal Python server in Docker.
