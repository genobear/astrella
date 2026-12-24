"""Astrella: pair with an Android phone, watch its screen, show each board solved.

Run as Astrella.exe (made by build.ps1) or: python app.py
"""
import ctypes, json, queue, re, sys, threading
import tkinter as tk
from pathlib import Path

from PIL import Image, ImageTk

from tournament import Tournament
from watch import HOME, Phone, loop

SETTINGS = HOME / "settings.json"
BG, PANEL, FIELD, TEXT, DIM, ACCENT = "#14142a", "#1e2044", "#2b2e5c", "#e6e8ff", "#9a9fd0", "#4a57d0"
GREY, AMBER, GREEN = "#6b6f99", "#e0a83a", "#4cc26a"
ADDRESS = re.compile(r"\d{1,3}(\.\d{1,3}){3}:\d{2,5}")
FONT = "Segoe UI"


def load_settings():
    try:
        return dict(json.loads(SETTINGS.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return {}


class App:
    def __init__(self, root):
        self.root = root
        self.saved = load_settings()
        self.events, self.stop = queue.Queue(), None
        self.board, self.drawn = None, 0
        self.auto = None                         # read by the watching thread
        self.tournament = None                   # so is this
        px = root.winfo_fpixels("1i") / 96
        self.px = lambda v: round(v * px)

        root.title("Astrella")
        root.configure(bg=BG)
        root.geometry(f"{self.px(600)}x{self.px(760)}")
        root.minsize(self.px(460), self.px(420))
        icon = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "astrella.ico"
        if icon.exists():
            root.iconbitmap(default=str(icon))

        self.build_top()
        self.build_pairing()
        self.build_auto()
        self.build_bottom()
        self.view = tk.Label(root, bg=BG, fg=DIM, font=(FONT, 12),
                             text="Press Start, and solved boards appear here")
        self.view.pack(expand=True, fill="both")

        root.protocol("WM_DELETE_WINDOW", self.close)
        self.set_top()
        self.disconnect()                        # the user presses Start, every time
        self.poll()

    # -------------------------------------------------------------- layout ----
    def button(self, parent, text, command, colour=FIELD):
        return tk.Button(parent, text=text, command=command, bg=colour, fg=TEXT, bd=0,
                         activebackground=ACCENT, activeforeground=TEXT, cursor="hand2",
                         disabledforeground=DIM, font=(FONT, 10), padx=self.px(12),
                         pady=self.px(4))

    def field(self, parent, value="", width=22):
        entry = tk.Entry(parent, width=width, bg=FIELD, fg=TEXT, insertbackground=TEXT, bd=0,
                         font=(FONT, 11), highlightthickness=1, highlightbackground=FIELD,
                         highlightcolor=ACCENT)
        entry.insert(0, value)
        return entry

    def label(self, parent, text, colour=DIM, size=10):
        return tk.Label(parent, text=text, bg=parent["bg"], fg=colour, font=(FONT, size),
                        justify="left", anchor="w")

    def build_top(self):
        p = self.px
        self.top = tk.Frame(self.root, bg=PANEL, padx=p(12), pady=p(10))
        self.top.pack(fill="x")
        row = tk.Frame(self.top, bg=PANEL)
        row.pack(fill="x")
        self.connect_button = self.button(row, "Start", self.toggle, ACCENT)
        self.connect_button.pack(side="right")
        self.button(row, "Pair a phone", self.toggle_pairing).pack(side="right", padx=p(8))
        self.dot = self.label(row, "\u25cf", GREY, 14)
        self.dot.pack(side="left")
        self.status = self.label(row, "", TEXT, 11)
        self.status.configure(wraplength=p(320))
        self.status.pack(side="left", padx=p(6))

        row = tk.Frame(self.top, bg=PANEL)
        row.pack(fill="x", pady=(p(8), 0))
        self.label(row, "Phone address").pack(side="left")
        self.address = self.field(row, self.saved.get("address", ""))
        self.address.pack(side="left", padx=p(8), ipady=p(3))
        self.address.bind("<Return>", lambda _: self.connect())
        self.label(row, "only if it isn't found by itself").pack(side="left")

    def build_pairing(self):
        p = self.px
        self.pairing = tk.Frame(self.root, bg=PANEL, padx=p(12), pady=p(10))
        self.label(self.pairing, "On the phone: Developer options > Wireless debugging > Pair "
                   "device with pairing code.\nKeep that popup open and copy what it shows. "
                   "You only do this once per phone.").pack(fill="x")
        row = tk.Frame(self.pairing, bg=PANEL)
        row.pack(fill="x", pady=p(8))
        self.label(row, "IP address & port").pack(side="left")
        self.pair_address = self.field(row)
        self.pair_address.pack(side="left", padx=p(8), ipady=p(3))
        self.label(row, "Code").pack(side="left")
        self.code = self.field(row, width=8)
        self.code.pack(side="left", padx=p(8), ipady=p(3))
        self.code.bind("<Return>", lambda _: self.pair())
        self.pair_button = self.button(row, "Pair", self.pair, ACCENT)
        self.pair_button.pack(side="left")
        self.pair_note = self.label(self.pairing, "", AMBER)
        self.pair_note.configure(wraplength=p(560))
        self.pair_note.pack(fill="x")

    def tick(self, parent, kind, text, command, **options):
        return kind(parent, text=text, command=command, bg=parent["bg"], fg=TEXT, bd=0,
                    selectcolor=FIELD, activebackground=parent["bg"], activeforeground=TEXT,
                    disabledforeground=GREY, font=(FONT, 10), **options)

    def build_auto(self):
        p = self.px
        row = tk.Frame(self.top, bg=PANEL)
        row.pack(fill="x", pady=(p(8), 0))
        self.auto_on = tk.BooleanVar(value=self.saved.get("auto", False))
        self.auto_mode = tk.StringVar(value=self.saved.get("mode", "natural"))
        self.tick(row, tk.Checkbutton, "Auto-solve", self.set_auto,
                  variable=self.auto_on).pack(side="left")
        self.modes = [self.tick(row, tk.Radiobutton, text, self.set_auto,
                                variable=self.auto_mode, value=value)
                      for text, value in (("Fast - stars only", "fast"),
                                          ("Natural - like a person", "natural"))]
        for button in self.modes:
            button.pack(side="left", padx=(p(14), 0))
        self.build_queue()
        self.set_auto()
        self.set_queue()

    def build_queue(self):
        p = self.px
        row = tk.Frame(self.top, bg=PANEL)
        row.pack(fill="x", pady=(p(4), 0))
        self.queue_on = tk.BooleanVar(value=self.saved.get("queue", False))
        self.tick(row, tk.Checkbutton, "Auto-queue tournaments", self.set_queue,
                  variable=self.queue_on).pack(side="left")
        self.label(row, "How many").pack(side="left", padx=(p(14), p(6)))
        self.rounds = tk.Spinbox(row, from_=1, to=99, width=4, bg=FIELD, fg=TEXT, bd=0,
                                 buttonbackground=FIELD, insertbackground=TEXT,
                                 disabledbackground=PANEL, disabledforeground=GREY,
                                 font=(FONT, 10))
        self.rounds.delete(0, "end")
        self.rounds.insert(0, self.saved.get("rounds", 5))
        self.rounds.pack(side="left")
        self.queue_note = self.label(row, "pays the coin entry each time")
        self.queue_note.pack(side="left", padx=p(8))

    def build_bottom(self):
        p = self.px
        row = tk.Frame(self.root, bg=BG, padx=p(12), pady=p(6))
        row.pack(side="bottom", fill="x")
        self.on_top = tk.BooleanVar(value=self.saved.get("on_top", True))
        self.tick(row, tk.Checkbutton, "Keep on top", self.set_top,
                  variable=self.on_top).pack(side="left")
        self.timing = self.label(row, "")
        self.timing.pack(side="right")

    # ------------------------------------------------------------- actions ----
    def set_top(self):
        self.root.attributes("-topmost", self.on_top.get())

    def set_auto(self):
        self.auto = self.auto_mode.get() if self.auto_on.get() else None
        for button in self.modes:
            button.configure(state="normal" if self.auto_on.get() else "disabled")

        if not self.auto and self.queue_on.get():            # it cannot race without solving
            self.queue_on.set(False)
            self.set_queue()

    def set_queue(self):
        if not self.queue_on.get():
            self.tournament = None
            self.rounds.configure(state="normal")
            return
        text = self.rounds.get().strip()
        if not text.isdigit() or not 1 <= int(text) <= 99:
            self.queue_on.set(False)
            self.queue_note.configure(text="Enter a number from 1 to 99", fg=AMBER)
            return
        self.queue_note.configure(text="pays the coin entry each time", fg=DIM)
        self.rounds.configure(state="disabled")
        self.auto_on.set(True)
        self.set_auto()
        self.tournament = Tournament(int(text))

    def say(self, colour, text):
        self.dot.configure(fg=colour)
        self.status.configure(text=text)

    def toggle_pairing(self):
        if self.pairing.winfo_ismapped():
            self.pairing.pack_forget()
        else:
            self.pairing.pack(fill="x", after=self.top, pady=(self.px(2), 0))
            self.pair_address.focus_set()

    def pair(self):
        address, code = self.pair_address.get().strip(), self.code.get().replace(" ", "")
        if not ADDRESS.fullmatch(address):
            self.pair_note.configure(text="Enter the address with its port, "
                                          "like 192.168.1.20:37123")
            return
        if not re.fullmatch(r"\d{6}", code):
            self.pair_note.configure(text="The code is 6 digits")
            return
        self.pair_note.configure(text="Pairing...")
        self.pair_button.configure(state="disabled")

        def work():
            try:
                Phone().pair(address, code)
                result = ""
            except Exception as e:
                result = str(e)
            self.events.put(lambda: self.paired(result))
        threading.Thread(target=work, daemon=True).start()

    def paired(self, problem):
        self.pair_button.configure(state="normal")
        self.pair_note.configure(text=problem)
        if not problem:
            self.code.delete(0, "end")
            if self.pairing.winfo_ismapped():
                self.toggle_pairing()
            if self.stop:
                self.connect()
            else:
                self.say(GREY, "Paired - press Start")

    def toggle(self):
        self.disconnect() if self.stop else self.connect()

    def connect(self):
        address = self.address.get().strip()
        if address and not ADDRESS.fullmatch(address):
            self.say(AMBER, "The address needs its port, like 192.168.1.20:41234")
            return
        self.disconnect()
        if self.tournament:
            self.tournament.resume()
        self.stop = stop = threading.Event()
        self.connect_button.configure(text="Stop", bg=FIELD)
        self.say(AMBER, "Connecting...")

        def emit(*news):
            self.events.put(lambda: self.show(*news) if self.stop is stop else None)

        def work():
            try:
                phone = Phone(address)
            except Exception as e:
                problem = str(e)
                self.events.put(lambda: self.failed(stop, problem))
                return
            loop(phone, emit, stop, lambda: self.auto,
                 lambda: self.tournament)
        threading.Thread(target=work, daemon=True).start()

    def failed(self, stop, problem):
        if self.stop is stop:
            self.disconnect()
            self.say(AMBER, problem)

    def disconnect(self):
        if self.stop:
            self.stop.set()
        self.stop = None
        self.connect_button.configure(text="Start", bg=ACCENT)
        self.say(GREY, "Stopped")

    def show(self, connected, status, image, timing):
        self.say(GREEN if connected else AMBER, status)
        if connected and self.address.get().strip() != self.saved.get("address", ""):
            self.save(address=self.address.get().strip())    # it worked, so remember it
        if image:
            self.board, self.drawn = image, 0
            self.timing.configure(text=timing)

    # -------------------------------------------------------- housekeeping ----
    def draw(self):
        side = min(self.view.winfo_width(), self.view.winfo_height()) - self.px(8)
        if self.board and side > 50 and side != self.drawn:
            photo = ImageTk.PhotoImage(self.board.resize((side, side), Image.LANCZOS))
            self.view.configure(image=photo, text="")
            self.view.photo, self.drawn = photo, side

    def poll(self):
        while not self.events.empty():
            self.events.get()()
        if self.tournament and self.tournament.done:         # ended by itself
            self.queue_note.configure(text=self.tournament.done, fg=GREEN
                                      if self.tournament.done.startswith("Fin") else AMBER)
            self.queue_on.set(False)
            self.set_queue()
        self.save()
        self.draw()
        self.root.after(50, self.poll)

    def save(self, **changes):
        """Remember the options for the next launch; only writes when one has changed."""
        new = {**self.saved, "on_top": self.on_top.get(), "auto": self.auto_on.get(),
               "mode": self.auto_mode.get(), "queue": self.queue_on.get(),
               "rounds": self.rounds.get(), **changes}
        if new == self.saved:
            return
        self.saved = new
        try:
            HOME.mkdir(parents=True, exist_ok=True)
            SETTINGS.write_text(json.dumps(self.saved), encoding="utf-8")
        except OSError:
            pass

    def close(self):
        self.save()
        if self.stop:
            self.stop.set()
        self.root.destroy()


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)       # sharp text on scaled displays
    except (AttributeError, OSError):
        pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
