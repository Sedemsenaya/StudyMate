# StudyMate changelog

## 1.0.4

**LeetCode math sheets and richer lessons**
- Every problem now gets a one-page **math sheet picture** (PNG): the problem, the rule, the example drawn,
  the steps with the real numbers, check and why it works, complexity, takeaway and a "your turn".
  It shows on the LeetCode page, is saved next to the lessons, and closes each video.
- Lessons follow the rule → example → step by step → check → why → how fast → takeaway → your turn
  (a new example, a pause, then the answer worked out).
- New drawings: trees with each node's range (−∞ < 5 < +∞), linked lists with slow/fast pointers and the
  loop arrow, chessboards, DP tables, two pointers.
- 32 hand-written number walkthroughs (was 14), e.g. Validate BST, Linked List Cycle, N-Queens, Stock with
  Cooldown, Unique Paths, LCS, 3Sum, Merge Intervals.
- AI option fixed: its own picker and Test button on the LeetCode page; markdown answers are read; failures
  are retried next time; the page says how many AI walkthroughs were kept.

**My videos**
- Search box to find a video by name.

## 1.0.3

**LeetCode math (new page)**
- Pick a NeetCode 150 category or problem from your LeetCode parquet files; read its math sheet in the app
  and make narrated videos that teach the math, not the code:
  problem, the condition, an example worked step by step with the real numbers, a pause to predict,
  the check, how fast it is in numbers (n = 10, 1,000, 100,000), and the takeaway.
- Every example's answer is checked by running a correct solution (132 of the 137 problems in the dataset match).
- Hand-written number walkthroughs for 14 problems; optional AI (your Ollama or Kaggle) writes the rest,
  kept only when it reaches the right answer.
- Command line too: `engine\leetcode.py --parquet LeetCode_train.parquet --parquet LeetCode_test.parquet`.
- The engine now also accepts ready lessons (`*.lesson.json`) besides PDFs.
- New packages: pyarrow, sortedcontainers.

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
