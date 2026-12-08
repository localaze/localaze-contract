#!/usr/bin/env python3
"""Records the web SDK's README animation, web-app.gif, from a real session.

    scripts/recording/capture_web.py             capture, then render
    scripts/recording/capture_web.py --render    render again from the last capture

A Coffee shop page, a Vite and TypeScript app with no framework, the README's
"Use in a web page" path, is made in a scratch folder from apps/web/ and depends
on @localaze/web, @localaze/core and @localaze/generator 0.4.0 from npm. The
session runs against demo_server.py, which stands in for Localaze:

  1. the page is built and served; checkout.cta is released reworded as 1.0.1,
     and the open page takes it within seconds, without a reload;
  2. order.ready gains {$counter} and is released as 2.0.0, a major: the page
     refuses it and keeps working;
  3. the app team generates from 2.0.0, the TypeScript compiler fails at the
     orderReady call site, the call gets its counter, and the build passes.

Every line drawn is output of that session: the generator's, npm's and Vite's,
the compiler's, and what the page logged in the browser console (lines starting
[localaze]). The compiler runs in a pseudo-terminal, so its output is what a
developer's terminal shows. The scratch folder is cut from paths and the key is
drawn as an ellipsis. Releases are made on the demo server's control endpoint,
standing for pressing Release in the web app; the # lines say so.

Needs Node 22+ and npm with access to registry.npmjs.org, Python Playwright and
its Chromium (python3 -m playwright install chromium), Pillow and ffmpeg.
Ports 8794 (the read API) and 5174 (the page) must be free.
Writes build/web/transcript.json, build/web/shots/*.png and build/web/web-app.gif.
"""
import json
import os
import pathlib
import pty
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "build" / "web"
TEMPLATE = HERE / "apps" / "web"
API_PORT, APP_PORT = 8794, 5174
API = f"http://127.0.0.1:{API_PORT}"
APP = f"http://localhost:{APP_PORT}/"
KEY = "demo-key"  # the demo server's; drawn as an ellipsis
SDK_VERSION = "0.4.0"
SCREEN = "src/screen.ts"

GENERATE = ["npx", "localaze-generate", "--version", "2.0.0", "--base-url", API]
TYPECHECK = ["npx", "tsc", "--noEmit"]
LAUNCH = "npm run build && npm run preview"

# ---- Processes ----------------------------------------------------------------------------------


def reachable(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2):
            return True
    except OSError:
        return False


def listening(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def get(url: str) -> str:
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.read().decode()


def until(condition, seconds: float, what: str) -> None:
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            sys.exit(f"{what} did not happen in {seconds:.0f}s")
        time.sleep(0.2)


def run(command: list[str], cwd: pathlib.Path, env: dict | None = None, ok: bool = True) -> str:
    result = subprocess.run(command, cwd=cwd, env={**os.environ, **(env or {})}, capture_output=True, text=True)
    output = result.stdout + result.stderr
    if ok != (result.returncode == 0):
        sys.exit(f"{' '.join(command)} {'failed' if ok else 'passed, and was meant to fail'}:\n{output[-4000:]}")
    return output


def run_in_terminal(command: list[str], cwd: pathlib.Path, ok: bool = True) -> str:
    """Runs a command on a pseudo-terminal, as typed into one, and returns what it printed."""
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(cwd)
        os.execvp(command[0], command)
    chunks = []
    while True:
        try:
            chunk = os.read(fd, 65536)
        except OSError:  # the other side closed
            break
        if not chunk:
            break
        chunks.append(chunk)
    os.close(fd)
    code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
    # What the terminal ends up showing: a carriage return or a move to column 1
    # (npx's spinner) starts the row again, and colours are dropped.
    rows = b"".join(chunks).decode(errors="replace").replace("\r\n", "\n").split("\n")
    rows = [re.split(r"\r|\x1b\[1G", row)[-1] for row in rows]
    output = "\n".join(re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", row) for row in rows)
    if ok != (code == 0):
        sys.exit(f"{' '.join(command)} {'failed' if ok else 'passed, and was meant to fail'}:\n{output[-4000:]}")
    return output


class Background:
    """A process in its own group, with its output in a file, stopped with everything it started."""

    def __init__(self, command: list[str], cwd: pathlib.Path, log: pathlib.Path):
        self.log = log
        self.file = open(log, "w", encoding="utf-8")
        self.process = subprocess.Popen(command, cwd=cwd, stdout=self.file, stderr=subprocess.STDOUT,
                                        start_new_session=True)

    def output(self) -> str:
        return self.log.read_text(encoding="utf-8", errors="replace")

    def running(self) -> bool:
        return self.process.poll() is None

    def stop(self) -> None:
        if self.running():
            try:
                os.killpg(self.process.pid, signal.SIGTERM)
                self.process.wait(10)
            except subprocess.TimeoutExpired:
                os.killpg(self.process.pid, signal.SIGKILL)
                self.process.wait(5)
            except ProcessLookupError:
                pass
        self.file.close()


def launch(app: pathlib.Path, log: pathlib.Path, started: list) -> Background:
    """Builds the page and serves the build, as the drawn command does."""
    preview = Background(["sh", "-c", LAUNCH], app, log)
    started.append(preview)
    until(lambda: "Local:" in preview.output() or not preview.running(), 120, "The preview server starting")
    if not preview.running():
        sys.exit(f"{LAUNCH} stopped:\n{preview.output()[-4000:]}")
    until(lambda: reachable(APP), 30, f"{APP} answering")
    return preview


# ---- Capture ------------------------------------------------------------------------------------


def capture() -> dict:
    from playwright.sync_api import sync_playwright

    for port in (API_PORT, APP_PORT):
        if listening(port):
            sys.exit(f"Port {port} is in use")
    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "shots").mkdir(parents=True)

    scratch = pathlib.Path(tempfile.mkdtemp(prefix="localaze-web-gif-"))
    app = scratch / "coffee-shop"
    shutil.copytree(TEMPLATE, app)
    session: dict = {"scratch": str(app), "console": []}
    started: list[Background] = []
    playwright = browser = None
    try:
        print(f"Demo read API on {API}")
        api = Background([sys.executable, str(HERE / "demo_server.py"), "--port", str(API_PORT)], HERE,
                         OUT / "demo_server.log")
        started.append(api)
        until(lambda: reachable(API + "/control/state"), 20, "The demo server starting")

        print(f"Installing @localaze/* {SDK_VERSION} from npm in {app}")
        run(["npm", "install", "--no-audit", "--no-fund"], app)
        for package in ("core", "web", "generator"):
            manifest = json.loads((app / "node_modules" / "@localaze" / package / "package.json").read_text())
            if manifest["version"] != SDK_VERSION:
                sys.exit(f"@localaze/{package} is {manifest['version']}, not {SDK_VERSION}")

        print("Generating from 1.0.0")
        run(["npx", "localaze-generate", "--version", "1.0.0", "--base-url", API], app, {"LOCALAZE_KEY": KEY})
        session["source"] = (app / SCREEN).read_text(encoding="utf-8")

        print("Building and serving the page")
        preview = launch(app, scratch / "preview-1.log", started)
        session["launch"] = preview.output()

        playwright = sync_playwright().start()
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                      locale="en-US")
        page = context.new_page()
        page.on("console", lambda message: session["console"].append(message.text))

        def text(element: str) -> str:
            return page.evaluate(f"document.getElementById({element!r}).textContent")

        def shot(name: str) -> str:
            page.screenshot(path=OUT / "shots" / name)
            return f"shots/{name}"

        def logged(*words: str):
            return lambda message: message.text.startswith("[localaze]") and all(w in message.text for w in words)

        def checked():
            return page.expect_response(lambda response: "/api/v1/read/version" in response.url, timeout=20000)

        with checked():
            page.goto(APP)
        page.wait_for_function("document.getElementById('checkout').textContent === 'Buy now'")
        session["shot_buy_now"] = shot("01-buy-now.png")

        print("Releasing 1.0.1")
        with page.expect_console_message(logged("1.0.1"), timeout=20000) as message:
            get(API + "/control/release/1.0.1")
        session["took_patch"] = message.value.text
        page.wait_for_function("document.getElementById('checkout').textContent === 'Order for pickup'")
        session["shot_patch"] = shot("02-order-for-pickup.png")

        print("Releasing 2.0.0")
        with page.expect_console_message(logged("2.0.0"), timeout=20000) as message:
            get(API + "/control/release/2.0.0")
        session["refused_major"] = message.value.text
        with checked():  # and the next check, still standing
            pass
        if (text("checkout"), text("ready")) != ("Order for pickup", "Sam, your flat white is ready"):
            sys.exit(f"After 2.0.0 the page shows {text('checkout')!r} and {text('ready')!r}")
        session["shot_major"] = shot("03-major-refused.png")

        preview.stop()
        print("Generating from 2.0.0")
        session["generate"] = run(GENERATE, app, {"LOCALAZE_KEY": KEY})
        print("Type checking, refused")
        session["typecheck"] = run_in_terminal(TYPECHECK, app, ok=False)
        session["source_broken"] = (app / SCREEN).read_text(encoding="utf-8")

        call = "t.orderReady({ name: 'Sam', drink: 'flat white' })"
        if call not in session["source_broken"]:
            sys.exit(f"{SCREEN} has no {call}")
        (app / SCREEN).write_text(session["source_broken"].replace(
            call, "t.orderReady({ name: 'Sam', drink: 'flat white', counter: 3 })"), encoding="utf-8")
        session["source_fixed"] = (app / SCREEN).read_text(encoding="utf-8")

        print("Building and serving again")
        preview = launch(app, scratch / "preview-2.log", started)
        session["relaunch"] = preview.output()
        page.reload()
        page.wait_for_function("document.getElementById('ready').textContent.endsWith('at counter 3')")
        session["final_ready"] = text("ready")
        session["shot_fixed"] = shot("04-counter.png")
    finally:
        if browser is not None:
            browser.close()
        if playwright is not None:
            playwright.stop()
        for process in reversed(started):
            process.stop()
        shutil.rmtree(scratch, ignore_errors=True)
    (OUT / "console.log").write_text("\n".join(session["console"]) + "\n", encoding="utf-8")
    return session


# ---- What is drawn ------------------------------------------------------------------------------


def pick(output: str, patterns: list[str], scratch: str) -> list[str]:
    """The first line matching each pattern, in order, with the scratch folder cut from paths."""
    for folder in sorted({scratch, os.path.realpath(scratch)}, key=len, reverse=True):
        output = output.replace(folder + "/", "")
    lines = output.splitlines()
    picked = []
    for pattern in patterns:
        found = next((line.rstrip() for line in lines if re.search(pattern, line)), None)
        if found is None:
            sys.exit(f"No line matches {pattern!r} in:\n{output[-3000:]}")
        picked.append(found)
    return picked


def line_of(source: str, needle: str) -> int:
    return next(number for number, line in enumerate(source.splitlines(), start=1) if needle in line)


def transcript(s: dict) -> dict:
    scratch = s["scratch"]
    source, broken, fixed = s["source"], s["source_broken"], s["source_fixed"]
    # From the import to the end of draw(): the call sites, and where their types come from.
    draw = line_of(source, "export function draw")
    end = next(n for n, line in enumerate(source.splitlines(), start=1) if n > draw and line == "}")
    window = {"kind": "file", "path": SCREEN, "first": 1, "last": end}
    cta, ready = line_of(source, "t.checkoutCta"), line_of(source, "t.orderReady(")

    launched = pick(s["launch"], [r"^> tsc --noEmit && vite build", r"✓ built in", r"Local:"], scratch)
    relaunched = pick(s["relaunch"], [r"^> tsc --noEmit && vite build", r"✓ built in", r"Local:"], scratch)
    compiler = pick(s["typecheck"], [rf"^{re.escape(SCREEN)}:\d+:\d+ - error TS", r"^\s+Property 'counter' is missing",
                                     r"^Found 1 error"], scratch)
    error_line = int(re.match(rf"{re.escape(SCREEN)}:(\d+):", compiler[0]).group(1))
    if error_line != ready:
        sys.exit(f"The compiler points at line {error_line}, not the orderReady call on {ready}")

    generate = " ".join(["LOCALAZE_KEY=…", *GENERATE])
    return {
        "name": "web-app",
        "language": "typescript",
        "device": {"kind": "browser", "label": "Your app, in the browser", "url": f"localhost:{APP_PORT}"},
        "steps": [
            {"title": "A wording fix reaches the app", "events": [
                dict(window, source=source, mark=[cta]),
                {"kind": "command", "text": LAUNCH},
                {"kind": "output", "lines": [launched[0], ["success", launched[1]], launched[2]]},
                {"kind": "screen", "image": s["shot_buy_now"]},
                {"kind": "comment", "text": '# in Localaze: checkout.cta "Buy now" → "Order for pickup", released as 1.0.1'},
                {"kind": "output", "lines": [["success", s["took_patch"]]]},
                {"kind": "screen", "image": s["shot_patch"], "hold": 18},
            ]},
            {"title": "A new parameter can't break it", "events": [
                dict(window, source=source, mark=[ready]),
                {"kind": "comment",
                 "text": "# in Localaze: order.ready gains {$counter}, 2 parameters → 3, released as 2.0.0 (major)"},
                {"kind": "output", "lines": [s["refused_major"]], "hold": 18},
                {"kind": "screen", "image": s["shot_major"], "hold": 18},
            ]},
            {"title": "The compiler shows where", "events": [
                {"kind": "command", "text": generate},
                {"kind": "output", "lines": pick(s["generate"], [r"^Generated "], scratch)},
                {"kind": "command", "text": " ".join(TYPECHECK)},
                {"kind": "output", "lines": [["error", compiler[0]], ["error", compiler[1]], compiler[2]],
                 "hold": 20},
                dict(window, source=broken, error=[error_line], hold=18),
                dict(window, source=fixed, mark=[line_of(fixed, "counter: 3")], hold=14),
                {"kind": "command", "text": LAUNCH},
                {"kind": "output", "lines": [relaunched[0], ["success", relaunched[1]], relaunched[2]]},
                {"kind": "screen", "image": s["shot_fixed"], "hold": 20},
            ]},
        ],
    }


def main() -> None:
    if "--render" not in sys.argv:
        session = capture()
        (OUT / "session.json").write_text(json.dumps(session, ensure_ascii=False, indent=2), encoding="utf-8")
        (OUT / "transcript.json").write_text(json.dumps(transcript(session), ensure_ascii=False, indent=2),
                                             encoding="utf-8")
        print(f"1.0.1: {session['took_patch']}\n2.0.0: {session['refused_major']}")
    subprocess.run([sys.executable, str(HERE / "render.py"), str(OUT / "transcript.json")], check=True)


if __name__ == "__main__":
    main()
