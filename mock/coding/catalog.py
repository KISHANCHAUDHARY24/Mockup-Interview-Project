from dataclasses import dataclass

from mock.coding import languages


@dataclass(frozen=True)
class Problem:
    id: str
    title: str
    difficulty: str         # easy / medium / hard
    description: str        # paragraphs separated by an empty line
    limits: tuple
    hint: str
    visible: tuple          # tests shown to the user
    hidden: tuple           # tests run on submit; only the number that passed is shown
    solutions: dict         # reference solutions in Python and JavaScript, or SQL. Never sent to the browser.
    function: str = ''      # Python name; see function_name() for the other languages
    params: tuple = ()
    tables: dict = None     # SQL only: table -> column definitions

    @property
    def kind(self):
        return 'sql' if self.tables else 'code'

    @property
    def languages(self):
        return ('sql',) if self.tables else ('python', 'javascript', *languages.LANGUAGES)

    @property
    def tests(self):
        return self.visible + self.hidden


CODE_PROBLEMS = [
    # --- Easy ---
    Problem(
        'double-booking', 'Double booking', 'easy',
        "A front desk writes down a room name each time someone books a room.\n\n"
        "Return the first room name that shows up for a second time, reading the list from the start. "
        "If no room is booked twice, return an empty string.",
        ('The list has 0 to 10,000 names.', 'Upper and lower case letters are different.'),
        'Keep the names you have already seen in a set. The answer is the first name that is already in it.',
        ((([["Oak", "Pine", "Elm", "Pine", "Oak"]]), "Pine"), ([["Oak", "Pine"]], "")),
        (([[]], ""), ([["A", "A"]], "A"), ([["a", "A", "b", "B", "b"]], "b"),
         ([["x", "y", "z", "z", "y", "x"]], "z")),
        {'python': """def first_double_booking(rooms):
    seen = set()
    for room in rooms:
        if room in seen:
            return room
        seen.add(room)
    return ""
""", 'javascript': """function firstDoubleBooking(rooms) {
  const seen = new Set();
  for (const room of rooms) {
    if (seen.has(room)) return room;
    seen.add(room);
  }
  return "";
}
"""}, 'first_double_booking', ('rooms',)),
    Problem(
        'practice-streak', 'Practice streak', 'easy',
        "A language app stores one number per day: 1 if the user practised that day, 0 if not.\n\n"
        "Return the length of the longest run of days in a row with practice.",
        ('The list has 0 to 100,000 numbers.', 'Every number is 0 or 1.'),
        'Go through the days once with a counter that goes back to 0 on a missed day. Remember its highest value.',
        (([[1, 1, 0, 1, 1, 1, 0]], 3), ([[0, 0]], 0)),
        (([[]], 0), ([[1]], 1), ([[1, 1, 1, 1]], 4), ([[0, 1, 0, 1, 1]], 2)),
        {'python': """def longest_streak(days):
    best = current = 0
    for day in days:
        current = current + 1 if day else 0
        best = max(best, current)
    return best
""", 'javascript': """function longestStreak(days) {
  let best = 0, current = 0;
  for (const day of days) {
    current = day ? current + 1 : 0;
    best = Math.max(best, current);
  }
  return best;
}
"""}, 'longest_streak', ('days',)),
    Problem(
        'missing-ticket', 'Missing ticket', 'easy',
        "A cinema printed tickets with the numbers 1 to n, but one ticket got lost. You get the numbers of the "
        "n - 1 tickets that are left, in any order.\n\n"
        "Return the number of the lost ticket.",
        ('The list has 0 to 100,000 numbers.', 'Exactly one number from 1 to n is missing. It can be the last one.'),
        'You know what 1 + 2 + ... + n should add up to. Compare that with the sum of the tickets you have.',
        (([[2, 4, 1]], 3), ([[1, 2, 3]], 4)),
        (([[]], 1), ([[2]], 1), ([[5, 3, 1, 2]], 4), ([[6, 5, 4, 3, 2]], 1)),
        {'python': """def missing_ticket(tickets):
    n = len(tickets) + 1
    return n * (n + 1) // 2 - sum(tickets)
""", 'javascript': """function missingTicket(tickets) {
  const n = tickets.length + 1;
  return n * (n + 1) / 2 - tickets.reduce((sum, t) => sum + t, 0);
}
"""}, 'missing_ticket', ('tickets',)),
    Problem(
        'mirror-text', 'Mirror text', 'easy',
        "A sign maker wants texts that read the same from left to right and from right to left.\n\n"
        "Return true if the text is a mirror text, and false if not. Look only at letters and digits, and treat "
        "upper and lower case as the same. A text without letters or digits is a mirror text.",
        ('The text has 0 to 100,000 characters.', 'Letters are only a to z and A to Z.'),
        'First build a clean version with only lower case letters and digits. Then compare it with its reverse.',
        ((["Never odd, or even!"], True), (["Hello"], False)),
        (([""], True), (["?!"], True), (["1a2 A1"], True), (["12:21"], True), (["1a2b1"], False), (["ab"], False)),
        {'python': """def is_mirror(text):
    clean = [c.lower() for c in text if c.isalnum()]
    return clean == clean[::-1]
""", 'javascript': """function isMirror(text) {
  const clean = text.toLowerCase().replace(/[^a-z0-9]/g, "");
  return clean === [...clean].reverse().join("");
}
"""}, 'is_mirror', ('text',)),
    Problem(
        'gift-card', 'Spend the gift card', 'easy',
        "You have a gift card and want to buy two different items that cost exactly its value together.\n\n"
        "Return the positions of the two items in the price list, smaller position first. Positions start at 0. "
        "Return an empty list if no two items fit. There is never more than one possible pair.",
        ('The list has 0 to 50,000 prices.', 'Prices and the card value are whole numbers from 1 to 1,000,000.'),
        'For each price you know exactly which other price you need. Store the prices you passed with their positions.',
        (([[5, 20, 8, 12], 13], [0, 2]), ([[4, 9], 8], [])),
        (([[], 10], []), ([[5, 5], 10], [0, 1]), ([[10, 1, 2], 10], []), ([[7, 3, 11, 30, 2], 32], [3, 4])),
        {'python': """def pick_two(prices, card):
    seen = {}
    for i, price in enumerate(prices):
        if card - price in seen:
            return [seen[card - price], i]
        seen[price] = i
    return []
""", 'javascript': """function pickTwo(prices, card) {
  const seen = new Map();
  for (let i = 0; i < prices.length; i++) {
    if (seen.has(card - prices[i])) return [seen.get(card - prices[i]), i];
    seen.set(prices[i], i);
  }
  return [];
}
"""}, 'pick_two', ('prices', 'card')),
    Problem(
        'short-log', 'Shorten the log', 'easy',
        "A server log repeats the same letter code many times in a row, for example \"EEEW\".\n\n"
        "Return a short version: each run of the same letter becomes the letter followed by how often it repeats. "
        "Write no number for a run of one, so \"EEEW\" becomes \"E3W\".",
        ('The text has 0 to 100,000 characters.', 'All characters are capital letters.'),
        'Remember the current letter and how often you saw it. Write them down when the letter changes, and once more at the end.',
        ((["EEEW"], "E3W"), (["AABBA"], "A2B2A")),
        (([""], ""), (["Z"], "Z"), (["XYZ"], "XYZ"), (["QQQQQQQQQQQQ"], "Q12"), (["ABBB"], "AB3")),
        {'python': """def shorten_log(log):
    parts = []
    start = 0
    for i in range(1, len(log) + 1):
        if i == len(log) or log[i] != log[start]:
            count = i - start
            parts.append(log[start] + (str(count) if count > 1 else ""))
            start = i
    return "".join(parts)
""", 'javascript': """function shortenLog(log) {
  let result = "", start = 0;
  for (let i = 1; i <= log.length; i++) {
    if (log[i] !== log[start]) {
      result += log[start] + (i - start > 1 ? i - start : "");
      start = i;
    }
  }
  return result;
}
"""}, 'shorten_log', ('log',)),

    # --- Medium ---
    Problem(
        'bracket-checker', 'Bracket checker', 'medium',
        "A code editor marks the first bracket that is wrong. The brackets are (), [] and {}, and all other "
        "characters are ignored.\n\n"
        "Go through the text from the left. If a closing bracket does not match the last open one, or nothing is "
        "open, return its position. If the text ends and brackets are still open, return the position of the "
        "first one that was never closed. Return -1 if everything is fine. Positions start at 0.",
        ('The text has 0 to 100,000 characters.',),
        'Use a stack that holds the positions of the open brackets. A closing bracket must match the one on top.',
        ((["f(a[0])"], -1), (["(]"], 1), (["{(a)"], 0)),
        (([""], -1), ([")"], 0), (["()[]{}"], -1), (["([)]"], 2), (["(()("], 0), (["a[b{c}]("], 7)),
        {'python': """def wrong_bracket(text):
    pairs = {")": "(", "]": "[", "}": "{"}
    open_positions = []
    for i, c in enumerate(text):
        if c in "([{":
            open_positions.append(i)
        elif c in pairs:
            if not open_positions or text[open_positions.pop()] != pairs[c]:
                return i
    return open_positions[0] if open_positions else -1
""", 'javascript': """function wrongBracket(text) {
  const pairs = { ")": "(", "]": "[", "}": "{" };
  const open = [];
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if ("([{".includes(c)) open.push(i);
    else if (pairs[c] && (!open.length || text[open.pop()] !== pairs[c])) return i;
  }
  return open.length ? open[0] : -1;
}
"""}, 'wrong_bracket', ('text',)),
    Problem(
        'busy-times', 'Busy times', 'medium',
        "A calendar shows when a person is busy. Each meeting is [start, end] in minutes since midnight, in any order.\n\n"
        "Join meetings that overlap or touch, so [60, 90] and [90, 120] become [60, 120]. "
        "Return the busy times sorted by start.",
        ('There are 0 to 10,000 meetings.', 'start is always smaller than end.'),
        'Sort the meetings by start. Then each meeting either makes the last busy time longer or begins a new one.',
        (([[[60, 90], [200, 230], [80, 120]]], [[60, 120], [200, 230]]), ([[[60, 90], [90, 120]]], [[60, 120]])),
        (([[]], []), ([[[1, 2]]], [[1, 2]]), ([[[10, 100], [20, 30], [40, 50]]], [[10, 100]]),
         ([[[50, 60], [10, 20], [30, 40]]], [[10, 20], [30, 40], [50, 60]]),
         ([[[1, 5], [100, 200], [4, 9], [9, 10]]], [[1, 10], [100, 200]])),
        {'python': """def busy_times(meetings):
    result = []
    for start, end in sorted(meetings):
        if result and start <= result[-1][1]:
            result[-1][1] = max(result[-1][1], end)
        else:
            result.append([start, end])
    return result
""", 'javascript': """function busyTimes(meetings) {
  const result = [];
  for (const [start, end] of [...meetings].sort((a, b) => a[0] - b[0])) {
    const last = result[result.length - 1];
    if (last && start <= last[1]) last[1] = Math.max(last[1], end);
    else result.push([start, end]);
  }
  return result;
}
"""}, 'busy_times', ('meetings',)),
    Problem(
        'fresh-playlist', 'Fresh playlist', 'medium',
        "A radio station has a long list of songs, given by their numbers. It wants to play a part of the list, "
        "without gaps, in which no song is played twice.\n\n"
        "Return the length of the longest such part.",
        ('The list has 0 to 100,000 songs.', 'Checking every possible part is too slow.'),
        'Slide a window over the list. When a song repeats, move the left edge to just after its last position.',
        (([[1, 2, 3, 1, 2]], 3), ([[7, 7, 7]], 1)),
        (([[]], 0), ([[4, 5, 6, 7]], 4), ([[1, 2, 2, 1, 3]], 3), ([[1, 2, 3, 2, 4, 5, 1]], 5), ([[9, 8, 9, 8]], 2)),
        {'python': """def longest_fresh_part(songs):
    last = {}
    best = left = 0
    for i, song in enumerate(songs):
        if last.get(song, -1) >= left:
            left = last[song] + 1
        last[song] = i
        best = max(best, i - left + 1)
    return best
""", 'javascript': """function longestFreshPart(songs) {
  const last = new Map();
  let best = 0, left = 0;
  songs.forEach((song, i) => {
    if (last.has(song) && last.get(song) >= left) left = last.get(song) + 1;
    last.set(song, i);
    best = Math.max(best, i - left + 1);
  });
  return best;
}
"""}, 'longest_fresh_part', ('songs',)),
    Problem(
        'letter-tiles', 'Letter tiles', 'medium',
        "Some words can be made from exactly the same letter tiles, for example \"stone\" and \"notes\".\n\n"
        "Put such words into groups. Keep the words inside a group in their original order, and sort the groups "
        "by the place of their first word.",
        ('There are 0 to 10,000 words with up to 50 small letters each.', 'The same word can appear more than once.'),
        'Words with the same tiles look the same when you sort their letters. Use that as the key of a dictionary.',
        (([["stone", "tea", "notes", "eat"]], [["stone", "notes"], ["tea", "eat"]]), ([["a", "b"]], [["a"], ["b"]])),
        (([[]], []), ([["aab", "abb", "aba"]], [["aab", "aba"], ["abb"]]), ([["x", "x"]], [["x", "x"]]),
         ([["ab", "abc", "ba", "cab", "b"]], [["ab", "ba"], ["abc", "cab"], ["b"]])),
        {'python': """def group_words(words):
    groups = {}
    for word in words:
        groups.setdefault("".join(sorted(word)), []).append(word)
    return list(groups.values())
""", 'javascript': """function groupWords(words) {
  const groups = new Map();
  for (const word of words) {
    const key = [...word].sort().join("");
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(word);
  }
  return [...groups.values()];
}
"""}, 'group_words', ('words',)),
    Problem(
        'best-sellers', 'Best sellers', 'medium',
        "A shop has a list of sales. Each sale is [product, quantity], and a product can be sold many times.\n\n"
        "Return the names of the k products with the highest total quantity, best first. If two products have the "
        "same total, the one that comes first in the alphabet wins.",
        ('There are 0 to 100,000 sales.', 'If there are fewer than k products, return all of them.',
         'Product names use only small letters.'),
        'Add up the quantities per product first. Then sort by two things: the total from high to low, and the name.',
        (([[["pen", 3], ["cup", 5], ["pen", 4]], 1], ["pen"]), ([[["bag", 2], ["ant", 2], ["cup", 1]], 2], ["ant", "bag"])),
        (([[], 3], []), ([[["a", 1]], 5], ["a"]), ([[["b", 1], ["a", 1], ["c", 9]], 3], ["c", "a", "b"]),
         ([[["x", 10], ["y", 9], ["y", 2], ["z", 11]], 2], ["y", "z"]), ([[["a", 1]], 0], [])),
        {'python': """def best_sellers(sales, k):
    totals = {}
    for product, quantity in sales:
        totals[product] = totals.get(product, 0) + quantity
    return sorted(totals, key=lambda name: (-totals[name], name))[:k]
""", 'javascript': """function bestSellers(sales, k) {
  const totals = new Map();
  for (const [product, quantity] of sales) totals.set(product, (totals.get(product) || 0) + quantity);
  return [...totals.keys()]
    .sort((a, b) => totals.get(b) - totals.get(a) || (a < b ? -1 : 1))
    .slice(0, k);
}
"""}, 'best_sellers', ('sales', 'k')),
    Problem(
        'storage-zones', 'Storage zones', 'medium',
        "A warehouse map is a list of rows of the same length. \"#\" is a full place and \".\" is an empty one.\n\n"
        "Full places that touch on the left, right, top or bottom belong to the same zone. Corners do not count. "
        "Return the number of zones.",
        ('The map has 0 to 200 rows and up to 200 places per row.', 'A solution that calls itself once per place may go too deep in Python.'),
        'Each time you find a full place you have not visited, count one zone. Then visit everything connected to it.',
        (([["##.", "..#", "#.#"]], 3), ([["..", ".."]], 0)),
        (([[]], 0), ([["#"]], 1), ([["#.#", ".#.", "#.#"]], 5), ([["###", "#.#", "###"]], 1),
         ([["#.#.#", "###.#", "....#"]], 2)),
        {'python': """def count_zones(rows):
    todo = {(r, c) for r, row in enumerate(rows) for c, place in enumerate(row) if place == "#"}
    zones = 0
    while todo:
        zones += 1
        stack = [todo.pop()]
        while stack:
            r, c = stack.pop()
            for place in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
                if place in todo:
                    todo.remove(place)
                    stack.append(place)
    return zones
""", 'javascript': """function countZones(rows) {
  const map = rows.map(row => [...row]);
  let zones = 0;
  for (let r = 0; r < map.length; r++) {
    for (let c = 0; c < map[r].length; c++) {
      if (map[r][c] !== "#") continue;
      zones++;
      const stack = [[r, c]];
      map[r][c] = ".";
      while (stack.length) {
        const [y, x] = stack.pop();
        for (const [a, b] of [[y + 1, x], [y - 1, x], [y, x + 1], [y, x - 1]]) {
          if (map[a] && map[a][b] === "#") {
            map[a][b] = ".";
            stack.push([a, b]);
          }
        }
      }
    }
  }
  return zones;
}
"""}, 'count_zones', ('rows',)),

    # --- Hard ---
    Problem(
        'build-order', 'Build order', 'hard',
        "A build tool has a list of packages. Each rule [a, b] means that package a needs package b, so b must be "
        "built before a.\n\n"
        "Return an order that follows all rules. If more than one package is ready, always build the one that comes "
        "first in the alphabet. Return an empty list if the rules make a circle.",
        ('There are 0 to 1,000 packages and up to 10,000 different rules.', 'Names use small letters, and every name is used once.'),
        'Count how many unbuilt packages each package still needs. Packages with a count of 0 are ready.',
        (([["app", "core", "log"], [["app", "core"], ["app", "log"]]], ["core", "log", "app"]),
         ([["a", "b"], [["a", "b"], ["b", "a"]]], [])),
        (([[], []], []), ([["c", "a", "b"], []], ["a", "b", "c"]),
         ([["a", "b", "c", "d"], [["a", "d"], ["b", "a"]]], ["c", "d", "a", "b"]),
         ([["a", "b", "c"], [["b", "c"], ["c", "b"]]], []),
         ([["w", "x", "y", "z"], [["w", "x"], ["x", "y"], ["y", "z"]]], ["z", "y", "x", "w"])),
        {'python': """import heapq

def build_order(packages, rules):
    needs = {p: 0 for p in packages}
    used_by = {p: [] for p in packages}
    for a, b in rules:
        needs[a] += 1
        used_by[b].append(a)
    ready = [p for p in packages if needs[p] == 0]
    heapq.heapify(ready)
    order = []
    while ready:
        package = heapq.heappop(ready)
        order.append(package)
        for other in used_by[package]:
            needs[other] -= 1
            if needs[other] == 0:
                heapq.heappush(ready, other)
    return order if len(order) == len(packages) else []
""", 'javascript': """function buildOrder(packages, rules) {
  const needs = new Map(packages.map(p => [p, 0]));
  const usedBy = new Map(packages.map(p => [p, []]));
  for (const [a, b] of rules) {
    needs.set(a, needs.get(a) + 1);
    usedBy.get(b).push(a);
  }
  const ready = packages.filter(p => needs.get(p) === 0);
  const order = [];
  while (ready.length) {
    ready.sort();
    const next = ready.shift();
    order.push(next);
    for (const other of usedBy.get(next)) {
      needs.set(other, needs.get(other) - 1);
      if (needs.get(other) === 0) ready.push(other);
    }
  }
  return order.length === packages.length ? order : [];
}
"""}, 'build_order', ('packages', 'rules')),
    Problem(
        'fewest-stamps', 'Fewest stamps', 'hard',
        "A post office sells stamps with certain values, and you can use each value as often as you like.\n\n"
        "Return the smallest number of stamps that add up to exactly the postage. Return -1 if it is not possible.",
        ('There are 1 to 20 stamp values.', 'The postage is from 0 to 10,000.',
         'Always taking the biggest stamp first does not always work.'),
        'Work out the best answer for every amount from 1 up to the postage, using the answers for smaller amounts.',
        (([[1, 5, 8], 10], 2), ([[4, 6], 9], -1)),
        (([[3], 0], 0), ([[1, 3, 4], 6], 2), ([[2], 3], -1), ([[7, 11], 50], 6), ([[1], 200], 200), ([[5, 10, 25], 65], 4)),
        {'python': """def fewest_stamps(values, postage):
    best = [0] + [None] * postage
    for amount in range(1, postage + 1):
        options = [best[amount - v] for v in values if v <= amount and best[amount - v] is not None]
        if options:
            best[amount] = min(options) + 1
    return -1 if best[postage] is None else best[postage]
""", 'javascript': """function fewestStamps(values, postage) {
  const best = [0];
  for (let amount = 1; amount <= postage; amount++) {
    best[amount] = Infinity;
    for (const v of values) {
      if (v <= amount) best[amount] = Math.min(best[amount], best[amount - v] + 1);
    }
  }
  return best[postage] === Infinity ? -1 : best[postage];
}
"""}, 'fewest_stamps', ('values', 'postage')),
    Problem(
        'typing-fixes', 'Typing fixes', 'hard',
        "A spell checker wants to know how far a typed word is from the right word. One fix is to add one letter, "
        "remove one letter, or replace one letter with another.\n\n"
        "Return the smallest number of fixes that turns the typed word into the right word.",
        ('Both words have 0 to 500 small letters.', 'Trying every possible fix is too slow.'),
        'Compare the beginnings of both words in a table. Each cell depends on the cells to the left, above and between them.',
        ((["wrld", "world"], 1), (["cat", "cut"], 1), (["planet", "plant"], 1)),
        ((["", ""], 0), (["", "abc"], 3), (["same", "same"], 0), (["flaw", "lawn"], 2), (["sunday", "saturday"], 3),
         (["abc", "xyz"], 3)),
        {'python': """def count_fixes(typed, right):
    row = list(range(len(right) + 1))
    for i, a in enumerate(typed, 1):
        new = [i]
        for j, b in enumerate(right, 1):
            new.append(min(row[j] + 1, new[j - 1] + 1, row[j - 1] + (a != b)))
        row = new
    return row[-1]
""", 'javascript': """function countFixes(typed, right) {
  let row = Array.from({ length: right.length + 1 }, (_, j) => j);
  for (let i = 1; i <= typed.length; i++) {
    const next = [i];
    for (let j = 1; j <= right.length; j++) {
      next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (typed[i - 1] === right[j - 1] ? 0 : 1));
    }
    row = next;
  }
  return row[right.length];
}
"""}, 'count_fixes', ('typed', 'right')),
    Problem(
        'cheapest-delivery', 'Cheapest delivery', 'hard',
        "A delivery company has one-way roads between towns. Each road is [from, to, cost].\n\n"
        "Return the lowest total cost to get from the start town to the goal town, or -1 if there is no way.",
        ('There are 0 to 10,000 roads.', 'Costs are whole numbers from 0 to 1,000.', 'There can be several roads between two towns.'),
        'Always continue from the town you can reach most cheaply so far. A priority queue gives you that town.',
        (([[["A", "B", 4], ["A", "C", 1], ["C", "B", 2]], "A", "B"], 3), ([[["A", "B", 4]], "B", "A"], -1)),
        (([[], "A", "A"], 0), ([[], "A", "B"], -1), ([[["A", "B", 9], ["A", "B", 5]], "A", "B"], 5),
         ([[["A", "B", 1], ["B", "A", 1], ["B", "C", 1], ["C", "D", 1], ["A", "D", 10]], "A", "D"], 3),
         ([[["S", "X", 0], ["X", "Y", 0], ["Y", "T", 7], ["S", "T", 8]], "S", "T"], 7)),
        {'python': """import heapq

def cheapest_route(roads, start, goal):
    next_towns = {}
    for a, b, cost in roads:
        next_towns.setdefault(a, []).append((b, cost))
    queue = [(0, start)]
    done = set()
    while queue:
        total, town = heapq.heappop(queue)
        if town == goal:
            return total
        if town in done:
            continue
        done.add(town)
        for other, cost in next_towns.get(town, []):
            if other not in done:
                heapq.heappush(queue, (total + cost, other))
    return -1
""", 'javascript': """function cheapestRoute(roads, start, goal) {
  const best = new Map([[start, 0]]);
  const queue = [start];
  const next = new Map();
  for (const [a, b, cost] of roads) {
    if (!next.has(a)) next.set(a, []);
    next.get(a).push([b, cost]);
  }
  while (queue.length) {
    const town = queue.shift();
    for (const [other, cost] of next.get(town) || []) {
      const total = best.get(town) + cost;
      if (!best.has(other) || total < best.get(other)) {
        best.set(other, total);
        queue.push(other);
      }
    }
  }
  return best.has(goal) ? best.get(goal) : -1;
}
"""}, 'cheapest_route', ('roads', 'start', 'goal')),
    Problem(
        'shortest-quote', 'Shortest quote', 'hard',
        "You look for the shortest part of a text, without gaps, that contains all the letters you need. If a letter "
        "is needed twice, the part must contain it at least twice.\n\n"
        "Return that part. If several parts have the same shortest length, return the first one. "
        "Return an empty string if there is none.",
        ('The text has 0 to 100,000 characters.', 'needed has 1 to 1,000 characters.', 'Upper and lower case letters are different.'),
        'Move the right edge until everything needed is inside. Then move the left edge as far as you can and repeat.',
        ((["xaybzacb", "abc"], "acb"), (["hello", "z"], "")),
        ((["", "a"], ""), (["aa", "aa"], "aa"), (["a", "aa"], ""), (["bdab", "ab"], "ab"),
         (["abcab", "abc"], "abc"), (["aXbbXa", "abb"], "aXbb")),
        {'python': """from collections import Counter

def shortest_part(text, needed):
    missing = Counter(needed)
    left_to_find = len(needed)
    best = ""
    left = 0
    for right, c in enumerate(text):
        if missing[c] > 0:
            left_to_find -= 1
        missing[c] -= 1
        while left_to_find == 0:
            if not best or right - left + 1 < len(best):
                best = text[left:right + 1]
            missing[text[left]] += 1
            if missing[text[left]] > 0:
                left_to_find += 1
            left += 1
    return best
""", 'javascript': """function shortestPart(text, needed) {
  const missing = new Map();
  for (const c of needed) missing.set(c, (missing.get(c) || 0) + 1);
  let toFind = needed.length, left = 0, best = "";
  for (let right = 0; right < text.length; right++) {
    const c = text[right];
    if ((missing.get(c) || 0) > 0) toFind--;
    missing.set(c, (missing.get(c) || 0) - 1);
    while (toFind === 0) {
      if (!best || right - left + 1 < best.length) best = text.slice(left, right + 1);
      const first = text[left++];
      missing.set(first, missing.get(first) + 1);
      if (missing.get(first) > 0) toFind++;
    }
  }
  return best;
}
"""}, 'shortest_part', ('text', 'needed')),
    Problem(
        'small-cache', 'Small cache', 'hard',
        "Build a cache that holds at most size entries. You get a list of actions:\n\n"
        "[\"put\", key, value] saves a value, or replaces the old value of that key. If the cache then has too many "
        "entries, it forgets the key that was not used for the longest time. Both put and get count as using a key.\n\n"
        "[\"get\", key] reads the value of a key, or -1 if the key is not in the cache.\n\n"
        "Return the results of all get actions, in order.",
        ('size is from 1 to 1,000.', 'There are 0 to 100,000 actions.', 'Values are whole numbers from 0.'),
        'Dictionaries keep the order in which keys were added. Remove a key and add it again each time it is used.',
        (([2, [["put", "a", 1], ["put", "b", 2], ["get", "a"], ["put", "c", 3], ["get", "b"], ["get", "a"]]], [1, -1, 1]),
         ([1, [["get", "x"]]], [-1])),
        (([3, []], []), ([1, [["put", "a", 1], ["put", "b", 2], ["get", "a"], ["get", "b"]]], [-1, 2]),
         ([2, [["put", "a", 1], ["put", "b", 2], ["put", "a", 9], ["put", "c", 3], ["get", "a"], ["get", "b"], ["get", "c"]]],
          [9, -1, 3]),
         ([2, [["put", "a", 0], ["get", "a"], ["put", "a", 5], ["get", "a"]]], [0, 5])),
        {'python': """def run_cache(size, actions):
    cache = {}
    results = []
    for action in actions:
        key = action[1]
        if action[0] == "put":
            cache.pop(key, None)
            cache[key] = action[2]
            if len(cache) > size:
                del cache[next(iter(cache))]
        elif key in cache:
            cache[key] = cache.pop(key)
            results.append(cache[key])
        else:
            results.append(-1)
    return results
""", 'javascript': """function runCache(size, actions) {
  const cache = new Map();
  const results = [];
  for (const [name, key, value] of actions) {
    if (name === "put") {
      cache.delete(key);
      cache.set(key, value);
      if (cache.size > size) cache.delete(cache.keys().next().value);
    } else if (cache.has(key)) {
      const found = cache.get(key);
      cache.delete(key);
      cache.set(key, found);
      results.push(found);
    } else {
      results.push(-1);
    }
  }
  return results;
}
"""}, 'run_cache', ('size', 'actions')),
]
_STAFF = {'staff': ('id INTEGER', 'name TEXT', 'team TEXT', 'salary INTEGER')}
_LOGINS = {'logins': ('user_name TEXT', 'day TEXT')}

SQL_PROBLEMS = [
    Problem(
        'quiet-customers', 'Quiet customers', 'easy',
        "A shop wants to write to customers who have never ordered anything.\n\n"
        "Return the name of each customer without orders, sorted by name.",
        ('orders.customer_id is the id of a customer.', 'Names are unique.'),
        'Join customers to orders in a way that keeps customers without orders, and then keep only those.',
        (({'customers': [[1, 'Asha'], [2, 'Ben'], [3, 'Chen']], 'orders': [[10, 1, 50], [11, 1, 20]]}, [['Ben'], ['Chen']]),),
        (({'customers': [], 'orders': []}, []),
         ({'customers': [[1, 'Zoe'], [2, 'Adam']], 'orders': []}, [['Adam'], ['Zoe']]),
         ({'customers': [[1, 'Asha'], [2, 'Ben']], 'orders': [[1, 2, 5], [2, 1, 5]]}, [])),
        {'sql': """SELECT c.name
FROM customers c
LEFT JOIN orders o ON o.customer_id = c.id
WHERE o.id IS NULL
ORDER BY c.name;
"""}, tables={'customers': ('id INTEGER', 'name TEXT'), 'orders': ('id INTEGER', 'customer_id INTEGER', 'amount INTEGER')}),
    Problem(
        'sales-by-category', 'Sales by category', 'easy',
        "Each row of sales is one sold product.\n\n"
        "Return each category with its total amount. Show only categories with a total of 100 or more. Sort by the "
        "total from high to low, and then by category name.",
        ('Return two columns: category, total.', 'Amounts are whole numbers.'),
        'WHERE filters single rows. To filter by a total, group the rows first and use HAVING.',
        (({'sales': [[1, 'toys', 70], [2, 'books', 40], [3, 'toys', 50], [4, 'food', 100]]}, [['toys', 120], ['food', 100]]),),
        (({'sales': []}, []), ({'sales': [[1, 'a', 99]]}, []),
         ({'sales': [[1, 'b', 200], [2, 'a', 150], [3, 'a', 50], [4, 'c', 99]]}, [['a', 200], ['b', 200]])),
        {'sql': """SELECT category, SUM(amount) AS total
FROM sales
GROUP BY category
HAVING SUM(amount) >= 100
ORDER BY total DESC, category;
"""}, tables={'sales': ('id INTEGER', 'category TEXT', 'amount INTEGER')}),
    Problem(
        'top-of-the-team', 'Top of the team', 'medium',
        "Find the person with the highest salary in each team. If several people in a team share the highest "
        "salary, return all of them.\n\n"
        "Sort by team, and then by name.",
        ('Return three columns: team, name, salary.',),
        'First find the highest salary per team. Then join that result back to staff to get the names.',
        (({'staff': [[1, 'Asha', 'web', 50], [2, 'Ben', 'web', 70], [3, 'Chen', 'data', 60], [4, 'Dina', 'data', 60]]},
          [['data', 'Chen', 60], ['data', 'Dina', 60], ['web', 'Ben', 70]]),),
        (({'staff': []}, []), ({'staff': [[1, 'Eli', 'qa', 10]]}, [['qa', 'Eli', 10]]),
         ({'staff': [[1, 'A', 'x', 70], [2, 'B', 'x', 60], [3, 'C', 'y', 60], [4, 'D', 'y', 50]]},
          [['x', 'A', 70], ['y', 'C', 60]])),
        {'sql': """SELECT s.team, s.name, s.salary
FROM staff s
JOIN (SELECT team, MAX(salary) AS top FROM staff GROUP BY team) t
  ON t.team = s.team AND t.top = s.salary
ORDER BY s.team, s.name;
"""}, tables=_STAFF),
    Problem(
        'active-users', 'Active users per month', 'medium',
        "Each row of logins is one login. A user can log in many times, even on the same day.\n\n"
        "Return each month with the number of different users who logged in, sorted by month. "
        "Leave out months without logins.",
        ("Dates look like '2026-03-09'.", "Return two columns: month like '2026-03', and the number of users."),
        'The first 7 characters of a date are its month. Count each user only once per month.',
        (({'logins': [['asha', '2026-01-05'], ['asha', '2026-01-20'], ['ben', '2026-01-07'], ['ben', '2026-02-01']]},
          [['2026-01', 2], ['2026-02', 1]]),),
        (({'logins': []}, []), ({'logins': [['a', '2025-12-31'], ['a', '2026-12-01']]}, [['2025-12', 1], ['2026-12', 1]]),
         ({'logins': [['a', '2026-05-01'], ['a', '2026-05-01'], ['b', '2026-04-30'], ['c', '2026-05-31']]},
          [['2026-04', 1], ['2026-05', 2]])),
        {'sql': """SELECT substr(day, 1, 7) AS month, COUNT(DISTINCT user_name) AS users
FROM logins
GROUP BY month
ORDER BY month;
"""}, tables=_LOGINS),
    Problem(
        'account-balance', 'Account balance', 'hard',
        "Each row of moves is money that comes into an account (positive) or goes out (negative).\n\n"
        "Return every move with the balance of its account right after it. Each account starts at 0, and its moves "
        "happen in the order of their id. Sort by account, and then by id.",
        ('Return three columns: account, id, balance.', 'Moves of different accounts are mixed.'),
        'SUM can also be a window function. Split the rows by account and order them by id.',
        (({'moves': [[1, 'A', 100], [2, 'B', 40], [3, 'A', -30], [4, 'B', 5]]},
          [['A', 1, 100], ['A', 3, 70], ['B', 2, 40], ['B', 4, 45]]),),
        (({'moves': []}, []), ({'moves': [[5, 'Z', -10]]}, [['Z', 5, -10]]),
         ({'moves': [[3, 'A', 1], [1, 'A', 10], [2, 'A', 10]]}, [['A', 1, 10], ['A', 2, 20], ['A', 3, 21]])),
        {'sql': """SELECT account, id, SUM(amount) OVER (PARTITION BY account ORDER BY id) AS balance
FROM moves
ORDER BY account, id;
"""}, tables={'moves': ('id INTEGER', 'account TEXT', 'amount INTEGER')}),
    Problem(
        'login-streaks', 'Login streaks', 'hard',
        "Find the longest login streak of each user: the most days in a row on which the user logged in. "
        "A user can log in more than once a day, and that counts as one day.\n\n"
        "Return each user with that number, sorted from the longest streak to the shortest, and then by user name.",
        ("Dates look like '2026-03-09'.", 'Return two columns: user_name, days.', 'A streak can continue into the next month.'),
        'Number the different days of each user in order. In one streak, the date minus that number is always the same.',
        (({'logins': [['asha', '2026-01-01'], ['asha', '2026-01-02'], ['asha', '2026-01-05'], ['ben', '2026-01-03']]},
          [['asha', 2], ['ben', 1]]),),
        (({'logins': []}, []),
         ({'logins': [['a', '2026-01-31'], ['a', '2026-02-01'], ['a', '2026-02-01'], ['a', '2026-02-02']]}, [['a', 3]]),
         ({'logins': [['b', '2026-03-01'], ['a', '2026-03-01'], ['c', '2026-03-09'], ['c', '2026-03-10'],
                      ['c', '2026-03-12'], ['c', '2026-03-13'], ['c', '2026-03-14']]}, [['c', 3], ['a', 1], ['b', 1]])),
        {'sql': """WITH days AS (
  SELECT DISTINCT user_name, day FROM logins
), numbered AS (
  SELECT user_name, julianday(day) - ROW_NUMBER() OVER (PARTITION BY user_name ORDER BY day) AS streak
  FROM days
), streaks AS (
  SELECT user_name, COUNT(*) AS length FROM numbered GROUP BY user_name, streak
)
SELECT user_name, MAX(length) AS days
FROM streaks
GROUP BY user_name
ORDER BY days DESC, user_name;
"""}, tables=_LOGINS),
]
PROBLEMS = {p.id: p for p in CODE_PROBLEMS + SQL_PROBLEMS}
