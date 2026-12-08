#!/usr/bin/env python3
"""Records the Flutter SDK's README animation, flutter-app.gif, from a real session.

    scripts/recording/capture_flutter.py             capture, then render
    scripts/recording/capture_flutter.py --render    draw again from the last capture
    scripts/recording/capture_flutter.py --keep      leave the scratch app and the simulator

Capture makes a Flutter app in a scratch folder with `flutter create --platforms
ios` and lays the coffee-shop app in apps/flutter/ over it. The app depends on
localaze and localaze_flutter 0.4.0 from pub.dev, as the SDK's README tells an
app team, and caches over-the-air catalogs in path_provider's support folder.
It starts demo_server.py on port 8791, creates and boots a simulator of its
own, generates from 1.0.0 and runs the session it draws:

  1. the app built and launched on 1.0.0 with `flutter run`; a wording fix
     released as 1.0.1 reaching it while it runs;
  2. 2.0.0, a major release whose order.ready gains a parameter, refused by
     the running app, which keeps rendering 1.0.1;
  3. the app generated from 2.0.0, `dart analyze` naming the call site, the
     call site fixed, and the app built and launched again.

Every line drawn is output of that session: the generator's, the analyzer's,
and `flutter run`'s, which echoes the app's console, where it prints each
Localaze diagnostic. Output is filtered to the lines shown and the scratch
folder is cut from paths. The only text not produced by the session is the #
narration, and the key is drawn as an ellipsis. A release is made with the
demo server's /control/release, which stands for pressing Release in the web
app.

Needs macOS with Xcode (xcodebuild, simctl) and an iOS simulator runtime,
Flutter (on PATH, or in ~/development/flutter/bin) with its iOS artifacts,
CocoaPods (path_provider is a plugin), network access to pub.dev and the
CocoaPods CDN, Python 3 with Pillow, and ffmpeg. The simulator ("Localaze GIF
flutter"), the scratch app with its build/ and ios/Pods, and the DerivedData
folder Xcode made for it are deleted when it finishes.

Writes build/flutter/session.json, transcript.json, shots/*.png and flutter-app.gif.
"""
import hashlib
import json
import os
import pathlib
import plistlib
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
TEMPLATE = HERE / "apps" / "flutter"
OUT = HERE / "build" / "flutter"
PORT = 8791
BASE_URL = f"http://127.0.0.1:{PORT}"
KEY = "demo-key"  # the demo server's; drawn as an ellipsis
SIMULATOR = "Localaze GIF flutter"
DEVICE_TYPE = "iPhone 16 Pro"
BUNDLE_ID = "com.example.coffeeShop"
SCREEN = "lib/home.dart"
CALL = "drink: 'flat white')"
FIXED = "drink: 'flat white', counter: 3)"
CLAY = (200, 100, 43)  # the checkout button, #C8642B: the screen has rendered
MIN_FREE = 3 * 1024 ** 3
DERIVED_DATA = pathlib.Path.home() / "Library/Developer/Xcode/DerivedData"
FLUTTER_HOME = pathlib.Path.home() / "development/flutter/bin"


def generate(version: str) -> list[str]:
    return ["dart", "run", "localaze:generate", "--version", version, "--base-url", BASE_URL]


def flutter_run(udid: str) -> list[str]:
    return ["flutter", "run", "-d", udid]


ANALYZE = ["dart", "analyze"]


# ---- Processes ----------------------------------------------------------------------------------


def log(text: str) -> None:
    print(f"· {text}", flush=True)


def environment(extra: dict | None = None) -> dict:
    env = {**os.environ, "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8"}  # CocoaPods insists on UTF-8
    if not shutil.which("flutter") and (FLUTTER_HOME / "flutter").exists():
        env["PATH"] = f"{FLUTTER_HOME}{os.pathsep}{env['PATH']}"
    return {**env, **(extra or {})}


def run(command: list[str], cwd: pathlib.Path | None = None, ok: bool = True, env: dict | None = None,
        timeout: int = 1200) -> str:
    """Runs a command to the end; its stdout and stderr, interleaved as a terminal shows them."""
    result = subprocess.run(command, cwd=cwd, env=environment(env), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, timeout=timeout)
    if ok != (result.returncode == 0):
        sys.exit(f"{shlex.join(command)} {'failed' if ok else 'passed, and was meant to fail'}:\n"
                 f"{result.stdout[-4000:]}")
    return result.stdout


def free_space() -> None:
    free = shutil.disk_usage(pathlib.Path.home()).free
    if free < MIN_FREE:
        raise SystemExit(f"Only {free / 1024 ** 3:.1f} GB free; stopping (needs 3 GB)")


class Attached:
    """`flutter run`, left running: its output, the app's console among it, is read as it arrives."""

    def __init__(self, command: list[str], cwd: pathlib.Path):
        self.command = command
        self.lines: list[str] = []
        self.process = subprocess.Popen(command, cwd=cwd, env=environment(), stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                                        start_new_session=True)
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self) -> None:
        for line in self.process.stdout:
            self.lines.append(line.rstrip("\n"))

    @property
    def output(self) -> str:
        return "\n".join(self.lines)

    def count(self, pattern: str) -> int:
        return sum(1 for line in list(self.lines) if re.search(pattern, line))

    def wait_for(self, pattern: str, seconds: int, times: int = 1) -> None:
        deadline = time.time() + seconds
        while time.time() < deadline:
            if self.count(pattern) >= times:
                return
            if self.process.poll() is not None:
                time.sleep(0.5)  # let the reader drain
                if self.count(pattern) >= times:
                    return
                sys.exit(f"{shlex.join(self.command)} ended before {pattern!r}:\n{self.output[-4000:]}")
            time.sleep(0.25)
        sys.exit(f"No {pattern!r} from {shlex.join(self.command)} in {seconds}s:\n{self.output[-4000:]}")

    def stop(self) -> None:
        """q, as a person would type it: flutter run stops the app and exits. Signals if it does not."""
        if self.process.poll() is None:
            try:
                self.process.stdin.write("q")
                self.process.stdin.flush()
                self.process.wait(20)
            except (OSError, subprocess.TimeoutExpired):
                pass
        if self.process.poll() is None:
            for sig, wait in ((signal.SIGINT, 15), (signal.SIGTERM, 10), (signal.SIGKILL, 5)):
                try:
                    os.killpg(self.process.pid, sig)
                except ProcessLookupError:
                    break
                try:
                    self.process.wait(wait)
                    break
                except subprocess.TimeoutExpired:
                    continue
        self.reader.join(5)


def reachable(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2):
            return True
    except OSError:
        return False


def release(version: str) -> None:
    """Stands for pressing Release in the web app."""
    with urllib.request.urlopen(f"{BASE_URL}/control/release/{version}", timeout=5) as response:
        assert json.load(response)["latest"] == version


# ---- The simulator ------------------------------------------------------------------------------


def simctl(*arguments: str, ok: bool = True) -> str:
    return run(["xcrun", "simctl", *arguments], ok=ok, timeout=600)


def ios_runtime() -> str:
    runtimes = json.loads(simctl("list", "runtimes", "-j"))["runtimes"]
    ios = [r for r in runtimes if r.get("platform") == "iOS" and r.get("isAvailable")]
    if not ios:
        sys.exit("No iOS simulator runtime is installed")
    return max(ios, key=lambda r: [int(part) for part in r["version"].split(".")])["identifier"]


def own_simulators() -> list[str]:
    devices = json.loads(simctl("list", "devices", "-j"))["devices"]
    return [d["udid"] for group in devices.values() for d in group if d["name"] == SIMULATOR]


def delete_simulator(udid: str) -> None:
    subprocess.run(["xcrun", "simctl", "shutdown", udid], capture_output=True)  # fails if already shut down
    simctl("delete", udid)


def create_simulator() -> str:
    for stale in own_simulators():  # left by a run that was killed; only ever this script's own
        log(f"Deleting a leftover {SIMULATOR} ({stale})")
        delete_simulator(stale)
    runtime = ios_runtime()
    udid = simctl("create", SIMULATOR, DEVICE_TYPE, runtime).strip()
    log(f"Booting {SIMULATOR} {udid} on {runtime.rsplit('.', 1)[-1]}")
    simctl("boot", udid)
    simctl("bootstatus", udid, "-b")
    simctl("ui", udid, "appearance", "light")
    simctl("status_bar", udid, "override", "--time", "9:41", "--batteryState", "charged", "--batteryLevel", "100",
           "--cellularBars", "4", "--wifiBars", "3")
    return udid


def screenshot(udid: str, path: pathlib.Path):
    from PIL import Image
    simctl("io", udid, "screenshot", "--type=png", str(path))
    with Image.open(path) as image:
        return image.convert("RGB")


def rendered(image) -> bool:
    """The checkout button is on screen: the app has drawn, not the launch screen or the home screen."""
    small = image.resize((image.width // 6, image.height // 6))
    return sum(1 for p in small.getdata() if all(abs(a - b) < 14 for a, b in zip(p, CLAY))) > 1500


def home_indicator(image) -> bool:
    """The bar iOS draws across the bottom just after a launch, and hides once the app sits idle."""
    w, h = image.size
    strip = image.crop((int(w * 0.3), int(h * 0.965), int(w * 0.7), int(h * 0.995)))
    return sum(1 for p in strip.getdata() if sum(p) < 300) > 200


def same(a, b) -> bool:
    from PIL import ImageChops
    return a.size == b.size and ImageChops.difference(a, b).getbbox() is None


def wait_screen(udid: str, name: str, seconds: int = 60, unlike: str | None = None) -> str:
    """Screenshots until the app has drawn, the screen holds still, and (given `unlike`) it has changed.

    Every shot should match the others but for what the session changed, so the
    home indicator is given 20 seconds to fade after a launch."""
    from PIL import Image
    shots = OUT / "shots"
    before = Image.open(shots / unlike).convert("RGB") if unlike else None
    probe = OUT / "probe.png"
    previous = None
    start = time.time()
    while time.time() < start + seconds:
        current = screenshot(udid, probe)
        if rendered(current) and previous is not None and same(previous, current) \
                and (before is None or not same(before, current)) \
                and (not home_indicator(current) or time.time() > start + 20):
            probe.replace(shots / name)
            return name
        previous = current
        time.sleep(0.6)
    sys.exit(f"The screen for {name} did not settle in {seconds}s")


def derived_data_name(path: str) -> str:
    """Xcode's DerivedData folder for a workspace or project: its name, then 28 letters from the MD5 of its path."""
    digest = hashlib.md5(path.encode()).digest()

    def letters(number: int) -> str:
        text = ""
        for _ in range(14):
            number, digit = divmod(number, 26)
            text = chr(ord("a") + digit) + text
        return text

    name = pathlib.PurePath(path).stem
    return f"{name}-{letters(int.from_bytes(digest[:8], 'big'))}{letters(int.from_bytes(digest[8:], 'big'))}"


def own_derived_data(app: pathlib.Path) -> list[pathlib.Path]:
    """The DerivedData folders Xcode made for the scratch app, and no others.

    The build makes one for Runner.xcworkspace; `-showBuildSettings` and `pod install`
    make small ones for Runner.xcodeproj and Pods.xcodeproj, which have no info.plist
    to say whose they are, so they are found by the name Xcode gives them."""
    roots = {str(app), os.path.realpath(app)}
    roots |= {root.removeprefix("/private") for root in roots}
    found = {DERIVED_DATA / derived_data_name(f"{root}/ios/{project}") for root in roots
             for project in ("Runner.xcworkspace", "Runner.xcodeproj", "Pods/Pods.xcodeproj")}
    for info in DERIVED_DATA.glob("*/info.plist"):
        try:
            workspace = plistlib.loads(info.read_bytes()).get("WorkspacePath", "")
        except (OSError, plistlib.InvalidFileException):
            continue
        if any(workspace.startswith(root + "/") for root in roots):
            found.add(info.parent)
    return sorted(folder for folder in found if folder.is_dir())


# ---- The session --------------------------------------------------------------------------------


def capture() -> dict:
    for tool in ("xcodebuild", "xcrun", "pod", "ffmpeg"):
        if not shutil.which(tool):
            sys.exit(f"{tool} is needed on PATH")
    if not shutil.which("flutter", path=environment()["PATH"]):
        sys.exit(f"flutter is needed on PATH or in {FLUTTER_HOME}")
    free_space()
    if reachable(f"{BASE_URL}/control/state"):
        sys.exit(f"Port {PORT} is in use; stop what is on it")

    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "shots").mkdir(parents=True)
    scratch = pathlib.Path(tempfile.mkdtemp(prefix="localaze-flutter-gif-"))
    app = scratch / "coffee-shop"
    session = {"scratch": str(app)}

    log("Creating the app (flutter create, then the coffee shop over it)")
    run(["flutter", "create", "--platforms", "ios", "--project-name", "coffee_shop", "--org", "com.example",
         "--empty", "--no-pub", app.name], scratch)
    (app / "lib" / "main.dart").unlink()
    shutil.copytree(TEMPLATE, app, dirs_exist_ok=True)
    log("Fetching localaze and localaze_flutter 0.4.0 from pub.dev")
    session["pub_get"] = run(["flutter", "pub", "get"], app)

    server = subprocess.Popen([sys.executable, str(HERE / "demo_server.py"), "--port", str(PORT)],
                              stdout=open(scratch / "server.log", "w"), stderr=subprocess.STDOUT)
    udid, running = None, []
    try:
        for _ in range(50):
            if reachable(f"{BASE_URL}/control/state"):
                break
            time.sleep(0.2)
        else:
            sys.exit("The demo server did not start")
        release("1.0.0")
        udid = session["udid"] = create_simulator()
        env = {"LOCALAZE_KEY": KEY}

        log("Generating from 1.0.0")
        session["generate_1"] = run(generate("1.0.0"), app, env=env)

        # 1. A wording fix reaches the app.
        log("Building and launching (the first build installs pods; a few minutes)")
        first = Attached(flutter_run(udid), app)
        running.append(first)
        first.wait_for(r"^flutter: localaze: on 1\.0\.0", 1500)
        free_space()
        session["shot_buy_now"] = wait_screen(udid, "01-buy-now.png")
        log("Releasing 1.0.1")
        release("1.0.1")
        first.wait_for(r"^flutter: localaze: now on 1\.0\.1", 30)
        session["shot_pickup"] = wait_screen(udid, "02-order-for-pickup.png", unlike=session["shot_buy_now"])

        # 2. A new parameter can't break it.
        log("Releasing 2.0.0")
        release("2.0.0")
        first.wait_for(r"refused", 30)
        first.wait_for(r"refused", 30, times=2)  # asked again, still on 1.0.1, still drawing
        session["shot_refused"] = wait_screen(udid, "03-still-1.0.1.png")
        first.stop()
        session["run_1"] = first.output

        # 3. The compiler shows where.
        log("Generating from 2.0.0")
        session["generate_2"] = run(generate("2.0.0"), app, env=env)
        session["source_before"] = (app / SCREEN).read_text(encoding="utf-8")
        log("Analyzing, refused by the analyzer")
        session["analyze_failed"] = run(ANALYZE, app, ok=False)
        source = session["source_before"]
        if source.count(CALL) != 1:
            sys.exit(f"{SCREEN} should have one {CALL!r}")
        session["source_after"] = source.replace(CALL, FIXED)
        (app / SCREEN).write_text(session["source_after"], encoding="utf-8")
        log("Building and launching the fixed app")
        second = Attached(flutter_run(udid), app)
        running.append(second)
        second.wait_for(r"^flutter: localaze: on 2\.0\.0", 900)
        session["shot_counter"] = wait_screen(udid, "04-counter.png", unlike=session["shot_refused"])
        second.stop()
        session["run_2"] = second.output
    finally:
        for attached in running:
            attached.stop()
        if udid and "--keep" not in sys.argv:
            log(f"Deleting {SIMULATOR}")
            delete_simulator(udid)
        server.terminate()
        server.wait(10)
        (OUT / "probe.png").unlink(missing_ok=True)
        if "--keep" in sys.argv:
            log(f"Kept {app}")
        else:
            for folder in own_derived_data(app):
                log(f"Deleting {folder}")
                shutil.rmtree(folder, ignore_errors=True)
            shutil.rmtree(scratch, ignore_errors=True)
    return session


# ---- What is drawn ------------------------------------------------------------------------------


def pick(output: str, scratch: str, *wanted: tuple[str, str]) -> list:
    """The first line matching each pattern, in order, with the scratch folder cut from paths."""
    # Tools write /tmp where the folder was made as /private/tmp, and the reverse.
    folders = {scratch, os.path.realpath(scratch)}
    folders |= {f.removeprefix("/private") for f in folders}
    for folder in sorted(folders, key=len, reverse=True):
        output = output.replace(folder + "/", "")
    lines = [line.rstrip() for line in output.splitlines()]
    picked = []
    for style, pattern in wanted:
        found = next((line for line in lines if re.search(pattern, line)), None)
        if found is None:
            sys.exit(f"No line matches {pattern!r} in:\n{output[-3000:]}")
        picked.append(found if style == "output" else [style, found])
    return picked


def line_of(source: str, text: str) -> int:
    return next(number for number, line in enumerate(source.splitlines(), start=1) if text in line)


def transcript(s: dict) -> dict:
    scratch, before, after = s["scratch"], s["source_before"], s["source_after"]
    cta, ready = line_of(before, "t.checkoutCta"), line_of(before, "t.orderReady(")
    first = line_of(before, "Widget build")

    def file(source: str, **marks) -> dict:
        return {"kind": "file", "path": SCREEN, "source": source, "first": first, "last": first + 9, **marks}

    launch = shlex.join(flutter_run(s["udid"]))
    regenerate = "LOCALAZE_KEY=… " + shlex.join(generate("2.0.0"))
    return {
        "name": "flutter-app",
        "language": "dart",
        "device": {"kind": "phone", "label": "Your app, on the iOS simulator"},
        "steps": [
            {"title": "A wording fix reaches the app", "events": [
                file(before, mark=[cta]),
                {"kind": "command", "text": launch},
                {"kind": "output", "lines": pick(s["run_1"], scratch, ("output", r"^Launching lib/main\.dart"),
                                                 ("success", r"^Xcode build done\."),
                                                 ("dim", r"^flutter: localaze: on 1\.0\.0"))},
                {"kind": "screen", "image": "shots/" + s["shot_buy_now"]},
                {"kind": "comment", "text": '# in Localaze: checkout.cta "Buy now" → "Order for pickup", '
                                            'released as 1.0.1'},
                {"kind": "output", "lines": pick(s["run_1"], scratch,
                                                 ("success", r"^flutter: localaze: now on 1\.0\.1"))},
                {"kind": "screen", "image": "shots/" + s["shot_pickup"], "hold": 22},
            ]},
            {"title": "A new parameter can't break it", "events": [
                file(before, mark=[ready]),
                {"kind": "comment", "text": "# in Localaze: order.ready gains {$counter}, 2 parameters → 3, "
                                            "released as 2.0.0 (major)"},
                {"kind": "output", "lines": pick(s["run_1"], scratch,
                                                 ("output", r"^flutter: localaze: .*2\.0\.0.*refused"))},
                {"kind": "screen", "image": "shots/" + s["shot_refused"], "hold": 26},
            ]},
            {"title": "The compiler shows where", "events": [
                {"kind": "command", "text": regenerate},
                {"kind": "output", "lines": pick(s["generate_2"], scratch, ("output", r"^Generated .* from 2\.0\.0"))},
                {"kind": "command", "text": shlex.join(ANALYZE)},
                {"kind": "output", "lines": pick(s["analyze_failed"], scratch,
                                                 ("error", r"error - lib/home\.dart:\d+:\d+ - The named parameter 'counter'"),
                                                 ("error", r"^1 issue found")), "hold": 18},
                file(before, error=[ready], hold=16),
                file(after, mark=[ready], hold=14),
                {"kind": "command", "text": launch},
                {"kind": "output", "lines": pick(s["run_2"], scratch, ("success", r"^Xcode build done\."),
                                                 ("dim", r"^flutter: localaze: on 2\.0\.0"))},
                {"kind": "screen", "image": "shots/" + s["shot_counter"], "hold": 20},
            ]},
        ],
    }


def main() -> None:
    session_file = OUT / "session.json"
    if "--render" in sys.argv:
        session = json.loads(session_file.read_text(encoding="utf-8"))
    else:
        session = capture()
        session_file.write_text(json.dumps(session, ensure_ascii=False, indent=2), encoding="utf-8")
    path = OUT / "transcript.json"
    path.write_text(json.dumps(transcript(session), ensure_ascii=False, indent=2), encoding="utf-8")
    subprocess.run([sys.executable, str(HERE / "render.py"), str(path)], check=True)


if __name__ == "__main__":
    main()
