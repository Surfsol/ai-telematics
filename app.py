import csv
import io
import json
import os
import re
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

SUPPORTED = {".csv", ".json", ".jsonl", ".log"}
APP_DIR = Path(__file__).resolve().parent
CATALOG = APP_DIR / "table-descriptions.md"
MERGED_DIR = APP_DIR / "merged tables"
CASES_DIR = APP_DIR / "cases"

_CASE_DRAFT_JS = r"""
export default function (component) {
  const { data, setTriggerValue } = component
  const storageKey = "ai-telematics.case-draft"

  const control = (key) => {
    const root = document.querySelector(".st-key-" + key)
    if (!root) return null
    return root.querySelector("textarea, input:not([type=checkbox])")
  }

  const readRaw = () => {
    try {
      return JSON.parse(localStorage.getItem(storageKey) || "null")
    } catch (error) {
      return null
    }
  }

  const emptyStore = () => ({ active: "", cases: {} })

  const readStore = () => {
    const raw = readRaw()
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return emptyStore()
    if (raw.cases && typeof raw.cases === "object" && !Array.isArray(raw.cases)) {
      return {
        active: typeof raw.active === "string" ? raw.active : "",
        cases: raw.cases,
      }
    }
    const folder = typeof raw.folder === "string" ? raw.folder : ""
    const store = emptyStore()
    store.active = folder
    store.cases[folder] = {
      folder,
      name: typeof raw.name === "string" ? raw.name : "",
      issue: typeof raw.issue === "string" ? raw.issue : "",
      theories: Array.isArray(raw.theories) ? raw.theories : [],
    }
    localStorage.setItem(storageKey, JSON.stringify(store))
    return store
  }

  const writeStore = (store) => {
    localStorage.setItem(storageKey, JSON.stringify(store))
  }

  const storedDraft = (store, folder) => {
    if (!Object.prototype.hasOwnProperty.call(store.cases, folder)) return null
    const draft = store.cases[folder]
    if (!draft || typeof draft !== "object" || Array.isArray(draft)) return null
    return draft
  }

  const widgetText = (key) => {
    const root = document.querySelector(".st-key-" + key)
    if (!root) return null
    const area = root.querySelector("textarea")
    if (area) return area.value
    const combo = root.querySelector("[role=combobox]")
    if (combo) {
      const typed = combo.querySelector("input")
      return ((typed && typed.value) || combo.textContent || "").replace(/\s+/g, " ").trim()
    }
    const field = root.querySelector("input:not([type=checkbox]):not([type=radio])")
    if (field) return field.value
    return null
  }

  const readIndexed = (ready, build) => {
    const rows = []
    for (let index = 0; index < 1000; index += 1) {
      if (!ready(index)) return rows.length ? rows : null
      rows.push(build(index))
    }
    return rows
  }

  const theoryOutcome = (index) => {
    const root = document.querySelector(".st-key-outcome_" + index)
    if (!root) return null
    const checked = root.querySelector("input[type=radio]:checked")
    if (!checked) return "Open"
    const label = checked.closest("label") || checked.parentElement
    return ((label && label.textContent) || "Open").trim()
  }

  const readTheories = () => readIndexed(
    (index) => control("theory_" + index) || control("proves_" + index) || control("disproves_" + index)
      || document.querySelector(".st-key-outcome_" + index),
    (index) => {
      const text = control("theory_" + index)
      const proves = control("proves_" + index)
      const disproves = control("disproves_" + index)
      return {
        text: text ? text.value : "",
        proves: proves ? proves.value : "",
        disproves: disproves ? disproves.value : "",
        outcome: theoryOutcome(index) || "Open",
      }
    },
  )

  const splitLines = (text) => text.split(/\r?\n/).map((line) => line.trim().replace(/^\d+\.\s*/, "")).filter((line) => line)

  const readSteps = () => {
    const text = widgetText("steps_text")
    if (text === null) return null
    return splitLines(text)
  }

  const readMentioned = () => {
    const text = widgetText("mentioned_text")
    if (text === null) return null
    return splitLines(text).map((line) => {
      const splitAt = line.includes(" — ") ? " — " : (line.includes(" :: ") ? " :: " : "")
      if (!splitAt) return { name: line, note: "" }
      const parts = line.split(splitAt)
      return { name: (parts.shift() || "").trim(), note: parts.join(splitAt).trim() }
    }).filter((row) => row.name)
  }

  const readFailures = () => readIndexed(
    (index) => widgetText("failure_" + index) !== null,
    (index) => ({
      text: widgetText("failure_" + index) || "",
      status: widgetText("failure_status_" + index) || "",
    }),
  )

  const readAsk = () => readIndexed(
    (index) => widgetText("ask_" + index) !== null,
    (index) => widgetText("ask_" + index) || "",
  )

  const writeFromDom = () => {
    const name = control("case_name")
    const issue = control("customer_issue")
    const requirements = widgetText("requirements")
    const analysisText = widgetText("analysis_text")
    const theories = readTheories()
    if (!name && !issue && requirements === null && analysisText === null && !theories) return
    const folder = window.__caseDraftFolder || ""
    const store = readStore()
    const previous = store.cases[folder] || {}
    store.cases[folder] = {
      folder,
      name: name ? name.value : "",
      issue: issue ? issue.value : "",
      requirements: requirements === null ? (previous.requirements || "") : requirements,
      analysis_text: analysisText === null ? (previous.analysis_text || "") : analysisText,
      steps: readSteps() || previous.steps || [],
      mentioned: readMentioned() || previous.mentioned || [],
      failures: (readFailures() || previous.failures || []).map((row, index) => ({
        text: row.text || "",
        status: row.status || ((previous.failures || [])[index] || {}).status || "No record",
      })),
      ask: readAsk() || previous.ask || [],
      theories: theories || previous.theories || [],
    }
    store.active = folder
    writeStore(store)
  }

  const fieldKey = (target) => {
    const box = target && target.closest && target.closest("[class*='st-key-']")
    if (!box) return ""
    for (const cls of box.classList) {
      if (cls.startsWith("st-key-")) return cls.slice("st-key-".length)
    }
    return ""
  }

  window.__caseDraftSend = setTriggerValue
  if (window.__caseDraftListenerVersion !== 9) {
    if (window.__caseDraftOnEdit) {
      document.removeEventListener("input", window.__caseDraftOnEdit, true)
      document.removeEventListener("change", window.__caseDraftOnEdit, true)
    }
    if (window.__caseDraftOnSave) {
      document.removeEventListener("click", window.__caseDraftOnSave, true)
    }
    window.__caseDraftListenerVersion = 9
    window.__caseDraftOnEdit = (event) => {
      const key = fieldKey(event.target)
      if (
        key === "case_name" || key === "customer_issue" || key === "requirements" || key === "analysis_text"
        || key === "steps_text" || key === "mentioned_text"
        || /^(theory|proves|disproves|outcome|failure|failure_status|ask)_\d+$/.test(key)
      ) {
        writeFromDom()
      }
    }
    window.__caseDraftOnSave = (event) => {
      const key = fieldKey(event.target)
      if (!key.startsWith("save_theory_")) return
      const index = Number(key.slice("save_theory_".length))
      if (!Number.isInteger(index)) return
      writeFromDom()
      const theories = readTheories() || []
      const theory = theories[index] || { text: "", proves: "", disproves: "", outcome: "Open" }
      if (window.__caseDraftSend) window.__caseDraftSend("save_request", { index, theory })
    }
    document.addEventListener("input", window.__caseDraftOnEdit, true)
    document.addEventListener("change", window.__caseDraftOnEdit, true)
    document.addEventListener("click", window.__caseDraftOnSave, true)
  }

  if (data && data.op === "read") {
    const store = readStore()
    const draft = storedDraft(store, store.active)
    window.__caseDraftFolder = (draft && draft.folder) || ""
    if (!window.__caseDraftRead) {
      window.__caseDraftRead = true
      setTriggerValue("restored", { ready: true, draft: draft || {} })
    }
    return
  }

  if (data && data.op === "lookup") {
    writeFromDom()
    const store = readStore()
    const folder = typeof data.folder === "string" ? data.folder : ""
    const draft = storedDraft(store, folder)
    if (window.__caseDraftLookupToken !== data.token) {
      window.__caseDraftLookupToken = data.token
      setTriggerValue("found", { ready: true, token: data.token, folder, draft })
    }
    return
  }

  const folder = (data && data.folder) || ""
  window.__caseDraftFolder = folder
  if (data && data.op === "replace" && data.draft) {
    const store = readStore()
    const next = data.draft.folder || ""
    if (typeof data.previous === "string" && data.previous !== next) {
      delete store.cases[data.previous]
    }
    store.cases[next] = data.draft
    store.active = next
    writeStore(store)
    window.__caseDraftFolder = next
    return
  }
  if (data && data.op === "listen") {
    const store = readStore()
    if (store.active !== folder) {
      store.active = folder
      writeStore(store)
    }
  }
}
"""

_CASE_DRAFT = st.components.v2.component(
    "case_draft",
    html="<div></div>",
    css=":host { display: none; }",
    js=_CASE_DRAFT_JS,
)


def load_csv(path: Path) -> pd.DataFrame:
    # An unquoted comma in a field makes pandas treat the first column as the index.
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    if not rows:
        return pd.DataFrame()
    header, *body = rows
    width = len(header)
    fixed = []
    for row in body:
        if len(row) > width:
            row = row[: width - 1] + [",".join(row[width - 1 :])]
        elif len(row) < width:
            row = row + [""] * (width - len(row))
        fixed.append(row)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    writer.writerows(fixed)
    buffer.seek(0)
    return pd.read_csv(buffer)


def load_jsonl(path: Path) -> pd.DataFrame:
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        lines.append(stripped)
    if not lines:
        return pd.DataFrame()
    return pd.read_json(io.StringIO("\n".join(lines)), lines=True)


def load_json(path: Path) -> pd.DataFrame:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return pd.DataFrame(data)
    if isinstance(data, dict):
        return pd.DataFrame([data])
    raise ValueError("JSON must be a list of objects or one object")


def load_log(path: Path) -> pd.DataFrame:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return pd.DataFrame({"line_no": range(1, len(lines) + 1), "text": lines})


def load_file(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        df = load_csv(path)
    elif suffix == ".jsonl":
        df = load_jsonl(path)
    elif suffix == ".json":
        df = load_json(path)
    elif suffix == ".log":
        df = load_log(path)
    else:
        raise ValueError(f"unsupported type {suffix}")
    df.insert(0, "source_file", path.name)
    return df


def load_folder(folder: Path):
    tables = {}
    skipped = []
    errors = []
    if not folder.is_dir():
        raise NotADirectoryError(f"{folder} is not a folder")
    for path in sorted(folder.iterdir()):
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        if suffix not in SUPPORTED:
            skipped.append(path.name)
            continue
        try:
            tables[path.name] = load_file(path)
        except Exception as exc:
            errors.append(f"{path.name}: {exc}")
    return tables, skipped, errors


def merge_tables(left: pd.DataFrame, right: pd.DataFrame, keys: list[str], how: str) -> pd.DataFrame:
    left = left.rename(columns={"source_file": "source_file_left"})
    right = right.rename(columns={"source_file": "source_file_right"})
    return left.merge(right, on=keys, how=how)


def stdlib_shape(path: Path) -> tuple[int, int]:
    """Row and column counts without pandas. Column count includes source_file."""
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.reader(handle))
        if not rows:
            return 0, 1
        return len(rows) - 1, len(rows[0]) + 1
    if suffix == ".jsonl":
        objects = []
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            objects.append(json.loads(stripped))
        keys = set()
        for obj in objects:
            if isinstance(obj, dict):
                keys.update(obj)
        return len(objects), len(keys) + 1
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            keys = set()
            for obj in data:
                if isinstance(obj, dict):
                    keys.update(obj)
            return len(data), len(keys) + 1
        if isinstance(data, dict):
            return 1, len(data) + 1
        raise ValueError("JSON must be a list of objects or one object")
    if suffix == ".log":
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return len(lines), 3
    raise ValueError(f"unsupported type {suffix}")


def read_catalog(path: Path = CATALOG) -> dict[str, dict[str, str]]:
    if not path.is_file():
        return {}
    entries = {}
    name = None
    file_path = ""
    body: list[str] = []

    def flush():
        if name is None:
            return
        entries[name] = {"path": file_path, "description": "\n".join(body).strip()}

    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            flush()
            name = line[3:].strip()
            file_path = ""
            body = []
            continue
        if name is None:
            continue
        if line.startswith("path: ") and not file_path and not any(part.strip() for part in body):
            file_path = line[len("path: ") :].strip()
            continue
        body.append(line)
    flush()
    return entries


def write_catalog(entries: dict[str, dict[str, str]], path: Path = CATALOG):
    parts = ["# Tables", ""]
    for name, entry in entries.items():
        parts.append(f"## {name}")
        parts.append(f"path: {entry.get('path', '')}")
        parts.append("")
        description = entry.get("description", "").strip()
        if description:
            parts.append(description)
            parts.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(parts).rstrip() + "\n", encoding="utf-8")


def ensure_entries(items: list[tuple[str, str]], path: Path = CATALOG):
    entries = read_catalog(path)
    for name, file_path in items:
        if name in entries:
            entries[name]["path"] = file_path
        else:
            entries[name] = {"path": file_path, "description": ""}
    write_catalog(entries, path)


def save_description(name: str, file_path: str, description: str, path: Path = CATALOG):
    entries = read_catalog(path)
    current = entries.get(name, {"path": file_path, "description": ""})
    current["path"] = file_path or current.get("path", "")
    current["description"] = description.strip()
    entries[name] = current
    write_catalog(entries, path)


def safe_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]', "_", name.strip())
    return cleaned or "table"


def save_merged_table(name: str, df: pd.DataFrame) -> Path:
    MERGED_DIR.mkdir(parents=True, exist_ok=True)
    out = MERGED_DIR / f"{safe_filename(name)}.csv"
    df.to_csv(out, index=False)
    ensure_entries([(name, str(out.resolve()))])
    return out


def to_xlsx_bytes(df: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    df.to_excel(buf, index=False, engine="openpyxl")
    return buf.getvalue()


def init_state():
    st.session_state.setdefault("tables", {})
    st.session_state.setdefault("skipped", [])
    st.session_state.setdefault("errors", [])
    st.session_state.setdefault("folder_path", "")
    st.session_state.setdefault("table_paths", {})
    st.session_state.setdefault("theories", [])
    st.session_state.setdefault("steps", [])
    st.session_state.setdefault("mentioned", [])
    st.session_state.setdefault("failures", [])
    st.session_state.setdefault("ask", [])
    st.session_state.setdefault("open_case_folder", "")
    st.session_state.setdefault("loaded_case", "")
    st.session_state.setdefault("case_files", [])


def pick_folder() -> str:
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    initial = st.session_state.get("folder_path") or None
    chosen = filedialog.askdirectory(parent=root, initialdir=initial)
    root.destroy()
    return chosen


def place_tables(existing_tables, existing_paths, loaded, folder: Path, replace: bool):
    tables = {} if replace else dict(existing_tables)
    paths = {} if replace else dict(existing_paths)
    entries = []
    for filename, df in loaded.items():
        name = filename
        if not replace and name in tables:
            name = f"{folder.name}/{filename}"
            n = 2
            while name in tables:
                name = f"{folder.name}/{filename} ({n})"
                n += 1
        full = str((folder / filename).resolve())
        tables[name] = df
        paths[name] = full
        entries.append((name, full))
    return tables, paths, entries


def store_loaded(folder: str, replace: bool):
    try:
        loaded, skipped, errors = load_folder(Path(folder))
    except Exception as exc:
        if replace:
            st.session_state.tables = {}
            st.session_state.table_paths = {}
        st.session_state.skipped = []
        st.session_state.errors = [str(exc)]
    else:
        folder_path = Path(folder)
        tables, paths, entries = place_tables(
            st.session_state.tables,
            st.session_state.table_paths,
            loaded,
            folder_path,
            replace,
        )
        st.session_state.tables = tables
        st.session_state.table_paths = paths
        st.session_state.skipped = skipped
        st.session_state.errors = errors
        if replace:
            for key in ("view_name", "left_name", "right_name", "match_on"):
                st.session_state.pop(key, None)
            names = list(tables)
            if names:
                st.session_state.pending_view = names[0]
        ensure_entries(entries)
    st.rerun()


def list_cases(cases_dir: Path = CASES_DIR) -> list[str]:
    if not cases_dir.is_dir():
        return []
    names = [path.name for path in cases_dir.iterdir() if path.is_dir() and (path / "case.md").is_file()]
    return sorted(names, reverse=True)


def split_case_folder(folder_name: str) -> tuple[str, str]:
    if len(folder_name) >= 11 and folder_name[4] == "-" and folder_name[7] == "-" and folder_name[10] == "-":
        return folder_name[:10], folder_name[11:]
    return "", folder_name


KIND_LABELS = ("Customer states", "Required")
STATUS_LABELS = ("Unverified", "Confirmed", "Contradicted")
STEP_LABELS = ("No record", "OK", "Stopped")
_KIND_FROM = {"customer": "Customer states", "customer states": "Customer states", "required": "Required"}
_STATUS_FROM = {"unverified": "Unverified", "confirmed": "Confirmed", "contradicted": "Contradicted"}
_STEP_FROM = {"none": "No record", "no record": "No record", "ok": "OK", "stopped": "Stopped"}


def choice_label(value, mapping: dict, default: str) -> str:
    text = " ".join(str(value or "").split())
    found = mapping.get(text.lower())
    if found:
        return found
    if text in mapping.values():
        return text
    lowered = text.lower()
    for label in mapping.values():
        if label.lower() in lowered:
            return label
    return default


def clean_statement(item: dict) -> dict:
    return {
        "text": str(item.get("text") or ""),
        "kind": choice_label(item.get("kind"), _KIND_FROM, "Customer states"),
        "status": choice_label(item.get("status"), _STATUS_FROM, "Unverified"),
    }


def clean_step(item: dict) -> dict:
    return {
        "name": str(item.get("name") or ""),
        "note": str(item.get("note") or ""),
        "status": choice_label(item.get("status"), _STEP_FROM, "No record"),
    }


def theory_outcome(item: dict) -> str:
    if item.get("fixes") is True:
        return "proved"
    raw = str(item.get("outcome") or "").strip().lower()
    if raw in {"proved", "yes", "true"}:
        return "proved"
    if raw == "disproved":
        return "disproved"
    return "open"


def clean_theory(item: dict) -> dict:
    proves = item.get("proves")
    if proves is None:
        proves = item.get("evidence", "")
    return {
        "text": str(item.get("text") or ""),
        "proves": str(proves or ""),
        "disproves": str(item.get("disproves") or ""),
        "outcome": theory_outcome(item),
    }


def bullet_parts(line: str) -> list[str]:
    return [part.strip() for part in line[2:].split(" :: ")]


def render_case_md(case: dict) -> str:
    lines = [
        f"# {case['name']}",
        "",
        f"date: {case['date']}",
        "",
        "## Requirements",
        "",
        case.get("requirements", "").strip(),
        "",
        "## Customer issue",
        "",
        case.get("issue", "").strip(),
        "",
        "## Analysis reply",
        "",
        case.get("analysis_text", "").strip(),
        "",
        "## Steps",
        "",
    ]
    for item in case.get("steps", []):
        text = str(item or "").strip()
        if text:
            lines.append(f"- {text}")
    lines.extend(["", "## Mentioned", ""])
    for item in case.get("mentioned", []):
        name = str(item.get("name") or "").strip()
        if name:
            lines.append(f"- {name} :: {str(item.get('note') or '').strip()}")
    lines.extend(["", "## Failures", ""])
    for item in case.get("failures", []):
        text = str(item.get("text") or "").strip()
        if text:
            status = choice_label(item.get("status"), _STEP_FROM, "No record")
            lines.append(f"- {text} :: {status}")
    lines.extend(["", "## Ask", ""])
    for item in case.get("ask", []):
        text = str(item or "").strip()
        if text:
            lines.append(f"- {text}")
    lines.append("")
    for index, theory in enumerate(case.get("theories", []), start=1):
        row = clean_theory(theory)
        lines.extend(
            [
                f"## Theory {index}",
                "",
                f"outcome: {row['outcome']}",
                "",
                row["text"].strip(),
                "",
                f"## Proves {index}",
                "",
                row["proves"].strip(),
                "",
                f"## Disproves {index}",
                "",
                row["disproves"].strip(),
                "",
            ]
        )
    lines.extend(["## Tables", ""])
    for item in case.get("tables", []):
        lines.append(f"- {item['file']} | {item['rows']} rows | {item['note']}")
    lines.append("")
    return "\n".join(lines)


def parse_case_md(text: str) -> dict:
    lines = text.splitlines()
    name = lines[0][2:].strip() if lines and lines[0].startswith("# ") else ""
    date_value = ""
    requirements = ""
    issue = ""
    analysis_text = ""
    steps = []
    mentioned = []
    failures = []
    ask = []
    theories = []
    tables = []
    section = None
    current = None
    buf: list[str] = []

    def finish_theory():
        nonlocal current
        if current is not None:
            theories.append(clean_theory(current))
            current = None

    def close_section():
        nonlocal requirements, issue, analysis_text, current
        body = "\n".join(buf).strip()
        if section == "requirements":
            requirements = body
        elif section == "issue":
            issue = body
        elif section == "analysis_text":
            analysis_text = body
        elif section == "theory" and current is not None:
            current["text"] = body
        elif section == "proves" and current is not None:
            current["proves"] = body
        elif section == "disproves" and current is not None:
            current["disproves"] = body
        elif section == "evidence" and current is not None and not current.get("proves"):
            current["proves"] = body

    for line in lines[1:]:
        if line.startswith("date: ") and not date_value and section is None:
            date_value = line[6:].strip()
            continue
        if line.startswith("## "):
            close_section()
            buf = []
            heading = line[3:].strip()
            if heading == "Requirements":
                section = "requirements"
            elif heading == "Customer issue":
                section = "issue"
            elif heading == "Analysis reply":
                section = "analysis_text"
            elif heading == "Steps":
                section = "steps"
            elif heading == "Mentioned":
                section = "mentioned"
            elif heading == "Failures":
                section = "failures"
            elif heading == "Ask":
                section = "ask"
            elif heading == "Network":
                section = "mentioned"
            elif heading == "Required data":
                section = "ask"
            elif heading == "Analysis":
                section = "ignored"
            elif heading.startswith("Theory "):
                finish_theory()
                section = "theory"
                current = {"text": "", "proves": "", "disproves": "", "outcome": "open"}
            elif heading.startswith("Proves "):
                section = "proves"
            elif heading.startswith("Disproves "):
                section = "disproves"
            elif heading.startswith("Evidence "):
                section = "evidence"
            elif heading == "Tables":
                finish_theory()
                section = "tables"
            else:
                section = None
            continue
        if section == "theory" and current is not None and not any(part.strip() for part in buf):
            if line.startswith("outcome: "):
                current["outcome"] = line.split(":", 1)[1].strip().lower()
                continue
            if line.startswith("fixes: "):
                current["fixes"] = line.split(":", 1)[1].strip().lower() == "yes"
                continue
        if section == "steps" and line.startswith("- "):
            steps.append(line[2:].strip())
            continue
        if section == "mentioned" and line.startswith("- "):
            parts = bullet_parts(line)
            if len(parts) > 2:
                name, note = parts[0], parts[2]
            else:
                name, note = parts[0] if parts else "", parts[1] if len(parts) > 1 else ""
            if name:
                mentioned.append({"name": name, "note": note})
            continue
        if section == "failures" and line.startswith("- "):
            parts = bullet_parts(line)
            text = parts[0] if parts else ""
            status = parts[1] if len(parts) > 1 else "No record"
            if text:
                failures.append({"text": text, "status": choice_label(status, _STEP_FROM, "No record")})
            continue
        if section == "ask" and line.startswith("- "):
            ask.append(line[2:].strip())
            continue
        if section == "tables" and line.startswith("- "):
            parts = [part.strip() for part in line[2:].split("|")]
            rows = 0
            if len(parts) > 1:
                token = parts[1].split()
                if token and token[0].isdigit():
                    rows = int(token[0])
            tables.append({"file": parts[0] if parts else "", "rows": rows, "note": parts[2] if len(parts) > 2 else ""})
            continue
        if section in {"requirements", "issue", "analysis_text", "theory", "proves", "disproves", "evidence"}:
            buf.append(line)
    close_section()
    finish_theory()
    return {
        "name": name,
        "date": date_value,
        "requirements": requirements,
        "issue": issue,
        "analysis_text": analysis_text,
        "steps": steps,
        "mentioned": mentioned,
        "failures": failures,
        "ask": ask,
        "theories": theories,
        "tables": tables,
        "folder": "",
    }


def clear_indexed(prefixes: tuple[str, ...], start: int):
    index = start
    while index < 1000:
        found = False
        for prefix in prefixes:
            key = f"{prefix}_{index}"
            if key in st.session_state:
                del st.session_state[key]
                found = True
        if not found:
            break
        index += 1


def steps_from_text(text: str) -> list[str]:
    rows = []
    for line in str(text or "").splitlines():
        line = re.sub(r"^\d+\.\s*", "", line).strip()
        if line:
            rows.append(line)
    return rows


def mentioned_from_text(text: str) -> list[dict]:
    rows = []
    for line in steps_from_text(text):
        if " — " in line:
            name, note = line.split(" — ", 1)
        elif " :: " in line:
            name, note = line.split(" :: ", 1)
        else:
            name, note = line, ""
        name = name.strip()
        if name:
            rows.append({"name": name, "note": note.strip()})
    return rows


def steps_to_text(steps) -> str:
    lines = [str(item or "").strip() for item in steps if str(item or "").strip()]
    return "\n".join(f"{index}. {line}" for index, line in enumerate(lines, start=1))


def mentioned_to_text(mentioned) -> str:
    lines = []
    for item in mentioned:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        note = str(item.get("note") or "").strip()
        if not name:
            continue
        lines.append(f"{name} — {note}" if note else name)
    return "\n".join(f"{index}. {line}" for index, line in enumerate(lines, start=1))


def current_steps() -> list[str]:
    if "steps_text" in st.session_state:
        return steps_from_text(st.session_state.steps_text)
    if any(isinstance(item, str) for item in st.session_state.steps):
        return steps_from_text("\n".join(str(item or "") for item in st.session_state.steps))
    return steps_from_text(
        "\n".join(str(st.session_state.get(f"step_{index}", "") or "") for index in range(len(st.session_state.steps)))
    )


def current_mentioned() -> list[dict]:
    if "mentioned_text" in st.session_state:
        return mentioned_from_text(st.session_state.mentioned_text)
    if any(isinstance(item, dict) and "name" in item for item in st.session_state.mentioned):
        return mentioned_from_text(mentioned_to_text(st.session_state.mentioned))
    rows = []
    for index in range(len(st.session_state.mentioned)):
        rows.append(
            {
                "name": str(st.session_state.get(f"mentioned_{index}", "") or ""),
                "note": str(st.session_state.get(f"mentioned_note_{index}", "") or ""),
            }
        )
    return mentioned_from_text(mentioned_to_text(rows))


def case_from_state() -> dict:
    folder = st.session_state.get("open_case_folder", "")
    saved_date, saved_name = split_case_folder(folder) if folder else ("", "")
    steps = current_steps()
    mentioned = current_mentioned()
    failures = [
        {
            "text": str(st.session_state.get(f"failure_{index}", "") or ""),
            "status": choice_label(st.session_state.get(f"failure_status_{index}", "No record"), _STEP_FROM, "No record"),
        }
        for index in range(len(st.session_state.failures))
    ]
    ask = [
        str(st.session_state.get(f"ask_{index}", "") or "")
        for index in range(len(st.session_state.ask))
    ]
    theories = []
    for index in range(len(st.session_state.theories)):
        theories.append(
            clean_theory(
                {
                    "text": st.session_state.get(f"theory_{index}", ""),
                    "proves": st.session_state.get(f"proves_{index}", ""),
                    "disproves": st.session_state.get(f"disproves_{index}", ""),
                    "outcome": st.session_state.get(f"outcome_{index}", "Open"),
                }
            )
        )
    return {
        "name": st.session_state.get("case_name", "").strip(),
        "date": saved_date,
        "saved_name": saved_name,
        "requirements": st.session_state.get("requirements", ""),
        "issue": st.session_state.get("customer_issue", ""),
        "analysis_text": st.session_state.get("analysis_text", ""),
        "steps": steps,
        "mentioned": mentioned,
        "failures": failures,
        "ask": ask,
        "theories": theories,
        "tables": list(st.session_state.get("case_files") or []),
    }


def write_case_folder(case: dict, cases_dir: Path = CASES_DIR, previous: str = "") -> str:
    if not case.get("name", "").strip():
        raise ValueError("Name the case before saving.")
    name = safe_filename(case["name"])
    if case.get("saved_name") == name and case.get("date"):
        folder_name = f"{case['date']}-{name}"
        case_date = case["date"]
    else:
        case_date = date.today().isoformat()
        folder_name = f"{case_date}-{name}"
    folder = cases_dir / folder_name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "data").mkdir(exist_ok=True)
    if previous and previous != folder_name:
        old = cases_dir / previous
        for item in case.get("tables", []):
            src = old / item["file"]
            dest = folder / item["file"]
            if src.is_file() and src.resolve() != dest.resolve():
                dest.write_bytes(src.read_bytes())
        old_data = old / "data"
        if old_data.is_dir():
            for src in old_data.iterdir():
                if not src.is_file():
                    continue
                dest = folder / "data" / src.name
                if src.resolve() != dest.resolve():
                    dest.write_bytes(src.read_bytes())
    payload = {
        "name": case["name"].strip(),
        "date": case_date,
        "requirements": case.get("requirements", ""),
        "issue": case.get("issue", ""),
        "analysis_text": case.get("analysis_text", ""),
        "steps": case.get("steps", []),
        "mentioned": case.get("mentioned", []),
        "failures": case.get("failures", []),
        "ask": case.get("ask", []),
        "theories": case.get("theories", []),
        "tables": case.get("tables", []),
    }
    (folder / "case.md").write_text(render_case_md(payload), encoding="utf-8")
    return folder_name


def remove_indexed(list_key: str, index: int, prefixes: tuple[str, ...], read_row, write_row):
    count = len(st.session_state[list_key])
    rows = [read_row(i) for i in range(count)]
    del rows[index]
    st.session_state[list_key] = [{} for _ in rows]
    for i, row in enumerate(rows):
        write_row(i, row)
    clear_indexed(prefixes, len(rows))


def remove_line(list_key: str, index: int, prefix: str):
    remove_indexed(
        list_key,
        index,
        (prefix, f"remove_{prefix}"),
        lambda i: str(st.session_state.get(f"{prefix}_{i}", "") or ""),
        lambda i, row: st.session_state.__setitem__(f"{prefix}_{i}", row),
    )


def remove_failure(index: int):
    remove_indexed(
        "failures",
        index,
        ("failure", "failure_status", "remove_failure"),
        lambda i: {
            "text": str(st.session_state.get(f"failure_{i}", "") or ""),
            "status": choice_label(st.session_state.get(f"failure_status_{i}", "No record"), _STEP_FROM, "No record"),
        },
        lambda i, row: (
            st.session_state.__setitem__(f"failure_{i}", row["text"]),
            st.session_state.__setitem__(f"failure_status_{i}", row["status"]),
        ),
    )


def remove_theory(index: int):
    remove_indexed(
        "theories",
        index,
        ("theory", "proves", "disproves", "outcome", "fixes", "remove_theory", "save_theory"),
        lambda i: clean_theory(
            {
                "text": st.session_state.get(f"theory_{i}", ""),
                "proves": st.session_state.get(f"proves_{i}", ""),
                "disproves": st.session_state.get(f"disproves_{i}", ""),
                "outcome": st.session_state.get(f"outcome_{i}", "Open"),
            }
        ),
        lambda i, row: (
            st.session_state.__setitem__(f"theory_{i}", row["text"]),
            st.session_state.__setitem__(f"proves_{i}", row["proves"]),
            st.session_state.__setitem__(f"disproves_{i}", row["disproves"]),
            st.session_state.__setitem__(f"outcome_{i}", {"open": "Open", "proved": "Proved", "disproved": "Disproved"}[row["outcome"]]),
        ),
    )


def apply_case_state(case: dict):
    st.session_state.case_name = case.get("name", "")
    st.session_state.requirements = case.get("requirements", "")
    st.session_state.customer_issue = case.get("issue", "")
    st.session_state.analysis_text = case.get("analysis_text", "")
    steps = [str(item or "") for item in case.get("steps", [])]
    mentioned = [
        {"name": str(item.get("name") or ""), "note": str(item.get("note") or "")}
        for item in case.get("mentioned", [])
        if isinstance(item, dict)
    ]
    failures = [
        {
            "text": str(item.get("text") or ""),
            "status": choice_label(item.get("status"), _STEP_FROM, "No record"),
        }
        for item in case.get("failures", [])
        if isinstance(item, dict)
    ]
    ask = [str(item or "") for item in case.get("ask", [])]
    theories = [clean_theory(item) for item in case.get("theories", [])]
    st.session_state.steps = [text.strip() for text in steps if text.strip()]
    st.session_state.mentioned = [
        row for row in mentioned if row["name"].strip()
    ]
    st.session_state.steps_text = steps_to_text(st.session_state.steps)
    st.session_state.mentioned_text = mentioned_to_text(st.session_state.mentioned)
    st.session_state.failures = [{} for _ in failures]
    st.session_state.ask = [{} for _ in ask]
    st.session_state.theories = [{} for _ in theories]
    st.session_state.case_files = list(case.get("tables", []))
    st.session_state.open_case_folder = case.get("folder", "")
    clear_indexed(("step",), 0)
    clear_indexed(("mentioned", "mentioned_note"), 0)
    for index, row in enumerate(failures):
        st.session_state[f"failure_{index}"] = row["text"]
        st.session_state[f"failure_status_{index}"] = row["status"]
    clear_indexed(("failure", "failure_status"), len(failures))
    for index, text in enumerate(ask):
        st.session_state[f"ask_{index}"] = text
    clear_indexed(("ask",), len(ask))
    for index, row in enumerate(theories):
        st.session_state[f"theory_{index}"] = row["text"]
        st.session_state[f"proves_{index}"] = row["proves"]
        st.session_state[f"disproves_{index}"] = row["disproves"]
        st.session_state[f"outcome_{index}"] = {"open": "Open", "proved": "Proved", "disproved": "Disproved"}[row["outcome"]]
    clear_indexed(("theory", "proves", "disproves", "outcome", "fixes", "evidence"), len(theories))


def merge_loaded(existing_tables, existing_paths, loaded, directory: Path, label: str):
    tables = dict(existing_tables)
    paths = dict(existing_paths)
    by_path = {path: name for name, path in paths.items()}
    entries = []
    for filename, df in loaded.items():
        full = str((directory / filename).resolve())
        if full in by_path:
            name = by_path[full]
        else:
            name = filename
            if name in tables:
                name = f"{label}/{filename}"
                n = 2
                while name in tables:
                    name = f"{label}/{filename} ({n})"
                    n += 1
        tables[name] = df
        paths[name] = full
        entries.append((name, full))
    return tables, paths, entries


def absorb_case_data(folder_name: str, cases_dir: Path = CASES_DIR):
    data_dir = cases_dir / folder_name / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    loaded, skipped, errors = load_folder(data_dir)
    tables, paths, entries = merge_loaded(
        st.session_state.tables,
        st.session_state.table_paths,
        loaded,
        data_dir,
        folder_name,
    )
    st.session_state.tables = tables
    st.session_state.table_paths = paths
    st.session_state.skipped = skipped
    st.session_state.errors = errors
    if entries:
        ensure_entries(entries)
    return len(loaded)


def contains_mask(frame: pd.DataFrame, column: str, text: str) -> pd.Series:
    return frame[column].astype(str).str.contains(text.strip(), case=False, na=False, regex=False)


def filtered_frame(frame: pd.DataFrame, filters: list[dict]) -> pd.DataFrame:
    mask = contains_mask(frame, filters[0]["column"], filters[0]["text"])
    for item in filters[1:]:
        nxt = contains_mask(frame, item["column"], item["text"])
        mask = mask | nxt if item.get("join") == "or" else mask & nxt
    return frame.loc[mask]


def filter_note(filters: list[dict]) -> str:
    parts = [f"{filters[0]['column']} contains {filters[0]['text'].strip()}"]
    for item in filters[1:]:
        parts.append(f"{item.get('join') or 'and'} {item['column']} contains {item['text'].strip()}")
    return " ".join(parts)


def filters_ready(rows: list[dict], columns: list[str]) -> str:
    if any(not str(row.get("text") or "").strip() for row in rows):
        return "Type the text to keep."
    if any(row.get("column") not in columns for row in rows):
        return "Choose a column."
    return ""


def read_filter_rows() -> list[dict]:
    rows = []
    for index in range(int(st.session_state.get("filter_count") or 1)):
        rows.append(
            {
                "join": "or" if st.session_state.get(f"filter_join_{index}") == "or" else "and",
                "column": st.session_state.get(f"filter_column_{index}", ""),
                "text": str(st.session_state.get(f"filter_text_{index}") or ""),
            }
        )
    return rows


def assign_filter_rows(rows: list[dict], columns: list[str]):
    cleaned = rows or [{}]
    st.session_state.filter_count = len(cleaned)
    for index, row in enumerate(cleaned):
        column = row.get("column") if row.get("column") in columns else (columns[0] if columns else "")
        st.session_state[f"filter_join_{index}"] = "or" if row.get("join") == "or" else "and"
        st.session_state[f"filter_column_{index}"] = column
        st.session_state[f"filter_text_{index}"] = str(row.get("text") or "")
    index = len(cleaned)
    while f"filter_column_{index}" in st.session_state or f"filter_text_{index}" in st.session_state:
        st.session_state.pop(f"filter_join_{index}", None)
        st.session_state.pop(f"filter_column_{index}", None)
        st.session_state.pop(f"filter_text_{index}", None)
        st.session_state.pop(f"remove_filter_{index}", None)
        index += 1


def remember_case_table(df: pd.DataFrame, table_name: str, filtered: bool, note: str):
    folder_name = st.session_state.get("open_case_folder", "")
    folder = CASES_DIR / folder_name if folder_name else None
    if folder is None or not (folder / "case.md").is_file():
        st.error("Save the case first.")
        return
    file_name = f"{safe_filename(table_name)}-filtered.csv" if filtered else f"{safe_filename(table_name)}.csv"
    df.to_csv(folder / file_name, index=False)
    files = [item for item in st.session_state.get("case_files") or [] if item["file"] != file_name]
    files.append({"file": file_name, "rows": int(len(df)), "note": note})
    st.session_state.case_files = files
    case = case_from_state()
    case_date, saved_name = split_case_folder(folder_name)
    payload = {
        "name": case["name"] or saved_name,
        "date": case_date,
        "requirements": case.get("requirements", ""),
        "issue": case["issue"],
        "analysis_text": case.get("analysis_text", ""),
        "steps": case.get("steps", []),
        "mentioned": case.get("mentioned", []),
        "failures": case.get("failures", []),
        "ask": case.get("ask", []),
        "theories": case["theories"],
        "tables": files,
    }
    (folder / "case.md").write_text(render_case_md(payload), encoding="utf-8")
    st.success(f"Saved {file_name}")


def draft_from_state() -> dict:
    case = case_from_state()
    return {
        "folder": st.session_state.get("open_case_folder", ""),
        "name": case["name"],
        "requirements": case["requirements"],
        "issue": case["issue"],
        "analysis_text": case["analysis_text"],
        "steps": case["steps"],
        "mentioned": case["mentioned"],
        "failures": case["failures"],
        "ask": case["ask"],
        "theories": case["theories"],
    }


def queue_draft_replace(previous: str | None = None):
    st.session_state.draft_replace = {
        "draft": draft_from_state(),
        "previous": previous,
    }


def _mount_case_draft(data: dict):
    return _CASE_DRAFT(
        key="case_draft",
        data=data,
        height=0,
        on_restored_change=lambda: None,
        on_save_request_change=lambda: None,
        on_found_change=lambda: None,
    )


def open_case_choice(choice: str):
    if choice:
        parsed = parse_case_md((CASES_DIR / choice / "case.md").read_text(encoding="utf-8"))
        parsed["folder"] = choice
    else:
        parsed = {
            "name": "",
            "issue": "",
            "theories": [],
            "tables": [],
            "folder": "",
        }
    apply_case_state(parsed)
    if choice:
        absorb_case_data(choice)
    st.session_state.case_choice = choice
    st.session_state.loaded_case = choice
    queue_draft_replace()


def resolve_case_lookup():
    choice = st.session_state.lookup_choice
    token = st.session_state.get("lookup_token", "")
    result = _mount_case_draft({"op": "lookup", "folder": choice, "token": token})
    found = getattr(result, "found", None)
    if not isinstance(found, dict) or not found.get("ready") or found.get("token") != token:
        st.stop()
    st.session_state.pop("lookup_choice", None)
    draft = found.get("draft")
    if isinstance(draft, dict):
        draft = dict(draft)
        draft["folder"] = choice
        apply_draft(draft)
    else:
        open_case_choice(choice)
    st.rerun()


def apply_draft(draft: dict):
    folder = draft.get("folder") or ""
    if folder and not (CASES_DIR / folder / "case.md").is_file():
        folder = ""
    theories = []
    for item in draft.get("theories") or []:
        if not isinstance(item, dict):
            item = {}
        theories.append(clean_theory(item))
    if any(key in draft for key in ("steps", "mentioned", "failures", "ask")):
        steps = [str(item or "") for item in draft.get("steps") or []]
        mentioned = [
            {"name": str(item.get("name") or ""), "note": str(item.get("note") or "")}
            for item in draft.get("mentioned") or []
            if isinstance(item, dict)
        ]
        failures = []
        for item in draft.get("failures") or []:
            if isinstance(item, dict):
                failures.append(
                    {
                        "text": str(item.get("text") or ""),
                        "status": choice_label(item.get("status"), _STEP_FROM, "No record"),
                    }
                )
            elif str(item or "").strip():
                failures.append({"text": str(item).strip(), "status": "No record"})
        ask = [str(item or "") for item in draft.get("ask") or []]
    else:
        steps = [
            str(item.get("text") or "")
            for item in draft.get("statements") or []
            if isinstance(item, dict) and str(item.get("text") or "").strip()
        ]
        mentioned = [
            {"name": str(item.get("name") or ""), "note": str(item.get("note") or "")}
            for item in draft.get("network") or []
            if isinstance(item, dict) and str(item.get("name") or "").strip()
        ]
        failures = []
        ask = [str(item or "") for item in draft.get("required_data") or []]
    tables = []
    if folder:
        parsed = parse_case_md((CASES_DIR / folder / "case.md").read_text(encoding="utf-8"))
        tables = list(parsed.get("tables") or [])
    apply_case_state(
        {
            "name": str(draft.get("name") or ""),
            "requirements": str(draft.get("requirements") or ""),
            "issue": str(draft.get("issue") or ""),
            "analysis_text": str(draft.get("analysis_text") or ""),
            "steps": steps,
            "mentioned": mentioned,
            "failures": failures,
            "ask": ask,
            "theories": theories,
            "tables": tables,
            "folder": folder,
        }
    )
    st.session_state.case_choice = folder
    st.session_state.loaded_case = folder
    if folder:
        absorb_case_data(folder)


def sync_case_draft(*, final: bool):
    if not st.session_state.get("draft_checked"):
        if final:
            return
        result = _mount_case_draft({"op": "read", "folder": ""})
        restored = getattr(result, "restored", None)
        if not isinstance(restored, dict) or not restored.get("ready"):
            st.stop()
        apply_draft(restored.get("draft") or {})
        st.session_state.draft_checked = True
        st.rerun()
    if not final:
        if "lookup_choice" in st.session_state:
            resolve_case_lookup()
        return
    if "draft_replace" in st.session_state:
        queued = st.session_state.pop("draft_replace")
        if isinstance(queued, dict) and "draft" in queued:
            draft = queued["draft"]
            previous = queued.get("previous")
        else:
            draft = queued
            previous = None
        data = {"op": "replace", "folder": draft.get("folder", ""), "draft": draft}
        if isinstance(previous, str):
            data["previous"] = previous
    else:
        data = {"op": "listen", "folder": st.session_state.get("open_case_folder", "")}
    result = _mount_case_draft(data)
    request = getattr(result, "save_request", None)
    if isinstance(request, dict) and isinstance(request.get("index"), int):
        save_theory(request["index"], request.get("theory") or {})


def save_theory(index: int, theory: dict | None = None):
    folder_name = st.session_state.get("open_case_folder", "")
    folder = CASES_DIR / folder_name if folder_name else None
    if folder is None or not (folder / "case.md").is_file():
        st.error("Save the case first.")
        return
    parsed = parse_case_md((folder / "case.md").read_text(encoding="utf-8"))
    case_date, saved_name = split_case_folder(folder_name)
    theories = list(parsed.get("theories") or [])
    while len(theories) < index:
        theories.append({"text": "", "proves": "", "disproves": "", "outcome": "open"})
    source = theory or {}
    proves = source.get("proves")
    if proves is None:
        proves = source.get("evidence", st.session_state.get(f"proves_{index}", ""))
    current = clean_theory(
        {
            "text": source.get("text", st.session_state.get(f"theory_{index}", "")),
            "proves": proves,
            "disproves": source.get("disproves", st.session_state.get(f"disproves_{index}", "")),
            "outcome": source.get("outcome", st.session_state.get(f"outcome_{index}", "Open")),
        }
    )
    if index == len(theories):
        theories.append(current)
    else:
        theories[index] = current
    payload = {
        "name": parsed.get("name") or saved_name,
        "date": parsed.get("date") or case_date,
        "requirements": parsed.get("requirements", ""),
        "issue": parsed.get("issue", ""),
        "analysis_text": parsed.get("analysis_text", ""),
        "steps": parsed.get("steps", []),
        "mentioned": parsed.get("mentioned", []),
        "failures": parsed.get("failures", []),
        "ask": parsed.get("ask", []),
        "theories": theories,
        "tables": list(parsed.get("tables") or []),
    }
    (folder / "case.md").write_text(render_case_md(payload), encoding="utf-8")
    st.success(f"Saved theory {index + 1}")


PATH_STEPS = ("GPS", "Ingest", "Stored", "Customer map", "Webhook")
PATH_OK = "OK"
PATH_STOPPED = "Stopped"
PATH_NONE = "No record"
PATH_COLORS = {PATH_OK: "green", PATH_STOPPED: "red", PATH_NONE: "gray"}


def path_table(name: str) -> pd.DataFrame | None:
    frame = (st.session_state.get("tables") or {}).get(name)
    if isinstance(frame, pd.DataFrame):
        return frame
    return None


def path_cell(value) -> str:
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def path_device_rows(frame: pd.DataFrame | None, device_id: str) -> pd.DataFrame | None:
    if frame is None or "device_id" not in frame.columns:
        return None
    return frame[frame["device_id"].map(path_cell) == device_id]


def path_log_text(name: str) -> str | None:
    frame = path_table(name)
    if frame is None:
        return None
    if "text" not in frame.columns:
        return ""
    return "\n".join(frame["text"].map(path_cell))


def judge_gps(device_id: str, positions: pd.DataFrame | None) -> str:
    log = path_log_text(f"device-{device_id}.log")
    if log is None:
        if positions is not None and "sats" in positions.columns:
            sats = pd.to_numeric(positions["sats"], errors="coerce")
            if (sats > 0).any():
                return PATH_OK
        return PATH_NONE
    if "fix=valid" in log:
        return PATH_OK
    if any("fix=" in line or re.search(r"\bgps\b", line) for line in log.splitlines()):
        return PATH_STOPPED
    return PATH_NONE


def judge_ingest(device_id: str) -> str:
    log = path_log_text("ingest.log")
    if log is None:
        device_log = path_log_text(f"device-{device_id}.log")
        codes = [int(item) for item in re.findall(r"result=(\d+)", device_log or "")]
    else:
        codes = []
        for line in log.splitlines():
            if not re.search(rf"device={re.escape(device_id)}(?:\s|$)", line):
                continue
            found = re.search(r"status=(\d+)", line)
            codes.append(int(found.group(1)) if found else -1)
    if not codes:
        return PATH_NONE
    if all(code == 202 for code in codes):
        return PATH_OK
    return PATH_STOPPED


def judge_map(device_id: str, positions: pd.DataFrame | None) -> str:
    if positions is None or positions.empty or "recorded_at_utc" not in positions.columns:
        return PATH_NONE
    mapped = path_device_rows(path_table("customer-map.csv"), device_id)
    if mapped is None or "recorded_at_utc" not in mapped.columns:
        return PATH_NONE
    latest = max(positions["recorded_at_utc"].map(path_cell))
    times = set(mapped["recorded_at_utc"].map(path_cell))
    if latest and latest in times:
        return PATH_OK
    return PATH_STOPPED


def judge_webhook(device_id: str) -> tuple[str, pd.Series | None]:
    rows = path_device_rows(path_table("webhooks.jsonl"), device_id)
    if rows is None or rows.empty or "status" not in rows.columns:
        return PATH_NONE, None
    codes = pd.to_numeric(rows["status"], errors="coerce")
    failed = rows[codes.isna() | (codes < 200) | (codes > 299)]
    if failed.empty:
        return PATH_OK, None
    if "at_utc" in failed.columns:
        failed = failed.sort_values("at_utc")
    return PATH_STOPPED, failed.iloc[-1]


def path_notes(device_row: pd.Series, device_id: str, statuses: list[str], webhook_row) -> str:
    notes = []
    if path_cell(device_row.get("status", "")) == "in_stock" and all(
        status == PATH_NONE for status in statuses[:3]
    ):
        notes.append("In stock. Not powered.")
    changes = path_device_rows(path_table("config-changes.csv"), device_id)
    if changes is not None:
        for _, row in changes.iterrows():
            text = (
                f"{path_cell(row.get('at_utc'))}: {path_cell(row.get('field'))} "
                f"{path_cell(row.get('old_value'))} to {path_cell(row.get('new_value'))}."
            )
            comment = path_cell(row.get("comment"))
            job = path_cell(row.get("job_id"))
            if comment:
                text += f" {comment}."
            if job:
                text += f" {job}."
            notes.append(" ".join(text.split()))
    if webhook_row is not None:
        notes.append(
            f"Webhook {path_cell(webhook_row.get('status'))} {path_cell(webhook_row.get('body'))}."
        )
    return " ".join(notes)


def device_path_label(row: pd.Series) -> str:
    parts = [path_cell(row.get("device_id"))]
    unit = path_cell(row.get("unit_id"))
    plate = path_cell(row.get("plate"))
    if unit:
        parts.append(f"unit {unit}")
    if plate:
        parts.append(plate)
    return " · ".join(parts)


FILE_STEPS = {
    "gps": "gps",
    "ingest": "ingest",
    "stored": "stored",
    "customer map": "map",
    "webhook": "webhook",
}


def judge_named_step(name: str, device_id: str) -> str | None:
    kind = FILE_STEPS.get(name.strip().lower())
    if not kind or not device_id:
        return None
    positions = path_device_rows(path_table("positions.csv"), device_id)
    if kind == "gps":
        return judge_gps(device_id, positions)
    if kind == "ingest":
        return judge_ingest(device_id)
    if kind == "stored":
        if positions is None or positions.empty:
            return PATH_NONE
        return PATH_OK
    if kind == "map":
        return judge_map(device_id, positions)
    status, _row = judge_webhook(device_id)
    return status


def step_diagram_status(name: str, chosen: str, device_id: str) -> str:
    label = choice_label(chosen, _STEP_FROM, PATH_NONE)
    if label != PATH_NONE:
        return label
    judged = judge_named_step(name, device_id)
    return judged or PATH_NONE


ANALYSIS_INSTRUCTIONS = (
    "Read the requirements and the customer issue before any case file is opened. "
    "Return one JSON object and nothing else. "
    "steps is an ordered list of actions to take when the requirements are long or the complaint is unclear. One line each. "
    "mentioned is the devices and connections already named in the requirements or the complaint. "
    "Each item is {name, note}. Add nothing the texts do not mention. "
    "failures is an educated list of possible failure points along that picture. One line each. "
    "ask is what to get from the customer or from management about the devices and the connections. One line each. "
    'Shape: {"steps":["..."],"mentioned":[{"name":"...","note":"..."}],"failures":["..."],"ask":["..."]}'
)


def analysis_script(requirements: str, issue: str) -> str:
    return f"{ANALYSIS_INSTRUCTIONS}\n\nRequirements:\n{requirements}\n\nCustomer issue:\n{issue}"


def strip_json_fence(text: str) -> str:
    body = str(text or "").strip()
    if body.startswith("```"):
        body = re.sub(r"^```(?:json)?", "", body).strip()
        body = re.sub(r"```$", "", body).strip()
    return body


def _reply_lines(value) -> list[str]:
    rows = []
    for item in value or []:
        if isinstance(item, str) and item.strip():
            rows.append(item.strip())
        elif isinstance(item, dict):
            text = str(item.get("text") or item.get("name") or "").strip()
            if text:
                rows.append(text)
    return rows


def _reply_mentioned(value) -> list[dict]:
    rows = []
    for item in value or []:
        if isinstance(item, str) and item.strip():
            rows.append({"name": item.strip(), "note": ""})
        elif isinstance(item, dict):
            name = str(item.get("name") or "").strip()
            if name:
                rows.append({"name": name, "note": str(item.get("note") or "").strip()})
    return rows


def parse_analysis_reply(text: str) -> dict:
    body = strip_json_fence(text)
    if not body:
        raise ValueError("The analysis reply is empty.")
    parsed = json.loads(body)
    if not isinstance(parsed, dict):
        raise ValueError("The analysis reply must be a JSON object.")
    steps = _reply_lines(parsed["steps"]) if "steps" in parsed else _reply_lines(parsed.get("statements"))
    mentioned = _reply_mentioned(parsed["mentioned"]) if "mentioned" in parsed else _reply_mentioned(parsed.get("network"))
    failures = _reply_lines(parsed["failures"]) if "failures" in parsed else []
    ask = _reply_lines(parsed["ask"]) if "ask" in parsed else _reply_lines(parsed.get("required_data"))
    return {"steps": steps, "mentioned": mentioned, "failures": failures, "ask": ask, "text": body}


def keep_analysis_status(parsed: dict) -> dict:
    current = case_from_state()
    kept: dict[str, list[str]] = {}
    for item in current["failures"]:
        kept.setdefault(item["text"].strip(), []).append(item["status"])
    failures = []
    for text in parsed.get("failures", []):
        bucket = kept.get(text.strip()) or []
        status = bucket.pop(0) if bucket else "No record"
        failures.append({"text": text, "status": choice_label(status, _STEP_FROM, "No record")})
    return {
        "steps": list(parsed.get("steps") or []),
        "mentioned": list(parsed.get("mentioned") or []),
        "failures": failures,
        "ask": list(parsed.get("ask") or []),
        "text": parsed.get("text", ""),
    }


def analyze_issue(requirements: str, issue: str) -> dict:
    key = os.environ.get("CASE_AI_KEY") or os.environ.get("OPENAI_API_KEY") or ""
    if not key:
        raise RuntimeError("Set CASE_AI_KEY to the model key, then start Analyze again.")
    url = os.environ.get("CASE_AI_URL") or "https://api.openai.com/v1/chat/completions"
    model = os.environ.get("CASE_AI_MODEL") or "gpt-4o-mini"
    prompt = {
        "model": model,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": ANALYSIS_INSTRUCTIONS},
            {"role": "user", "content": f"Requirements:\n{requirements}\n\nCustomer issue:\n{issue}"},
        ],
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(prompt).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"The analysis call failed ({exc.code}). {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"The analysis call could not connect. {exc.reason}") from exc
    return parse_analysis_reply(payload["choices"][0]["message"]["content"])


def store_analysis(result: dict):
    steps = [str(item or "") for item in result.get("steps", [])]
    mentioned = [
        {"name": str(item.get("name") or ""), "note": str(item.get("note") or "")}
        for item in result.get("mentioned", [])
        if isinstance(item, dict)
    ]
    failures = [
        {
            "text": str(item.get("text") or ""),
            "status": choice_label(item.get("status"), _STEP_FROM, "No record"),
        }
        for item in result.get("failures", [])
        if isinstance(item, dict)
    ]
    ask = [str(item or "") for item in result.get("ask", [])]
    st.session_state.steps = [text.strip() for text in steps if text.strip()]
    st.session_state.mentioned = [row for row in mentioned if row["name"].strip()]
    st.session_state.steps_text = steps_to_text(st.session_state.steps)
    st.session_state.mentioned_text = mentioned_to_text(st.session_state.mentioned)
    st.session_state.failures = [{} for _ in failures]
    st.session_state.ask = [{} for _ in ask]
    clear_indexed(("step",), 0)
    clear_indexed(("mentioned", "mentioned_note"), 0)
    for index, row in enumerate(failures):
        st.session_state[f"failure_{index}"] = row["text"]
        st.session_state[f"failure_status_{index}"] = row["status"]
    clear_indexed(("failure", "failure_status"), len(failures))
    for index, text in enumerate(ask):
        st.session_state[f"ask_{index}"] = text
    clear_indexed(("ask",), len(ask))


def render_data_path():
    if not st.session_state.get("open_case_folder"):
        return
    with st.expander("Data path"):
        named = [
            index
            for index in range(len(st.session_state.failures))
            if str(st.session_state.get(f"failure_{index}", "") or "").strip()
        ]
        if not named:
            st.caption("Add a possible failure first.")
            return
        steps = []
        for index in named:
            name = str(st.session_state.get(f"failure_{index}", "") or "").strip()
            status = st.selectbox(name, STEP_LABELS, key=f"failure_status_{index}")
            steps.append((name, status))
        device_id = ""
        named = any(name.strip().lower() in FILE_STEPS for name, _status in steps)
        devices = path_table("devices.csv")
        device_row = None
        if named and devices is not None and "device_id" in devices.columns and not devices.empty:
            options = [path_cell(value) for value in devices["device_id"] if path_cell(value)]
            labels = {
                path_cell(row.get("device_id")): device_path_label(row)
                for _, row in devices.iterrows()
                if path_cell(row.get("device_id"))
            }
            if options:
                if st.session_state.get("data_path_device") not in options:
                    st.session_state.pop("data_path_device", None)
                device_id = st.selectbox(
                    "Device",
                    options,
                    format_func=lambda value: labels.get(value, value),
                    key="data_path_device",
                )
                device_row = devices[devices["device_id"].map(path_cell) == device_id].iloc[0]
        statuses = [step_diagram_status(name, chosen, device_id) for name, chosen in steps]
        badges = st.container(horizontal=True)
        for (name, _chosen), status in zip(steps, statuses):
            badges.badge(f"{name}: {status}", color=PATH_COLORS[status])
        lines = ["flowchart LR"]
        node_ids = [f"step{index}" for index in range(len(steps))]
        for node_id, (name, _chosen), status in zip(node_ids, steps, statuses):
            label = f"{name}: {status}".replace('"', "'")
            lines.append(f'  {node_id}["{label}"]')
        for left, right in zip(node_ids, node_ids[1:]):
            lines.append(f"  {left} --> {right}")
        stopped = next((name for (name, _chosen), status in zip(steps, statuses) if status == PATH_STOPPED), None)
        title = device_id or "Network"
        alt = f"{title} path, first stop at {stopped}" if stopped else f"{title} path, no stopped step"
        st.mermaid_chart("\n".join(lines), alt=alt)
        watched = {"gps", "ingest", "stored"}
        present = {name.strip().lower() for name, _chosen in steps}
        if device_row is not None and watched <= present:
            by_name = {
                name.strip().lower(): step_diagram_status(name, chosen, device_id)
                for name, chosen in steps
            }
            ordered = [by_name[name] for name in ("gps", "ingest", "stored")]
            webhook_row = None
            if any(name.strip().lower() == "webhook" and status == PATH_STOPPED for (name, _chosen), status in zip(steps, statuses)):
                _status, webhook_row = judge_webhook(device_id)
            note = path_notes(device_row, device_id, ordered[:3], webhook_row)
            if note:
                st.caption(note)


def render_line_list(title: str, list_key: str, prefix: str, add_label: str, item_label: str, remover=None):
    pending = f"pending_remove_{prefix}"
    if pending in st.session_state:
        index = st.session_state.pop(pending)
        if remover:
            remover(index)
        else:
            remove_line(list_key, index, prefix)
        queue_draft_replace()
    st.markdown(f"**{title}**")
    if st.button(add_label):
        st.session_state[list_key].append({})
        queue_draft_replace()
        st.rerun()
    for index in range(len(st.session_state[list_key])):
        fields, actions = st.columns([5, 1], vertical_alignment="bottom")
        with fields:
            st.text_input(f"{item_label} {index + 1}", key=f"{prefix}_{index}")
        with actions:
            if st.button("Remove", key=f"remove_{prefix}_{index}"):
                st.session_state[pending] = index
                st.rerun()


def render_investigation():
    cases = list_cases()
    if "pending_case_choice" in st.session_state:
        st.session_state.case_choice = st.session_state.pop("pending_case_choice")
    case_row = st.container(horizontal=True, vertical_alignment="bottom")
    choice = case_row.selectbox(
        "Cases",
        [""] + cases,
        format_func=lambda value: value if value else "Select a case",
        key="case_choice",
    )
    if choice != st.session_state.get("loaded_case", ""):
        serial = int(st.session_state.get("lookup_serial", 0)) + 1
        st.session_state.lookup_serial = serial
        st.session_state.lookup_choice = choice
        st.session_state.lookup_token = str(serial)
        st.rerun()
    case_row.text_input("Case name", key="case_name")
    if st.button("Save case"):
        previous = st.session_state.get("open_case_folder", "")
        try:
            folder_name = write_case_folder(
                case_from_state(),
                previous=previous,
            )
        except ValueError as exc:
            st.error(str(exc))
        else:
            st.session_state.open_case_folder = folder_name
            st.session_state.loaded_case = folder_name
            st.session_state.pending_case_choice = folder_name
            queue_draft_replace(None if previous == folder_name else previous)
            st.success(f"Saved {folder_name}")
            st.rerun()
    requirements = st.text_area("Requirements", key="requirements")
    issue = st.text_area("Customer issue", key="customer_issue")
    if "pending_analysis_text" in st.session_state:
        st.session_state.analysis_text = st.session_state.pop("pending_analysis_text")
    analysis = st.text_area("Analysis", key="analysis_text")
    analyze_col, script_col, apply_col = st.columns(3)
    if analyze_col.button("Analyze"):
        try:
            result = keep_analysis_status(analyze_issue(requirements, issue))
        except (RuntimeError, KeyError, json.JSONDecodeError, ValueError) as exc:
            st.error(str(exc))
        else:
            st.session_state.pending_analysis_text = result["text"]
            store_analysis(result)
            draft = draft_from_state()
            draft["analysis_text"] = result["text"]
            st.session_state.draft_replace = {"draft": draft, "previous": None}
            st.rerun()
    if script_col.button("Get AI script"):
        st.session_state.show_ai_script = True
    if apply_col.button("Apply analysis"):
        try:
            result = keep_analysis_status(parse_analysis_reply(analysis))
        except json.JSONDecodeError:
            st.error("The analysis reply is not a JSON object.")
        except ValueError as exc:
            st.error(str(exc))
        else:
            store_analysis(result)
            draft = draft_from_state()
            draft["analysis_text"] = analysis
            st.session_state.draft_replace = {"draft": draft, "previous": None}
            st.rerun()
    if st.session_state.get("show_ai_script"):
        st.code(analysis_script(requirements, issue), language="text")
    if "pending_steps_text" in st.session_state:
        st.session_state.steps_text = st.session_state.pop("pending_steps_text")
    elif "steps_text" not in st.session_state:
        st.session_state.steps_text = steps_to_text(current_steps())
    if "pending_mentioned_text" in st.session_state:
        st.session_state.mentioned_text = st.session_state.pop("pending_mentioned_text")
    elif "mentioned_text" not in st.session_state:
        st.session_state.mentioned_text = mentioned_to_text(current_mentioned())
    steps_body = st.text_area("Steps", key="steps_text", height="content", placeholder="1. First step")
    mentioned_body = st.text_area("Mentioned", key="mentioned_text", height="content", placeholder="1. Name — note")
    steps_canonical = steps_to_text(steps_from_text(steps_body or ""))
    mentioned_canonical = mentioned_to_text(mentioned_from_text(mentioned_body or ""))
    renumber = False
    if (steps_body or "").strip() != steps_canonical:
        st.session_state.pending_steps_text = steps_canonical
        renumber = True
    if (mentioned_body or "").strip() != mentioned_canonical:
        st.session_state.pending_mentioned_text = mentioned_canonical
        renumber = True
    if renumber:
        st.rerun()
    st.session_state.steps = steps_from_text(steps_body or "")
    st.session_state.mentioned = mentioned_from_text(mentioned_body or "")
    render_line_list("Possible failures", "failures", "failure", "Add failure", "Failure", remove_failure)
    render_line_list("Ask", "ask", "ask", "Add question", "Question")
    lists_ready = bool(st.session_state.steps or st.session_state.mentioned or st.session_state.failures)
    if lists_ready:
        case_folder = st.session_state.get("open_case_folder", "")
        with st.expander("Add data"):
            if not case_folder:
                st.caption("Save the case first.")
            else:
                data_dir = CASES_DIR / case_folder / "data"
                st.caption(str(data_dir))
                uploads = st.file_uploader("Upload data", accept_multiple_files=True, key="data_uploads")
                if st.button("Save uploads"):
                    if not uploads:
                        st.error("Choose at least one file.")
                    else:
                        data_dir.mkdir(parents=True, exist_ok=True)
                        for uploaded in uploads:
                            (data_dir / uploaded.name).write_bytes(uploaded.getvalue())
                        count = absorb_case_data(case_folder)
                        st.success(f"Saved {len(uploads)} files. Loaded {count} tables.")
                st.text_input("Pasted file name", key="paste_name")
                st.text_area("Paste file text", key="paste_body", height=68)
                if st.button("Save pasted file"):
                    paste_name = st.session_state.get("paste_name", "").strip()
                    if not paste_name:
                        st.error("Name the file, including its extension.")
                    else:
                        data_dir.mkdir(parents=True, exist_ok=True)
                        (data_dir / safe_filename(paste_name)).write_text(
                            st.session_state.get("paste_body", ""),
                            encoding="utf-8",
                        )
                        if Path(paste_name).suffix.lower() in SUPPORTED:
                            absorb_case_data(case_folder)
                        st.success(f"Saved {safe_filename(paste_name)}")
                if st.button("Reload data"):
                    count = absorb_case_data(case_folder)
                    st.success(f"Loaded {count} tables from data.")
            if st.session_state.tables:
                st.caption("Available data")
                st.write("\n".join(st.session_state.tables))
    if st.button("Add theory"):
        st.session_state.theories.append({})
        queue_draft_replace()
        st.rerun()
    if "pending_remove_theory" in st.session_state:
        remove_theory(st.session_state.pop("pending_remove_theory"))
        queue_draft_replace()
    proved = []
    disproved = []
    for i in range(len(st.session_state.theories)):
        fields, actions = st.columns([5, 1], vertical_alignment="center")
        with fields:
            st.text_area(f"Theory {i + 1}", key=f"theory_{i}")
            st.text_area("Evidence that proves it", key=f"proves_{i}")
            st.text_area("Evidence that disproves it", key=f"disproves_{i}")
            outcome = st.radio(
                "Theory status",
                ["Open", "Proved", "Disproved"],
                key=f"outcome_{i}",
                horizontal=True,
            )
            if outcome == "Proved":
                proved.append(i + 1)
            elif outcome == "Disproved":
                disproved.append(i + 1)
        with actions:
            st.button("Save theory", key=f"save_theory_{i}")
            if st.button("Remove theory", key=f"remove_theory_{i}"):
                st.session_state.pending_remove_theory = i
                st.rerun()
    if proved:
        names = ", ".join(f"Theory {n}" for n in proved)
        st.success(f"{names} proved")
    if disproved:
        names = ", ".join(f"Theory {n}" for n in disproved)
        st.info(f"{names} disproved")
    if st.session_state.theories and len(proved) + len(disproved) < len(st.session_state.theories):
        st.info("Issue open. A theory stays open until it is proved or disproved.")
    render_data_path()


def main():
    st.set_page_config(page_title="Customer Issue", layout="wide")
    init_state()
    sync_case_draft(final=False)

    with st.sidebar:
        if "pending_folder" in st.session_state:
            st.session_state.folder_path = st.session_state.pop("pending_folder")
            st.session_state.load_now = st.session_state.pop("pending_mode", "replace")
        folder = st.text_input("Folder", key="folder_path")
        browse_col, add_col = st.columns(2)
        if browse_col.button("Browse"):
            try:
                chosen = pick_folder()
            except Exception as exc:
                st.session_state.errors = [f"Could not open the folder dialog: {exc}"]
            else:
                if chosen:
                    st.session_state.pending_folder = chosen
                    st.session_state.pending_mode = "replace"
            st.rerun()
        if add_col.button("Add folder"):
            try:
                chosen = pick_folder()
            except Exception as exc:
                st.session_state.errors = [f"Could not open the folder dialog: {exc}"]
            else:
                if chosen:
                    st.session_state.pending_folder = chosen
                    st.session_state.pending_mode = "add"
            st.rerun()
        load_now = st.session_state.pop("load_now", None)
        if st.button("Load", type="primary"):
            load_now = "replace"
        if load_now:
            store_loaded(folder, replace=load_now != "add")
        if st.session_state.skipped:
            st.caption("Skipped")
            st.write("\n".join(st.session_state.skipped))
        if st.session_state.errors:
            st.caption("Errors")
            for message in st.session_state.errors:
                st.error(message)

    render_investigation()

    st.markdown(
        '<p style="font-size:1.15rem;font-weight:700;margin:1rem 0 0.4rem 0;">Evidence Table Viewer</p>',
        unsafe_allow_html=True,
    )
    tables = st.session_state.tables
    if not tables:
        st.info("Choose a folder, or paste a path and click Load.")
        sync_case_draft(final=True)
        return

    names = list(tables)
    if "pending_descriptions" in st.session_state:
        for name, text in st.session_state.pop("pending_descriptions").items():
            st.session_state[f"description_{name}"] = text
    catalog = read_catalog()
    for name in names:
        desc_key = f"description_{name}"
        if desc_key not in st.session_state and name in catalog:
            st.session_state[desc_key] = catalog[name]["description"]
    if "pending_view" in st.session_state:
        st.session_state.view_name = st.session_state.pop("pending_view")
    if st.session_state.get("view_name") not in names:
        st.session_state.view_name = names[0]
    selected = st.selectbox("Table", names, key="view_name")
    current = tables[selected]
    desc_key = f"description_{selected}"
    desc_text = st.session_state.get(desc_key, "") or ""
    desc_lines = max(2, desc_text.count("\n") + 1 if desc_text else 2)
    st.text_area("Description", key=desc_key, height=16 + desc_lines * 22)
    noted_path = st.session_state.table_paths.get(selected) or catalog.get(selected, {}).get("path", "")
    if noted_path:
        st.caption(noted_path)
    save_col, reload_col = st.columns(2)
    if save_col.button("Save description"):
        save_description(selected, noted_path, st.session_state.get(desc_key, ""))
        st.success("Description saved.")
    if reload_col.button("Reload descriptions"):
        fresh = read_catalog()
        st.session_state.pending_descriptions = {
            name: entry.get("description", "") for name, entry in fresh.items()
        }
        st.rerun()
    pandas_shape = (len(current), len(current.columns))
    source = Path(st.session_state.table_paths.get(selected, ""))
    merged_file = source.is_file() and source.parent.resolve() == MERGED_DIR.resolve()
    if source.is_file() and not merged_file:
        try:
            stdlib = stdlib_shape(source)
        except Exception as exc:
            st.write(f"pandas {pandas_shape[0]} rows, {pandas_shape[1]} columns")
            st.error(f"stdlib count failed: {exc}")
        else:
            if pandas_shape == stdlib:
                st.markdown(
                    f"pandas {pandas_shape[0]} rows, {pandas_shape[1]} columns :green[match]"
                )
            else:
                st.write(
                    f"pandas {pandas_shape[0]} rows, {pandas_shape[1]} columns"
                )
                st.write(f"stdlib {stdlib[0]} rows, {stdlib[1]} columns differ")
    else:
        st.write(f"pandas {pandas_shape[0]} rows, {pandas_shape[1]} columns")
    columns = list(current.columns)
    st.session_state.setdefault("filter_count", 1)
    if "pending_filter_rows" in st.session_state:
        assign_filter_rows(st.session_state.pop("pending_filter_rows"), columns)
    if st.session_state.get("filter_for_table") != selected:
        st.session_state.filter_for_table = selected
        st.session_state.applied_filters = None
        st.session_state.applied_filter_table = ""
        for index in range(int(st.session_state.filter_count)):
            column_key = f"filter_column_{index}"
            if st.session_state.get(column_key) not in columns and columns:
                st.session_state[column_key] = columns[0]
    for index in range(int(st.session_state.filter_count)):
        filter_row = st.container(horizontal=True, vertical_alignment="bottom")
        if index:
            filter_row.segmented_control(
                "Match",
                ["and", "or"],
                default="and",
                key=f"filter_join_{index}",
            )
        filter_row.selectbox("Filter column", columns, key=f"filter_column_{index}")
        filter_row.text_input("Contains", key=f"filter_text_{index}")
        if index and filter_row.button("Remove", key=f"remove_filter_{index}"):
            rows = read_filter_rows()
            del rows[index]
            st.session_state.pending_filter_rows = rows
            st.rerun()
    applied = st.session_state.get("applied_filters")
    filter_active = bool(applied) and st.session_state.get("applied_filter_table") == selected
    filter_actions = st.container(horizontal=True, vertical_alignment="bottom")
    if filter_actions.button("Add filter"):
        rows = read_filter_rows()
        rows.append({"join": "and", "column": columns[0] if columns else "", "text": ""})
        st.session_state.pending_filter_rows = rows
        st.rerun()
    if filter_actions.button(
        "Apply filter",
        type="primary" if filter_active else "secondary",
    ):
        rows = read_filter_rows()
        message = filters_ready(rows, columns)
        if message:
            st.error(message)
        else:
            st.session_state.applied_filters = rows
            st.session_state.applied_filter_table = selected
            st.rerun()
    if filter_actions.button("Clear filter"):
        st.session_state.applied_filters = None
        st.session_state.applied_filter_table = ""
        st.rerun()
    shown = filtered_frame(current, applied) if filter_active else current
    entire_col, filtered_col = st.columns(2)
    if entire_col.button("Add entire table"):
        remember_case_table(current, selected, filtered=False, note="entire")
    if filtered_col.button("Add filtered table"):
        if not filter_active:
            st.error("Apply the filter first.")
        else:
            remember_case_table(shown, selected, filtered=True, note=filter_note(applied))
    st.caption(f"Showing {len(shown)} of {len(current)} rows")
    st.dataframe(shown)
    st.download_button(
        "Download xlsx",
        data=to_xlsx_bytes(current),
        file_name=f"{safe_filename(selected)}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    st.subheader("Merge")
    left_name = st.selectbox("Left table", names, key="left_name")
    right_name = st.selectbox("Right table", names, key="right_name")
    common = sorted(set(tables[left_name].columns) & set(tables[right_name].columns))
    if "match_on" in st.session_state:
        st.session_state.match_on = [c for c in st.session_state.match_on if c in common]
    keys = st.multiselect("Match on", common, key="match_on")
    how = st.selectbox("Join", ["left", "inner", "outer"])
    result_name = st.text_input("Save as", value="merged")
    if st.button("Merge"):
        if not keys:
            st.error("Pick at least one column to match on.")
        elif not result_name.strip():
            st.error("Name the new table.")
        else:
            merged = merge_tables(tables[left_name], tables[right_name], keys, how)
            name = result_name.strip()
            st.session_state.tables[name] = merged
            saved = save_merged_table(name, merged)
            st.session_state.table_paths[name] = str(saved.resolve())
            st.session_state.pending_view = name
            st.rerun()

    sync_case_draft(final=True)


if __name__ == "__main__":
    main()
