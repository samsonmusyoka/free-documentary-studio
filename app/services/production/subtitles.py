import re
from pathlib import Path


def srt_timestamp(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, milliseconds = divmod(milliseconds, 3_600_000)
    minutes, milliseconds = divmod(milliseconds, 60_000)
    secs, milliseconds = divmod(milliseconds, 1000)
    return f"{hours:02}:{minutes:02}:{secs:02},{milliseconds:03}"


def ass_timestamp(seconds: float) -> str:
    centiseconds = max(0, round(seconds * 100))
    hours, centiseconds = divmod(centiseconds, 360_000)
    minutes, centiseconds = divmod(centiseconds, 6_000)
    secs, centiseconds = divmod(centiseconds, 100)
    return f"{hours}:{minutes:02}:{secs:02}.{centiseconds:02}"


def parse_srt(path: str | Path) -> list[dict]:
    text = Path(path).read_text(encoding="utf-8-sig")
    blocks = re.split(r"\n\s*\n", text.strip())
    cues = []
    for block in blocks:
        lines = block.splitlines()
        if len(lines) < 2:
            continue
        timing = lines[1] if lines[0].isdigit() else lines[0]
        content_index = 2 if lines[0].isdigit() else 1
        start_raw, end_raw = timing.split("-->", 1)
        parse = lambda value: sum(
            float(part) * multiplier
            for part, multiplier in zip(value.strip().replace(",", ".").split(":"), [3600, 60, 1])
        )
        cues.append(
            {
                "start": parse(start_raw),
                "end": parse(end_raw),
                "text": " ".join(lines[content_index:]).strip(),
            }
        )
    return cues


def _ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", "\\N")


def build_ass(
    path: str | Path,
    cues: list[dict],
    title: str,
    outro_title: str,
    total_duration: float,
    scene_titles: list[dict],
    width: int,
    height: int,
) -> Path:
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Subtitle,Arial,{max(24, round(height * 0.035))},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,2,1,2,{round(width * 0.08)},{round(width * 0.08)},{round(height * 0.07)},1
Style: LowerThird,Arial,{max(28, round(height * 0.042))},&H00FFFFFF,&H000000FF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,3,2,0,1,{round(width * 0.06)},{round(width * 0.06)},{round(height * 0.16)},1
Style: Title,Arial,{max(40, round(height * 0.065))},&H00FFFFFF,&H000000FF,&H00000000,&H70000000,-1,0,0,0,100,100,1,0,1,3,1,5,{round(width * 0.1)},{round(width * 0.1)},{round(height * 0.12)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    if title:
        events.append(
            f"Dialogue: 2,{ass_timestamp(0.3)},{ass_timestamp(2.7)},Title,,0,0,0,,{_ass_escape(title)}"
        )
    if outro_title and total_duration > 2:
        events.append(
            f"Dialogue: 2,{ass_timestamp(total_duration - 2.6)},"
            f"{ass_timestamp(total_duration - 0.3)},Title,,0,0,0,,{_ass_escape(outro_title)}"
        )
    for item in scene_titles:
        events.append(
            f"Dialogue: 1,{ass_timestamp(item['start'])},{ass_timestamp(item['end'])},"
            f"LowerThird,,0,0,0,,{_ass_escape(item['text'])}"
        )
    for cue in cues:
        events.append(
            f"Dialogue: 0,{ass_timestamp(cue['start'])},{ass_timestamp(cue['end'])},"
            f"Subtitle,,0,0,0,,{_ass_escape(cue['text'])}"
        )
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return output
