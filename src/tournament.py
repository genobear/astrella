"""Tournament auto-queue: decides what to press on the screens around the races.

It enters a tournament and plays it to the end. Races start by themselves, so between them it
waits.
"""
import re, time

AGAIN = 2.5                      # seconds before pressing anything again
TRIES = 6                        # presses of one button before giving up
LOST = 25                        # seconds on an unknown screen before giving up
FOLLOW = 900                     # the same on a page with the groups or bracket, as when knocked out


class Tournament:
    """step() takes the words on screen -> (status, point to press or None).

    Afterwards `done` holds the reason once the queue has ended by itself."""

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
        return f"Tournament {self.finished + 1} of {self.limit}"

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

    def step(self, lines):
        text = " ".join(t for t, _ in lines).lower()

        def line(pattern):
            return next((box for t, box in lines if re.search(pattern, t.strip(), re.I)), None)
        seated = re.search(r"\b(\d+) players? \W* ?empty seats", text)
        again = line(r"^\W*another tourn")
        if again:
            if self.running:
                self.finished, self.running = self.finished + 1, False
            if self.finished >= self.limit:
                return self.end(f"Finished - played {self.finished} "
                                f"tournament{'s' * (self.finished != 1)}")
            return self.press("Another tournament", again, self.count() + " - next one")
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
        if "daily puzzle" in text and "quick game" in text:
            return self.press("Tournament", line(r"^tournament$"), "Opening Tournament")
        following = re.search(r"\b(bracket|group a)\b", text)
        if self.clock() - self.known_at > (FOLLOW if following else LOST):
            return self.end("Stopped - this screen is new to me")
        return ("Waiting for the tournament to finish" if following
                else "Looking for the tournament"), None
