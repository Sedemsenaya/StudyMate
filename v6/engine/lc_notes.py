"""
The math behind each NeetCode 150 problem, in plain words and numbers:
    slug: (condition / recurrence, key idea, why it is correct, cost)
Written by hand so every lesson's math is right without an AI.
"""

NOTES = {
    # ------------------------------------------------------------------ Arrays & Hashing
    "contains-duplicate": (
        "Find i ≠ j with nums[i] = nums[j]",
        "Keep a set of numbers seen so far. A number already in the set is a repeat.",
        "If x appears twice, the second time we meet x the first x is already in the set.",
        "O(n) time, O(n) space"),
    "valid-anagram": (
        "count_s(c) = count_t(c) for every letter c",
        "Count each letter in s, subtract each letter in t. Anagrams leave every count at 0.",
        "Two words are rearrangements of each other exactly when every letter appears the same number of times.",
        "O(n) time, O(1) space (26 letters)"),
    "two-sum": (
        "a + b = target, so b = target − a",
        "For each number a, the partner it needs is fixed: target − a. Remember the numbers already seen.",
        "When we reach the second number of the pair, the first is already remembered, so the pair is found.",
        "O(n) time, O(n) space"),
    "group-anagrams": (
        "key(word) = its letters sorted (or its 26 letter counts)",
        "Anagrams share the same key, so group words by key.",
        "Two words get the same key exactly when they use the same letters the same number of times.",
        "O(n · k log k) time for n words of length k"),
    "top-k-frequent-elements": (
        "Bucket b holds the numbers that appear exactly b times (b ≤ n)",
        "Count each number, put it in the bucket of its count, read buckets from n down to 1 until k numbers.",
        "Buckets are visited from most to least frequent, so the first k numbers read are the k most frequent.",
        "O(n) time, O(n) space"),
    "product-of-array-except-self": (
        "answer[i] = (product left of i) × (product right of i)",
        "One pass left to right builds the left products, one pass right to left multiplies in the right ones.",
        "Everything except nums[i] is exactly the part to its left times the part to its right, with no division.",
        "O(n) time, O(1) extra space"),
    "valid-sudoku": (
        "Box number = (row ÷ 3) × 3 + (col ÷ 3), each 0–8",
        "Every digit may appear once per row, once per column and once per 3×3 box: record (digit, row), "
        "(digit, col), (digit, box).",
        "A repeat in any of the 27 groups shows up as a pair already recorded.",
        "O(81) = O(1) for a fixed 9×9 board"),
    "longest-consecutive-sequence": (
        "x starts a run when x − 1 is not in the set; the run is x, x+1, x+2, …",
        "Put all numbers in a set. Only count upward from numbers that start a run.",
        "Every run has exactly one start, and each number is counted once inside its run.",
        "O(n) time, O(n) space"),
    # ------------------------------------------------------------------ Two Pointers
    "valid-palindrome": (
        "s[l] = s[r] for l going up and r going down (letters and digits only)",
        "Compare the two ends and move both inward, skipping anything that is not a letter or digit.",
        "A palindrome reads the same both ways, which is exactly every outer pair matching.",
        "O(n) time, O(1) space"),
    "two-sum-ii-input-array-is-sorted": (
        "numbers[l] + numbers[r] = target, with l < r",
        "Sum too small: move l right (bigger). Sum too big: move r left (smaller).",
        "When the sum is too small, numbers[l] is too small even with the largest partner, so l can never be in "
        "the answer: each move throws away a row of pairs.",
        "O(n) time, O(1) space"),
    "3sum": (
        "a + b + c = 0, so b + c = −a",
        "Sort. For each a, solve Two Sum II on the rest with target −a, skipping repeated values.",
        "Every triple is found once, with its smallest number as a, and duplicates are skipped by value.",
        "O(n²) time"),
    "container-with-most-water": (
        "area = (r − l) × min(height[l], height[r])",
        "Start with the widest container and always move the shorter wall inward.",
        "Moving the taller wall can only shrink the width without raising the min height, so it never helps.",
        "O(n) time, O(1) space"),
    "trapping-rain-water": (
        "water[i] = min(max left of i, max right of i) − height[i]",
        "Two pointers: the side with the smaller max is limited by that max, so its water is known now.",
        "The water above a bar is set by the lower of the two tallest walls around it.",
        "O(n) time, O(1) space"),
    # ------------------------------------------------------------------ Sliding Window
    "best-time-to-buy-and-sell-stock": (
        "profit = price[sell] − min(price[0..sell])",
        "Walk once, remembering the lowest price so far; the best profit is today's price minus it.",
        "The best sale on any day uses the cheapest earlier day.",
        "O(n) time, O(1) space"),
    "longest-substring-without-repeating-characters": (
        "Window [l, r] with no repeated letter; answer = max(r − l + 1)",
        "Grow r; when s[r] repeats, jump l past its last position.",
        "Any window containing the repeat must start after its earlier copy.",
        "O(n) time"),
    "longest-repeating-character-replacement": (
        "Window is valid when (length − count of its most common letter) ≤ k",
        "Grow the window; shrink from the left when it needs more than k changes.",
        "The cheapest way to make a window one letter is to keep its most common letter.",
        "O(n) time, O(26) space"),
    "permutation-in-string": (
        "count(window of len(s1) in s2) = count(s1)",
        "Slide a window of fixed size and update the 26 counts by one letter in, one letter out.",
        "A permutation of s1 is exactly a window with the same letter counts.",
        "O(n) time"),
    "minimum-window-substring": (
        "Window holds every letter of t with at least t's count; minimise its length",
        "Grow right until the window covers t, then shrink left while it still covers.",
        "Each smallest covering window ending at r is found when shrinking stops.",
        "O(m + n) time"),
    "sliding-window-maximum": (
        "max of each window of size k",
        "Keep a deque of indices with decreasing values; the front is the window max.",
        "A smaller value to the left of a bigger one can never be a max again, so it is dropped.",
        "O(n) time"),
    # ------------------------------------------------------------------ Stack
    "valid-parentheses": (
        "Each closing bracket must match the most recent unmatched opening one",
        "Push openings; on a closing bracket pop and compare. Valid if nothing is left.",
        "Brackets nest: the last one opened is always the first one that must close.",
        "O(n) time, O(n) space"),
    "evaluate-reverse-polish-notation": (
        "On an operator: b = pop, a = pop, push a op b",
        "Numbers go on the stack; an operator works on the top two.",
        "In postfix every operator applies to the two values just before it.",
        "O(n) time"),
    "generate-parentheses": (
        "Add '(' while open < n; add ')' while close < open",
        "Build strings one bracket at a time, never letting closes outnumber opens.",
        "Those two rules are exactly what keeps every prefix balanced; there are Catalan(n) answers.",
        "O(4ⁿ / √n) results"),
    "daily-temperatures": (
        "answer[i] = j − i for the first j > i with t[j] > t[i]",
        "Keep a stack of days still waiting (falling temperatures). A warmer day answers them all.",
        "Each day is pushed and popped once; it is popped by the first warmer day.",
        "O(n) time"),
    "car-fleet": (
        "time to target = (target − position) ÷ speed",
        "Sort by position from the front. A car that needs more time than the fleet ahead starts a new fleet.",
        "A car can't pass the one ahead, so it joins that fleet if it would arrive sooner.",
        "O(n log n) time"),
    "largest-rectangle-in-histogram": (
        "area(bar i) = height[i] × (right limit − left limit − 1)",
        "Keep a stack of increasing heights; when a lower bar comes, popped bars know both limits.",
        "The best rectangle uses some bar as its lowest one, stretched until a lower bar on each side.",
        "O(n) time"),
    # ------------------------------------------------------------------ Binary Search
    "binary-search": (
        "mid = (l + r) ÷ 2; target < nums[mid] → r = mid − 1, else l = mid + 1",
        "Each comparison throws away half of the sorted range.",
        "The array is sorted, so everything on the far side of mid is too big (or too small).",
        "O(log n) time: 1,000,000 numbers in about 20 steps"),
    "search-a-2d-matrix": (
        "index k → row = k ÷ columns, col = k mod columns",
        "Treat the matrix as one sorted list of m × n numbers and binary search it.",
        "Rows are sorted and each row starts after the previous ends.",
        "O(log(m · n)) time"),
    "koko-eating-bananas": (
        "hours(k) = Σ ⌈pile ÷ k⌉ ≤ h; smallest k",
        "Binary search the speed k between 1 and the biggest pile.",
        "hours(k) only goes down as k goes up, so the answer splits the range into 'too slow' and 'fast enough'.",
        "O(n log max) time"),
    "find-minimum-in-rotated-sorted-array": (
        "nums[mid] > nums[r] → minimum is right of mid; else it is at mid or left",
        "Compare mid with the right end to see which half is still sorted.",
        "The minimum is where the order breaks, which is always in the unsorted half.",
        "O(log n) time"),
    "search-in-rotated-sorted-array": (
        "One half of [l, r] is always sorted; check if target lies in it",
        "Find the sorted half, test if target is inside its range, keep that half or the other.",
        "A rotation breaks the order at one point only, so one half is always in order.",
        "O(log n) time"),
    "median-of-two-sorted-arrays": (
        "Cut A at i and B at j with i + j = half: A[i−1] ≤ B[j] and B[j−1] ≤ A[i]",
        "Binary search the cut in the smaller array; the other cut follows.",
        "A correct cut puts the smaller half of all numbers on the left; the median sits at the cut.",
        "O(log min(m, n)) time"),
    # ------------------------------------------------------------------ Linked List
    "reverse-linked-list": (
        "For each node: next = node.next, node.next = prev, prev = node, node = next",
        "Turn the arrows around one node at a time.",
        "After k steps the first k nodes are reversed and prev points at their new head.",
        "O(n) time, O(1) space"),
    "merge-two-sorted-lists": (
        "take min(a.val, b.val) next",
        "Like merging two sorted piles of cards: always take the smaller front card.",
        "The smaller front is the smallest card left, so the result stays sorted.",
        "O(m + n) time"),
    "linked-list-cycle": (
        "fast moves 2, slow moves 1: in a loop the gap shrinks by 1 each step",
        "Floyd's tortoise and hare: they meet only if there is a loop.",
        "Inside a loop of length L the gap changes by 1 per step, so it hits 0 within L steps.",
        "O(n) time, O(1) space"),
    "reorder-list": (
        "L0 → Ln → L1 → Ln−1 → …",
        "Find the middle, reverse the second half, then weave the two halves.",
        "The second half reversed lists Ln, Ln−1, … in the order we need.",
        "O(n) time, O(1) space"),
    "remove-nth-node-from-end-of-list": (
        "Node n from the end = node (length − n) from the start",
        "Move one pointer n steps ahead, then move both until the first hits the end.",
        "The gap stays n, so the second pointer stops just before the node to remove.",
        "O(n) time, one pass"),
    "add-two-numbers": (
        "digit = (a + b + carry) mod 10, carry = (a + b + carry) ÷ 10",
        "Add digit by digit from the ones place, exactly like on paper.",
        "Digits are stored lowest first, so the lists already go in the order addition needs.",
        "O(max(m, n)) time"),
    "find-the-duplicate-number": (
        "i → nums[i] is a linked list; the duplicate is where the loop starts",
        "Floyd's cycle detection: meet inside the loop, then walk from the start and the meeting point.",
        "Two indices point to the duplicate value, so the path enters a loop exactly there.",
        "O(n) time, O(1) space"),
    "merge-k-sorted-lists": (
        "next node = smallest of the k list fronts",
        "Keep the k fronts in a min-heap; pop the smallest, push its next.",
        "The heap always holds the smallest remaining node of each list.",
        "O(N log k) time for N nodes"),
    "reverse-nodes-in-k-group": (
        "Reverse each full group of k nodes; leave a shorter tail alone",
        "Check k nodes exist, reverse them, link the group back, repeat.",
        "Each group is reversed exactly once and stays connected to its neighbours.",
        "O(n) time, O(1) space"),
    # ------------------------------------------------------------------ Trees
    "invert-binary-tree": (
        "invert(node): swap left and right, then invert both",
        "Mirror every node.",
        "A tree is mirrored when every node's two children are swapped.",
        "O(n) time"),
    "maximum-depth-of-binary-tree": (
        "depth(node) = 1 + max(depth(left), depth(right)); depth(empty) = 0",
        "A node's depth comes from its deeper child.",
        "The longest path down goes through the deeper of the two subtrees.",
        "O(n) time"),
    "diameter-of-binary-tree": (
        "best through node = height(left) + height(right)",
        "While computing heights, also try the path that bends at each node.",
        "Every longest path has a highest node where it bends.",
        "O(n) time"),
    "balanced-binary-tree": (
        "|height(left) − height(right)| ≤ 1 at every node",
        "Compute heights bottom-up and stop as soon as one node breaks the rule.",
        "Balanced means the rule holds at every node, which one bottom-up pass checks.",
        "O(n) time"),
    "same-tree": (
        "same(p, q) = p.val = q.val and same(lefts) and same(rights)",
        "Compare the roots, then both pairs of subtrees.",
        "Two trees are equal exactly when roots and both subtrees are equal.",
        "O(n) time"),
    "subtree-of-another-tree": (
        "some node s in root has same(s, subRoot)",
        "Try every node of root as the start of a match.",
        "A subtree must start at some node of the bigger tree.",
        "O(m · n) time"),
    "lowest-common-ancestor-of-a-binary-tree": (
        "LCA = the node where p and q split into different subtrees",
        "Search both sides; the node that finds one on each side is the answer.",
        "Below the LCA, p and q are on different branches; above it, on the same one.",
        "O(n) time"),
    "binary-tree-level-order-traversal": (
        "level k = all nodes at distance k from the root",
        "BFS with a queue, one level at a time.",
        "A queue processes nodes in order of distance from the root.",
        "O(n) time"),
    "binary-tree-right-side-view": (
        "answer[k] = last node of level k",
        "BFS by levels and keep each level's last node.",
        "From the right side you see exactly the rightmost node of each level.",
        "O(n) time"),
    "count-good-nodes-in-binary-tree": (
        "node is good when node.val ≥ max on the path from the root",
        "DFS carrying the largest value seen so far.",
        "The path maximum is all we need to decide each node.",
        "O(n) time"),
    "validate-binary-search-tree": (
        "low < node.val < high, with the range narrowing as we go down",
        "Left children get a new upper limit, right children a new lower limit.",
        "A BST needs every node inside the range set by all its ancestors, not just its parent.",
        "O(n) time"),
    "kth-smallest-element-in-a-bst": (
        "in-order visit = numbers in sorted order; answer = k-th visited",
        "Walk left, node, right and count.",
        "In a BST everything left is smaller and everything right is bigger.",
        "O(h + k) time"),
    "construct-binary-tree-from-preorder-and-inorder-traversal": (
        "root = preorder[0]; its position in inorder splits left and right",
        "Take the root from preorder, split inorder at it, build both sides.",
        "Inorder puts the left subtree before the root and the right subtree after.",
        "O(n) time with a position map"),
    "binary-tree-maximum-path-sum": (
        "through node = val + max(0, gain left) + max(0, gain right)",
        "Each node returns its best one-sided gain; the two-sided sum is tried as the answer.",
        "A path bends at one highest node; negative branches are better left out (max with 0).",
        "O(n) time"),
    # ------------------------------------------------------------------ Tries
    "word-search-ii": (
        "Walk the board and a trie of the words at the same time",
        "Put every word in a trie; DFS from each cell, stopping when no word starts with the path.",
        "The trie shares common prefixes, so one walk checks all words at once.",
        "O(cells · 4 · 3ᴸ⁻¹) time for words of length L"),
    # ------------------------------------------------------------------ Heap / Priority Queue
    "last-stone-weight": (
        "smash the two biggest: x ≤ y → y − x remains (if > 0)",
        "Keep stones in a max-heap so the two biggest are always on top.",
        "The rule always picks the two heaviest, which a max-heap gives directly.",
        "O(n log n) time"),
    "k-closest-points-to-origin": (
        "distance² = x² + y² (no square root needed)",
        "Keep a max-heap of the k closest so far; drop the farthest when it grows past k.",
        "Comparing x² + y² orders points the same as comparing real distances.",
        "O(n log k) time"),
    "kth-largest-element-in-an-array": (
        "the k-th largest = the smallest of the k largest",
        "Keep a min-heap of size k; its top is the answer.",
        "Anything smaller than the heap's top can't be among the k largest.",
        "O(n log k) time"),
    "task-scheduler": (
        "time = max(tasks, (maxCount − 1) × (n + 1) + number of tasks with maxCount)",
        "The most common task sets the frame; others fill the gaps.",
        "The most frequent task needs n idle slots between copies, unless other tasks fill them.",
        "O(n) time"),
    # ------------------------------------------------------------------ Backtracking
    "subsets": (
        "each number is in or out: 2ⁿ subsets",
        "Decide in/out for each number in turn (a binary tree of choices).",
        "Every subset is one path of in/out decisions.",
        "O(n · 2ⁿ) time"),
    "combination-sum": (
        "choose c (reusable) while remaining − c ≥ 0",
        "Try each candidate from the current one onward, subtract it, recurse.",
        "Starting from the current candidate avoids counting the same set twice.",
        "exponential in the target"),
    "combination-sum-ii": (
        "each number used once; skip equal numbers at the same depth",
        "Sort, recurse, and skip a value that repeats the previous one at the same level.",
        "Equal values at the same level would start the same combinations again.",
        "O(2ⁿ) time"),
    "permutations": (
        "n choices, then n − 1, … : n! permutations",
        "Fill positions one by one with numbers not used yet.",
        "Every ordering is one path of choices.",
        "O(n · n!) time"),
    "subsets-ii": (
        "subsets without repeats: skip equal values at the same level",
        "Sort, then like Subsets, but don't start a branch with a value just tried.",
        "Equal values at the same level would build the same subsets again.",
        "O(n · 2ⁿ) time"),
    "word-search": (
        "path of adjacent cells spelling word, no cell used twice",
        "DFS from every cell, marking cells as used and unmarking on the way back.",
        "Every possible path is tried once from its first letter.",
        "O(cells · 3ᴸ) time"),
    "palindrome-partitioning": (
        "cut s into pieces where every piece reads the same both ways",
        "Try every palindrome prefix, then partition the rest.",
        "Every valid partition starts with some palindrome prefix.",
        "O(n · 2ⁿ) time"),
    "letter-combinations-of-a-phone-number": (
        "results = product of the letter groups: e.g. 3 × 3 = 9 for '23'",
        "Pick one letter per digit, in order.",
        "Each combination is one choice per digit.",
        "O(4ⁿ · n) time"),
    "n-queens": (
        "same row-col diagonal: r − c equal; other diagonal: r + c equal",
        "Place one queen per row, skipping columns and diagonals already taken.",
        "Two queens attack exactly when they share a column, an r − c value or an r + c value.",
        "O(n!) time"),
    # ------------------------------------------------------------------ Graphs
    "number-of-islands": (
        "islands = number of times we find unvisited land",
        "Scan the grid; each new '1' starts a flood fill that sinks its whole island.",
        "Flood fill visits every cell connected to the start, so each island is counted exactly once.",
        "O(rows × cols) time"),
    "max-area-of-island": (
        "area = number of land cells reached by one flood fill",
        "Flood fill each island and count its cells; keep the biggest.",
        "Each island is filled once, so every area is counted exactly.",
        "O(rows × cols) time"),
    "walls-and-gates": (
        "distance(room) = fewest steps to any gate",
        "BFS from all gates at once; the first time a room is reached is its distance.",
        "BFS visits cells in order of distance, so first arrival is the shortest.",
        "O(rows × cols) time"),
    "rotting-oranges": (
        "minutes = number of BFS rings from all rotten oranges",
        "BFS from every rotten orange at once, one minute per ring.",
        "Rot spreads one step per minute in all directions, exactly like BFS rings.",
        "O(rows × cols) time"),
    "pacific-atlantic-water-flow": (
        "answer = cells reachable uphill from the Pacific AND from the Atlantic",
        "Search backwards: from each ocean's border, climb to cells of equal or higher height.",
        "Water flows downhill, so reversing it means climbing up from the ocean.",
        "O(rows × cols) time"),
    "surrounded-regions": (
        "an 'O' survives if it connects to the border",
        "Mark every 'O' reachable from the border, then flip the rest to 'X'.",
        "A region is captured exactly when no path leads from it to the edge.",
        "O(rows × cols) time"),
    "course-schedule": (
        "possible ⇔ the prerequisite graph has no cycle",
        "Kahn's algorithm: take courses with 0 prerequisites left; count how many get taken.",
        "If a cycle exists, its courses never reach 0 prerequisites.",
        "O(V + E) time"),
    "course-schedule-ii": (
        "order = a topological order of the graph",
        "Kahn's algorithm, recording the order courses are taken.",
        "A course is only taken after all its prerequisites.",
        "O(V + E) time"),
    "graph-valid-tree": (
        "tree ⇔ n − 1 edges and connected (no cycle)",
        "Check the edge count, then join nodes with union-find, failing on a cycle.",
        "A connected graph with n − 1 edges has no room for a cycle.",
        "O(n) time"),
    "number-of-connected-components-in-an-undirected-graph": (
        "components = n − (number of successful unions)",
        "Union-find: each edge that joins two different groups removes one component.",
        "Start with n groups; every real union merges two into one.",
        "O(E · α(n)) time"),
    "redundant-connection": (
        "the first edge whose two ends are already connected",
        "Union-find: add edges in order; the one joining an already-joined pair is extra.",
        "A tree plus one edge has exactly one cycle, closed by that edge.",
        "O(n α(n)) time"),
    "word-ladder": (
        "length = BFS distance from beginWord to endWord (+1)",
        "BFS over words, changing one letter at a time.",
        "BFS finds the fewest changes because it explores by distance.",
        "O(n · L² ) time"),
    # ------------------------------------------------------------------ Advanced Graphs
    "reconstruct-itinerary": (
        "use every ticket once, choosing the smallest airport name first",
        "Hierholzer's algorithm: DFS, add an airport to the route when it has no tickets left, then reverse.",
        "An Euler path uses each edge once; adding on the way back fixes dead ends.",
        "O(E log E) time"),
    "min-cost-to-connect-all-points": (
        "cost = |x1 − x2| + |y1 − y2|; total = minimum spanning tree",
        "Prim's algorithm: repeatedly add the cheapest point to connect to the tree.",
        "The cheapest edge across any cut is always safe to add (the cut property).",
        "O(n²) time"),
    "network-delay-time": (
        "dist[v] = min(dist[u] + w(u, v)); answer = largest dist",
        "Dijkstra: always finalise the closest unfinished node.",
        "With no negative times, the closest unfinished node can't get any closer.",
        "O(E log V) time"),
    "swim-in-rising-water": (
        "time = smallest possible maximum height on a path",
        "Dijkstra where a path's cost is its highest cell.",
        "Always extending the path with the lowest maximum finds the best one first.",
        "O(n² log n) time"),
    "cheapest-flights-within-k-stops": (
        "cost after i flights: price[v] = min(price[u] + w)",
        "Bellman-Ford for k + 1 rounds, each from a copy of the last round's prices.",
        "After round i the prices are the cheapest using at most i flights.",
        "O(k · E) time"),
    "alien-dictionary": (
        "first different letter of neighbouring words gives an order a < b",
        "Build letter edges, then topological sort.",
        "A sorted dictionary only tells us the first difference between neighbours.",
        "O(total letters) time"),
    # ------------------------------------------------------------------ 1-D DP
    "climbing-stairs": (
        "ways(n) = ways(n − 1) + ways(n − 2); ways(1) = 1, ways(2) = 2",
        "The last move is 1 step or 2 steps, so add the two smaller answers.",
        "Every way to reach n ends with a 1-step or a 2-step, never both.",
        "O(n) time, O(1) space (Fibonacci numbers)"),
    "min-cost-climbing-stairs": (
        "best(i) = cost[i] + min(best(i − 1), best(i − 2))",
        "Reach each step from the cheaper of the two before it.",
        "Any path to step i comes from step i − 1 or i − 2.",
        "O(n) time"),
    "house-robber": (
        "best(i) = max(best(i − 1), best(i − 2) + money[i])",
        "At each house: skip it, or rob it and add the best from two houses back.",
        "Robbing house i rules out house i − 1 only.",
        "O(n) time, O(1) space"),
    "house-robber-ii": (
        "answer = max(rob houses 0..n−2, rob houses 1..n−1)",
        "The first and last houses touch, so solve House Robber twice without one of them.",
        "An answer can't use both the first and the last house.",
        "O(n) time"),
    "longest-palindromic-substring": (
        "expand from each centre while s[l] = s[r]",
        "Try every centre (2n − 1 of them: letters and gaps) and grow outward.",
        "Every palindrome has a centre and grows symmetrically from it.",
        "O(n²) time, O(1) space"),
    "palindromic-substrings": (
        "count = Σ over centres of the number of successful expansions",
        "Same expansion as above, counting every palindrome found.",
        "Each palindrome is found once, from its own centre.",
        "O(n²) time"),
    "decode-ways": (
        "ways(i) = ways(i − 1) [if s[i] ≠ 0] + ways(i − 2) [if 10 ≤ s[i−1..i] ≤ 26]",
        "The last code is one digit or two digits.",
        "Like climbing stairs, but a step is only allowed when it spells a letter.",
        "O(n) time"),
    "coin-change": (
        "fewest(a) = 1 + min over coins c of fewest(a − c); fewest(0) = 0",
        "Fill a table from amount 0 up to the target.",
        "The last coin used is some c, and the rest must be the best way to make a − c.",
        "O(amount × coins) time"),
    "maximum-product-subarray": (
        "keep both max and min product ending here (a negative flips them)",
        "At each number: new max/min = best of x, x × old max, x × old min.",
        "A very negative product times a negative number can become the biggest.",
        "O(n) time"),
    "word-break": (
        "ok(i) = some word w with ok(i − len(w)) and s ends with w at i",
        "Mark which prefixes can be split into words.",
        "A split of the first i letters ends with some dictionary word.",
        "O(n² ) time"),
    "longest-increasing-subsequence": (
        "tails[k] = smallest possible end of an increasing run of length k + 1",
        "For each number, binary search where it fits in tails and replace.",
        "Keeping the smallest tails leaves the most room for later numbers.",
        "O(n log n) time"),
    "partition-equal-subset-sum": (
        "is there a subset with sum = total ÷ 2?",
        "Keep the set of reachable sums, adding each number to every reachable sum.",
        "Two equal halves exist exactly when half the total can be made.",
        "O(n × total) time"),
    # ------------------------------------------------------------------ 2-D DP
    "unique-paths": (
        "paths(r, c) = paths(r − 1, c) + paths(r, c − 1); also = C(m + n − 2, m − 1)",
        "Each cell is reached from above or from the left.",
        "Every path is (m − 1) downs and (n − 1) rights in some order.",
        "O(m × n) time"),
    "longest-common-subsequence": (
        "L(i, j) = L(i−1, j−1) + 1 if a[i] = b[j], else max(L(i−1, j), L(i, j−1))",
        "Fill a table comparing every prefix of a with every prefix of b.",
        "Matching last letters extend the answer; otherwise drop one of them.",
        "O(m × n) time"),
    "best-time-to-buy-and-sell-stock-with-cooldown": (
        "hold, sold, rest: three states updated each day",
        "Track the best profit for each state; selling forces one rest day.",
        "Every day you are in exactly one of the three states.",
        "O(n) time"),
    "coin-change-ii": (
        "ways(a) += ways(a − c), coins taken one at a time",
        "Loop coins outside, amounts inside, so each combination is counted once.",
        "Fixing the coin order stops 1+2 and 2+1 counting twice.",
        "O(amount × coins) time"),
    "target-sum": (
        "P − N = target and P + N = total → P = (total + target) ÷ 2",
        "Count subsets with sum P (a subset-sum count).",
        "Choosing which numbers get + is choosing the subset P.",
        "O(n × total) time"),
    "interleaving-string": (
        "ok(i, j) = (ok(i−1, j) and s1[i] = s3[i+j]) or (ok(i, j−1) and s2[j] = s3[i+j])",
        "The next letter of s3 comes from s1 or from s2.",
        "Every interleaving builds s3 one letter at a time from one of the two.",
        "O(m × n) time"),
    "longest-increasing-path-in-a-matrix": (
        "len(cell) = 1 + max len(bigger neighbour)",
        "DFS with memory: each cell's answer is computed once.",
        "Strictly increasing paths can't loop, so the memory never goes stale.",
        "O(rows × cols) time"),
    "distinct-subsequences": (
        "N(i, j) = N(i−1, j) + [s[i] = t[j]] · N(i−1, j−1)",
        "Either skip s[i], or use it to match t[j] when the letters agree.",
        "Each way to form t either uses the last letter of s or doesn't.",
        "O(m × n) time"),
    "edit-distance": (
        "D(i, j) = D(i−1, j−1) if letters match, else 1 + min(insert, delete, replace)",
        "Fill a table of the cost to turn each prefix of a into each prefix of b.",
        "The last operation is one of the three, applied to smaller prefixes.",
        "O(m × n) time"),
    "burst-balloons": (
        "best(l, r) = max over k of best(l, k) + best(k, r) + nums[l]·nums[k]·nums[r]",
        "Choose the LAST balloon k to burst between l and r.",
        "If k bursts last, its neighbours are l and r, and the two sides are independent.",
        "O(n³) time"),
    "regular-expression-matching": (
        "M(i, j) by cases: letter or '.', or 'x*' = zero copies or one more copy",
        "Fill a table of whether each prefix of s matches each prefix of p.",
        "A star either matches nothing or eats one letter and stays.",
        "O(m × n) time"),
    # ------------------------------------------------------------------ Greedy
    "maximum-subarray": (
        "best ending here = max(x, x + best ending at the previous number)",
        "Kadane: drop the running sum when it goes negative.",
        "A negative prefix only makes any later sum smaller.",
        "O(n) time, O(1) space"),
    "jump-game": (
        "reach = max(reach, i + nums[i]) while i ≤ reach",
        "Track the farthest index reachable so far.",
        "Any index up to reach can be reached, so we can keep extending it.",
        "O(n) time"),
    "jump-game-ii": (
        "jumps = number of BFS levels over index ranges",
        "Each jump covers a range; the next range ends at the farthest reach from it.",
        "Ranges are BFS levels on the indices, so their count is the fewest jumps.",
        "O(n) time"),
    "gas-station": (
        "possible ⇔ Σ gas ≥ Σ cost; start after the last point where the tank went negative",
        "Walk once; when the tank drops below 0, start again from the next station.",
        "No station between the old start and the failure point can work as a start.",
        "O(n) time"),
    "hand-of-straights": (
        "each smallest card x must start a group x, x+1, …, x+k−1",
        "Count cards; repeatedly take the smallest and use one of each next card.",
        "The smallest card can only be the start of a group.",
        "O(n log n) time"),
    "merge-triplets-to-form-target-triplet": (
        "keep triplets with every part ≤ target; they must reach each target part",
        "Ignore triplets that overshoot; check the good ones cover all three values.",
        "Merging takes maxima, so any part above the target ruins it.",
        "O(n) time"),
    "partition-labels": (
        "a part ends at i when i = the last position of every letter seen in it",
        "Record each letter's last position; extend the part's end as letters appear.",
        "A letter forces its part to include its last position.",
        "O(n) time"),
    "valid-parenthesis-string": (
        "keep the range [low, high] of open brackets possible",
        "'(' raises both, ')' lowers both, '*' lowers low and raises high.",
        "The string works if some choice keeps opens ≥ 0 and ends at 0.",
        "O(n) time"),
    # ------------------------------------------------------------------ Intervals
    "insert-interval": (
        "overlap when a.start ≤ b.end and b.start ≤ a.end",
        "Copy intervals before, merge the overlapping ones, copy the rest.",
        "The list is sorted, so the overlaps form one block.",
        "O(n) time"),
    "merge-intervals": (
        "sorted by start: merge when next.start ≤ current.end",
        "Sort, then extend the current interval or start a new one.",
        "After sorting, overlapping intervals are neighbours.",
        "O(n log n) time"),
    "non-overlapping-intervals": (
        "keep the interval that ends first; remove the others it overlaps",
        "Sort by end; count intervals that start before the last kept end.",
        "Ending earliest leaves the most room for the rest.",
        "O(n log n) time"),
    "meeting-rooms": (
        "possible ⇔ after sorting, every start ≥ the previous end",
        "Sort by start and check neighbours.",
        "Any overlap shows up between neighbours once sorted.",
        "O(n log n) time"),
    "meeting-rooms-ii": (
        "rooms = the most meetings happening at the same time",
        "Sweep the starts and ends in time order: +1 at a start, −1 at an end.",
        "The peak count is the fewest rooms that can hold everything.",
        "O(n log n) time"),
    "minimum-interval-to-include-each-query": (
        "smallest interval with start ≤ q ≤ end",
        "Sort queries; add intervals by start into a heap by size; drop those that ended.",
        "The heap holds exactly the intervals covering q, smallest first.",
        "O((n + q) log n) time"),
    # ------------------------------------------------------------------ Math & Geometry
    "rotate-image": (
        "(r, c) → (c, n − 1 − r): transpose, then reverse each row",
        "Rotating 90° = swap across the diagonal, then flip left-right.",
        "Both steps map cell (r, c) to (c, n − 1 − r).",
        "O(n²) time, in place"),
    "spiral-matrix": (
        "walk the borders top, right, bottom, left; then shrink them by 1",
        "Keep four limits and move them inward after each side.",
        "Each ring is a border; peeling rings visits every cell once.",
        "O(m × n) time"),
    "set-matrix-zeroes": (
        "row i or column j has a 0 → cell (i, j) becomes 0",
        "Use the first row and column as markers.",
        "The markers record every row and column to clear without extra memory.",
        "O(m × n) time, O(1) space"),
    "happy-number": (
        "next(n) = sum of the squares of its digits; happy if it reaches 1",
        "Repeat next(n) and detect a loop (seen set or slow/fast).",
        "The numbers drop below 243 quickly, so a loop or 1 must appear.",
        "O(log n) per step"),
    "plus-one": (
        "add 1 from the right: 9 → 0 and carry 1",
        "Same as adding on paper.",
        "A carry passes left only through 9s.",
        "O(n) time"),
    "powx-n": (
        "xⁿ = (x^(n÷2))² × (x if n is odd)",
        "Halve the power each time (fast exponentiation).",
        "Squaring doubles the exponent, so about log₂ n steps reach n.",
        "O(log n) time: 2³⁰ in about 30 steps"),
    "multiply-strings": (
        "digit i × digit j adds to position i + j (+1)",
        "Long multiplication on paper, then carry.",
        "Each digit pair contributes to exactly one column.",
        "O(m × n) time"),
    # ------------------------------------------------------------------ Bit Manipulation
    "single-number": (
        "a ⊕ a = 0 and a ⊕ 0 = a, so XOR of all = the single one",
        "XOR every number together.",
        "Pairs cancel out, leaving the number that appears once.",
        "O(n) time, O(1) space"),
    "number-of-1-bits": (
        "n & (n − 1) removes the lowest 1 bit",
        "Count how many times that can be done before n is 0.",
        "Each step clears exactly one 1 bit.",
        "O(number of 1 bits) time"),
    "counting-bits": (
        "bits(i) = bits(i ÷ 2) + (i mod 2)",
        "Shifting right drops the last bit, so reuse the answer for i ÷ 2.",
        "i and i ÷ 2 share all bits except the last.",
        "O(n) time"),
    "reverse-bits": (
        "result = result × 2 + (n mod 2), 32 times",
        "Take bits off the right of n and put them on the right of the result.",
        "The first bit taken ends up in the highest place.",
        "O(32) time"),
    "missing-number": (
        "missing = n(n + 1) ÷ 2 − sum(nums)",
        "The sum 0 + 1 + … + n is known; subtract what is there.",
        "Only the missing number is absent from the sum.",
        "O(n) time, O(1) space"),
    "sum-of-two-integers": (
        "sum = a ⊕ b (no carry), carry = (a & b) << 1; repeat until carry = 0",
        "Add without +: XOR adds, AND finds carries.",
        "Each round moves the carries one place left until none remain.",
        "O(32) time"),
    "reverse-integer": (
        "result = result × 10 + (x mod 10), stop if outside −2³¹ … 2³¹ − 1",
        "Take digits off the end and build the reversed number.",
        "Checking the limit before each step catches overflow.",
        "O(number of digits) time"),
}

TAKEAWAY = {
    "Arrays & Hashing": "Turn 'search for something' into 'have I seen it?' with a set or a map.",
    "Two Pointers": "In sorted data, each comparison lets you throw away a whole row of pairs.",
    "Sliding Window": "Grow the right side, shrink the left side only when a rule breaks.",
    "Stack": "The most recent unfinished thing is the first one to finish.",
    "Binary Search": "If a yes/no answer flips only once, halve the range each step.",
    "Linked List": "Rewire pointers in a fixed order, or use two speeds to measure distance.",
    "Trees": "Answer for a node = combine the answers of its children.",
    "Tries": "Share common prefixes so one walk checks many words.",
    "Heap / Priority Queue": "When you keep needing the smallest or biggest, keep a heap.",
    "Backtracking": "Every answer is a path of choices: choose, explore, un-choose.",
    "Graphs": "BFS for fewest steps, flood fill for regions, topological order for prerequisites.",
    "Advanced Graphs": "Dijkstra for cheapest paths, MST for cheapest connections.",
    "1-D Dynamic Programming": "Write the answer for n using smaller answers, then fill them in order.",
    "2-D Dynamic Programming": "A table of prefixes: each cell uses the cells above and to the left.",
    "Greedy": "A local choice is safe when an exchange argument shows it never hurts.",
    "Intervals": "Sort first; then overlaps are neighbours.",
    "Math & Geometry": "Find the formula that maps positions or numbers directly.",
    "Bit Manipulation": "XOR cancels pairs; n & (n − 1) drops the lowest 1 bit.",
}

# the dataset has "lowest-common-ancestor-of-a-binary-tree" (not the BST version NeetCode lists)
SUBSTITUTE = {"lowest-common-ancestor-of-a-binary-search-tree": "lowest-common-ancestor-of-a-binary-tree"}

# NeetCode 150 problems the LeetCode parquet dataset doesn't have (mostly "design a class" problems)
NOT_IN_DATASET = {"encode-and-decode-strings", "min-stack", "time-based-key-value-store", "copy-list-with-random-pointer",
                  "lru-cache", "serialize-and-deserialize-binary-tree", "implement-trie-prefix-tree",
                  "design-add-and-search-words-data-structure", "kth-largest-element-in-a-stream", "design-twitter",
                  "find-median-from-data-stream", "clone-graph", "detect-squares"}
