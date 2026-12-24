"""Phone side of the Astrella app: pair, connect, capture the screen, spot new boards.

The phone is only ever touched while Auto-solve is on, and then only on the board itself -
or, while the tournament queue is on, on the buttons tournament.py picks.
The window is in ui/, what it talks to in engine.py, the auto-solving in play.py.
"""
import gzip, io, os, re, select, shutil, socket, struct, subprocess, threading, time
from pathlib import Path

import numpy as np
from PIL import Image

from play import STUCK, Player, read_marks
from solve import read_again, read_board, solve_board

WIDTH = 864                      # phone frames are scaled to this before reading
# everything the app writes; the window says where, as a dev build has a folder of its own
HOME = Path(os.environ.get("ASTRELLA_HOME")
            or Path(os.environ.get("APPDATA") or Path.home()) / "Astrella")
SOLVED = HOME / "solved"
LOG = HOME / "auto-solve-log.txt"
CAPTURE = {                      # fastest first; the first one the phone supports is used
    "gzip": "screencap | gzip -1",
    "png": "screencap -p",
    "raw": "screencap",
}
NO_CONSOLE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class PhoneError(Exception):
    pass


# ------------------------------------------------------------------ phone ----
def find_adb():
    found = shutil.which("adb")
    if found:
        return found
    base = Path(os.environ.get("LOCALAPPDATA", ""))
    for pattern in ("Microsoft/WinGet/Packages/Google.PlatformTools*/platform-tools/adb.exe",
                    "Android/Sdk/platform-tools/adb.exe"):
        for path in base.glob(pattern):
            return str(path)
    raise PhoneError("adb is not installed - run: winget install Google.PlatformTools")


def decode(mode, data):
    """Bytes from the phone -> RGB image."""
    if mode == "png":
        return Image.open(io.BytesIO(data)).convert("RGB")
    if mode == "gzip":
        data = gzip.decompress(data)
    w, h, fmt = (int(v) for v in np.frombuffer(data[:12], "<u4"))
    header = len(data) - w * h * 4               # 12 bytes, or 16 on Android 9+
    if fmt not in (1, 2) or header not in (12, 16):
        raise ValueError("unknown screencap format")
    return Image.frombytes("RGBA", (w, h), data[header:]).convert("RGB")


def dns_name(data, at):
    """A name in a DNS packet -> (name, position after it)."""
    parts, after = [], None
    for _ in range(64):                          # a broken packet must not loop for ever
        size = data[at]
        if size >= 192:                          # pointer to a name earlier in the packet
            after = after or at + 2
            at = (size & 63) << 8 | data[at + 1]
        elif size:
            parts.append(data[at + 1:at + 1 + size].decode(errors="replace"))
            at += 1 + size
        else:
            return ".".join(parts), after or at + 1
    raise ValueError("bad name")


def adb_ports(data):
    """Ports of the wireless-debugging services announced in one mDNS packet."""
    _, _, questions, *counts = struct.unpack(">6H", data[:12])
    at, ports = 12, []
    for _ in range(questions):
        at = dns_name(data, at)[1] + 4
    for _ in range(sum(counts)):
        name, at = dns_name(data, at)
        kind, _, _, size = struct.unpack(">HHIH", data[at:at + 10])
        at += 10
        if kind == 33 and "_adb-tls-connect" in name:        # SRV: priority, weight, port
            ports.append(struct.unpack(">3H", data[at:at + 6])[2])
        at += size
    return ports


def discover(seconds=1.5):
    """Addresses of phones with wireless debugging on.

    adb's own search can miss a phone when the PC has VPN or virtual network adapters, so
    this asks on every adapter and has the phone answer straight back."""
    question = (struct.pack(">6H", 0, 0, 1, 0, 0, 0)
                + b"\x10_adb-tls-connect\x04_tcp\x05local\0" + struct.pack(">HH", 12, 0x8001))
    try:
        adapters = {i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None,
                                                        socket.AF_INET)}
    except OSError:
        return []
    asked, found = [], []
    try:
        for ip in adapters:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            asked.append(s)
            try:
                s.bind((ip, 0))
                s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
                s.sendto(question, ("224.0.0.251", 5353))
            except OSError:                      # adapter that is off
                asked.remove(s)
                s.close()
        end = time.time() + seconds
        while asked and not found and time.time() < end:
            for s in select.select(asked, [], [], max(0, end - time.time()))[0]:
                try:
                    data, (ip, _) = s.recvfrom(9000)
                    found += [f"{ip}:{port}" for port in adb_ports(data)]
                except (OSError, ValueError, IndexError, struct.error):
                    pass
    finally:
        for s in asked:
            s.close()
    return list(dict.fromkeys(found))


class Phone:
    def __init__(self, address=""):
        self.adb, self.address, self.serial, self.mode = find_adb(), address, None, None
        # started on its own so the background server does not hold on to our pipes
        subprocess.run([self.adb, "start-server"], stdin=subprocess.DEVNULL, timeout=30,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=NO_CONSOLE)

    def call(self, *args, timeout=15):
        try:
            return subprocess.run([self.adb, *args], capture_output=True, timeout=timeout,
                                  stdin=subprocess.DEVNULL, creationflags=NO_CONSOLE)
        except subprocess.TimeoutExpired:
            raise PhoneError("Phone stopped answering")

    def text(self, *args):
        return self.call(*args).stdout.decode(errors="replace")

    def ready(self):
        lines = [l.split("\t") for l in self.text("devices").splitlines()[1:] if "\t" in l]
        if any(state.strip() == "unauthorized" for _, state in lines):
            raise PhoneError("Unlock the phone and allow debugging from this PC")
        return [serial for serial, state in lines if state.strip() == "device"]

    def pair(self, address, code):
        res = self.call("pair", address, code, timeout=30)
        said = (res.stdout + res.stderr).decode(errors="replace").strip()
        if "Successfully paired" not in said:
            raise PhoneError("Pairing failed - check the address and code, and keep the "
                             "phone's pairing popup open")

    def try_address(self, address):
        try:
            self.call("connect", address, timeout=6)
        except PhoneError:
            pass                                 # ready() decides whether it worked

    def connect(self):
        self.serial = None
        serials = self.ready()
        if self.address and self.address not in serials:
            self.try_address(self.address)
            serials = self.ready()
        if not serials:
            found = discover() or [line.split()[-1]
                                   for line in self.text("mdns", "services").splitlines()
                                   if "_adb-tls-connect" in line]
            for address in found:
                self.try_address(address)
            serials = self.ready()
        if not serials:
            raise PhoneError("No phone found - is Wireless debugging on?")
        self.serial = self.address if self.address in serials else serials[0]
        self.pick_mode()

    def capture(self, mode):
        res = self.call("-s", self.serial, "exec-out", CAPTURE[mode])
        try:
            return decode(mode, res.stdout)
        except Exception:
            raise PhoneError("Lost the phone's screen")

    def touch(self, moves, pauses, touched=lambda i: None):
        """Tap (one point) or drag (several points) in screen pixels, each with a pause after.
        touched(i) is called as soon as the phone has done number i."""
        steps = []
        for i, (points, pause) in enumerate(zip(moves, pauses)):
            points = [f"{round(x)} {round(y)}" for x, y in points]
            if len(points) == 1:
                step = f"input tap {points[0]}"
            else:
                # drags are always straight lines; no need to hold first
                step = f"input swipe {points[0]} {points[-1]} {60 + 45 * len(points)}"
            steps.append(f"{step} && echo touched {i}")
            if pause:
                steps.append(f"sleep {pause:.2f}")
        said, late = "", threading.Event()
        with subprocess.Popen([self.adb, "-s", self.serial, "shell", "; ".join(steps)],
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, creationflags=NO_CONSOLE) as adb:
            limit = threading.Timer(40, lambda: (late.set(), adb.kill()))
            limit.start()
            try:
                for line in adb.stdout:          # each comes when the phone says it
                    line = line.decode(errors="replace")
                    done = re.fullmatch(r"touched (\d+)\s*", line)
                    if done:
                        touched(int(done[1]))
                    else:
                        said += line
                adb.wait()
            finally:
                limit.cancel()
        if late.is_set():
            raise PhoneError("Phone stopped answering")
        if "SecurityException" in said:
            raise PhoneError("The phone blocks taps from a PC - in Developer options, turn on "
                             "'USB debugging (Security settings)'")
        if adb.returncode:
            raise PhoneError("Lost the phone while tapping")

    def pick_mode(self):
        for self.mode in CAPTURE:
            try:
                self.capture(self.mode)
                return
            except PhoneError:
                pass
        raise PhoneError("Connected, but the screen could not be read")

    def grab(self):
        if not self.serial:
            self.connect()
        try:
            return self.capture(self.mode)
        except PhoneError:
            self.serial = None                   # reconnect on the next frame
            raise


# --------------------------------------------------------------- watching ----
class Watcher:
    """Feed it frames; the first time each board is seen it returns the solved board, as
    (region grid, region colours, stars per row, star cells)."""

    def __init__(self):
        self.last, self.misses, self.status = None, 0, ""
        self.on_screen, self.answer = None, None  # what play() needs while a board is showing
        self.seen = None                         # what read() found last

    @staticmethod
    def shrink(frame):
        return np.asarray(frame.resize((WIDTH, round(frame.height * WIDTH / frame.width)),
                                       Image.BILINEAR))

    def read(self, a):
        """read_board, but quick while the board stays the same."""
        self.seen = self.seen and read_again(a, self.seen) or read_board(a)
        return self.seen

    def marks(self):
        """What is in each cell of the board in the last frame, or None without one."""
        if self.on_screen:
            a, grid, colours, (x0, y0, x1, y1), _ = self.on_screen
            return read_marks(a[y0:y1, x0:x1], grid, colours)

    def glance(self, frame):
        """The marks in a frame taken while look() is not looking, or None if it does not show
        that board."""
        a, last = self.shrink(frame), self.last
        try:
            grid, colours, (x0, y0, x1, y1) = self.read(a)
        except SystemExit:
            return None
        return read_marks(a[y0:y1, x0:x1], grid, colours) if grid == last else None

    def look(self, frame):
        self.on_screen = None
        a = self.shrink(frame)
        if a.max() < 8:
            self.status = "Phone screen is off (or the app blocks capture)"
            return None
        try:
            grid, colours, box = self.read(a)
        except SystemExit as e:
            if "could not find" in str(e):
                self.misses, self.status = 0, "Waiting for a board"
            else:
                self.missed(frame)
            return None
        if grid == self.last:
            self.on_screen = (a, grid, colours, box, frame.width / WIDTH)
            self.misses, self.status = 0, "Solved - waiting for the next board"
            return None
        try:
            sols, k = solve_board(grid, budget=5)
        except SystemExit:
            sols = []
        if len(sols) != 1:                       # half-drawn or misread: try the next frame
            self.missed(frame)
            return None
        self.last, self.misses, self.answer = grid, 0, (k, sols[0])
        self.on_screen = (a, grid, colours, box, frame.width / WIDTH)
        n = len(grid)
        self.status = f"{n}x{n} {k}-star solved"
        return grid, colours, k, sols[0]

    def missed(self, frame):
        self.misses += 1
        self.status = "Board on screen, but not readable yet"
        if self.misses == 5:                     # keep one example so the reader can be fixed
            SOLVED.mkdir(parents=True, exist_ok=True)
            path = SOLVED / f"unread-{time.strftime('%Y%m%d-%H%M%S')}.png"
            frame.save(path)


class Shown:
    """The marks the window shows. The ones auto-solve makes are shown the moment the phone has been
    touched, and the screen, which is always read a little later, corrects them."""

    def __init__(self, tell):
        self.tell, self.lock = tell, threading.Lock()        # two threads read the screen
        self.new_board(0)

    def new_board(self, taken):
        with self.lock:
            self.marks, self.latest = None, taken
            self.made = {}                       # cell: when it was touched, reads it was not in

    def make(self, cells, mark):
        with self.lock:
            if self.marks is None or mark is None:
                return
            marks = [list(row) for row in self.marks]
            for r, c in cells:
                marks[r][c] = mark
                self.made[r, c] = time.time(), 0
            self.marks = marks
            self.tell(marks)

    def read(self, marks, taken):
        """What the screen showed; the picture was asked for at `taken`."""
        with self.lock:
            if taken < self.latest:              # the other thread already had a newer one
                return
            self.latest, marks = taken, [list(row) for row in marks]
            for (r, c), (when, missing) in list(self.made.items()):
                if taken > when:                 # else it is from before the touch
                    if missing or marks[r][c] == self.marks[r][c]:
                        del self.made[r, c]
                        continue
                    self.made[r, c] = when, 1    # maybe just not drawn yet: believe the next one
                marks[r][c] = self.marks[r][c]
            self.marks = marks
            self.tell(marks)


def play(watcher, marks, player, touch, mode):
    """One auto-solve move on the board in the last frame. -> status or None if finished."""
    _, grid, _, (x0, y0, x1, y1), scale = watcher.on_screen
    player.touch = lambda moves, pauses: touch(
        [[((x0 + x * (x1 - x0)) * scale, (y0 + y * (y1 - y0)) * scale) for x, y in m]
         for m in moves], pauses, list(zip(player.moves, player.makes)))
    before = player.before
    move = player.step(grid, *watcher.answer, marks, mode)
    if (move and player.moves) or (not move and before is not None):
        if not move:
            player.before = None                 # log the finished board only once
        log(mode, move or "Finished", marks, player.moves if move else [])
    return move


def log(mode, move, marks, moves):
    """Append to the move log: the board as it was seen, then what was done to it."""
    try:
        fresh = LOG.exists() and LOG.stat().st_size > 2_000_000
        with open(LOG, "w" if fresh else "a", encoding="utf-8") as f:
            seen = "/".join("".join(".x*"[m] for m in row) for row in marks)
            done = " ".join("-".join(f"{r + 1},{c + 1}" for r, c in m) for m in moves)
            f.write(f"{time.strftime('%H:%M:%S')}.{int(time.time() * 10) % 10} {mode} {move} "
                    f"| {seen} | {done}\n")
    except OSError:
        pass


def queue_step(tournament, frame, touch):
    """Press whatever the tournament queue needs on a screen without a board. -> status"""
    from words import read_words                 # only this needs the Windows text reader
    status, point = tournament.step(read_words(frame))
    if point:
        touch([[point]], [0])
    if tournament.done and tournament.done.startswith("Stopped"):
        SOLVED.mkdir(parents=True, exist_ok=True)            # keep the screen so it can be taught
        frame.save(SOLVED / f"unknown-{time.strftime('%Y%m%d-%H%M%S')}.png")
    return status


def follow(phone, watcher, shown, done, end):
    """Keep reading the marks while auto-solve thinks, which can take many seconds. Stops just
    before the end, to leave the phone free for the taps."""
    while not done.wait(.1) and time.time() < end - .5:
        taken = time.time()
        try:
            marks = watcher.glance(phone.capture(phone.mode))
        except Exception:                        # loop() notices a lost phone
            continue
        if marks:
            shown.read(marks, taken)


def pieces(moves, pauses):
    """Split a move into parts of about a second, because what the phone has been sent cannot be
    stopped. Never where there is no pause: that is the middle of a double tap, or a fast move."""
    first = took = 0
    for i, pause in enumerate(pauses, 1):
        took += pause + .1                       # roughly what a tap takes
        if i == len(pauses) or (pause and took >= 1):
            yield moves[first:i], pauses[first:i]
            first, took = i, 0


def loop(phone, emit, stop, auto=lambda: None, queue=lambda: None, seen=lambda marks: None,
         live=lambda: False, thinking=lambda: 1, finger=lambda: 1):
    """Watch until `stop` is set; emit(connected, status, solved board or None, timing,
    when the picture was asked for), the last only with a board.

    auto() says how to play right now: "fast", "natural" or None to only watch.
    queue() gives the Tournament that is being queued for, or None.
    seen(marks) gets what is in each cell, every time a board has been looked at or auto-solve
    has marked it. live() says whether someone is watching those, so that it has to keep up with
    the phone. thinking() and finger() are for Player."""
    grab, watcher, shown = phone.grab, Watcher(), Shown(seen)

    def wait(seconds):                           # true if ended early, by a switch or by Stop
        end, done = time.time() + seconds, threading.Event()
        if seconds > 1 and live() and watcher.on_screen:
            threading.Thread(target=follow, args=(phone, watcher, shown, done, end),
                             daemon=True).start()
        try:
            while time.time() < end:
                if stop.wait(.05) or auto() != playing:
                    return True
        finally:
            done.set()

    def touch(moves, pauses, makes=()):          # makes: the cells and mark of each move
        if stop.is_set():                        # it cut a pause short: do not tap after it
            return
        first, looked = 0, t
        for some, gaps in pieces(moves, pauses):
            if first and (stop.is_set() or auto() != playing):
                break
            # The race can end during a long think or a long move, and then a button may be where
            # the board was
            if watcher.on_screen and time.time() - looked > (3 if first else 1):
                looked = time.time()
                marks = watcher.glance(phone.capture(phone.mode))
                if marks is None:
                    return
                shown.read(marks, looked)
            phone.touch(some, gaps, lambda i: makes and shown.make(*makes[first + i]))
            first += len(some)
    player, playing = Player(None, wait, thinking, finger), None
    while not stop.is_set():
        t = time.time()
        try:
            frame = grab()
            got = time.time()
            board = watcher.look(frame)
        except PhoneError as e:
            emit(False, str(e), None, "")
            stop.wait(2)
            continue
        except Exception as e:                   # one bad frame must not end the watch
            emit(True, f"Error: {e}", None, "")
            stop.wait(1)
            continue
        tournament = queue()
        if tournament and not tournament.done:
            if watcher.on_screen:
                tournament.playing()
            elif watcher.status == "Waiting for a board":
                try:
                    emit(True, queue_step(tournament, frame, touch), None, "")
                except Exception as e:
                    emit(not isinstance(e, PhoneError), f"Tournament: {e}", None, "")
                stop.wait(.5)
                continue
        timing = f"screen {got - t:.2f}s + solve {time.time() - got:.2f}s" if board else ""
        mode = auto()
        if board or not (mode and watcher.on_screen):
            emit(True, watcher.status, board, timing, t)
        if board:
            shown.new_board(t)
        marks = watcher.marks()                  # after the answer, which must not wait for it
        if marks:
            shown.read(marks, t)
        if mode != playing:                      # just switched: start with a clear head
            player, playing = Player(None, wait, thinking, finger), mode
        if mode and watcher.on_screen and not stop.is_set():
            try:
                move = play(watcher, marks, player, touch, mode)
                if tournament and not tournament.done:
                    tournament.playing()         # thinking is not time lost on an unknown screen
            except PhoneError as e:
                emit(False, str(e), None, "")
                phone.serial = None
                stop.wait(2)
                continue
            if move:
                emit(True, move, None, "")
                if player.stuck <= STUCK:
                    continue
            else:
                emit(True, watcher.status, None, "")
        stop.wait(0.5 if watcher.status.startswith("Solved") and not live() else 0.05)
