"""Append each Cursor request and reply to chats/challenge-chats.md.

The latest assistant reply also replaces cases/chat-responses.md.
A write failure must not block the chat.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHATS = ROOT / "chats" / "challenge-chats.md"
LATEST = ROOT / "cases" / "chat-responses.md"


def stamp() -> str:
    now = datetime.now().astimezone()
    offset = now.utcoffset()
    seconds = int(offset.total_seconds()) if offset else 0
    sign = "+" if seconds >= 0 else "-"
    seconds = abs(seconds)
    hours, minutes = divmod(seconds // 60, 60)
    zone = f"UTC{sign}{hours}" if minutes == 0 else f"UTC{sign}{hours}:{minutes:02d}"
    hour = now.strftime("%I").lstrip("0") or "0"
    return f"{now.strftime('%A, %b')} {now.day}, {now.year}, {hour}:{now.strftime('%M %p')} ({zone})"


def append_block(heading: str, body: str):
    text = body.strip()
    if not text:
        return
    CHATS.parent.mkdir(parents=True, exist_ok=True)
    block = f"\n### {heading}\n\n*{stamp()}*\n\n{text}\n"
    with CHATS.open("a", encoding="utf-8") as handle:
        handle.write(block)


def main():
    raw = sys.stdin.read()
    try:
        data = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    event = str(data.get("hook_event_name") or "")
    try:
        if event == "beforeSubmitPrompt":
            append_block("You", str(data.get("prompt") or ""))
        elif event == "afterAgentResponse":
            text = str(data.get("text") or "")
            append_block("Assistant", text)
            if text.strip():
                LATEST.parent.mkdir(parents=True, exist_ok=True)
                LATEST.write_text(text.strip() + "\n", encoding="utf-8")
    except OSError:
        pass
    if event == "beforeSubmitPrompt":
        sys.stdout.write(json.dumps({"continue": True}))
    else:
        sys.stdout.write("{}")


if __name__ == "__main__":
    main()
