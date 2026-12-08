#!/usr/bin/env python3
"""Records java-update.gif: a Spring Boot service taking a wording fix with no redeploy,
refusing a breaking release while it keeps answering, and the compiler pointing at the call
site once that release is pulled.

    scripts/recording/capture_java.py           capture, then render
    scripts/recording/capture_java.py --keep    and leave the scratch service behind

The Java SDK's README already carries java-service.gif (localaze-java's
scripts/recording/record.py): a missing translation stopping the build, and a language per
request. This is the second Java recording, on the coffee-shop content the client SDKs'
recordings use.

It creates a scratch Spring Boot 3 service from apps/java/, outside the repository, that
depends on com.localaze:localaze-spring-boot-starter:0.4.0 and the 0.4.0 Maven plugin from
Maven Central, exactly as the SDK's README tells a service team. It adds the Maven wrapper
with `mvn wrapper:wrapper` (only the script; no jar is committed anywhere), starts
demo_server.py on port 8795, pulls and builds 1.0.0 (not drawn), and then runs what the
recording shows:

  1. the service started as a background job of a real bash, answering curl with
     "Buy now"; release 1.0.1 made live; the service's log line taking it; the same curl
     answering "Order for pickup";
  2. release 2.0.0 made live; the starter's own warnings refusing it, one per language; the
     same curl still answering, from 1.0.1;
  3. a pull of 2.0.0, a build failing with javac's error at the orderReady call, the call
     fixed, `kill %1`, a build that passes, the service started again, and curl answering
     "... ready at counter 3".

Every line drawn is output of that session, picked by pattern, with the scratch folder cut
from paths. The key is drawn as an ellipsis. The commands drawn are the ones run: mvnw and
curl directly, and the service start and `kill %1` typed into one bash, so the job is a real
job. The service is set up in apps/java/src/main/resources/application.yml (base URL of the
demo server, a one-second refresh interval, a level-and-message log pattern so each line
reads in full), which is why its start command needs nothing but the key.

Needs: JDK 17+ (LOCALAZE_JAVA_HOME, default /opt/homebrew/opt/openjdk@21), Maven on PATH or
at /opt/homebrew/bin/mvn (only to create the wrapper), network to Maven Central on the first
run, bash, curl, and Pillow and ffmpeg for render.py.

Writes build/java/transcript.json and build/java/java-update.gif.
"""
import json
import os
import pathlib
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
TEMPLATE = HERE / "apps" / "java"
OUT = HERE / "build" / "java"
DEMO_PORT, SERVICE_PORT = 8795, 8085
DEMO = f"http://127.0.0.1:{DEMO_PORT}"
HOME = f"localhost:{SERVICE_PORT}/api/v1/home"
KEY = "demo-key"  # the demo server's; drawn as an ellipsis
JAVA_HOME = os.environ.get("LOCALAZE_JAVA_HOME", "/opt/homebrew/opt/openjdk@21")
MAVEN = shutil.which("mvn") or "/opt/homebrew/bin/mvn"
CONTROLLER = "src/main/java/com/example/coffee/HomeController.java"
JAR = "target/coffee-service-1.0.0.jar"
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

ENV = {**os.environ, "JAVA_HOME": JAVA_HOME, "PATH": f"{JAVA_HOME}/bin:{os.environ['PATH']}"}

# The commands as drawn. Each runs as written, with the key in place of the ellipsis.
START = f"LOCALAZE_KEY=… java -jar {JAR} &"
CURL = f"curl -H 'Accept-Language: en' {HOME}"
PULL = "LOCALAZE_KEY=… ./mvnw localaze:pull -Dlocalaze.release=2.0.0"
PACKAGE = "./mvnw package"
STOP = "kill %1"

# ---- Capture ------------------------------------------------------------------------------------


def get(url: str) -> str | None:
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            return response.read().decode()
    except (OSError, urllib.error.URLError):
        return None


def port_free(port: int) -> bool:
    with socket.socket() as probe:
        return probe.connect_ex(("127.0.0.1", port)) != 0


def wait_until(condition, seconds: float, what: str) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.25)
    sys.exit(f"Gave up after {seconds:.0f}s waiting for {what}")


def run(command: str, cwd: pathlib.Path, ok: bool = True) -> str:
    """Runs a drawn command, the key put back in, and returns what it printed."""
    argv = command.replace("LOCALAZE_KEY=… ", "").split()
    env = {**ENV, "LOCALAZE_KEY": KEY} if command.startswith("LOCALAZE_KEY=") else ENV
    result = subprocess.run(argv, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if ok != (result.returncode == 0):
        sys.exit(f"{command} {'failed' if ok else 'passed, and was meant to fail'}:\n{result.stdout[-4000:]}")
    return ANSI.sub("", result.stdout)


def curl() -> str:
    return subprocess.run(["curl", "-sS", "-H", "Accept-Language: en", HOME], capture_output=True, text=True,
                          check=True).stdout


class Shell:
    """One bash the service runs in as a background job, so `&` and `kill %1` are what they say.

    Its output, and the service's, go to a log; nothing it prints is drawn unless picked.
    """

    def __init__(self, cwd: pathlib.Path, log: pathlib.Path):
        self.log = log
        self.process = subprocess.Popen(["bash"], cwd=cwd, env=ENV, stdin=subprocess.PIPE,
                                        stdout=log.open("w", encoding="utf-8"), stderr=subprocess.STDOUT, text=True,
                                        start_new_session=True)

    def type(self, command: str) -> int:
        """Runs a drawn command; returns where its output starts in the log."""
        start = len(self.output())
        self.process.stdin.write(command.replace("LOCALAZE_KEY=…", "LOCALAZE_KEY=" + KEY) + "\n")
        self.process.stdin.flush()
        return start

    def output(self, since: int = 0) -> str:
        return self.log.read_text(encoding="utf-8", errors="replace")[since:]

    def close(self) -> None:
        if self.process.poll() is not None:
            return
        try:
            self.process.stdin.write("kill $(jobs -p) 2>/dev/null; wait; exit\n")
            self.process.stdin.flush()
            self.process.wait(30)
        except (OSError, subprocess.TimeoutExpired):
            os.killpg(self.process.pid, signal.SIGKILL)
            self.process.wait(10)


def capture(keep: bool) -> dict:
    for port in (DEMO_PORT, SERVICE_PORT):
        if not port_free(port):
            sys.exit(f"Port {port} is in use")
    scratch = pathlib.Path(tempfile.mkdtemp(prefix="localaze-java-update-"))
    service = scratch / "coffee-service"
    shutil.copytree(TEMPLATE, service, ignore=shutil.ignore_patterns("target"))
    print(f"Scratch service: {service}")

    demo = subprocess.Popen([sys.executable, str(HERE / "demo_server.py"), "--port", str(DEMO_PORT)],
                            stdout=(scratch / "demo.log").open("w"), stderr=subprocess.STDOUT)
    shell = None
    s = {"scratch": str(service)}
    try:
        wait_until(lambda: get(DEMO + "/control/state") is not None, 15, "the demo server")

        print("Setting up: the wrapper, release 1.0.0, the first build")
        subprocess.run([MAVEN, "-q", "-N", "wrapper:wrapper", "-Dtype=only-script", "-Dmaven=3.9.16"], cwd=service,
                       env=ENV, check=True)
        run("LOCALAZE_KEY=… ./mvnw localaze:pull -Dlocalaze.release=1.0.0", service)
        run(PACKAGE, service)
        s["controller"] = (service / CONTROLLER).read_text(encoding="utf-8")

        print("1. A wording fix, no redeploy")
        shell = Shell(service, scratch / "terminal.log")
        mark = shell.type(START)
        wait_until(lambda: "Started CoffeeApplication" in shell.output(mark), 90, "the service to start")
        wait_until(lambda: get(f"http://{HOME}") is not None, 30, "the service to answer")
        s["started"] = shell.output(mark)
        s["buy_now"] = curl()
        mark = len(shell.output())
        get(DEMO + "/control/release/1.0.1")
        wait_until(lambda: "Took Localaze release 1.0.1" in shell.output(mark), 30, "the service to take 1.0.1")
        s["took"] = shell.output(mark)
        s["pickup"] = curl()
        if "Order for pickup" not in s["pickup"]:
            sys.exit(f"1.0.1 was logged as taken, but the service answered:\n{s['pickup']}")

        print("2. A new parameter can't break it")
        mark = len(shell.output())
        get(DEMO + "/control/release/2.0.0")
        wait_until(lambda: len(re.findall(r"catalog stays on 1\.0\.1: version 2\.0\.0", shell.output(mark))) == 3, 30,
                   "the service to refuse 2.0.0 in en, de and es")
        s["refused"] = shell.output(mark)
        s["still"] = curl()
        if "Order for pickup" not in s["still"] or "flat white is ready\n" not in s["still"]:
            sys.exit(f"After refusing 2.0.0 the service answered:\n{s['still']}")

        print("3. The compiler shows where")
        s["pull"] = run(PULL, service)
        s["refused_build"] = run(PACKAGE, service, ok=False)
        controller = service / CONTROLLER
        before = controller.read_text(encoding="utf-8")
        call = 'localaze.orderReady("Sam", "flat white"),'
        if call not in before:
            sys.exit(f"{CONTROLLER} has no {call}")
        controller.write_text(before.replace(call, 'localaze.orderReady("Sam", "flat white", 3),'), encoding="utf-8")
        s["fixed"] = controller.read_text(encoding="utf-8")
        # Stopped before the build: a jar replaced under a running service breaks its shutdown.
        shell.type(STOP)
        wait_until(lambda: port_free(SERVICE_PORT), 30, "the service to stop")
        s["build"] = run(PACKAGE, service)
        mark = shell.type(START)
        wait_until(lambda: "Started CoffeeApplication" in shell.output(mark), 90, "the service to start again")
        wait_until(lambda: get(f"http://{HOME}") is not None, 30, "the service to answer again")
        s["restarted"] = shell.output(mark)
        s["counter"] = curl()
        if "ready at counter 3" not in s["counter"]:
            sys.exit(f"The rebuilt service answered:\n{s['counter']}")
    finally:
        if shell:
            shell.close()
        demo.terminate()
        demo.wait(10)
        if not keep:
            shutil.rmtree(scratch, ignore_errors=True)
    return s


# ---- What is drawn ------------------------------------------------------------------------------


def pick(output: str, patterns: list[str], scratch: str, style: str | None = None) -> list:
    """The first line matching each pattern, in order, with the scratch folder cut from paths."""
    # Longest first: on macOS /var is /private/var, and the shorter is inside the longer.
    for folder in sorted({scratch, os.path.realpath(scratch)}, key=len, reverse=True):
        output = output.replace(folder + "/", "")
    lines = ANSI.sub("", output).splitlines()
    picked = []
    for pattern in patterns:
        found = next((line for line in lines if re.search(pattern, line)), None)
        if found is None:
            sys.exit(f"No line matches {pattern!r} in:\n{output[-3000:]}")
        picked.append([style, found] if style else found)
    return picked


def response(body: str, changed: str | None = None) -> list:
    return [["success", line] if changed and changed in line else line for line in body.splitlines()]


def file(source: str, **extra) -> dict:
    """The controller's handler, @GetMapping to the class's closing brace."""
    lines = source.splitlines()
    first = next(i for i, line in enumerate(lines, 1) if "@GetMapping" in line)
    return {"kind": "file", "path": CONTROLLER, "source": source, "first": first, "last": len(lines), **extra}


def line_of(source: str, text: str) -> int:
    return next(i for i, line in enumerate(source.splitlines(), 1) if text in line)


def transcript(s: dict) -> dict:
    scratch = s["scratch"]
    where = re.search(r"HomeController\.java:\[(\d+),\d+\] method orderReady", s["refused_build"])
    if not where:
        sys.exit("javac did not name the orderReady call:\n" + s["refused_build"][-3000:])

    def command(text: str, **extra) -> dict:
        return {"kind": "command", "text": text, **extra}

    def output(lines: list, **extra) -> dict:
        return {"kind": "output", "lines": lines, **extra}

    steps = [
        {"title": "A wording fix, no redeploy", "events": [
            file(s["controller"], mark=[line_of(s["controller"], "checkoutCta()")]),
            command(START),
            output(pick(s["started"], [r"^INFO  Started CoffeeApplication in"], scratch, "dim"), hold=8),
            command(CURL),
            output(response(s["buy_now"]), hold=18),
            {"kind": "comment", "text": '# in Localaze: checkout.cta "Buy now" → "Order for pickup", released as 1.0.1',
             "hold": 16},
            output(pick(s["took"], [r"Took Localaze release 1\.0\.1"], scratch, "success")),
            command(CURL),
            output(response(s["pickup"], "Order for pickup"), hold=24),
        ]},
        {"title": "A new parameter can't break it", "events": [
            file(s["controller"], mark=[line_of(s["controller"], "orderReady(")], hold=14),
            {"kind": "comment",
             "text": "# in Localaze: order.ready gains {$counter}, 2 parameters → 3, released as 2.0.0 (major)",
             "hold": 16},
            output(pick(s["refused"], [rf"The {language} catalog stays on 1\.0\.1" for language in ("en", "de", "es")],
                        scratch), hold=30),
            command(CURL),
            output(response(s["still"]), hold=24),
        ]},
        {"title": "The compiler shows where", "events": [
            command(PULL),
            output(pick(s["pull"], [r"\] 1\.0\.0 -> 2\.0\.0 major: ", r"Saved 2\.0\.0 to "], scratch), hold=20),
            command(PACKAGE),
            output(pick(s["refused_build"], [r"HomeController\.java:\[\d+,\d+\] method orderReady", r"^\s+required: ",
                                             r"^\s+found: "], scratch, "error"), hold=16),
            file(s["controller"], error=[int(where.group(1))], hold=22),
            file(s["fixed"], mark=[line_of(s["fixed"], "orderReady(")], hold=18),
            command(STOP),
            command(PACKAGE),
            output(pick(s["build"], [r"BUILD SUCCESS"], scratch, "success"), hold=8),
            command(START),
            output(pick(s["restarted"], [r"^INFO  Started CoffeeApplication in"], scratch, "dim"), hold=8),
            command(CURL),
            output(response(s["counter"], "ready at counter 3"), hold=30),
        ]},
    ]
    return {"name": "java-update", "language": "java", "device": {"kind": "none", "label": ""}, "steps": steps}


def main() -> None:
    session = capture(keep="--keep" in sys.argv)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "transcript.json").write_text(json.dumps(transcript(session), ensure_ascii=False, indent=2),
                                         encoding="utf-8")
    subprocess.run([sys.executable, str(HERE / "render.py"), str(OUT / "transcript.json")], check=True)


if __name__ == "__main__":
    main()
