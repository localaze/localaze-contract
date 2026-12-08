#!/usr/bin/env python3
"""Draws an SDK recording, a GIF in the style of the others in assets/, from a captured session.

    scripts/recording/render.py build/flutter/transcript.json [out.gif]

A capture script (capture_<platform>.py beside this file) runs the session and
writes transcript.json beside the screenshots it took. This only draws it: the
steps as pills across the top, the source file and a terminal on the left, and
the app's real screen on the right. Every line and every screen comes from the
transcript; nothing is typed in here.

transcript.json:

    {"name": "flutter-app", "language": "dart",
     "device": {"kind": "phone" | "browser", "label": "...", "url": "localhost:5174"},
     "steps": [{"title": "...", "events": [...]}]}

A phone's screen is drawn with corners of radius 30, an iPhone's; "corner" in
"device" sets another, for a screen whose status bar sits closer to its edges.

Events, in order:

    {"kind": "file", "path": "lib/home.dart", "source": "<the whole file>",
     "first": 10, "last": 19, "mark": [14], "error": [14]}      at most 10 rows show
    {"kind": "screen", "image": "shots/01.png"}        relative to the transcript
    {"kind": "comment", "text": "# ..."}
    {"kind": "command", "text": "flutter run"}          typed out
    {"kind": "output", "lines": ["...", ["error", "..."], ["success", "..."]]}
    {"kind": "pause", "frames": 15}

Needs Pillow and ffmpeg.
"""
import json
import pathlib
import re
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ASSETS = HERE.parent.parent / "assets"

W, H = 1100, 619
FPS = 15
BG, PANEL, BORDER, RULE, DOTS = "#0c0a10", "#131018", "#26232b", "#1f1c25", "#292730"
TEXT, DIM, LINE_NO, COMMENT = "#edebf1", "#98959f", "#4b4852", "#716f77"
KEYWORD, CALL, STRING, NUMBER = "#e092da", "#71d8ff", "#97d589", "#ec817d"
GREEN, RED, VIOLET, VIOLET_DIM, PILL_ON = "#63c984", "#ef5f5b", "#b799f0", "#7a5a8b", "#272035"
MARK, MARK_ERROR = "#1e1a29", "#3a1a1f"

LEFT_X0, LEFT_X1 = 24, 760
EDITOR_Y0, EDITOR_Y1 = 62, 304
TERMINAL_Y0, TERMINAL_Y1 = 316, 600
DEVICE_X0, DEVICE_X1 = 780, 1080
DEVICE_Y0, DEVICE_Y1 = 86, 604
CODE_ROW, TERM_ROW = 19.4, 17.2
TERM_ROWS = int((TERMINAL_Y1 - TERMINAL_Y0 - 40) // TERM_ROW)
CODE_ROWS = int((EDITOR_Y1 - EDITOR_Y0 - 36) // CODE_ROW)

KEYWORDS = {
    "dart": "import class extends final const return new var void if else true false null required override "
            "static await async this super late",
    "swift": "import struct class var let func return some if else true false nil private static self in guard "
             "case enum",
    "kotlin": "package import class fun val var return if else true false null object private override when by "
              "data",
    "typescript": "import from export const let function return new if else true false null undefined await async "
                  "type interface",
    "java": "public private final class return new static package import void if null false true this record int",
}


def fonts():
    from PIL import ImageFont
    sans = ImageFont.truetype("/System/Library/Fonts/SFNS.ttf", 15)
    sans.set_variation_by_name("Regular")
    label = ImageFont.truetype("/System/Library/Fonts/SFNS.ttf", 13)
    label.set_variation_by_name("Regular")
    return {
        "sans": sans,
        "label": label,
        "code": ImageFont.truetype("/System/Library/Fonts/SFNSMono.ttf", 13),
        "term": ImageFont.truetype("/System/Library/Fonts/SFNSMono.ttf", 12),
        "small": ImageFont.truetype("/System/Library/Fonts/SFNSMono.ttf", 12),
        "digit": ImageFont.truetype("/System/Library/Fonts/SFNS.ttf", 11),
    }


def highlight(line: str, language: str) -> list[tuple[str, str]]:
    """Colour runs for one source line: enough to read as an editor, not a full lexer."""
    keywords = set(KEYWORDS[language].split())
    runs = []
    token = re.compile(r'//.*|"(?:\\.|[^"])*"|\'(?:\\.|[^\'])*\'|`[^`]*`|@\w+|\b\d+(?:\.\d+)?\b|\b\w+\b|.')
    for match in token.finditer(line):
        text = match.group(0)
        if text.startswith("//"):
            colour = COMMENT
        elif text[0] in "\"'`":
            colour = STRING
        elif text.startswith("@") or text in keywords:
            colour = KEYWORD
        elif text[0].isdigit():
            colour = NUMBER
        elif re.fullmatch(r"\w+", text) and re.match(r"\s*[(<]", line[match.end():match.end() + 2]) \
                and text[0].islower():
            colour = CALL
        else:
            colour = TEXT
        runs.append((text, colour))
    return runs


def fit(d, text: str, font, width: float) -> str:
    if d.textlength(text, font=font) <= width:
        return text
    while text and d.textlength(text + "…", font=font) > width:
        text = text[:-1]
    # End on a whole word when one is near, so the cut line still reads.
    head = text.rstrip()
    if " " in head[-24:]:
        head = head.rsplit(" ", 1)[0].rstrip()
    return head + "…"


class Screens:
    """Each screenshot scaled once to the device pane, with rounded corners."""

    def __init__(self, root: pathlib.Path, kind: str, corner: int = 30):
        self.root, self.kind, self.corner, self.cache = root, kind, corner, {}

    def area(self, image) -> tuple[int, int, int, int]:
        top = DEVICE_Y0 + (14 if self.kind == "phone" else 40)
        bottom = DEVICE_Y1 - 14 if self.kind == "phone" else DEVICE_Y1 - 2
        height = bottom - top
        width = round(height * image.width / image.height)
        x0 = round((DEVICE_X0 + DEVICE_X1 - width) / 2)
        return x0, top, x0 + width, bottom

    def get(self, name: str):
        if name not in self.cache:
            from PIL import Image, ImageDraw
            image = Image.open(self.root / name).convert("RGB")
            x0, y0, x1, y1 = self.area(image)
            scaled = image.resize((x1 - x0, y1 - y0), Image.LANCZOS)
            mask = Image.new("L", scaled.size, 0)
            radius = self.corner if self.kind == "phone" else 0
            corners = (False, False, True, True) if self.kind == "browser" else None
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, scaled.width - 1, scaled.height - 1), radius=radius or 8,
                                                   fill=255, corners=corners)
            self.cache[name] = (scaled, mask, (x0, y0, x1, y1))
        return self.cache[name]


def draw_device(image, d, state: dict, f: dict, screens: Screens, device: dict) -> None:
    d.text(((DEVICE_X0 + DEVICE_X1) / 2, 74), device["label"], font=f["label"], anchor="mm", fill=DIM)
    if not state.get("screen"):
        return
    scaled, mask, (x0, y0, x1, y1) = screens.get(state["screen"])
    if device["kind"] == "phone":
        d.rounded_rectangle((x0 - 9, y0 - 9, x1 + 9, y1 + 9), radius=screens.corner + 9, fill="#1b1820", outline="#34303c", width=2)
    else:
        d.rounded_rectangle((x0 - 1, y0 - 31, x1 + 1, y1 + 1), radius=9, fill=PANEL, outline=BORDER)
        for i in range(3):
            cx = x0 + 14 + i * 13
            d.ellipse((cx - 4, y0 - 20, cx + 4, y0 - 12), fill=DOTS)
        d.rounded_rectangle((x0 + 58, y0 - 24, x1 - 10, y0 - 8), radius=8, fill="#1d1a23")
        d.text((x0 + 68, y0 - 16), device.get("url", ""), font=f["small"], anchor="lm", fill=DIM)
    previous = state.get("previous")
    if previous and state.get("fade", 1) < 1:
        from PIL import Image
        before = screens.get(previous)[0]
        if before.size == scaled.size:
            scaled = Image.blend(before, scaled, state["fade"])
    image.paste(scaled, (x0, y0), mask)


def draw_frame(state: dict, steps: list[dict], f: dict, wordmark, screens: Screens, transcript: dict):
    from PIL import Image, ImageDraw
    image = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(image)
    image.paste(wordmark, (0, 0))

    # The step pills, centred in the space right of the wordmark.
    widths = [d.textlength(step["title"], font=f["sans"]) + 54 for step in steps]
    x = 130 + (W - 130 - (sum(widths) + 10 * (len(widths) - 1))) / 2
    for index, (step, width) in enumerate(zip(steps, widths)):
        active, done = index == state["step"], index < state["step"]
        d.rounded_rectangle((x, 12, x + width, 43), radius=15.5, fill=PILL_ON if active else BG,
                            outline="#9c81ce" if active else BORDER)
        d.ellipse((x + 13, 18.5, x + 31, 36.5), fill=VIOLET if active else VIOLET_DIM if done else "#2a2731")
        d.text((x + 22, 27.5), str(index + 1), font=f["digit"], anchor="mm",
               fill="#1a1522" if active else TEXT if done else DIM)
        d.text((x + 40, 27.5), step["title"], font=f["sans"], anchor="lm", fill=TEXT if active else DIM)
        x += width + 10

    def panel(y0, y1, title):
        d.rounded_rectangle((LEFT_X0, y0, LEFT_X1, y1), radius=8, fill=PANEL, outline=BORDER)
        d.line((LEFT_X0 + 1, y0 + 29, LEFT_X1 - 1, y0 + 29), fill=RULE)
        for i in range(3):
            cx = LEFT_X0 + 15 + i * 15
            d.ellipse((cx - 4.5, y0 + 10, cx + 4.5, y0 + 19), fill=DOTS)
        d.text((LEFT_X0 + 64, y0 + 14.5), title, font=f["small"], anchor="lm", fill=DIM)

    # The editor.
    file = state.get("file")
    panel(EDITOR_Y0, EDITOR_Y1, file["path"] if file else "")
    if file:
        source = file["source"].splitlines()
        for row, number in enumerate(range(file["first"], min(file["last"], file["first"] + CODE_ROWS - 1) + 1)):
            y = EDITOR_Y0 + 46 + row * CODE_ROW
            if number in file.get("error", []):
                d.rectangle((LEFT_X0 + 1, y - CODE_ROW / 2, LEFT_X1 - 1, y + CODE_ROW / 2), fill=MARK_ERROR)
                d.rectangle((LEFT_X0 + 1, y - CODE_ROW / 2, LEFT_X0 + 3, y + CODE_ROW / 2), fill=RED)
            elif number in file.get("mark", []):
                d.rectangle((LEFT_X0 + 1, y - CODE_ROW / 2, LEFT_X1 - 1, y + CODE_ROW / 2), fill=MARK)
                d.rectangle((LEFT_X0 + 1, y - CODE_ROW / 2, LEFT_X0 + 3, y + CODE_ROW / 2), fill=VIOLET)
            d.text((LEFT_X0 + 39, y), str(number), font=f["code"], anchor="rm", fill=LINE_NO)
            cx = LEFT_X0 + 52
            line = source[number - 1] if number <= len(source) else ""
            for text, colour in highlight(line, transcript["language"]):
                if cx > LEFT_X1 - 20:
                    break
                d.text((cx, y), text, font=f["code"], anchor="lm", fill=colour)
                cx += d.textlength(text, font=f["code"])

    # The terminal: the last rows that fit, as a terminal scrolls.
    panel(TERMINAL_Y0, TERMINAL_Y1, "Terminal")
    width = LEFT_X1 - LEFT_X0 - 30
    for row, (kind, text) in enumerate(state["terminal"][-TERM_ROWS:]):
        y = TERMINAL_Y0 + 44 + row * TERM_ROW
        if kind == "command":
            d.text((LEFT_X0 + 14, y), "$", font=f["term"], anchor="lm", fill=GREEN)
            offset = d.textlength("$ ", font=f["term"])
            d.text((LEFT_X0 + 14 + offset, y), fit(d, text, f["term"], width - offset), font=f["term"], anchor="lm",
                   fill=TEXT)
        else:
            colour = {"comment": COMMENT, "error": RED, "success": GREEN, "dim": DIM}.get(kind, "#c3c1c7")
            d.text((LEFT_X0 + 14, y), fit(d, text, f["term"], width), font=f["term"], anchor="lm", fill=colour)

    if transcript["device"]["kind"] != "none":
        draw_device(image, d, state, f, screens, transcript["device"])
    return image


def line_of(value) -> tuple[str, str]:
    return ("output", value) if isinstance(value, str) else (value[0], value[1])


def frames(steps: list[dict]):
    """Every frame, in order: each command typed, its output, a pause."""
    state = {"step": 0, "file": None, "screen": None, "terminal": []}
    for index, step in enumerate(steps):
        state = dict(state, step=index, terminal=[])
        yield from [dict(state)] * 8
        for event in step["events"]:
            kind = event["kind"]
            if kind == "file":
                state["file"] = event
                yield from [dict(state)] * event.get("hold", 10)
            elif kind == "screen":
                previous = state["screen"]
                state["screen"] = event["image"]
                if previous and previous != event["image"]:
                    for fade in (0.25, 0.5, 0.75):
                        yield dict(state, previous=previous, fade=fade)
                yield from [dict(state)] * event.get("hold", 14)
            elif kind == "comment":
                state["terminal"] = state["terminal"] + [("comment", event["text"])]
                yield from [dict(state)] * event.get("hold", 12)
            elif kind == "command":
                text = event["text"]
                for typed in range(4, len(text) + 4, 4):
                    yield dict(state, terminal=state["terminal"] + [("command", text[:typed])])
                state["terminal"] = state["terminal"] + [("command", text)]
                yield from [dict(state)] * event.get("hold", 5)
            elif kind == "output":
                state["terminal"] = state["terminal"] + [line_of(line) for line in event["lines"]]
                yield from [dict(state)] * event.get("hold", 14)
            elif kind == "pause":
                yield from [dict(state)] * event["frames"]
            else:
                sys.exit(f"Unknown event kind {kind!r}")
        yield from [dict(state)] * 30


def render(transcript_path: pathlib.Path, gif: pathlib.Path) -> None:
    from PIL import Image
    global LEFT_X0, LEFT_X1
    transcript = json.loads(transcript_path.read_text(encoding="utf-8"))
    steps = transcript["steps"]
    if transcript["device"]["kind"] == "none":
        LEFT_X0, LEFT_X1 = 107, 993  # where java-service.gif has them
    f = fonts()
    wordmark = Image.open(ASSETS / "type-safety.gif").convert("RGB").crop((0, 0, 130, 56))
    screens = Screens(transcript_path.parent, transcript["device"]["kind"], transcript["device"].get("corner", 30))
    frames_dir = transcript_path.parent / "frames"
    shutil.rmtree(frames_dir, ignore_errors=True)
    frames_dir.mkdir(parents=True)
    count = 0
    for count, state in enumerate(frames(steps), start=1):
        draw_frame(state, steps, f, wordmark, screens, transcript).save(frames_dir / f"{count:04d}.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", str(frames_dir / "%04d.png"),
                    "-vf", "split[a][b];[a]palettegen=max_colors=160:stats_mode=full[p];"
                           "[b][p]paletteuse=dither=none:diff_mode=rectangle",
                    "-loop", "0", str(gif)], check=True)
    print(f"{gif}: {count} frames, {count / FPS:.1f}s, {gif.stat().st_size // 1024} KB")


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    transcript = pathlib.Path(sys.argv[1]).resolve()
    name = json.loads(transcript.read_text(encoding="utf-8"))["name"]
    gif = pathlib.Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else transcript.parent / f"{name}.gif"
    render(transcript, gif)


if __name__ == "__main__":
    main()
