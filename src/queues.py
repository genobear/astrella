"""Auto-queue: decides what to press on the screens around the races.

Tournament enters a tournament and plays it to the end. Races start by themselves, so between them
it waits. Ranked finds one ranked race after another. Only one of the two can be on.
"""
import re, time

AGAIN = 2.5                      # seconds before pressing anything again
TRIES = 6                        # presses of one button before giving up
LOST = 25                        # seconds on an unknown screen before giving up
FOLLOW = 900                     # the same on a page with the groups or bracket, as when knocked out


def finder(lines):
    """-> line(pattern), which gives the box of the first line of text that matches, or None"""
    return lambda pattern: next((box for t, box in lines
                                 if re.search(pattern, t.strip(), re.I)), None)


def on_menu(text):
    return "daily puzzle" in text and "quick game" in text


class Queue:
    """step() takes the words on screen -> (status, point to press or None).

    Afterwards `done` holds the reason once the queue has ended by itself."""
    noun = ""                                    # what is played `limit` times

    def __init__(self, limit, clock=time.time):
        self.limit, self.clock = limit, clock
        self.finished, self.running, self.done = 0, False, None
        self.pressed, self.pressed_at, self.tries, self.known_at = None, -99, 0, clock()

    def playing(self):
        """A board is on screen."""
        self.running, self.known_at, self.pressed = True, self.clock(), None

    def resume(self):
        """The app was stopped for a while: carry on, without counting that time as lost."""
        self.known_at, self.pressed = self.clock(), None

    def count(self):
        return f"{self.noun} {self.finished + 1} of {self.limit}"

    def end(self, reason):
        self.done = reason
        return reason, None

    def press(self, name, box, status):
        now = self.clock()
        self.known_at = now
        if name != self.pressed:
            self.pressed, self.tries = name, 0
        elif now - self.pressed_at < AGAIN:
            return status, None
        if self.tries == TRIES:
            return self.end(f"Stopped - pressing '{name}' does nothing")
        self.tries, self.pressed_at = self.tries + 1, now
        x0, y0, x1, y1 = box
        return status, ((x0 + x1) / 2, (y0 + y1) / 2)

    def wait(self, status):
        self.known_at, self.pressed = self.clock(), None
        return status, None

    def next(self, name, box):
        """One is over, and this button starts another."""
        if self.running:
            self.finished, self.running = self.finished + 1, False
        if self.finished >= self.limit:
            return self.end(f"Finished - played {self.finished} "
                            f"{self.noun.lower()}{'s' * (self.finished != 1)}")
        return self.press(name, box, self.count() + " - next one")

    def unknown(self, status, patience=LOST):
        """Maybe only a page on its way in, so give it some time."""
        if self.clock() - self.known_at > patience:
            return self.end("Stopped - this screen is new to me")
        return status, None


class Tournament(Queue):
    noun = "Tournament"

    def step(self, lines):
        text, line = " ".join(t for t, _ in lines).lower(), finder(lines)
        seated = re.search(r"\b(\d+) players? \W* ?empty seats", text)
        again = line(r"^\W*another tourn")
        if again:
            return self.next("Another tournament", again)
        if "enter the tournament for" in text:
            return self.press("Enter", line(r"^enter$") or (0, 0, 0, 0),
                              self.count() + " - entering")
        if line(r"^leave the room"):
            return self.wait(self.count() + " - waiting for the start")
        enter = line(r"^\W*enter\b.*\d")
        if seated:
            if enter:
                return self.press("Enter the room", enter, self.count() + " - entering")
            return self.wait(self.count() + " - entering")
        if re.search(r"race in|starts in|waiting for the other duels", text):
            self.running = True
            return self.wait(self.count() + " - next race soon")
        if on_menu(text):
            return self.press("Tournament", line(r"^tournament$"), "Opening Tournament")
        if re.search(r"\b(bracket|group a)\b", text):
            return self.unknown("Waiting for the tournament to finish", FOLLOW)
        return self.unknown("Looking for the tournament")


class Ranked(Queue):
    noun = "Race"

    def step(self, lines):
        text, line = " ".join(t for t, _ in lines).lower(), finder(lines)
        again, find = line(r"\brace again$"), line(r"\bfind match$")
        if again:
            return self.next("Race again", again)
        if find:
            return self.press("Find match", find, self.count() + " - finding an opponent")
        if "finding an opponent" in text or line(r"^cancel search$"):
            return self.wait(self.count() + " - finding an opponent")
        if on_menu(text):
            return self.press("Ranked", line(r"^ranked$"), "Opening Ranked")
        return self.unknown("Looking for the ranked race")


QUEUES = {"tournament": Tournament, "ranked": Ranked}
