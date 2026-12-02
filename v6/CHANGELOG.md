# StudyMate changelog

## 1.0.2

**CCNA labs**
- Lab PDFs (lesson style "Every page, in order") now get:
  - a network drawing from the lab's Addressing Table, with Cisco-style icons
  - Cisco CLI walkthroughs: one command at a time, the prompt and mode changing, each command explained
  - show-command output explained line by line (`show ip interface brief`, `show ip route`,
    `show vlan brief`, `show interfaces trunk`, `show ip ospf neighbor`, `show mac address-table`)
  - subnetting worked out with plain numbers (block size, network, broadcast, usable hosts,
    "N subnets" and "N hosts" questions)
- New **Check my lab** page: choose the lab PDF, paste `show running-config`, and see what's done,
  what's missing, and the commands that fix it. From the command line too: `engine\ccna_check.py`.

**Videos**
- Code in lessons now uses a real monospace font (Cascadia Code), so commands and output line up.
- Video player: replay, back/forward 10 seconds, loop (off / this lesson / all lessons) and speed
  controls on the video's own bar, in normal and full screen; no black bars at the sides.
- Practice tests: question, choices, then right/wrong and the explanation.
- Stop button for a lesson that's being made; re-running a PDF no longer replaces earlier videos.

## 1.0.1

- Earlier fixes (see the 1.0.1 release on GitHub).

## 1.0.0

- First release.
