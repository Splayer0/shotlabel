SHORT = """My screenshots folder was a wall of files all called "Screenshot from 2026-11-27 14-09-24.png". Impossible to find anything in there.

So I built shotlabel. It watches the folder and renames each new shot to what's on screen, a couple of seconds after you take it."""

MAIN = """My screenshots folder was a wall of files all called "Screenshot from 2026-11-27 14-09-24.png", and I couldn't find anything in it without opening them one by one.

So I built shotlabel. It watches your screenshot folder, reads each new capture, and renames it to what's actually on screen. You take a shot, a couple of seconds later it's called "Lisbon Flight Booking Confirmation.png" and search actually finds it.

Offline it uses local OCR: read the text on screen, rank the lines by size and position, keep the one that looks like a title. About 4 seconds and 400MB of RAM on my old laptop. I tried small vision models first and every one of them was slower and gave vaguer names.

Point it at any OpenAI-compatible endpoint and it gets faster and sharper, around 2 seconds, because then it's reading the picture. You can have it upload only the extracted text if you'd rather the screenshot never leave your machine.

There is a `find` command as well. Every rename records what the model saw plus the words on screen, so months later `shotlabel find turnstile` still turns up the screenshot whose filename told you nothing.

Linux, one install line, no account, config in one file. https://github.com/Splayer0/shotlabel"""

THREAD = [
    """My screenshots folder was a wall of files all called "Screenshot from 2026-11-27 14-09-24.png". I couldn't find anything in it without opening them, so I built shotlabel to name them for me.""",
    """It watches the folder. When a new screenshot lands it reads it, works out what's on screen, and renames the file. A couple of seconds later "Screenshot from 2026-11-27 14-09-24.png" is "Lisbon Flight Booking Confirmation.png".""",
    """Offline, local OCR reads the text on screen and ranks the lines by size and position to pick the title. About 4 seconds and 400MB on my old laptop. I tried small vision models first: all of them were slower and gave vaguer names.""",
    """If you have a model you like, point it at any OpenAI-compatible endpoint. Then it reads the picture instead of the text, so it's quicker and sharper. You can also make it upload only the text, so the screenshot never leaves the machine.""",
    """It keeps an index of what each shot contained, so `shotlabel find turnstile` still finds a screenshot whose name says nothing about turnstiles. Undo works, and it leaves files you named yourself alone.""",
    """Linux, one install line, config in a single file, and a curses settings screen if you don't want to edit it by hand: https://github.com/Splayer0/shotlabel""",
]

BANNED = ["\u2014", "\u2013", "\u201c", "\u201d", "\u2018", "\u2019"]
PHRASES = ["not just", "isn't just", "not only", "say goodbye", "meet ", "tired of",
           "game changer", "game-changer", "revolutionary", "seamless", "effortlessly"]


def check(label, text, limit=None):
    problems = []
    for ch in BANNED:
        if ch in text:
            problems.append(f"curly/dash char {ch!r}")
    low = text.lower()
    for p in PHRASES:
        if p in low:
            problems.append(f"phrase {p!r}")
    n = len(text)
    if limit and n > limit:
        problems.append(f"{n} chars, over {limit}")
    print(f"[{'ok  ' if not problems else 'FAIL'}] {label}: {n} chars" + ("" if not problems else f"  -> {problems}"))
    return not problems


ok = True
ok &= check("short post", SHORT, 280)
ok &= check("main post", MAIN, 2000)
for i, p in enumerate(THREAD, 1):
    ok &= check(f"thread {i}", p, 280)

print()
print("=== SHORT ===\n" + SHORT + "\n")
print("=== MAIN ===\n" + MAIN + "\n")
print("=== THREAD ===")
for i, p in enumerate(THREAD, 1):
    print(f"{i}. {p}\n")
raise SystemExit(0 if ok else 1)
