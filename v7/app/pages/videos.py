"""
My videos: the account's lessons in a list (with Download and Delete), the player beside it.
On a phone (narrow screen) the player is on top and the list below it.

Videos are not public files: the player and Download use signed links that only work for this
account's own videos (media.py).
"""
import math
import re
import time
from pathlib import Path

import flet as ft
import flet_video as ftv

from app import config, db, job, media, session

SPEEDS = [0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0]
SKIP_MS = 10_000                                   # back / forward jump
LOOP_NEXT = {"off": "one", "one": "all", "all": "off"}
LOOP_ICON = {"off": ft.Icons.REPEAT, "one": ft.Icons.REPEAT_ONE, "all": ft.Icons.REPEAT}
LOOP_TIP = {"off": "Loop: off", "one": "Loop: this lesson", "all": "Loop: all my lessons"}

# Why the page is split up like this: when the Video control's button bars are rebuilt, the desktop
# player rebuilds its controls and can jump in or out of full screen. So:
#   - the toolbar is its own component: back / forward / replay / the status text never redraw the video
#   - the player's button bars are built once per lesson and reused, so a redraw never swaps them
#   - speed redraws the video, but only the speed changes (that works on desktop)
#   - loop never touches the player: when a video ends, on_complete replays it or opens the next lesson


async def _jump(player_ref, delta_ms):
    """Move the playhead by delta_ms (negative = back), kept inside the video. Returns the new time (s)."""
    player = player_ref.current
    if player is None:
        return None
    pos = (await player.get_current_position()).in_milliseconds
    end = (await player.get_duration()).in_milliseconds
    target = max(0, pos + delta_ms)
    if end:
        target = min(target, max(0, end - 500))
    await player.seek(ft.Duration(milliseconds=target))
    return target / 1000


async def _replay(player_ref):
    player = player_ref.current
    if player is None:
        return False
    await player.seek(ft.Duration(milliseconds=0))
    await player.play()
    return True


def _toggle_big(st, redraw):
    """StudyMate's own full screen: the app window goes full screen and the lesson list hides, so the
    video fills the screen. The player stays in its normal mode, so changing speed or loop never kicks
    you out (the player's built-in full screen closes whenever the player is updated)."""
    st["big"] = not st.get("big", False)
    page = st["page"]
    if not getattr(page, "web", False):
        try:
            page.window.full_screen = st["big"]
            page.update()
        except Exception as ex:
            print("[videos] window full screen:", type(ex).__name__, ex, flush=True)
    (st.get("app_redraw") or redraw)(time.time())   # the app hides its title bar too


def _say(st, text):
    """A one-second message at the bottom of the window ("Loop: this lesson", "Speed 2x"). It floats over
    the page, so it never touches the video."""
    try:
        st["page"].show_dialog(ft.SnackBar(ft.Text(text), duration=1500, behavior=ft.SnackBarBehavior.FLOATING,
                                           width=280))
    except Exception as ex:
        print("[videos] message:", type(ex).__name__, ex, flush=True)


async def _safe(coro):
    try:
        return await coro
    except Exception as ex:
        print("[videos] player call failed:", type(ex).__name__, ex, flush=True)
        return None


@ft.component
def VideosPage():
    _, redraw = ft.use_state(0.0)
    st = session.current()
    uid = st["uid"]
    job.listen(uid, "videos", redraw)              # a lesson that just finished shows up here
    st.setdefault("redraws", set()).add(redraw)
    page = st["page"]
    page.on_resize = lambda e: redraw(time.time())  # phone / desktop layout
    player_ref = ft.use_ref(None)
    st["player_ref"] = player_ref

    vids = [str(v) for v in job.videos(uid)]
    if not vids:
        return ft.Column([ft.Text("No lessons yet", size=24, weight=ft.FontWeight.BOLD),
                          ft.Text("Make one on the 'Make a lesson' page."),
                          ft.Text(f"Videos are kept for {config.KEEP_VIDEOS_DAYS} days. Download the ones you "
                                  "want to keep.", color=ft.Colors.GREY_700)])
    chosen = st.get("video") if st.get("video") in vids else vids[0]

    def choose(path):
        def on_click(e):
            st["video"] = path
            redraw(time.time())
        return on_click

    def build_bars():
        """The video's own button bars (window and full screen), built once per lesson and reused.
        Every button here has a fixed look, so the bars never need rebuilding (rebuilding them made the
        desktop player jump in or out of full screen). The toolbar under the video shows the state."""
        title = _title(chosen)

        async def back(e):
            await _safe(_jump(player_ref, -SKIP_MS))

        async def forward(e):
            await _safe(_jump(player_ref, SKIP_MS))

        async def replay(e):
            await _safe(_replay(player_ref))

        def pick_loop(mode):                       # loop never touches the player (see on_complete)
            def on_click(e):
                st["loop"] = mode
                _say(st, LOOP_TIP[mode])
            return on_click

        def pick_speed(sp):
            def on_click(e):
                st["speed"] = sp
                redraw(time.time())                # the player gets the new speed (this works on desktop)
                _say(st, f"Speed {sp:g}×")
            return on_click

        def toggle_big(e):
            _toggle_big(st, redraw)

        def bar(size):
            def btn(icon, tip, handler):
                return ft.IconButton(icon=icon, icon_size=size, tooltip=tip, icon_color=ft.Colors.WHITE,
                                     on_click=handler)
            return [
                btn(ft.Icons.REPLAY, "Replay from the start", replay),
                btn(ft.Icons.REPLAY_10, "Back 10 seconds", back),
                ftv.VideoPlayOrPauseButton(icon_size=size + 6),
                btn(ft.Icons.FORWARD_10, "Forward 10 seconds", forward),
                ftv.VideoVolumeButton(icon_size=size),
                ftv.VideoPositionIndicator(),
                ftv.VideoSpacer(),
                ft.PopupMenuButton(
                    tooltip="Loop",
                    content=ft.Icon(ft.Icons.REPEAT, color=ft.Colors.WHITE, size=size),
                    items=[ft.PopupMenuItem(content=ft.Text(t), on_click=pick_loop(m))
                           for m, t in (("off", "Loop off"), ("one", "Loop this lesson"),
                                        ("all", "Loop all my lessons"))]),
                ft.PopupMenuButton(
                    tooltip="Playback speed",
                    content=ft.Icon(ft.Icons.SPEED, color=ft.Colors.WHITE, size=size),
                    items=[ft.PopupMenuItem(content=ft.Text(f"{sp:g}×"), on_click=pick_speed(sp)) for sp in SPEEDS]),
                btn(ft.Icons.FULLSCREEN, "Full screen on / off", toggle_big),
            ]

        return {
            ftv.VideoControlsMode.NORMAL: ftv.MaterialDesktopVideoControls(
                visible_on_mount=True, bottom_button_bar=bar(24)),
            ftv.VideoControlsMode.FULLSCREEN: ftv.MaterialDesktopVideoControls(
                visible_on_mount=True,
                top_button_bar=[ft.Text(title, size=20, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE)],
                bottom_button_bar=bar(30)),
        }

    bars = ft.use_memo(build_bars, [chosen])
    async def on_complete(e):
        """The video reached its end: loop it, go on to the next lesson, or stop."""
        mode = st.get("loop", "off")
        if mode == "off":
            return
        # a player that has just been created can report "completed" at once: only act on a real end
        if time.time() - st.get("looped_at", 0) < 3:
            return
        pos = await _safe(e.control.get_current_position())
        if pos is None or pos.in_milliseconds < 1500:
            return
        st["looped_at"] = time.time()
        if mode == "one":
            await _safe(_replay(player_ref))
        elif mode == "all":
            current = st.get("video") if st.get("video") in vids else vids[0]
            st["video"] = vids[(vids.index(current) + 1) % len(vids)]
            st["autoplay"] = True
            redraw(time.time())

    player = ftv.Video(
        key=chosen, ref=player_ref, on_complete=on_complete,
        expand=True, autoplay=st.pop("autoplay", False), title=_title(chosen),
        playback_rate=st.get("speed", 1.0),         # speed: changing it on the live player works
        fill_color=ft.Colors.WHITE,                 # side/top gaps match the white lesson background (no black bars)
        playlist=[ftv.VideoMedia(media.link(uid, chosen))],
        controls=bars)

    def delete(path):
        def on_click(e):
            def really(e):
                page.pop_dialog()
                for f in (Path(path), Path(path).with_suffix(".log")):
                    f.unlink(missing_ok=True)
                db.log(uid, "delete")
                if st.get("video") == path:
                    st.pop("video", None)
                redraw(time.time())
            page.show_dialog(ft.AlertDialog(
                title=ft.Text("Delete this video?"), content=ft.Text(_title(path)),
                actions=[ft.TextButton("Cancel", on_click=lambda e: page.pop_dialog()),
                         ft.TextButton("Delete", on_click=really,
                                       style=ft.ButtonStyle(color=ft.Colors.RED_700))]))
        return on_click

    def row(p):
        made = Path(p).stat().st_mtime
        left = max(0, math.ceil((made + config.KEEP_VIDEOS_DAYS * 86400 - time.time()) / 86400))
        return ft.ListTile(
            leading=ft.Icon(ft.Icons.PLAY_CIRCLE_OUTLINE), title=ft.Text(_title(p), max_lines=2),
            subtitle=ft.Text(time.strftime("%b %d, %H:%M", time.localtime(made)) +
                             (f"  ·  deleted in {left} day{'s' if left != 1 else ''}" if left else "  ·  deleted today"),
                             size=12),
            selected=p == chosen, on_click=choose(p), content_padding=ft.Padding.only(left=12, right=0),
            trailing=ft.Row(tight=True, spacing=0, controls=[
                ft.IconButton(ft.Icons.DOWNLOAD, tooltip="Download",
                              url=ft.Url(media.link(uid, p, download=True), target="_blank")),
                ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Delete", on_click=delete(p))]))

    big = st.get("big", False)
    narrow = (page.width or 1000) < 760
    lessons = ft.ListView(expand=True, controls=[row(p) for p in vids])
    # the same layout whether full screen or not (only visibility changes), so the player keeps playing
    if narrow:                                     # phone: player on top, list below
        height = None if big else max(180, (page.width or 360) * 9 / 16)
        return ft.Column(expand=True, spacing=8, controls=[
            ft.Container(height=height, expand=big, content=player),
            ft.Container(expand=True, visible=not big, content=lessons)])
    return ft.Row(expand=True, vertical_alignment=ft.CrossAxisAlignment.START, controls=[
        ft.Container(width=340, visible=not big, content=lessons),
        ft.Container(expand=True, content=player)])


def _clock(secs):
    secs = int(secs)
    h, m, s = secs // 3600, secs % 3600 // 60, secs % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _title(path):
    """ "practice_test3_p11-20_r2_StudyMate" -> "Practice Test3 (pages 11-20, run 2)" """
    name = re.sub(r"^[0-9a-f]{8}_", "", Path(path).stem).replace("_StudyMate", "")   # drop the upload's prefix
    extra = []
    m = re.search(r"(?:_p([\d+\-]+))?(?:_r(\d+))?$", name)
    if m and m.group(0):
        name = name[:m.start()]
        if m.group(1):
            extra.append("page " + m.group(1) if m.group(1).isdigit() else "pages " + m.group(1).replace("+", ", "))
        if m.group(2):
            extra.append(f"run {m.group(2)}")
    title = name.replace("_", " ").strip().title()
    return f"{title} ({', '.join(extra)})" if extra else title
