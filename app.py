import csv
import io
import json
import re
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

  const readTheories = () => {
    const theories = []
    for (let index = 0; index < 1000; index += 1) {
      const text = control("theory_" + index)
      const evidence = control("evidence_" + index)
      const fixes = document.querySelector(".st-key-fixes_" + index + " input[type=checkbox]")
      if (!text && !evidence && !fixes) break
      theories.push({
        text: text ? text.value : "",
        evidence: evidence ? evidence.value : "",
        fixes: !!(fixes && fixes.checked),
      })
    }
    return theories
  }

  const writeFromDom = () => {
    const name = control("case_name")
    const issue = control("customer_issue")
    const theories = readTheories()
    if (!name && !issue && theories.length === 0) return
    const folder = window.__caseDraftFolder || ""
    const store = readStore()
    store.cases[folder] = {
      folder,
      name: name ? name.value : "",
      issue: issue ? issue.value : "",
      theories,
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
  if (window.__caseDraftListenerVersion !== 3) {
    if (window.__caseDraftOnEdit) {
      document.removeEventListener("input", window.__caseDraftOnEdit, true)
      document.removeEventListener("change", window.__caseDraftOnEdit, true)
    }
    if (window.__caseDraftOnSave) {
      document.removeEventListener("click", window.__caseDraftOnSave, true)
    }
    window.__caseDraftListenerVersion = 3
    window.__caseDraftOnEdit = (event) => {
      const key = fieldKey(event.target)
      if (key === "case_name" || key === "customer_issue" || /^(theory|evidence|fixes)_\d+$/.test(key)) {
        writeFromDom()
      }
    }
    window.__caseDraftOnSave = (event) => {
      const key = fieldKey(event.target)
      if (!key.startsWith("save_theory_")) return
      const index = Number(key.slice("save_theory_".length))
      if (!Number.isInteger(index)) return
      writeFromDom()
      const theories = readTheories()
      const theory = theories[index] || { text: "", evidence: "", fixes: false }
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
    return pd.read_csv(path)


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


def render_case_md(case: dict) -> str:
    lines = [
        f"# {case['name']}",
        "",
        f"date: {case['date']}",
        "",
        "## Customer issue",
        "",
        case.get("issue", "").strip(),
        "",
    ]
    for index, theory in enumerate(case.get("theories", []), start=1):
        lines.extend(
            [
                f"## Theory {index}",
                "",
                f"fixes: {'yes' if theory.get('fixes') else 'no'}",
                "",
                theory.get("text", "").strip(),
                "",
                f"## Evidence {index}",
                "",
                theory.get("evidence", "").strip(),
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
    issue = ""
    theories = []
    tables = []
    section = None
    current = None
    buf: list[str] = []

    def close_section():
        nonlocal issue, current
        body = "\n".join(buf).strip()
        if section == "issue":
            issue = body
        elif section == "theory" and current is not None:
            current["text"] = body
        elif section == "evidence" and current is not None:
            current["evidence"] = body
            theories.append(current)
            current = None

    for line in lines[1:]:
        if line.startswith("date: ") and not date_value and section is None:
            date_value = line[6:].strip()
            continue
        if line.startswith("## "):
            close_section()
            buf = []
            heading = line[3:].strip()
            if heading == "Customer issue":
                section = "issue"
            elif heading.startswith("Theory "):
                section = "theory"
                current = {"text": "", "evidence": "", "fixes": False}
            elif heading.startswith("Evidence "):
                section = "evidence"
            elif heading == "Tables":
                section = "tables"
            else:
                section = None
            continue
        if section == "theory" and current is not None and line.startswith("fixes: ") and not any(part.strip() for part in buf):
            current["fixes"] = line.split(":", 1)[1].strip().lower() == "yes"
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
        if section in {"issue", "theory", "evidence"}:
            buf.append(line)
    close_section()
    return {"name": name, "date": date_value, "issue": issue, "theories": theories, "tables": tables, "folder": ""}


def case_from_state() -> dict:
    folder = st.session_state.get("open_case_folder", "")
    saved_date, saved_name = split_case_folder(folder) if folder else ("", "")
    name = st.session_state.get("case_name", "").strip()
    theories = []
    for index in range(len(st.session_state.theories)):
        theories.append(
            {
                "text": st.session_state.get(f"theory_{index}", ""),
                "evidence": st.session_state.get(f"evidence_{index}", ""),
                "fixes": bool(st.session_state.get(f"fixes_{index}", False)),
            }
        )
    return {
        "name": name,
        "date": saved_date,
        "saved_name": saved_name,
        "issue": st.session_state.get("customer_issue", ""),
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
        "issue": case.get("issue", ""),
        "theories": case.get("theories", []),
        "tables": case.get("tables", []),
    }
    (folder / "case.md").write_text(render_case_md(payload), encoding="utf-8")
    return folder_name


def remove_theory(index: int):
    count = len(st.session_state.theories)
    texts = [st.session_state.get(f"theory_{i}", "") for i in range(count)]
    evidence = [st.session_state.get(f"evidence_{i}", "") for i in range(count)]
    fixes = [bool(st.session_state.get(f"fixes_{i}", False)) for i in range(count)]
    del texts[index]
    del evidence[index]
    del fixes[index]
    st.session_state.theories = [{} for _ in texts]
    for i, (text, item, fix) in enumerate(zip(texts, evidence, fixes)):
        st.session_state[f"theory_{i}"] = text
        st.session_state[f"evidence_{i}"] = item
        st.session_state[f"fixes_{i}"] = fix
    for i in range(len(texts), count):
        for prefix in ("theory", "evidence", "fixes"):
            st.session_state.pop(f"{prefix}_{i}", None)


def apply_case_state(case: dict):
    st.session_state.case_name = case.get("name", "")
    st.session_state.customer_issue = case.get("issue", "")
    theories = case.get("theories", [])
    st.session_state.theories = [{} for _ in theories]
    st.session_state.case_files = list(case.get("tables", []))
    st.session_state.open_case_folder = case.get("folder", "")
    index = 0
    while True:
        has_keys = any(
            f"{prefix}_{index}" in st.session_state for prefix in ("theory", "evidence", "fixes")
        )
        if index >= len(theories) and not has_keys:
            break
        if index < len(theories):
            st.session_state[f"theory_{index}"] = theories[index].get("text", "")
            st.session_state[f"evidence_{index}"] = theories[index].get("evidence", "")
            st.session_state[f"fixes_{index}"] = bool(theories[index].get("fixes"))
        else:
            for prefix in ("theory", "evidence", "fixes"):
                st.session_state.pop(f"{prefix}_{index}", None)
        index += 1
        if index > 1000:
            break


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
        "issue": case["issue"],
        "theories": case["theories"],
        "tables": files,
    }
    (folder / "case.md").write_text(render_case_md(payload), encoding="utf-8")
    st.success(f"Saved {file_name}")


def draft_from_state() -> dict:
    return {
        "folder": st.session_state.get("open_case_folder", ""),
        "name": st.session_state.get("case_name", ""),
        "issue": st.session_state.get("customer_issue", ""),
        "theories": [
            {
                "text": st.session_state.get(f"theory_{index}", ""),
                "evidence": st.session_state.get(f"evidence_{index}", ""),
                "fixes": bool(st.session_state.get(f"fixes_{index}", False)),
            }
            for index in range(len(st.session_state.theories))
        ],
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
        theories.append(
            {
                "text": str(item.get("text") or ""),
                "evidence": str(item.get("evidence") or ""),
                "fixes": bool(item.get("fixes")),
            }
        )
    tables = []
    if folder:
        parsed = parse_case_md((CASES_DIR / folder / "case.md").read_text(encoding="utf-8"))
        tables = list(parsed.get("tables") or [])
    apply_case_state(
        {
            "name": str(draft.get("name") or ""),
            "issue": str(draft.get("issue") or ""),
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
        theories.append({"text": "", "evidence": "", "fixes": False})
    source = theory or {}
    current = {
        "text": str(source.get("text", st.session_state.get(f"theory_{index}", "")) or ""),
        "evidence": str(source.get("evidence", st.session_state.get(f"evidence_{index}", "")) or ""),
        "fixes": bool(source.get("fixes", st.session_state.get(f"fixes_{index}", False))),
    }
    if index == len(theories):
        theories.append(current)
    else:
        theories[index] = current
    payload = {
        "name": parsed.get("name") or saved_name,
        "date": parsed.get("date") or case_date,
        "issue": parsed.get("issue", ""),
        "theories": theories,
        "tables": list(parsed.get("tables") or []),
    }
    (folder / "case.md").write_text(render_case_md(payload), encoding="utf-8")
    st.success(f"Saved theory {index + 1}")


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
    case_folder = st.session_state.get("open_case_folder", "")
    if case_folder:
        data_dir = CASES_DIR / case_folder / "data"
        with st.expander("Add data"):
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
    if st.session_state.case_files:
        st.caption("Saved tables")
        for item in st.session_state.case_files:
            st.write(f"{item['file']} | {item['rows']} rows | {item['note']}")
    st.text_area("Customer issue", key="customer_issue")
    if st.button("Add theory"):
        st.session_state.theories.append({})
        queue_draft_replace()
        st.rerun()
    if "pending_remove_theory" in st.session_state:
        remove_theory(st.session_state.pop("pending_remove_theory"))
        for key in [key for key in st.session_state if key.startswith("remove_theory_")]:
            del st.session_state[key]
        queue_draft_replace()
    resolved = []
    for i in range(len(st.session_state.theories)):
        fields, actions = st.columns([5, 1], vertical_alignment="center")
        with fields:
            st.text_area(f"Theory {i + 1}", key=f"theory_{i}")
            st.text_area("Evidence", key=f"evidence_{i}")
            if st.checkbox("This evidence fixes the issue", key=f"fixes_{i}"):
                resolved.append(i + 1)
        with actions:
            st.button("Save theory", key=f"save_theory_{i}")
            if st.button("Remove theory", key=f"remove_theory_{i}"):
                st.session_state.pending_remove_theory = i
                st.rerun()
    if resolved:
        names = ", ".join(f"Theory {n}" for n in resolved)
        st.success(f"Issue resolved by {names}")
    elif st.session_state.theories:
        st.info("Issue open. Add another theory if this evidence does not fix it.")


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
    if "filter_column" in st.session_state and st.session_state.filter_column not in list(current.columns):
        st.session_state.filter_column = list(current.columns)[0]
    filter_column = st.selectbox("Filter column", list(current.columns), key="filter_column")
    filter_text = st.text_input("Contains", key="filter_text")
    entire_col, filtered_col = st.columns(2)
    if entire_col.button("Add entire table"):
        remember_case_table(current, selected, filtered=False, note="entire")
    if filtered_col.button("Add filtered table"):
        if not filter_text.strip():
            st.error("Type the text to keep.")
        elif filter_column not in current.columns:
            st.error("Choose a column.")
        else:
            mask = current[filter_column].astype(str).str.contains(filter_text.strip(), case=False, na=False)
            remember_case_table(
                current.loc[mask],
                selected,
                filtered=True,
                note=f"{filter_column} contains {filter_text.strip()}",
            )
    st.dataframe(current)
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
