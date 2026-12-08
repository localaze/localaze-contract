#!/usr/bin/env python3
"""Records the Kotlin SDK's README animation, android-app.gif, from a real session.

    scripts/recording/capture_android.py             capture, then render
    scripts/recording/capture_android.py --render    draw again from the last capture
    scripts/recording/capture_android.py --keep      leave the scratch app and the emulator

Capture copies the coffee-shop app in apps/android/ to a scratch folder. It is a
Compose app that depends on com.localaze:localaze-android 0.4.0 from Maven
Central and runs com.localaze:localaze-generator 0.4.0 from a generateLocalaze
task, as the SDK's README tells an app team. The Gradle wrapper is added to the
scratch copy with `gradle wrapper` (no jar is kept in this repository). It starts
demo_server.py on port 8793, creates and boots an emulator of its own, generates
from 1.0.0 and runs the session it draws:

  1. the app built, installed and launched on 1.0.0; a wording fix released as
     1.0.1 reaching it while it runs;
  2. 2.0.0, a major release whose order.ready gains a parameter, refused by
     the running app, which keeps rendering 1.0.1;
  3. the app generated from 2.0.0, the Kotlin compiler naming the call site,
     the call site fixed, and the app built and launched again.

Every line drawn is output of that session: Gradle's, the generator's, the
Kotlin compiler's, and the app's log, which scripts/run-android.sh follows with
logcat and where the app logs each Localaze diagnostic. Output is filtered to
the lines shown and the scratch folder is cut from paths (including the file://
form the compiler prints). The only text not produced by the session is the #
narration, and the key is drawn as an ellipsis. A release is made with the demo
server's /control/release, which stands for pressing Release in the web app.

The emulator reaches the demo server on this machine at 10.0.2.2, which the SDK
accepts over plain http and the app's network security config allows.

Needs macOS or Linux with an Android SDK (ANDROID_HOME, default
~/Library/Android/sdk) holding the emulator, platform-tools, cmdline-tools and
an arm64-v8a or x86_64 system image of API 26 or later; JDK 17+
(LOCALAZE_JAVA_HOME, default /opt/homebrew/opt/openjdk@21); a Gradle install on
PATH or in ~/.gradle/wrapper/dists, only to write the wrapper; network access
to Maven Central and Google's Maven on the first run; Python 3 with Pillow, and
ffmpeg. The AVD ("Localaze_GIF_android"), the scratch app and any Gradle daemon
the session started are removed when it finishes. No other AVD is touched.

Writes build/android/session.json, transcript.json, shots/*.png and android-app.gif.
"""
import glob
import json
import os
import pathlib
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
TEMPLATE = HERE / "apps" / "android"
OUT = HERE / "build" / "android"
PORT = 8793
BASE_URL = f"http://127.0.0.1:{PORT}"  # the generator's; the app's is 10.0.2.2, the host from the emulator
KEY = "demo-key"  # the demo server's; drawn as an ellipsis
AVD = "Localaze_GIF_android"
DEVICE_PROFILE = "pixel_7"
CONSOLE_PORT = 5584  # away from 5554, where an emulator started by hand lands
SERIAL = f"emulator-{CONSOLE_PORT}"
PACKAGE = "com.example.coffeeshop"
SCREEN = "src/main/kotlin/HomeScreen.kt"
CALL = 'drink = "flat white")'
FIXED = 'drink = "flat white", counter = 3)'
CLAY = (200, 100, 43)  # the checkout button, #C8642B: the screen has rendered
MIN_FREE = 3 * 1024 ** 3
GRADLE_VERSION = "8.14"

JAVA_HOME = os.environ.get("LOCALAZE_JAVA_HOME", "/opt/homebrew/opt/openjdk@21")
ANDROID_HOME = pathlib.Path(os.environ.get("ANDROID_HOME", pathlib.Path.home() / "Library/Android/sdk"))
ADB = str(ANDROID_HOME / "platform-tools" / "adb")
EMULATOR = str(ANDROID_HOME / "emulator" / "emulator")
AVDMANAGER = str(ANDROID_HOME / "cmdline-tools" / "latest" / "bin" / "avdmanager")


def generate(version: str | None = None) -> list[str]:
    return ["./gradlew", "generateLocalaze", *([f"-Plocalaze.version={version}"] if version else [])]


COMPILE = ["./gradlew", "compileDebugKotlin"]


def run_android() -> list[str]:
    return ["scripts/run-android.sh", SERIAL]


# ---- Processes ----------------------------------------------------------------------------------


def log(text: str) -> None:
    print(f"· {text}", flush=True)


def run(command: list[str], cwd: pathlib.Path | None = None, ok: bool | None = True, env: dict | None = None,
        timeout: int = 1200, stdin: str | None = None) -> str:
    """Runs a command to the end; its stdout and stderr, interleaved as a terminal shows them.

    `ok` says whether it must pass (True), must fail (False), or may do either (None)."""
    result = subprocess.run(command, cwd=cwd, env={**os.environ, **(env or {})}, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, timeout=timeout, input=stdin)
    if ok is not None and ok != (result.returncode == 0):
        sys.exit(f"{shlex.join(command)} {'failed' if ok else 'passed, and was meant to fail'}:\n"
                 f"{result.stdout[-4000:]}")
    return result.stdout


def free_space() -> None:
    free = shutil.disk_usage(pathlib.Path.home()).free
    if free < MIN_FREE:
        raise SystemExit(f"Only {free / 1024 ** 3:.1f} GB free; stopping (needs 3 GB)")


class Attached:
    """A command left running, as scripts/run-android.sh is: its output is read as it arrives."""

    def __init__(self, command: list[str], cwd: pathlib.Path):
        self.command = command
        self.lines: list[str] = []
        self.process = subprocess.Popen(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True, bufsize=1, start_new_session=True)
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
        """Ctrl-C, as a person would. It stops following the log; the app keeps running."""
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


def gradle_daemons() -> set[int]:
    found = subprocess.run(["pgrep", "-f", "org.gradle.launcher.daemon.bootstrap.GradleDaemon"],
                           capture_output=True, text=True).stdout
    return {int(pid) for pid in found.split()}


def add_wrapper(app: pathlib.Path, scratch: pathlib.Path) -> None:
    """`gradle wrapper`, in an empty project so the app's plugins are not configured for it."""
    gradle = shutil.which("gradle") or next(iter(sorted(
        glob.glob(str(pathlib.Path.home() / ".gradle/wrapper/dists/gradle-*-bin/*/gradle-*/bin/gradle")),
        reverse=True)), None)
    if not gradle:
        sys.exit("Gradle is needed, on PATH or in ~/.gradle/wrapper/dists, to write the wrapper")
    empty = scratch / "wrapper"
    empty.mkdir()
    (empty / "settings.gradle.kts").write_text("", encoding="utf-8")
    run([gradle, "--no-daemon", "-q", "wrapper", "--gradle-version", GRADLE_VERSION, "--distribution-type", "bin"],
        empty, timeout=600)
    shutil.copy2(empty / "gradlew", app / "gradlew")
    shutil.copytree(empty / "gradle", app / "gradle")
    shutil.rmtree(empty)


# ---- The emulator -------------------------------------------------------------------------------


def adb(*arguments: str, ok: bool | None = True) -> str:
    return run([ADB, "-s", SERIAL, *arguments], ok=ok, timeout=120)


def system_image() -> str:
    """The newest installed image for this machine's ABI, a plain Google APIs one before a Play one."""
    abi = "arm64-v8a" if os.uname().machine in ("arm64", "aarch64") else "x86_64"
    found = []
    for path in glob.glob(str(ANDROID_HOME / "system-images" / "android-*" / "*" / abi)):
        api, tag = pathlib.Path(path).parts[-3:-1]
        if api.removeprefix("android-").isdigit() and int(api.removeprefix("android-")) >= 26 \
                and tag in ("google_apis", "google_apis_playstore", "default"):
            found.append((int(api.removeprefix("android-")), tag == "google_apis", f"system-images;{api};{tag};{abi}"))
    if not found:
        sys.exit(f"No {abi} system image of API 26 or later under {ANDROID_HOME / 'system-images'}")
    return max(found)[2]


def avd_home() -> pathlib.Path:
    return pathlib.Path(os.environ.get("ANDROID_AVD_HOME", pathlib.Path.home() / ".android" / "avd"))


def delete_avd() -> None:
    subprocess.run([ADB, "-s", SERIAL, "emu", "kill"], capture_output=True)
    for _ in range(60):
        if not subprocess.run(["pgrep", "-f", f"-avd {AVD} "], capture_output=True).stdout:
            break
        time.sleep(0.5)
    else:
        subprocess.run(["pkill", "-9", "-f", f"-avd {AVD} "], capture_output=True)
    if (avd_home() / f"{AVD}.ini").exists():
        run([AVDMANAGER, "delete", "avd", "-n", AVD], timeout=120)


def create_avd() -> None:
    if (avd_home() / f"{AVD}.ini").exists():  # left by a run that was killed; only ever this script's own
        log(f"Deleting a leftover {AVD}")
        delete_avd()
    image = system_image()
    log(f"Creating {AVD} from {image}")
    run([AVDMANAGER, "create", "avd", "-n", AVD, "-k", image, "-d", DEVICE_PROFILE], stdin="no\n", timeout=300)
    config = avd_home() / f"{AVD}.avd" / "config.ini"
    settings = dict(line.split("=", 1) for line in config.read_text(encoding="utf-8").splitlines() if "=" in line)
    # A small data partition, in a temporary file the emulator removes when it exits.
    settings.update({"disk.dataPartition.size": "3G", "disk.dataPartition.path": "<temp>", "hw.ramSize": "2048M",
                     "hw.gpu.enabled": "yes", "hw.gpu.mode": "auto", "showDeviceFrame": "no"})
    config.write_text("".join(f"{k}={v}\n" for k, v in settings.items()), encoding="utf-8")


def boot(scratch: pathlib.Path) -> subprocess.Popen:
    log(f"Booting {AVD} as {SERIAL}")
    emulator = subprocess.Popen([EMULATOR, "-avd", AVD, "-port", str(CONSOLE_PORT), "-no-snapshot", "-no-boot-anim",
                                 "-no-audio", "-no-window"],
                                stdout=open(scratch / "emulator.log", "w"), stderr=subprocess.STDOUT,
                                start_new_session=True)
    run([ADB, "-s", SERIAL, "wait-for-device"], timeout=300)
    deadline = time.time() + 300
    while adb("shell", "getprop", "sys.boot_completed", ok=None).strip() != "1":
        if emulator.poll() is not None or time.time() > deadline:
            sys.exit(f"{AVD} did not boot:\n{(scratch / 'emulator.log').read_text()[-3000:]}")
        time.sleep(1)
    # Light theme, no animations, awake, and no Play Protect prompt over the app on install.
    for command in (["cmd", "uimode", "night", "no"],
                    ["settings", "put", "global", "window_animation_scale", "0"],
                    ["settings", "put", "global", "transition_animation_scale", "0"],
                    ["settings", "put", "global", "animator_duration_scale", "0"],
                    ["settings", "put", "global", "package_verifier_user_consent", "-1"],
                    ["settings", "put", "global", "verifier_verify_adb_installs", "0"],
                    ["svc", "power", "stayon", "true"],
                    ["wm", "dismiss-keyguard"]):
        adb("shell", *command, ok=None)
    return emulator


def demo_mode() -> None:
    """SystemUI's demo mode: a fixed clock, a full battery, wifi, no notification icons.

    Set once the app is up rather than at boot: in the first minute after a boot
    the setting that allows it is reset and some of its commands are lost. It is
    left first, because entering it twice draws its icons twice."""
    adb("shell", "settings", "put", "global", "sysui_demo_allowed", "1")
    for extras in (["exit"], ["enter"], ["clock", "-e", "hhmm", "0941"],
                   ["battery", "-e", "level", "100", "-e", "plugged", "false"],
                   ["network", "-e", "wifi", "show", "-e", "level", "4", "-e", "fully", "true"],
                   ["network", "-e", "mobile", "hide"], ["notifications", "-e", "visible", "false"]):
        adb("shell", "am", "broadcast", "-a", "com.android.systemui.demo", "-e", "command", *extras)


def screenshot(path: pathlib.Path):
    from PIL import Image
    shot = subprocess.run([ADB, "-s", SERIAL, "exec-out", "screencap", "-p"], capture_output=True, timeout=60)
    path.write_bytes(shot.stdout)
    with Image.open(path) as image:
        return image.convert("RGB")


def rendered(image) -> bool:
    """The checkout button is on screen: the app has drawn, not the splash screen or the launcher."""
    small = image.resize((image.width // 6, image.height // 6))
    return sum(1 for p in small.getdata() if all(abs(a - b) < 14 for a, b in zip(p, CLAY))) > 1500


def status_bar(image):
    return image.crop((0, 0, image.width, round(image.height * 0.03)))


def same(a, b) -> bool:
    from PIL import ImageChops
    return a.size == b.size and ImageChops.difference(a, b).getbbox() is None


def wait_screen(name: str, seconds: int = 60, unlike: str | None = None, status: str | None = None) -> str:
    """Screenshots until the app has drawn, the screen holds still, and (given `unlike`) it has changed.

    Given `status`, the status bar must also match that shot's, and demo mode is
    set again while it does not."""
    from PIL import Image
    shots = OUT / "shots"
    before = Image.open(shots / unlike).convert("RGB") if unlike else None
    bar = status_bar(Image.open(shots / status).convert("RGB")) if status else None
    probe = OUT / "probe.png"
    previous = None
    deadline = time.time() + seconds
    demo_set = time.time()
    while time.time() < deadline:
        try:
            current = screenshot(probe)
        except OSError:  # a screencap cut short while the app is replaced
            previous = None
            time.sleep(0.5)
            continue
        if bar is not None and not same(bar, status_bar(current)) and time.time() > demo_set + 5:
            log("The status bar left demo mode; setting it again")
            demo_mode()
            demo_set = time.time()
        if rendered(current) and previous is not None and same(previous, current) \
                and (before is None or not same(before, current)) \
                and (bar is None or same(bar, status_bar(current))):
            probe.replace(shots / name)
            return name
        previous = current
        time.sleep(0.5)
    sys.exit(f"The screen for {name} did not settle in {seconds}s")


# ---- The session --------------------------------------------------------------------------------


def capture() -> dict:
    for tool in (ADB, EMULATOR, AVDMANAGER, f"{JAVA_HOME}/bin/java"):
        if not os.access(tool, os.X_OK):
            sys.exit(f"{tool} is needed")
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg is needed on PATH")
    os.environ.update({"JAVA_HOME": JAVA_HOME, "ANDROID_HOME": str(ANDROID_HOME),
                       "PATH": f"{ANDROID_HOME / 'platform-tools'}{os.pathsep}{os.environ['PATH']}"})
    free_space()
    if reachable(f"{BASE_URL}/control/state"):
        sys.exit(f"Port {PORT} is in use; stop what is on it")
    if SERIAL in run([ADB, "devices"]):
        sys.exit(f"{SERIAL} is already running; stop it first")

    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "shots").mkdir(parents=True)
    scratch = pathlib.Path(tempfile.mkdtemp(prefix="localaze-android-gif-"))
    app = scratch / "coffee-shop"
    shutil.copytree(TEMPLATE, app)
    (app / run_android()[0]).chmod(0o755)
    session = {"scratch": str(app)}
    daemons = gradle_daemons()

    server = subprocess.Popen([sys.executable, str(HERE / "demo_server.py"), "--port", str(PORT)],
                              stdout=open(scratch / "server.log", "w"), stderr=subprocess.STDOUT)
    emulator, running = None, []
    try:
        for _ in range(50):
            if reachable(f"{BASE_URL}/control/state"):
                break
            time.sleep(0.2)
        else:
            sys.exit("The demo server did not start")
        release("1.0.0")
        create_avd()
        emulator = boot(scratch)
        free_space()

        log("Adding the Gradle wrapper")
        add_wrapper(app, scratch)
        env = {"LOCALAZE_KEY": KEY}
        log("Generating from 1.0.0 (Gradle fetches localaze-generator 0.4.0)")
        session["generate_1"] = run(generate(), app, env=env)

        # 1. A wording fix reaches the app.
        log("Building, installing and launching (the first build resolves the dependencies; a few minutes)")
        first = Attached(run_android(), app)
        running.append(first)
        first.wait_for(r"^I/Localaze: on 1\.0\.0", 1500)
        free_space()
        demo_mode()
        session["shot_buy_now"] = wait_screen("01-buy-now.png")
        log("Releasing 1.0.1")
        release("1.0.1")
        first.wait_for(r"^I/Localaze: now on 1\.0\.1", 30)
        session["shot_pickup"] = wait_screen("02-order-for-pickup.png", unlike=session["shot_buy_now"],
                                             status=session["shot_buy_now"])

        # 2. A new parameter can't break it.
        log("Releasing 2.0.0")
        release("2.0.0")
        first.wait_for(r"refused", 30)
        first.wait_for(r"refused", 30, times=2)  # asked again, still on 1.0.1, still drawing
        session["shot_refused"] = wait_screen("03-still-1.0.1.png", status=session["shot_buy_now"])
        first.stop()
        session["run_1"] = first.output

        # 3. The compiler shows where.
        log("Generating from 2.0.0")
        session["generate_2"] = run(generate("2.0.0"), app, env=env)
        session["source_before"] = (app / SCREEN).read_text(encoding="utf-8")
        log("Compiling, refused by the Kotlin compiler")
        session["compile_failed"] = run(COMPILE, app, ok=False)
        source = session["source_before"]
        if source.count(CALL) != 1:
            sys.exit(f"{SCREEN} should have one {CALL!r}")
        session["source_after"] = source.replace(CALL, FIXED)
        (app / SCREEN).write_text(session["source_after"], encoding="utf-8")
        log("Building, installing and launching the fixed app")
        second = Attached(run_android(), app)
        running.append(second)
        second.wait_for(r"^I/Localaze: on 2\.0\.0", 600)
        session["shot_counter"] = wait_screen("04-counter.png", unlike=session["shot_refused"],
                                              status=session["shot_buy_now"])
        second.stop()
        session["run_2"] = second.output
    finally:
        for attached in running:
            attached.stop()
        if "--keep" not in sys.argv:
            log(f"Deleting {AVD}")
            delete_avd()
            if emulator:
                emulator.wait(30)
        for pid in gradle_daemons() - daemons:  # the session's own daemon, not one that was already running
            os.kill(pid, signal.SIGTERM)
        server.terminate()
        server.wait(10)
        (OUT / "probe.png").unlink(missing_ok=True)
        if "--keep" in sys.argv:
            log(f"Kept {app} and {AVD} ({SERIAL})")
        else:
            shutil.rmtree(scratch, ignore_errors=True)
    return session


# ---- What is drawn ------------------------------------------------------------------------------


def pick(output: str, scratch: str, *wanted: tuple[str, str]) -> list:
    """The first line matching each pattern, in order, with the scratch folder cut from paths."""
    # The folder is made under /var but resolves to /private/var, and the compiler
    # names files as file:// URLs.
    folders = {scratch, os.path.realpath(scratch)}
    folders |= {f.removeprefix("/private") for f in folders}
    for folder in sorted(folders, key=len, reverse=True):
        output = output.replace("file://" + folder + "/", "").replace(folder + "/", "")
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
    first = line_of(before, "fun HomeScreen")

    def file(source: str, **marks) -> dict:
        return {"kind": "file", "path": SCREEN, "source": source, "first": first, "last": first + 9, **marks}

    launch = shlex.join(run_android())
    regenerate = "LOCALAZE_KEY=… " + shlex.join(generate("2.0.0"))
    return {
        "name": "android-app",
        "language": "kotlin",
        # The emulator's display is square-cornered and its status bar sits near the
        # edges, so the screen is drawn with a Pixel's tighter corners, not an iPhone's.
        "device": {"kind": "phone", "label": "Your app, on the Android emulator", "corner": 20},
        "steps": [
            {"title": "A wording fix reaches the app", "events": [
                file(before, mark=[cta]),
                {"kind": "command", "text": launch},
                {"kind": "output", "lines": pick(s["run_1"], scratch, ("dim", r"^Installed on 1 device\.$"),
                                                 ("success", r"^BUILD SUCCESSFUL in "),
                                                 ("dim", r"^I/Localaze: on 1\.0\.0"))},
                {"kind": "screen", "image": "shots/" + s["shot_buy_now"]},
                {"kind": "comment", "text": '# in Localaze: checkout.cta "Buy now" → "Order for pickup", '
                                            'released as 1.0.1'},
                {"kind": "output", "lines": pick(s["run_1"], scratch, ("success", r"^I/Localaze: now on 1\.0\.1"))},
                {"kind": "screen", "image": "shots/" + s["shot_pickup"], "hold": 22},
            ]},
            {"title": "A new parameter can't break it", "events": [
                file(before, mark=[ready]),
                {"kind": "comment", "text": "# in Localaze: order.ready gains {$counter}, 2 parameters → 3, "
                                            "released as 2.0.0 (major)"},
                {"kind": "output", "lines": pick(s["run_1"], scratch, ("output", r"^W/Localaze: .*2\.0\.0.*refused"))},
                {"kind": "screen", "image": "shots/" + s["shot_refused"], "hold": 26},
            ]},
            {"title": "The compiler shows where", "events": [
                {"kind": "command", "text": regenerate},
                {"kind": "output", "lines": pick(s["generate_2"], scratch, ("output", r"^Generated .* from 2\.0\.0"))},
                {"kind": "command", "text": shlex.join(COMPILE)},
                {"kind": "output", "lines": pick(s["compile_failed"], scratch,
                                                 ("dim", r"^> Task :compileDebugKotlin FAILED"),
                                                 ("error", r"^e: .*No value passed for parameter 'counter'"),
                                                 ("error", r"^BUILD FAILED in ")), "hold": 18},
                file(before, error=[ready], hold=16),
                file(after, mark=[ready], hold=14),
                {"kind": "command", "text": launch},
                {"kind": "output", "lines": pick(s["run_2"], scratch, ("success", r"^BUILD SUCCESSFUL in "),
                                                 ("dim", r"^I/Localaze: on 2\.0\.0"))},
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
