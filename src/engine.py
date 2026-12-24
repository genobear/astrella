"""The part of the app behind the window: options, pairing, starting and stopping.

The window (ui/) runs this and talks to it in lines of JSON, commands in on stdin and news out on
stdout. Closing stdin ends it, so it can never outlive the window and keep playing unseen.

in   {"do": "hello"}                           send everything the window needs to draw itself
     {"do": "start", "address": ""}  {"do": "stop"}
     {"do": "set", "auto": true}               any of auto, mode, think_percent, finger_percent,
                                               queue, queue_for, rounds, races, on_top, view
     {"do": "pair", "address": "", "code": ""}
out  {"type": "state", ...}                    see Engine.state
     {"type": "board", "grid", "colours", "stars", "level", "timing", "began"}
                                               began: when it was first seen, in seconds since 1970
     {"type": "marks", "marks"}                what is in each cell of that board on the phone now:
                                               0 nothing, 1 an X, 2 a star. Auto-solve's own marks
                                               come as they are made, before the screen is read
     {"type": "paired", "problem": ""}         no problem: it worked
"""
import json, os, queue, re, sys, threading, time

from queues import QUEUES
from watch import HOME, Phone, loop

SETTINGS = HOME / "settings.json"
ADDRESS = re.compile(r"\d{1,3}(\.\d{1,3}){3}:\d{2,5}")
OPTIONS = {"auto": False, "mode": "natural", "think_percent": 100,
           "finger_percent": 100, "queue": False, "queue_for": "tournament", "rounds": 5,
           "races": 5, "on_top": True, "view": "solved", "address": ""}
COUNT = {"tournament": "rounds", "ranked": "races"}          # the option with how many to play
MOST_THINKING = 300                              # percent; the slider ends here too
FINGER = 50, 300                                 # the same; at the most it does not pause at all


def clean(options):
    """Only the options that exist, with values that make sense."""
    good = {k: bool(options[k]) for k in ("auto", "queue", "on_top") if k in options}
    if options.get("queue_for") in tuple(QUEUES):
        good["queue_for"] = options["queue_for"]
    if options.get("mode") in ("fast", "natural"):
        good["mode"] = options["mode"]
    if type(options.get("think_percent")) in (int, float):
        good["think_percent"] = int(min(MOST_THINKING, max(0, options["think_percent"])))
    if type(options.get("finger_percent")) in (int, float):
        good["finger_percent"] = int(min(FINGER[1], max(FINGER[0], options["finger_percent"])))
    if options.get("view") in ("solved", "live"):
        good["view"] = options["view"]
    for key in COUNT.values():
        if str(options.get(key, "")).strip().isdecimal():
            good[key] = min(99, max(1, int(options[key])))
    if isinstance(options.get("address"), str):
        good["address"] = options["address"].strip()
    return good


def load_settings():
    try:
        return {**OPTIONS, **clean(json.loads(SETTINGS.read_text(encoding="utf-8")))}
    except (OSError, ValueError, TypeError, AttributeError):
        return dict(OPTIONS)


class Engine:
    """Everything here runs on one thread, in run(). Other threads only put work in `events`."""

    def __init__(self, send):
        self.send, self.events = send, queue.Queue()
        self.options = load_settings()
        self.stop = None                         # set while started; ends the watching thread
        self.auto = self.queued = None           # read by the watching thread
        self.light, self.status = "off", "Stopped"
        self.note = None                         # how the last queue ended
        self.board = self.marks = self.sent = None
        self.apply()

    # ------------------------------------------------------------- options ----
    def apply(self):
        """Make what the watching thread reads follow the options."""
        self.auto = self.options["mode"] if self.options["auto"] else None
        kind = self.options["queue_for"]
        if not self.options["queue"]:
            self.queued = None
        elif not self.queued:
            self.queued = QUEUES[kind](self.options[COUNT[kind]])

    def set(self, changes):
        changes = clean(changes)
        changes.pop("address", None)             # only remembered once it has worked
        if self.options["queue"] and changes.get("queue", True):
            for key in ("queue_for", *COUNT.values()):
                changes.pop(key, None)           # fixed while the queue is on
        if changes.get("queue"):                 # it cannot race without solving
            changes["auto"], self.note = True, None
        elif changes.get("auto") is False:
            changes["queue"] = False
        self.save(changes)
        self.apply()

    def save(self, changes):
        new = {**self.options, **changes}
        if new == self.options:
            return
        self.options = new
        try:
            HOME.mkdir(parents=True, exist_ok=True)
            SETTINGS.write_text(json.dumps(new), encoding="utf-8")
        except OSError:
            pass

    # --------------------------------------------------------------- phone ----
    def say(self, light, status):
        self.light, self.status = light, status

    def start(self, address):
        if address and not ADDRESS.fullmatch(address):
            self.say("warn", "The address needs its port, like 192.168.1.20:41234")
            return
        self.end()
        if self.queued:
            self.queued.resume()
        self.stop = stop = threading.Event()
        self.say("warn", "Connecting...")

        def emit(*news):
            self.events.put(lambda: self.show(address, *news) if self.stop is stop else None)

        def seen(marks):
            self.events.put(lambda: self.mark(marks) if self.stop is stop else None)

        def work():
            try:
                phone = Phone(address)
            except Exception as e:
                problem = str(e)
                self.events.put(lambda: self.failed(stop, problem))
                return
            loop(phone, emit, stop, lambda: self.auto, lambda: self.queued, seen,
                 lambda: self.options["view"] == "live",
                 lambda: self.options["think_percent"] / 100, self.finger)
        threading.Thread(target=work, daemon=True).start()

    def finger(self):
        """How long the finger takes between touches, where 1 is usual."""
        speed = self.options["finger_percent"]
        return 0 if speed >= FINGER[1] else 100 / speed

    def failed(self, stop, problem):
        if self.stop is stop:
            self.end()
            self.say("warn", problem)

    def end(self):
        if self.stop:
            self.stop.set()
        self.stop = None
        self.say("off", "Stopped")

    def show(self, address, connected, status, board, timing, began=None):
        self.say("on" if connected else "warn", status)
        if connected:
            self.save({"address": address})      # it worked, so remember it
        if board:
            grid, colours, level, stars = board
            self.board = {"type": "board", "grid": grid, "colours": colours, "stars": stars,
                          "level": level, "timing": timing, "began": began}
            self.marks = None
            self.send(self.board)

    def mark(self, marks):
        if marks != self.marks:
            self.marks = marks
            self.send({"type": "marks", "marks": marks})

    def pair(self, address, code):
        if not ADDRESS.fullmatch(address):
            return self.paired("Enter the address with its port, like 192.168.1.20:37123")
        if not re.fullmatch(r"\d{6}", code):
            return self.paired("The code is 6 digits")

        def work():
            try:
                Phone().pair(address, code)
                problem = ""
            except Exception as e:
                problem = str(e) or "Pairing failed"
            self.events.put(lambda: self.paired(problem))
        threading.Thread(target=work, daemon=True).start()

    def paired(self, problem):
        self.send({"type": "paired", "problem": problem})
        if problem:
            return
        if self.stop:
            self.start(self.options["address"])
        else:
            self.say("off", "Paired - press Start")

    # ------------------------------------------------------------- talking ----
    def state(self):
        return {"type": "state", "running": bool(self.stop), "light": self.light,
                "status": self.status, "options": self.options, "note": self.note,
                "finished": self.queued.finished if self.queued else 0}

    def do(self, command):
        what = command.get("do")
        text = lambda key: str(command.get(key) or "").strip()
        if what == "hello":
            self.sent = None                     # a new window: send it all again
            if self.board:
                self.send(self.board)
            if self.marks:
                self.send({"type": "marks", "marks": self.marks})
        elif what == "start":
            self.start(text("address"))
        elif what == "stop":
            self.end()
        elif what == "set":
            self.set(command)
        elif what == "pair":
            self.pair(text("address"), text("code").replace(" ", ""))

    def update(self):
        """After every event: notice a queue that ended by itself, and tell the window."""
        if self.queued and self.queued.done:
            done = self.queued.done
            self.set({"queue": False})
            self.note = {"text": done, "good": done.startswith("Fin")}
        state = self.state()
        if state != self.sent:
            self.sent = state
            self.send(state)

    def run(self):
        """Until an event is None."""
        while (event := self.events.get()) is not None:
            event()
            self.update()
        self.end()


def main():
    # Loading a DLL can hang while another thread waits on stdin, so load the text reader first
    try:
        import words                             # noqa: F401
    except ImportError:
        pass                                     # only the queues need it
    out, sys.stdout = sys.stdout.buffer, sys.stderr          # nothing else may print to the window

    def send(news):
        out.write(json.dumps(news).encode() + b"\n")
        out.flush()
    engine = Engine(send)

    def listen():
        for line in sys.stdin.buffer:
            try:
                command = dict(json.loads(line))
            except (ValueError, TypeError):
                continue
            engine.events.put(lambda command=command: engine.do(command))
        stop = engine.stop                       # the window is gone
        if stop:
            stop.set()
        engine.events.put(None)
        time.sleep(2)
        os._exit(0)                              # in case the other thread is stuck
    threading.Thread(target=listen, daemon=True).start()
    try:
        engine.run()
    except OSError:                              # the window went away while being told something
        if engine.stop:
            engine.stop.set()
    finally:
        sys.stderr.flush()
        os._exit(0)


if __name__ == "__main__":
    main()
