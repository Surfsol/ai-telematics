import colorsys
import csv
import html
import io
import json
import re
import urllib.error
import urllib.request
import zlib
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pandas as pd
import streamlit as st

SUPPORTED = {".csv", ".json", ".jsonl", ".log"}
APP_DIR = Path(__file__).resolve().parent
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

  const pointStatus = (index) => {
    const root = document.querySelector(".st-key-status_row_" + index)
    if (!root) return null
    const selected = root.querySelector("[data-testid='stBaseButton-primary']")
    if (!selected) return "Unknown"
    const text = (selected.textContent || "").replace(/\s+/g, " ").trim()
    const match = text.match(/Functioning|Changed|Failed|Unknown/)
    return match ? match[0] : "Unknown"
  }

  const checkboxOn = (key) => {
    const root = document.querySelector(".st-key-" + key)
    if (!root) return null
    const box = root.querySelector("input[type=checkbox]")
    if (!box) return null
    return !!box.checked
  }

  const readPoints = () => readIndexed(
    (index) => control("point_name_" + index) || control("functioning_" + index) || control("failed_" + index)
      || document.querySelector(".st-key-status_row_" + index),
    (index) => {
      const name = control("point_name_" + index)
      const hops = control("hops_" + index)
      const definition = control("definition_" + index)
      const priorHop = control("prior_hop_" + index)
      const functioning = control("functioning_" + index)
      const failed = control("failed_" + index)
      const notIssue = control("not_issue_" + index)
      const peer = control("peer_" + index)
      const sequence = control("sequence_" + index)
      const causes = control("causes_" + index)
      const fix = control("fix_" + index)
      return {
        name: name ? name.value : "",
        hops: hops ? hops.value : null,
        definition: definition ? definition.value : null,
        prior_hop: priorHop ? priorHop.value : null,
        functioning: functioning ? functioning.value : "",
        failed: failed ? failed.value : "",
        not_issue: notIssue ? notIssue.value : null,
        peer: peer ? peer.value : null,
        peer_same: checkboxOn("peer_same_" + index),
        status: pointStatus(index) || "Unknown",
        sequence: sequence ? sequence.value : null,
        causes: causes ? causes.value : null,
        fix: fix ? fix.value : null,
      }
    },
  )

  const splitLines = (text) => text.split(/\r?\n/).map((line) => line.trim().replace(/^\d+\.\s*/, "")).filter((line) => line)

  const readSteps = () => {
    const text = widgetText("steps_text")
    if (text === null) return null
    return splitLines(text)
  }

  const mergePoint = (point, prior) => {
    const keep = (value, fallback) => (value === null || value === undefined ? (fallback || "") : value)
    return {
      name: point.name,
      hops: keep(point.hops, prior.hops),
      definition: keep(point.definition, prior.definition),
      prior_hop: keep(point.prior_hop, prior.prior_hop),
      functioning: point.functioning,
      failed: point.failed,
      not_issue: keep(point.not_issue, prior.not_issue),
      peer: keep(point.peer, prior.peer),
      peer_same: point.peer_same === null || point.peer_same === undefined ? !!prior.peer_same : point.peer_same,
      status: point.status || prior.status || "Unknown",
      sequence: keep(point.sequence, prior.sequence),
      causes: keep(point.causes, prior.causes),
      fix: keep(point.fix, prior.fix),
    }
  }

  const writeFromDom = () => {
    const name = control("case_name")
    const issue = control("customer_issue")
    const requirements = widgetText("requirements")
    const connections = widgetText("connections")
    const fileZone = widgetText("file_zone")
    const customerZone = widgetText("customer_zone")
    const normalization = widgetText("normalization")
    const prior = widgetText("previous_fixes")
    const webhook = widgetText("webhook_summary")
    const points = readPoints()
    if (!name && !issue && requirements === null && connections === null && fileZone === null && customerZone === null && normalization === null && prior === null && webhook === null && !points) return
    const folder = window.__caseDraftFolder || ""
    const store = readStore()
    const previous = store.cases[folder] || {}
    const storedPoints = Array.isArray(previous.points) ? previous.points : []
    store.cases[folder] = {
      folder,
      name: name ? name.value : "",
      issue: issue ? issue.value : "",
      requirements: requirements === null ? (previous.requirements || "") : requirements,
      connections: connections === null ? (previous.connections || "") : connections,
      file_zone: fileZone === null ? (previous.file_zone || "") : fileZone,
      customer_zone: customerZone === null ? (previous.customer_zone || "") : customerZone,
      normalization: normalization === null ? (previous.normalization || "") : normalization,
      prior: prior === null ? (previous.prior || "") : prior,
      webhook: webhook === null ? (previous.webhook || "") : webhook,
      steps: readSteps() || previous.steps || [],
      points: points ? points.map((point, index) => mergePoint(point, storedPoints[index] || {})) : storedPoints,
      theories: previous.theories || [],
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
    if (window.__caseDraftListenerVersion !== 21) {
    if (window.__caseDraftOnEdit) {
      document.removeEventListener("input", window.__caseDraftOnEdit, true)
      document.removeEventListener("change", window.__caseDraftOnEdit, true)
      document.removeEventListener("click", window.__caseDraftOnEdit, true)
    }
    if (window.__caseDraftOnSave) {
      document.removeEventListener("click", window.__caseDraftOnSave, true)
    }
    window.__caseDraftListenerVersion = 21
    window.__caseDraftOnEdit = (event) => {
      const key = fieldKey(event.target)
      if (
        key === "case_name" || key === "customer_issue" || key === "requirements" || key === "connections" || key === "steps_text"
        || key === "file_zone" || key === "customer_zone" || key === "normalization" || key === "previous_fixes"
        || key === "webhook_summary"
        || /^(point_name|hops|definition|prior_hop|functioning|failed|not_issue|peer|peer_same|status|sequence|causes|fix)_\d+$/.test(key)
      ) {
        writeFromDom()
      }
    }
    window.__caseDraftOnSave = (event) => {
      const key = fieldKey(event.target)
      if (!key.startsWith("save_point_")) return
      const index = Number(key.slice("save_point_".length))
      if (!Number.isInteger(index)) return
      writeFromDom()
      const points = readPoints() || []
      const stored = (readStore().cases[window.__caseDraftFolder || ""] || {}).points || []
      const point = mergePoint(points[index] || { name: "", functioning: "", failed: "", status: "Unknown" }, stored[index] || {})
      if (window.__caseDraftSend) window.__caseDraftSend("save_request", { index, point })
    }
    document.addEventListener("input", window.__caseDraftOnEdit, true)
    document.addEventListener("change", window.__caseDraftOnEdit, true)
    document.addEventListener("click", window.__caseDraftOnEdit, true)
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

_VEHICLE_COLOR_JS = r"""
export default function (component) {
  const colors = (component.data && component.data.colors) || {}
  const paint = () => {
    document.querySelectorAll("[role=option]").forEach((el) => {
      const name = (el.textContent || "").trim()
      const color = colors[name]
      if (!color) return
      el.style.color = color
      el.querySelectorAll("*").forEach((child) => {
        child.style.color = color
      })
    })
  }
  paint()
  if (window.__vehicleColorObserver) window.__vehicleColorObserver.disconnect()
  window.__vehicleColorObserver = new MutationObserver(paint)
  window.__vehicleColorObserver.observe(document.body, { childList: true, subtree: true })
}
"""

_VEHICLE_COLOR = st.components.v2.component(
    "vehicle_colors",
    html="<div></div>",
    css=":host { display: none; }",
    js=_VEHICLE_COLOR_JS,
)

_LISTEN_JS = r"""
export default function (component) {
  const { parentElement, key } = component
  const playBtn = parentElement.querySelector("[data-act=play]")
  const pauseBtn = parentElement.querySelector("[data-act=pause]")
  const stopBtn = parentElement.querySelector("[data-act=stop]")
  if (!playBtn || !pauseBtn || !stopBtn) return
  const id = key || ""

  if (!document.getElementById("case-speak-mark-style")) {
    const style = document.createElement("style")
    style.id = "case-speak-mark-style"
    style.textContent = "mark.case-speak-word { background: #ffe0b2; color: inherit; }"
    document.head.appendChild(style)
  }

  const speechState = () => window.__caseSpeak || (window.__caseSpeak = {
    id: "",
    token: 0,
    playing: false,
    paused: false,
    parts: [],
    resumeAt: 0,
    target: "",
    highlight: "",
    domFrom: 0,
    domNext: 0,
  })
  const watchers = () => window.__caseSpeakWatchers || (window.__caseSpeakWatchers = new Map())

  const notify = () => {
    for (const paint of watchers().values()) paint()
  }

  const readText = () => {
    const payload = component.data || {}
    if (typeof payload.text === "string") return payload.text.replace(/`/g, "")
    const target = payload.target || ""
    if (!target) return ""
    const root = document.querySelector(".st-key-" + target)
    if (!root) return ""
    const area = root.querySelector("textarea")
    if (area) return area.value || ""
    const field = root.querySelector("input:not([type=checkbox]):not([type=radio])")
    return field ? field.value || "" : ""
  }

  const piecesOf = (text) => {
    const pieces = []
    const lineRe = /[^\r\n]+/g
    let lineMatch
    while ((lineMatch = lineRe.exec(text))) {
      const raw = lineMatch[0]
      const lead = raw.match(/^\s*/)[0].length
      const core = raw.slice(lead).trimEnd()
      if (!core) continue
      const coreBase = lineMatch.index + lead
      const bounds = [0]
      const splitRe = /(?<!\d)(?<=[.!?])\s+/g
      let split
      while ((split = splitRe.exec(core))) bounds.push(split.index + split[0].length)
      bounds.push(core.length)
      for (let i = 0; i < bounds.length - 1; i += 1) {
        let from = bounds[i]
        const to = bounds[i + 1]
        while (from < to && /\s/.test(core[from])) from += 1
        let endBound = to
        while (endBound > from && /\s/.test(core[endBound - 1])) endBound -= 1
        let cursor = from
        while (cursor < endBound) {
          if (endBound - cursor <= 220) {
            pieces.push({ text: core.slice(cursor, endBound), start: coreBase + cursor })
            break
          }
          let cut = core.lastIndexOf(", ", cursor + 220)
          if (cut < cursor + 40) cut = core.lastIndexOf(" ", cursor + 220)
          if (cut < cursor + 40) cut = cursor + 220
          let end = cut
          while (end > cursor && /\s/.test(core[end - 1])) end -= 1
          if (end <= cursor) end = Math.min(endBound, cursor + 220)
          pieces.push({ text: core.slice(cursor, end), start: coreBase + cursor })
          cursor = cut
          while (cursor < endBound && /[,\s]/.test(core[cursor])) cursor += 1
        }
      }
    }
    return pieces
  }

  const pieceIndexFor = (parts, abs) => {
    for (let i = 0; i < parts.length; i += 1) {
      const next = parts[i + 1]
      if (!next || abs < next.start) return i
    }
    return parts.length
  }

  const wordLen = (spoken, index) => {
    let end = index
    while (end < spoken.length && !/\s/.test(spoken[end])) end += 1
    return Math.max(1, end - index)
  }

  const clearMarks = () => {
    document.querySelectorAll("mark.case-speak-word").forEach((mark) => {
      const parent = mark.parentNode
      if (!parent) return
      while (mark.firstChild) parent.insertBefore(mark.firstChild, mark)
      parent.removeChild(mark)
      parent.normalize()
    })
  }

  const clearSelection = (target) => {
    if (!target) return
    const root = document.querySelector(".st-key-" + target)
    const area = root && (root.querySelector("textarea") || root.querySelector("input:not([type=checkbox]):not([type=radio])"))
    if (!area || area.selectionStart === area.selectionEnd) return
    const pos = area.selectionEnd
    area.setSelectionRange(pos, pos)
  }

  const selectField = (target, start, length) => {
    const root = document.querySelector(".st-key-" + target)
    const area = root && (root.querySelector("textarea") || root.querySelector("input:not([type=checkbox]):not([type=radio])"))
    if (!area) return
    const end = Math.min(area.value.length, start + length)
    if (document.activeElement !== area) area.focus({ preventScroll: true })
    area.setSelectionRange(start, Math.max(start, end))
  }

  const markShown = (root, word, from) => {
    clearMarks()
    if (!word) return from
    const nodes = []
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
    let node
    while ((node = walker.nextNode())) nodes.push(node)
    let cum = 0
    for (const textNode of nodes) {
      const value = textNode.nodeValue || ""
      const start = cum
      cum += value.length
      if (cum < from) continue
      let at = value.indexOf(word, Math.max(0, from - start))
      while (at >= 0) {
        const before = at === 0 ? "" : value[at - 1]
        const after = value[at + word.length] || ""
        if (!/[\p{L}\p{N}]/u.test(before) && !/[\p{L}\p{N}]/u.test(after)) break
        at = value.indexOf(word, at + 1)
      }
      if (at < 0) continue
      const range = document.createRange()
      range.setStart(textNode, at)
      range.setEnd(textNode, at + word.length)
      const mark = document.createElement("mark")
      mark.className = "case-speak-word"
      try {
        range.surroundContents(mark)
      } catch (error) {
        return from
      }
      mark.scrollIntoView({ block: "nearest", inline: "nearest" })
      return start + at
    }
    return -1
  }

  const paint = () => {
    const current = speechState()
    playBtn.classList.toggle("is-playing", !!(current.id === id && current.playing))
  }
  watchers().set(id, paint)
  paint()

  const begin = (fromAbs, fresh) => {
    const synth = window.speechSynthesis
    if (!synth) return
    const text = readText()
    if (!text.trim()) return
    const current = speechState()
    const previousTarget = current.target
    if (fresh || current.id !== id) {
      clearMarks()
      if (previousTarget && previousTarget !== ((component.data || {}).target || "")) clearSelection(previousTarget)
    }
    current.token += 1
    const token = current.token
    const payload = component.data || {}
    current.id = id
    current.playing = true
    current.paused = false
    current.target = payload.target || ""
    current.highlight = payload.highlight || ""
    if (fresh) {
      current.parts = piecesOf(text)
      current.domFrom = 0
      current.domNext = 0
      fromAbs = current.parts.length ? current.parts[0].start : 0
    }
    if (!current.parts.length) {
      current.playing = false
      current.paused = false
      current.id = ""
      notify()
      return
    }
    current.resumeAt = fromAbs
    synth.cancel()
    notify()

    const speakAt = (index, abs) => {
      if (current.id !== id || current.token !== token) return
      if (index >= current.parts.length) {
        current.playing = false
        current.paused = false
        current.id = ""
        clearMarks()
        clearSelection(current.target)
        notify()
        return
      }
      const piece = current.parts[index]
      let local = Math.max(0, abs - piece.start)
      let spoken = piece.text.slice(local)
      const lead = spoken.length - spoken.trimStart().length
      spoken = spoken.trim()
      if (!spoken) {
        const next = current.parts[index + 1]
        speakAt(index + 1, next ? next.start : abs)
        return
      }
      const absStart = piece.start + local + lead
      const utterance = new SpeechSynthesisUtterance(spoken)
      const show = (localIndex, length) => {
        if (current.token !== token) return
        const at = absStart + localIndex
        current.resumeAt = at
        if (current.target) {
          selectField(current.target, at, length)
          return
        }
        if (!current.highlight) return
        const root = document.querySelector(".st-key-" + current.highlight)
        if (!root) return
        const word = spoken.slice(localIndex, localIndex + length)
        const found = markShown(root, word, current.domNext || 0)
        if (found < 0) return
        current.domFrom = found
        current.domNext = found + word.length
      }
      utterance.onboundary = (event) => {
        if (current.token !== token || current.id !== id) return
        if (event.name && event.name !== "word") return
        if (event.charIndex === 0 && current.resumeAt === absStart) return
        const length = event.charLength > 0 ? event.charLength : wordLen(spoken, event.charIndex)
        show(event.charIndex, length)
      }
      utterance.onend = () => {
        if (current.token !== token || current.id !== id) return
        const next = current.parts[index + 1]
        speakAt(index + 1, next ? next.start : 0)
      }
      show(0, wordLen(spoken, 0))
      synth.speak(utterance)
    }
    window.setTimeout(() => speakAt(pieceIndexFor(current.parts, fromAbs), fromAbs), 0)
  }

  playBtn.onclick = () => {
    const current = speechState()
    if (current.id === id && current.paused) {
      begin(current.resumeAt, false)
      return
    }
    begin(0, true)
  }

  pauseBtn.onclick = () => {
    const synth = window.speechSynthesis
    const current = speechState()
    if (!synth || current.id !== id || !current.playing) return
    current.playing = false
    current.paused = true
    current.domNext = current.domFrom || 0
    current.token += 1
    synth.cancel()
    notify()
  }

  stopBtn.onclick = () => {
    const synth = window.speechSynthesis
    const current = speechState()
    if (current.id !== id) return
    const target = current.target
    current.token += 1
    current.playing = false
    current.paused = false
    current.id = ""
    current.domFrom = 0
    current.domNext = 0
    if (synth) synth.cancel()
    clearMarks()
    clearSelection(target)
    notify()
  }

  return () => {
    watchers().delete(id)
    const current = window.__caseSpeak
    if (!current || current.id !== id) return
    const target = current.target
    current.token += 1
    current.playing = false
    current.paused = false
    current.id = ""
    if (window.speechSynthesis) window.speechSynthesis.cancel()
    clearMarks()
    clearSelection(target)
    notify()
  }
}
"""

_LISTEN_HTML = """
<div class="row">
  <button type="button" data-act="play" aria-label="Play"><svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path fill="currentColor" d="M8 5v14l11-7z"/></svg></button>
  <button type="button" data-act="pause" aria-label="Pause"><svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path fill="currentColor" d="M6 5h4v14H6zm8 0h4v14h-4z"/></svg></button>
  <button type="button" data-act="stop" aria-label="Stop"><svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path fill="currentColor" d="M6 6h12v12H6z"/></svg></button>
</div>
"""

_LISTEN = st.components.v2.component(
    "listen",
    html=_LISTEN_HTML,
    css="""
.row { display: flex; gap: 0.25rem; }
button {
  font: inherit;
  color: var(--st-text-color);
  background: var(--st-secondary-background-color);
  border: 1px solid var(--st-primary-color);
  border-radius: 0.5rem;
  padding: 0.28rem 0.35rem;
  cursor: pointer;
  line-height: 0;
}
button.is-playing {
  background: #f57c00;
  border-color: #f57c00;
  color: #fff;
}
:host { display: block; width: fit-content; }
""",
    js=_LISTEN_JS,
)


def listen(*, key: str, target: str = "", text: str | None = None, highlight: str = ""):
    payload = {"target": target, "highlight": highlight}
    if text is not None:
        payload["text"] = text
    _LISTEN(data=payload, key=key, width="content", height="content")


def spoken_text_area(label: str, *, key: str, **kwargs):
    with st.container(horizontal=True, vertical_alignment="top"):
        text = st.text_area(label, key=key, **kwargs)
        listen(target=key, key=f"listen_{key}")
    return text


@st.fragment(run_every=2)
def show_latest_reply():
    path = CASES_DIR / "chat-responses.md"
    mtime = path.stat().st_mtime if path.is_file() else None
    if st.session_state.get("chat_response_mtime") != mtime:
        st.session_state.chat_response = path.read_text(encoding="utf-8") if path.is_file() else ""
        st.session_state.chat_response_mtime = mtime
    st.text_area("Assistant response", key="chat_response", height=160)
    listen(target="chat_response", key="listen_chat_response")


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


def open_case_dir() -> Path | None:
    folder = st.session_state.get("open_case_folder", "")
    if not folder:
        return None
    return CASES_DIR / folder


def catalog_path() -> Path | None:
    folder = open_case_dir()
    if folder is None:
        return None
    return folder / "table-descriptions.md"


def queue_case_descriptions():
    path = catalog_path()
    catalog = read_catalog(path) if path else {}
    pending = {
        name: catalog.get(name, {}).get("description", "")
        for name in st.session_state.get("tables") or {}
    }
    for name, entry in catalog.items():
        pending.setdefault(name, entry.get("description", ""))
    for key in list(st.session_state.keys()):
        if isinstance(key, str) and key.startswith("description_"):
            del st.session_state[key]
    st.session_state.pending_descriptions = pending


def read_catalog(path: Path | None = None) -> dict[str, dict[str, str]]:
    if path is None:
        path = catalog_path()
    if path is None or not path.is_file():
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


def write_catalog(entries: dict[str, dict[str, str]], path: Path | None = None):
    if path is None:
        path = catalog_path()
    if path is None:
        return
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


def ensure_entries(items: list[tuple[str, str]], path: Path | None = None):
    if path is None:
        path = catalog_path()
    if path is None:
        return
    entries = read_catalog(path)
    for name, file_path in items:
        if name in entries:
            entries[name]["path"] = file_path
        else:
            entries[name] = {"path": file_path, "description": ""}
    write_catalog(entries, path)


def safe_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]', "_", name.strip())
    return cleaned or "table"


def _json_object_line(line: str) -> bool:
    try:
        value = json.loads(line)
    except json.JSONDecodeError:
        return False
    return isinstance(value, dict)


def api_table_body(body: bytes, content_type: str) -> tuple[str, str]:
    """Return a table suffix and file text, or raise ValueError."""
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("The response was not text.") from exc
    stripped = text.strip()
    if not stripped:
        raise ValueError("The response was empty.")
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError:
        data = None
    if isinstance(data, list):
        return ".json", json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if isinstance(data, dict):
        lists = [value for value in data.values() if isinstance(value, list)]
        if len(lists) == 1 and all(isinstance(item, dict) for item in lists[0]):
            return ".json", json.dumps(lists[0], ensure_ascii=False, indent=2) + "\n"
        return ".json", json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    lines = [line.strip() for line in stripped.splitlines() if line.strip() and not line.strip().startswith("#")]
    if lines and all(_json_object_line(line) for line in lines):
        return ".jsonl", "\n".join(lines) + "\n"
    if "csv" in content_type.lower() or (stripped.splitlines() and "," in stripped.splitlines()[0]):
        return ".csv", text if text.endswith("\n") else text + "\n"
    raise ValueError("The response is not a table.")


def api_save_name(name: str, suffix: str) -> str:
    cleaned = safe_filename(name)
    stem = Path(cleaned)
    if stem.suffix.lower() in {".csv", ".json", ".jsonl"}:
        return f"{stem.stem}{suffix}"
    return f"{cleaned}{suffix}"


def fetch_api_response(url: str, header_name: str, header_value: str) -> tuple[int, str]:
    """Return the status code and response text. Raise ValueError when the request does not return."""
    headers = {
        "Accept": "application/json, text/csv, application/x-ndjson, */*",
        "User-Agent": "Mozilla/5.0",
    }
    if header_name or header_value:
        if not header_name or not header_value:
            raise ValueError("Enter both the header name and the header value.")
        if header_name.lower() == "user-agent":
            headers["User-Agent"] = header_value
        else:
            headers[header_name] = header_value
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = response.read()
            status = response.status
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        status = exc.code
    except urllib.error.URLError as exc:
        raise ValueError(f"Could not reach the API. {exc.reason}") from exc
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("The response was not text.") from exc
    return status, text


def save_merged_table(name: str, df: pd.DataFrame) -> Path | None:
    folder = open_case_dir()
    if folder is None or not (folder / "case.md").is_file():
        return None
    merged_dir = folder / "merged"
    merged_dir.mkdir(parents=True, exist_ok=True)
    out = merged_dir / f"{safe_filename(name)}.csv"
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
    st.session_state.setdefault("points", [])
    st.session_state.setdefault("steps", [])
    st.session_state.setdefault("file_zone", "")
    st.session_state.setdefault("customer_zone", "")
    st.session_state.setdefault("open_case_folder", "")
    st.session_state.setdefault("loaded_case", "")
    st.session_state.setdefault("case_files", [])
    st.session_state.setdefault("saved_case_fields", None)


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


def diagram_source(text: str) -> str:
    lines = str(text or "").strip().splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
    return "\n".join(lines).strip()


def reference_mermaid_blocks(path: Path | None = None) -> list[str]:
    source_path = path or (APP_DIR / "reference" / "device-networks.md")
    if not source_path.is_file():
        return []
    text = source_path.read_text(encoding="utf-8")
    blocks = []
    for part in re.split(r"```mermaid[^\n]*\n", text)[1:]:
        chart = diagram_source(part.split("```", 1)[0])
        if chart:
            blocks.append(chart)
    return blocks


def mermaid_section(lines: list[str], heading: str, source: str):
    lines.extend([f"## {heading}", ""])
    body = diagram_source(source)
    if body:
        lines.extend(["```mermaid", body, "```", ""])


def column_named(frame: pd.DataFrame, names: tuple[str, ...]) -> str | None:
    lookup = {str(column).strip().lower(): column for column in frame.columns}
    for name in names:
        if name in lookup:
            return lookup[name]
    return None


_COUNT_WORDS = {
    1: "one",
    2: "two",
    3: "three",
    4: "four",
    5: "five",
    6: "six",
    7: "seven",
    8: "eight",
    9: "nine",
    10: "ten",
}


def _plain(value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = str(value).strip()
    if text.lower() == "nan":
        return ""
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return text


def _as_list(value) -> list:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    if isinstance(value, dict):
        return []
    if isinstance(value, str):
        text = value.strip()
        return [text] if text else []
    if isinstance(value, (list, tuple)):
        return list(value)
    if hasattr(value, "tolist") and not isinstance(value, (str, bytes)):
        return _as_list(value.tolist())
    return [value]


def _text_list(value) -> list[str]:
    items = []
    for item in _as_list(value):
        text = _plain(item)
        if text and text not in items:
            items.append(text)
    return items


def _join_and(items: list[str]) -> str:
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + ", and " + items[-1]


def _status_label(value) -> str:
    text = _plain(value)
    if text.isdigit() and 100 <= int(text) <= 599:
        return f"HTTP {text}"
    return text


def _first_column_value(frame: pd.DataFrame, names: tuple[str, ...]):
    column = column_named(frame, names)
    if column is None or frame.empty:
        return None
    return frame.iloc[0][column]


def _unique_column(frame: pd.DataFrame, names: tuple[str, ...]) -> list[str]:
    column = column_named(frame, names)
    if column is None:
        return []
    found = []
    for value in frame[column].tolist():
        text = _plain(value)
        if text and text not in found:
            found.append(text)
    return found


def _webhook_frames(tables: dict) -> list[pd.DataFrame]:
    frames = []
    for name, frame in tables.items():
        if "webhook" not in str(name).lower() or not isinstance(frame, pd.DataFrame) or frame.empty:
            continue
        frames.append(frame)
    return frames


def _is_webhook_config(frame: pd.DataFrame) -> bool:
    return column_named(frame, ("endpoint", "event_types", "monitoring_notes", "sample_error_response", "authentication")) is not None and (
        len(frame) == 1 or column_named(frame, ("http_status", "status")) is None
    )


def _is_webhook_delivery(frame: pd.DataFrame) -> bool:
    if column_named(frame, ("http_status", "status")) is None:
        return False
    if len(frame) == 1 and _is_webhook_config(frame):
        return False
    return True


def _status_detail(frame: pd.DataFrame, error_col: str | None, subject_col: str | None) -> str:
    subjects = []
    if subject_col is not None:
        for value in frame[subject_col].tolist():
            text = _plain(value)
            if text and text not in subjects:
                subjects.append(text)
    errors = []
    if error_col is not None:
        errors = [_plain(value) for value in frame[error_col].tolist() if _plain(value)]
    count = len(frame)
    if subjects and len(subjects) <= 2 and not errors:
        return _join_and(subjects)
    if count == 2:
        return "two"
    word = _COUNT_WORDS.get(count, str(count))
    noun = "delivery" if count == 1 else "deliveries"
    return f"{word} {noun}"


def _attempt_phrase(attempts: list[str]) -> str:
    if not attempts:
        return ""
    if len(attempts) == 1:
        return f"attempt {attempts[0]}"
    return "attempts " + _join_and(attempts)


def _error_sentences(frame: pd.DataFrame) -> list[str]:
    error_col = column_named(frame, ("response_error", "body", "error", "message"))
    if error_col is None:
        return []
    status_col = column_named(frame, ("http_status", "status"))
    subject_col = column_named(frame, ("vehicle_id", "unit_id", "device_id"))
    attempt_col = column_named(frame, ("attempt",))
    groups: dict[tuple[str, str, str], list[str]] = {}
    order: list[tuple[str, str, str]] = []
    failed_subjects: set[str] = set()
    success_after: dict[str, list[tuple[str, str]]] = {}
    for _, row in frame.iterrows():
        error = _plain(row[error_col])
        status = _status_label(row[status_col]) if status_col else ""
        subject = _plain(row[subject_col]) if subject_col else ""
        attempt = _plain(row[attempt_col]) if attempt_col else ""
        if error:
            key = (subject, status, error)
            if key not in groups:
                groups[key] = []
                order.append(key)
            if attempt and attempt not in groups[key]:
                groups[key].append(attempt)
            failed_subjects.add(subject)
        elif subject in failed_subjects and status:
            success_after.setdefault(subject, []).append((attempt, status))
    if attempt_col is None:
        merged: dict[tuple[str, str], list[str]] = {}
        merged_order: list[tuple[str, str]] = []
        for subject, status, error in order:
            key = (status, error)
            if key not in merged:
                merged[key] = []
                merged_order.append(key)
            if subject and subject not in merged[key]:
                merged[key].append(subject)
        sentences = []
        for status, error in merged_order:
            subjects = merged[(status, error)]
            who = _join_and(subjects) if subjects else "A delivery"
            verb = "returns" if len(subjects) == 1 else "return"
            sentences.append(f"{who} {verb} {status} {error}.".replace("  ", " "))
        return sentences
    sentences = []
    reported_success: set[str] = set()
    for subject, status, error in order:
        attempts = groups[(subject, status, error)]
        who = subject or "A delivery"
        if attempts:
            phrase = _attempt_phrase(attempts)
            verb = "returns" if len(attempts) == 1 else "return"
            sentences.append(f"{who} {phrase} {verb} {status} {error}.")
        else:
            sentences.append(f"{who} returns {status} {error}.")
        if subject in reported_success:
            continue
        reported_success.add(subject)
        by_status: dict[str, list[str]] = {}
        status_order: list[str] = []
        for attempt, ok_status in success_after.get(subject, []):
            if ok_status not in by_status:
                by_status[ok_status] = []
                status_order.append(ok_status)
            if attempt and attempt not in by_status[ok_status]:
                by_status[ok_status].append(attempt)
        for ok_status in status_order:
            ok_attempts = by_status[ok_status]
            if ok_attempts:
                phrase = _attempt_phrase(ok_attempts)
                verb = "returns" if len(ok_attempts) == 1 else "return"
                sentences.append(f"{phrase[:1].upper()}{phrase[1:]} {verb} {ok_status}.")
            else:
                sentences.append(f"A later delivery returns {ok_status}.")
    return sentences


def _sample_error_sentence(value) -> str:
    if not isinstance(value, dict):
        return ""
    error = _plain(value.get("error"))
    message = _plain(value.get("message"))
    vehicle = _plain(value.get("vehicle_id") or value.get("unit_id") or "")
    bits = []
    if error:
        bits.append(error)
    if message:
        bits.append(f'"{message}"')
    if vehicle:
        bits.append(f"vehicle {vehicle}")
    if not bits:
        return ""
    return "The sample error is " + ", ".join(bits) + "."


def webhook_summary(tables: dict) -> str:
    """Info sent, response types, and errors from webhook tables."""
    frames = _webhook_frames(tables or {})
    configs = [frame for frame in frames if _is_webhook_config(frame)]
    deliveries = [frame for frame in frames if _is_webhook_delivery(frame)]
    if not configs and not deliveries:
        return ""
    delivery = pd.concat(deliveries, ignore_index=True) if deliveries else pd.DataFrame()
    info = []
    endpoint = ""
    auth = ""
    retries = ""
    subscribed: list[str] = []
    notes: list[str] = []
    sample = ""
    for frame in configs:
        endpoint = endpoint or _plain(_first_column_value(frame, ("endpoint", "target")))
        auth = auth or _plain(_first_column_value(frame, ("authentication",)))
        retries = retries or _plain(_first_column_value(frame, ("retry_policy_attempts",)))
        for item in _text_list(_first_column_value(frame, ("event_types",))):
            if item not in subscribed:
                subscribed.append(item)
        for item in _text_list(_first_column_value(frame, ("monitoring_notes",))):
            sentence = item if item.endswith(".") else item + "."
            if sentence not in notes:
                notes.append(sentence)
        if not sample:
            sample = _sample_error_sentence(_first_column_value(frame, ("sample_error_response",)))
    if not endpoint and not delivery.empty:
        targets = _unique_column(delivery, ("endpoint", "target"))
        if len(targets) == 1:
            endpoint = targets[0]
    opening = []
    if endpoint:
        opening.append(f"Endpoint {endpoint}")
    if auth:
        opening.append(auth)
    if retries:
        opening.append(f"{retries} attempts")
    if opening:
        info.append(", ".join(opening) + ".")
    if subscribed:
        info.append(f"Subscribed events are {_join_and(subscribed)}.")
    if not delivery.empty:
        sent = _unique_column(delivery, ("event_type", "event"))
        subjects = _unique_column(delivery, ("vehicle_id", "unit_id", "device_id"))
        if sent and subjects:
            info.append(f"This extract sends {_join_and(sent)} for {_join_and(subjects)}.")
        elif sent:
            info.append(f"This extract sends {_join_and(sent)}.")
        elif subjects:
            info.append(f"This extract sends deliveries for {_join_and(subjects)}.")
    response = []
    if not delivery.empty:
        status_col = column_named(delivery, ("http_status", "status"))
        error_col = column_named(delivery, ("response_error", "body", "error", "message"))
        subject_col = column_named(delivery, ("vehicle_id", "unit_id", "device_id"))
        if status_col is not None:
            labels = []
            for status in _unique_column(delivery, ("http_status", "status")):
                rows = delivery[delivery[status_col].map(_plain) == status]
                detail = _status_detail(rows, error_col, subject_col)
                labels.append(f"{_status_label(status)} ({detail})")
            if labels:
                response.append(", ".join(labels) + ".")
    response.extend(notes)
    errors = _error_sentences(delivery) if not delivery.empty else []
    if sample:
        errors.append(sample)
    if not errors:
        errors.append("None in this extract.")
    blocks = []
    if info:
        blocks.append("Info sent. " + " ".join(info))
    if response:
        blocks.append("Response types. " + " ".join(response))
    blocks.append("Errors. " + " ".join(errors))
    return "\n\n".join(blocks)


def ensure_webhook_summary():
    if str(st.session_state.get("webhook_summary") or "").strip():
        return
    text = webhook_summary(st.session_state.get("tables") or {})
    if text.strip():
        st.session_state.webhook_summary = text


def location_table_names() -> list[str]:
    names = []
    for name, frame in (st.session_state.get("tables") or {}).items():
        if column_named(frame, ("lat", "latitude")) and column_named(frame, ("lon", "lng", "longitude")):
            names.append(name)
    return names


TRACK_COLORS = (
    ([33, 150, 243, 220], "blue"),
    ([245, 124, 0, 220], "orange"),
    ([46, 125, 50, 220], "green"),
    ([156, 39, 176, 220], "purple"),
    ([0, 150, 136, 220], "teal"),
)


def vehicle_color(index: int, label: str) -> tuple[list[int], str]:
    """Return the track color for one vehicle. The first five are named; later ones keep a hue from the id."""
    if index < len(TRACK_COLORS):
        return TRACK_COLORS[index]
    hue = (zlib.crc32(label.encode("utf-8")) % 360) / 360
    red, green, blue = colorsys.hsv_to_rgb(hue, 0.65, 0.75)
    return [round(red * 255), round(green * 255), round(blue * 255), 220], ""


def vehicle_color_css(labels: list[str]) -> str:
    rules = []
    for index, label in enumerate(labels):
        color, _name = vehicle_color(index, label)
        hex_color = f"#{color[0]:02x}{color[1]:02x}{color[2]:02x}"
        safe = label.replace("\\", "\\\\").replace('"', '\\"')
        rules.append(
            ".st-key-gps_vehicle_colors :has(> button[aria-label=\"Remove "
            f'{safe}"]) {{ background: {hex_color} !important; }}'
        )
        rules.append(
            ".st-key-gps_vehicle_colors button[aria-label=\"Remove "
            f'{safe}"], .st-key-gps_vehicle_colors :has(> button[aria-label="Remove {safe}"]) * '
            "{ color: #fff !important; }"
        )
        rules.append(
            f'.st-key-gps_vehicle_colors [role="option"][aria-label="{safe}"], '
            f'.st-key-gps_vehicle_colors [role="option"][data-key="{safe}"] '
            f"{{ color: {hex_color} !important; }}"
        )
    return " ".join(rules)


def clock_label(value, file_name: str, customer_name: str) -> str:
    file_zone = clock_zone(file_name) or ZoneInfo("UTC")
    customer_zone = clock_zone(customer_name)
    parsed = parse_times(pd.Series([value]), file_zone)
    if not pd.api.types.is_datetime64_any_dtype(parsed) or pd.isna(parsed.iloc[0]):
        text = str(value).strip()
        return "" if text.lower() in {"", "nan", "none", "nat"} else text
    instant = parsed.iloc[0]
    zone = customer_zone or file_zone
    if getattr(instant, "tzinfo", None) is not None:
        instant = instant.tz_convert(zone)
    return instant.strftime("%Y-%m-%d %H:%M")


def show_gps_map():
    st.markdown("**GPS tracking**")
    names = location_table_names()
    if not names:
        st.caption("No locations are loaded.")
        return
    preferred = next((name for name in names if "position" in name.lower()), names[0])
    if st.session_state.get("gps_table") not in names:
        st.session_state.gps_table = preferred
    selected = st.selectbox("Location table", names, key="gps_table")
    frame = st.session_state.tables[selected]
    lat_col = column_named(frame, ("lat", "latitude"))
    lon_col = column_named(frame, ("lon", "lng", "longitude"))
    points = frame.copy()
    points[lat_col] = pd.to_numeric(points[lat_col], errors="coerce")
    points[lon_col] = pd.to_numeric(points[lon_col], errors="coerce")
    points = points.dropna(subset=[lat_col, lon_col])
    if points.empty:
        st.caption("No locations are loaded.")
        return
    time_col = column_named(points, ("recorded_at_utc",))
    group_col = column_named(points, ("unit_id", "device_id"))
    if group_col is None:
        groups = [("track", points.sort_values(time_col) if time_col else points)]
    else:
        groups = []
        for label, group in points.groupby(group_col, sort=False):
            if time_col:
                group = group.sort_values(time_col)
            groups.append((label, group))
    labels = [str(label) for label, _group in groups]
    vehicle_key = f"gps_vehicles_{selected}"
    if vehicle_key not in st.session_state:
        st.session_state[vehicle_key] = labels
    else:
        st.session_state[vehicle_key] = [item for item in st.session_state[vehicle_key] if item in labels]
    st.markdown(
        f"<style>{vehicle_color_css(labels)}</style>",
        unsafe_allow_html=True,
    )
    color_map = {}
    for index, label in enumerate(labels):
        color, _name = vehicle_color(index, label)
        color_map[label] = f"#{color[0]:02x}{color[1]:02x}{color[2]:02x}"
    _VEHICLE_COLOR(data={"colors": color_map}, key="vehicle_color_paint", height=0)
    with st.container(key="gps_vehicle_colors"):
        chosen = set(st.multiselect("Vehicles", labels, key=vehicle_key))
    visible = [(index, label, group) for index, (label, group) in enumerate(groups) if str(label) in chosen]
    if not visible:
        st.caption("No vehicles selected.")
        return
    path_rows = []
    point_rows = []
    legend = []
    visible_points = []
    for index, label, group in visible:
        color, color_name = vehicle_color(index, str(label))
        legend.append(f"{label} in {color_name}" if color_name else str(label))
        path = [[float(row[lon_col]), float(row[lat_col])] for _, row in group.iterrows()]
        path_rows.append({"name": str(label), "path": path, "color": color})
        visible_points.append(group)
        for _, row in group.iterrows():
            when = ""
            if time_col:
                when = clock_label(
                    row[time_col],
                    st.session_state.get("file_zone", ""),
                    st.session_state.get("customer_zone", ""),
                )
            point_rows.append(
                {
                    "name": str(label),
                    "when": when,
                    "position": [float(row[lon_col]), float(row[lat_col])],
                    "color": color,
                }
            )
    shown = pd.concat(visible_points)
    st.caption(", ".join(legend))
    try:
        import pydeck as pdk
    except ImportError:
        st.error("The map library is not installed.")
        return
    span = max(
        float(shown[lat_col].max() - shown[lat_col].min()),
        float(shown[lon_col].max() - shown[lon_col].min()),
    )
    zoom = 12 if span < 0.05 else 11 if span < 0.2 else 10 if span < 0.5 else 9 if span < 1 else 8
    deck = pdk.Deck(
        map_provider="carto",
        map_style="light",
        initial_view_state=pdk.ViewState(
            latitude=float(shown[lat_col].mean()),
            longitude=float(shown[lon_col].mean()),
            zoom=zoom,
        ),
        layers=[
            pdk.Layer(
                "PathLayer",
                data=path_rows,
                get_path="path",
                get_color="color",
                width_min_pixels=3,
            ),
            pdk.Layer(
                "ScatterplotLayer",
                data=point_rows,
                get_position="position",
                get_fill_color="color",
                get_radius=40,
                radius_min_pixels=4,
                pickable=True,
            ),
        ],
        tooltip={"text": "{name}\n{when}"},
    )
    st.pydeck_chart(deck, alt="Vehicle tracks")


def show_diagram(label: str, key: str, placeholder: str, alt: str, *, edit: bool = True):
    if edit:
        text = st.text_area(label, key=key, height="content", placeholder=placeholder, persist_state="session")
    else:
        st.markdown(f"**{label}**")
        text = st.session_state.get(key, "")
    body = diagram_source(text or "")
    if body:
        st.mermaid_chart(body, alt=alt)


def show_sample_chart(index: int):
    blocks = reference_mermaid_blocks()
    if index >= len(blocks):
        st.error("That sample diagram is missing from reference/device-networks.md.")
        return
    st.mermaid_chart(blocks[index])


@st.dialog("Sample Layout on Truck", width="large")
def show_sample_layout_on_truck():
    show_sample_chart(0)


@st.dialog("Sample Layout Network", width="large")
def show_sample_layout_network():
    show_sample_chart(1)


def render_sample_layouts():
    row = st.container(horizontal=True)
    if row.button("Sample Layout on Truck", key="sample_layout_truck"):
        show_sample_layout_on_truck()
    if row.button("Sample Layout Network", key="sample_layout_network"):
        show_sample_layout_network()


POINT_STATUS = {
    "functioning": "Functioning",
    "changed": "Changed",
    "failed": "Failed",
    "unknown": "Unknown",
}
STATUS_HELP = {
    "Functioning": "This hop worked during the time this case covers, and Evidence it is functioning has an observation. With no observation the point stays Unknown.",
    "Changed": "This hop worked, and then what it did was different. Stopping is one kind of difference. It may also have kept going in a different way.",
    "Failed": "This hop did not work.",
    "Unknown": "No status is chosen yet. Choosing Functioning without an observation in Evidence it is functioning also leaves the point Unknown.",
}
ALIAS_GROUPS = {
    "unit": ("unit_id", "unit", "vehicle_id", "vehicle"),
    "plate": ("plate", "license_plate", "licence_plate", "registration"),
    "device": ("device_id", "device", "imei", "serial"),
    "account": ("account_id", "account"),
}
TIME_NAME = re.compile(r"(time|timestamp|_at|_utc|date)", re.I)
ISO_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}")
EVIDENCE_BREAK = re.compile(
    r"""(?<=\.)["']*\s+(?=[A-Z]|\S+\.(?i:csv|log|jsonl)\b)"""
)


def empty_point() -> dict:
    return {
        "name": "",
        "hops": "",
        "definition": "",
        "prior_hop": "",
        "functioning": "",
        "failed": "",
        "not_issue": "",
        "peer": "",
        "peer_same": False,
        "status": "unknown",
        "sequence": "",
        "causes": "",
        "fix": "",
    }


def point_status_label(value: str) -> str:
    return POINT_STATUS.get(str(value or "").strip().lower(), "Unknown")


def clean_point(item: dict) -> dict:
    row = empty_point()
    if not isinstance(item, dict):
        return row
    hops = item.get("hops", "")
    if isinstance(hops, list):
        hops = "\n".join(str(part) for part in hops)
    row.update(
        {
            "name": str(item.get("name") or item.get("text") or ""),
            "hops": str(hops or ""),
            "definition": str(item.get("definition") or ""),
            "prior_hop": str(item.get("prior_hop") or ""),
            "functioning": evidence_to_text(
                evidence_lines(item.get("functioning") if item.get("functioning") is not None else item.get("proves") or "")
            ),
            "failed": evidence_to_text(
                evidence_lines(item.get("failed") if item.get("failed") is not None else item.get("disproves") or "")
            ),
            "not_issue": str(item.get("not_issue") or ""),
            "peer": str(item.get("peer") or ""),
            "peer_same": bool(item.get("peer_same")),
            "status": point_status_label(item.get("status") or "unknown").lower(),
            "sequence": diagram_source(item.get("sequence") or ""),
            "causes": str(item.get("causes") or ""),
            "fix": str(item.get("fix") or ""),
        }
    )
    return row


def points_from_legacy(theories: list, sequence: str = "") -> list[dict]:
    points = []
    for item in theories:
        if not isinstance(item, dict):
            item = {}
        outcome = str(item.get("outcome") or "").strip().lower()
        if item.get("fixes") is True or outcome in {"proved", "yes", "true"}:
            status = "changed"
        elif outcome == "disproved":
            status = "functioning"
        else:
            status = "unknown"
        proves = item.get("proves")
        if proves is None:
            proves = item.get("evidence", "")
        text = str(item.get("text") or "").strip()
        points.append(
            clean_point(
                {
                    "name": text.splitlines()[0] if text else "",
                    "functioning": proves or "",
                    "failed": item.get("disproves") or "",
                    "status": status,
                }
            )
        )
    body = diagram_source(sequence)
    if body and points:
        for point in points:
            if point["status"] != "functioning":
                point["sequence"] = body
                break
        else:
            points[-1]["sequence"] = body
    return points


def hop_lines(text: str) -> list[str]:
    return [line.strip() for line in str(text or "").splitlines() if line.strip()]


def mermaid_label(text: str) -> str:
    return str(text or "").replace('"', "'").replace("[", "(").replace("]", ")").replace("\n", " ")


def points_diagram(points: list[dict]) -> str:
    lines = ["flowchart LR"]
    named = {}
    for index, point in enumerate(points):
        name = str(point.get("name") or "").strip() or f"Point {index + 1}"
        named.setdefault(name.casefold(), f"p{index}")
        lines.append(f'  p{index}["{mermaid_label(name)}"]')
        lines.append(f"  class p{index} {effective_status(point).lower()}")
    for index, point in enumerate(points):
        for hop in hop_lines(point.get("hops", "")):
            source = named.get(hop.casefold())
            if source and source != f"p{index}":
                lines.append(f"  {source} --> p{index}")
    lines.extend(
        [
            "  classDef functioning fill:#e8f5e9,stroke:#2e7d32,color:#1b5e20",
            "  classDef changed fill:#fff3e0,stroke:#ef6c00,color:#e65100",
            "  classDef failed fill:#ffebee,stroke:#c62828,color:#b71c1c",
            "  classDef unknown fill:#f5f5f5,stroke:#757575,color:#424242",
        ]
    )
    return "\n".join(lines)


def show_points_diagram(points: list[dict]):
    if not points:
        return
    st.mermaid_chart(points_diagram(points), alt="Points of failure and the hops that feed them")
    for index, point in enumerate(points):
        name = str(point.get("name") or "").strip() or f"Point {index + 1}"
        sentence = str(point.get("definition") or "").strip()
        if sentence:
            st.markdown(f"**{name}.** {sentence}")
        else:
            st.markdown(f"**{name}.**")


def effective_status(point: dict) -> str:
    label = point_status_label(point.get("status"))
    if label == "Functioning" and not evidence_lines(point.get("functioning", "")):
        return "Unknown"
    return label


def cause_report(points: list[dict]) -> list[dict]:
    named = {}
    for point in points:
        name = str(point.get("name") or "").strip()
        if name:
            named.setdefault(name.casefold(), point)
    notes = []
    for point in points:
        status = effective_status(point)
        if status not in {"Changed", "Failed"}:
            continue
        title = str(point.get("name") or "").strip() or "This point"
        if not evidence_lines(point.get("peer", "")):
            notes.append({"kind": "peer", "name": title})
            continue
        hops = hop_lines(point.get("hops", ""))
        if not hops:
            notes.append({"kind": "unnamed", "name": title})
            continue
        missing = []
        blocked = []
        for hop in hops:
            other = named.get(hop.casefold())
            if other is None or other is point:
                missing.append(hop)
            elif effective_status(other) != "Functioning":
                blocked.append(hop)
        if missing or blocked:
            notes.append({"kind": "upstream", "name": title, "missing": missing, "blocked": blocked})
        else:
            notes.append({
                "kind": "cause",
                "name": title,
                "hops": hops,
                "fix": str(point.get("fix") or "").strip(),
            })
    return notes


def functioning_hops_sentence(hops: list[str]) -> str:
    names = [str(hop).strip() for hop in hops if str(hop).strip()]
    if not names:
        return "The hops that feed it are functioning."
    if len(names) == 1:
        return f"{names[0]} is functioning."
    if len(names) == 2:
        return f"{names[0]} and {names[1]} are functioning."
    return ", ".join(names[:-1]) + f", and {names[-1]} are functioning."


def conclusion_items(points: list[dict]) -> list[dict]:
    notes = cause_report(points)
    unknown = [
        str(point.get("name") or "").strip() or "Unnamed point"
        for point in points
        if effective_status(point) == "Unknown"
    ]
    items = []
    theory = 0
    has_theory = any(note["kind"] == "cause" for note in notes)
    for note in notes:
        if note["kind"] == "cause":
            theory += 1
            title = f"Theory {theory} — Cause: {note['name']}."
            body = functioning_hops_sentence(note["hops"])
            items.append({"widget": "success", "title": title, "body": body, "speech": f"{title} {body}"})
            if note["fix"]:
                items.append({"widget": "markdown", "body": f"**To confirm.** {note['fix']}", "speech": f"To confirm. {note['fix']}"})
        elif note["kind"] == "peer":
            if has_theory:
                title = f"Not this theory: {note['name']}."
                body = "A peer has not succeeded at this hop."
                items.append({"widget": "info", "title": title, "body": body, "speech": f"{title} {body}"})
            else:
                body = f"A peer has not succeeded at {note['name']}."
                items.append({"widget": "info", "body": body, "speech": body})
        elif note["kind"] == "unnamed":
            body = f"Name the hops that feed {note['name']} before it can be a theory."
            items.append({"widget": "info", "body": body, "speech": body})
        elif note["kind"] == "upstream":
            parts = []
            if note["missing"]:
                parts.append("no point named " + ", ".join(note["missing"]))
            if note["blocked"]:
                parts.append(", ".join(note["blocked"]) + " still open")
            body = f"{note['name']} waits on its hops: " + "; ".join(parts) + "."
            items.append({"widget": "info", "body": body, "speech": body})
    if unknown:
        body = "No functioning evidence yet for " + ", ".join(unknown) + "."
        items.append({"widget": "info", "body": body, "speech": body})
    return items


def show_causes(points: list[dict]):
    items = conclusion_items(points)
    if not items:
        return
    with st.container(horizontal=True, vertical_alignment="top"):
        st.markdown("**Conclusions**")
        listen(
            text=" ".join(item["speech"] for item in items),
            highlight="conclusions_text",
            key="listen_conclusions",
        )
    with st.container(key="conclusions_text"):
        for item in items:
            if item["widget"] == "success":
                st.success(item["body"], title=item["title"])
            elif item["widget"] == "markdown":
                st.markdown(item["body"])
            elif item.get("title"):
                st.info(item["body"], title=item["title"])
            else:
                st.info(item["body"])


def clock_zone(name: str) -> ZoneInfo | None:
    text = str(name or "").strip()
    if not text:
        return None
    try:
        return ZoneInfo(text)
    except ZoneInfoNotFoundError:
        return None


def time_columns(frame: pd.DataFrame) -> list:
    found = []
    for column in frame.columns:
        if str(column).strip().lower() in {"source_file", "line_no"}:
            continue
        if TIME_NAME.search(str(column)):
            found.append(column)
            continue
        sample = frame[column].dropna().astype(str).str.strip().head(12)
        if len(sample) and float(sample.map(lambda value: bool(ISO_TIME.match(value))).mean()) >= 0.6:
            found.append(column)
    return found


def parse_times(series: pd.Series, file_zone: ZoneInfo) -> pd.Series:
    parsed = pd.to_datetime(series, errors="coerce", utc=False)
    if not pd.api.types.is_datetime64_any_dtype(parsed):
        parsed = pd.to_datetime(series, errors="coerce", utc=True)
    if not pd.api.types.is_datetime64_any_dtype(parsed):
        return parsed
    if getattr(parsed.dt, "tz", None) is None:
        parsed = parsed.dt.tz_localize(file_zone)
    return parsed


def with_clocks(frame: pd.DataFrame, file_name: str, customer_name: str) -> pd.DataFrame:
    file_zone = clock_zone(file_name)
    customer_zone = clock_zone(customer_name)
    if file_zone is None or customer_zone is None or str(file_zone) == str(customer_zone):
        return frame
    out = frame.copy()
    for column in time_columns(frame):
        try:
            parsed = parse_times(out[column], file_zone)
        except (TypeError, ValueError):
            continue
        if not pd.api.types.is_datetime64_any_dtype(parsed) or int(parsed.notna().sum()) == 0:
            continue
        out[f"{column} @ {file_name.strip()}"] = parsed.dt.tz_convert(file_zone).dt.strftime("%Y-%m-%d %H:%M:%S")
        out[f"{column} @ {customer_name.strip()}"] = parsed.dt.tz_convert(customer_zone).dt.strftime("%Y-%m-%d %H:%M:%S")
    return out


def id_text(value) -> str:
    text = str(value).strip()
    if text.lower() in {"", "nan", "none", "<na>"}:
        return ""
    if text.endswith(".0") and text[:-2].lstrip("-").isdigit():
        return text[:-2]
    return text


def alias_columns(frame: pd.DataFrame) -> list:
    lookup = {str(column).strip().lower(): column for column in frame.columns}
    found = []
    for names in ALIAS_GROUPS.values():
        for name in names:
            column = lookup.get(name)
            if column is not None and column not in found:
                found.append(column)
    return found


def subject_source() -> tuple[str, pd.DataFrame] | None:
    best = None
    for name, frame in (st.session_state.get("tables") or {}).items():
        found = {}
        for label, names in ALIAS_GROUPS.items():
            column = column_named(frame, names)
            if column is not None:
                found[label] = column
        if "device" not in found or len(found) < 2:
            continue
        rank = (len(found), 1 if "device" in name.lower() else 0)
        if best is None or rank > best[0]:
            best = (rank, name, frame, found)
    if best is None:
        return None
    _, name, frame, found = best
    rows = []
    for _, row in frame.iterrows():
        item = {}
        for label in ("unit", "plate", "device", "account"):
            column = found.get(label)
            if column is None:
                continue
            item[label] = id_text(row[column])
        if len([value for value in item.values() if value]) >= 2:
            rows.append(item)
    seen = set()
    unique = []
    for item in rows:
        key = tuple(
            (label, item[label])
            for label in ("unit", "plate", "device", "account")
            if item.get(label)
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return name, pd.DataFrame(unique)


def subject_index(frame: pd.DataFrame) -> dict[str, str]:
    index = {}
    if frame is None or frame.empty:
        return index
    for _, row in frame.iterrows():
        parts = [id_text(row[column]) for column in frame.columns if id_text(row[column])]
        label = " · ".join(parts)
        for part in parts:
            index.setdefault(part.casefold(), label)
    return index


def with_subjects(frame: pd.DataFrame, index: dict[str, str]) -> pd.DataFrame:
    columns = alias_columns(frame)
    if not index or not columns:
        return frame
    labels = []
    for _, row in frame.iterrows():
        label = ""
        for column in columns:
            label = index.get(id_text(row[column]).casefold(), "")
            if label:
                break
        labels.append(label)
    if not any(labels):
        return frame
    out = frame.copy()
    insert_at = 1 if "source_file" in out.columns else 0
    out.insert(insert_at, "subject", labels)
    return out


def numeric_series_columns(frame: pd.DataFrame) -> list:
    skip = {
        "lat",
        "latitude",
        "lon",
        "lng",
        "longitude",
        "source_file",
        "line_no",
        "subject",
        *(name for names in ALIAS_GROUPS.values() for name in names),
    }
    found = []
    for column in frame.columns:
        if str(column).strip().lower() in skip:
            continue
        values = pd.to_numeric(frame[column], errors="coerce")
        if int(values.notna().sum()) >= 2:
            found.append(column)
    return found


def show_evidence_table(tables, names):
    catalog = read_catalog()
    if "pending_view" in st.session_state:
        st.session_state.view_name = st.session_state.pop("pending_view")
    if st.session_state.get("view_name") not in names:
        st.session_state.view_name = names[0]
    selected = st.selectbox("Table", names, key="view_name", width=240)
    current = tables[selected]
    noted_path = st.session_state.table_paths.get(selected) or catalog.get(selected, {}).get("path", "")
    if noted_path:
        st.caption(noted_path)
    description = str(catalog.get(selected, {}).get("description") or "").strip()
    if description:
        prose, control = st.columns([3, 1], vertical_alignment="top")
        with prose.container(key="table_description_text"):
            st.markdown(description)
        with control:
            listen(
                text=description.replace("`", ""),
                highlight="table_description_text",
                key="listen_table_description",
            )
    pandas_shape = (len(current), len(current.columns))
    source = Path(st.session_state.table_paths.get(selected, ""))
    case_dir = open_case_dir()
    merged_dir = (case_dir / "merged").resolve() if case_dir is not None else None
    merged_file = source.is_file() and merged_dir is not None and source.parent.resolve() == merged_dir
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
    source = subject_source()
    view = with_clocks(shown, st.session_state.get("file_zone", ""), st.session_state.get("customer_zone", ""))
    view = with_subjects(view, subject_index(source[1]) if source else {})
    st.dataframe(view, hide_index=True, alt="Evidence rows")
    st.download_button(
        "Download xlsx",
        data=to_xlsx_bytes(current),
        file_name=f"{safe_filename(selected)}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def show_merge_tables(tables):
    if not tables:
        st.info("Choose a folder, or paste a path and click Load.")
        return
    names = list(tables)
    left_name = st.selectbox("Left table", names, key="left_name")
    right_name = st.selectbox("Right table", names, key="right_name")
    common = sorted(set(tables[left_name].columns) & set(tables[right_name].columns))
    if "match_on" in st.session_state:
        st.session_state.match_on = [c for c in st.session_state.match_on if c in common]
    keys = st.multiselect("Match on", common, key="match_on")
    how = st.selectbox("Join", ["left", "inner", "outer"])
    result_name = st.text_input("Save as", value="merged")
    if st.button("Apply Merge", key="run_merge", type="primary"):
        if not keys:
            st.error("Pick at least one column to match on.")
        elif not result_name.strip():
            st.error("Name the new table.")
        elif open_case_dir() is None:
            st.error("Save the case first.")
        else:
            merged = merge_tables(tables[left_name], tables[right_name], keys, how)
            name = result_name.strip()
            saved = save_merged_table(name, merged)
            if saved is None:
                st.error("Save the case first.")
            else:
                st.session_state.tables[name] = merged
                st.session_state.table_paths[name] = str(saved.resolve())
                st.session_state.pending_view = name
                st.rerun()


def show_subjects():
    source = subject_source()
    if source is None:
        return
    name, frame = source
    if frame.empty:
        return
    st.markdown("**Subjects**")
    st.caption(f"Taken from {name}. Ids on one row are the same subject.")
    st.dataframe(frame, hide_index=True, alt="Subjects linked by unit, plate, device, and account")


def show_series_chart():
    tables = st.session_state.get("tables") or {}
    options = [name for name, frame in tables.items() if time_columns(frame) and numeric_series_columns(frame)]
    if not options:
        st.caption("No series to chart.")
        return
    if st.session_state.get("series_table") not in options:
        st.session_state.series_table = options[0]
    selected = st.selectbox("Series table", options, key="series_table")
    frame = tables[selected]
    times = time_columns(frame)
    metrics = numeric_series_columns(frame)
    if st.session_state.get("series_metric") not in metrics:
        st.session_state.series_metric = metrics[0]
    metric = st.selectbox("Value", metrics, key="series_metric")
    file_zone = clock_zone(st.session_state.get("file_zone", "")) or ZoneInfo("UTC")
    plotted = frame.copy()
    plotted[times[0]] = parse_times(plotted[times[0]], file_zone)
    plotted[metric] = pd.to_numeric(plotted[metric], errors="coerce")
    plotted = plotted.dropna(subset=[times[0], metric])
    if plotted.empty:
        st.caption("No values to chart.")
        return
    group = column_named(plotted, ("unit_id", "unit", "device_id", "device", "plate"))
    alt = f"{metric} over time"
    if group is not None and plotted[group].nunique(dropna=True) > 1:
        wide = plotted.pivot_table(index=times[0], columns=group, values=metric, aggfunc="first").sort_index()
        st.line_chart(wide, alt=alt)
    else:
        st.line_chart(plotted.sort_values(times[0]), x=times[0], y=metric, alt=alt)


def show_clocks():
    row = st.container(horizontal=True, vertical_alignment="bottom")
    file_name = row.text_input("File time zone", key="file_zone", placeholder="UTC")
    customer_name = row.text_input("Customer time zone", key="customer_zone", placeholder="Area/City")
    for label, value in (("File", file_name), ("Customer", customer_name)):
        if str(value or "").strip() and clock_zone(value) is None:
            st.warning(f"{label} time zone is not a known IANA name.")
    if clock_zone(file_name) and clock_zone(customer_name) and str(file_name).strip() != str(customer_name).strip():
        st.caption("Evidence timestamps show the file zone and the customer zone.")
    if "normalization" not in st.session_state:
        folder_name = st.session_state.get("open_case_folder", "")
        path = CASES_DIR / folder_name / "case.md" if folder_name else None
        text = ""
        if path is not None and path.is_file():
            text = parse_case_md(path.read_text(encoding="utf-8")).get("normalization", "")
        st.session_state.normalization = text
    spoken_text_area(
        "Normalization",
        key="normalization",
        height="content",
        placeholder="Clocks, the subject, and what the packet does not have",
    )


def render_case_md(case: dict) -> str:
    lines = [
        f"# {case['name']}",
        "",
        f"date: {case['date']}",
        f"file_zone: {str(case.get('file_zone') or '').strip()}",
        f"customer_zone: {str(case.get('customer_zone') or '').strip()}",
        "",
        "## Requirements",
        "",
        case.get("requirements", "").strip(),
        "",
        "## Customer issue",
        "",
        case.get("issue", "").strip(),
        "",
        "## Previous issues and fixes",
        "",
        case.get("prior", "").strip(),
        "",
        "## Webhook summary",
        "",
        case.get("webhook", "").strip(),
        "",
    ]
    mermaid_section(lines, "Devices and connections", case.get("connections", ""))
    lines.extend(["## Normalization", "", case.get("normalization", "").strip(), "", "## Steps", ""])
    for item in case.get("steps", []):
        text = str(item or "").strip()
        if text:
            lines.append(f"- {text}")
    lines.append("")
    for index, point in enumerate(case.get("points", []), start=1):
        row = clean_point(point)
        lines.extend(
            [
                f"## Point {index}",
                "",
                f"status: {row['status']}",
                f"peer_same: {'yes' if row['peer_same'] else 'no'}",
                "",
                row["name"].strip(),
                "",
                f"## Definition {index}",
                "",
                row["definition"].strip(),
                "",
                f"## Hops {index}",
                "",
                row["hops"].strip(),
                "",
                f"## Previous updates {index}",
                "",
                row["prior_hop"].strip(),
                "",
                f"## Functioning {index}",
                "",
                row["functioning"].strip(),
                "",
                f"## Failed {index}",
                "",
                row["failed"].strip(),
                "",
                f"## Not the issue {index}",
                "",
                row["not_issue"].strip(),
                "",
                f"## Peer {index}",
                "",
                row["peer"].strip(),
                "",
                f"## Causes {index}",
                "",
                row["causes"].strip(),
                "",
            ]
        )
        mermaid_section(lines, f"Sequence {index}", row["sequence"])
        lines.extend([f"## To confirm {index}", "", row["fix"].strip(), ""])
    lines.extend(["## Tables", ""])
    for item in case.get("tables", []):
        lines.append(f"- {item['file']} | {item['rows']} rows | {item['note']}")
    lines.append("")
    return "\n".join(lines)


def parse_case_md(text: str) -> dict:
    lines = text.splitlines()
    name = lines[0][2:].strip() if lines and lines[0].startswith("# ") else ""
    date_value = ""
    file_zone = ""
    customer_zone = ""
    requirements = ""
    normalization = ""
    issue = ""
    prior = ""
    webhook = ""
    connections = ""
    sequence = ""
    steps = []
    theories = []
    points = []
    tables = []
    section = None
    current = None
    buf: list[str] = []
    point_sections = {
        "point",
        "definition",
        "hops",
        "prior_hop",
        "functioning",
        "failed",
        "not_issue",
        "peer",
        "causes",
        "sequence_point",
        "fix",
        "theory",
        "proves",
        "disproves",
        "evidence",
    }

    def finish_current():
        nonlocal current
        if current is None:
            return
        if current.get("_kind") == "point":
            points.append(clean_point(current))
        else:
            theories.append(current)
        current = None

    def close_section():
        nonlocal requirements, normalization, issue, prior, webhook, connections, sequence, current
        body = "\n".join(buf).strip()
        if section == "requirements":
            requirements = body
        elif section == "normalization":
            normalization = body
        elif section == "issue":
            issue = body
        elif section == "prior":
            prior = body
        elif section == "webhook":
            webhook = body
        elif section == "connections":
            connections = diagram_source(body)
        elif section == "sequence":
            sequence = diagram_source(body)
        elif section == "point" and current is not None:
            current["name"] = body
        elif section == "hops" and current is not None:
            current["hops"] = body
        elif section == "definition" and current is not None:
            current["definition"] = body
        elif section == "prior_hop" and current is not None:
            current["prior_hop"] = body
        elif section == "functioning" and current is not None:
            current["functioning"] = body
        elif section == "failed" and current is not None:
            current["failed"] = body
        elif section == "not_issue" and current is not None:
            current["not_issue"] = body
        elif section == "peer" and current is not None:
            current["peer"] = body
        elif section == "causes" and current is not None:
            current["causes"] = body
        elif section == "sequence_point" and current is not None:
            current["sequence"] = diagram_source(body)
        elif section == "fix" and current is not None:
            current["fix"] = body
        elif section == "theory" and current is not None:
            current["text"] = body
        elif section == "proves" and current is not None:
            current["proves"] = body
        elif section == "disproves" and current is not None:
            current["disproves"] = body
        elif section == "evidence" and current is not None and not current.get("proves"):
            current["proves"] = body

    for line in lines[1:]:
        if section is None and line.startswith("date: ") and not date_value:
            date_value = line.split(":", 1)[1].strip()
            continue
        if section is None and line.startswith("file_zone: ") and not file_zone:
            file_zone = line.split(":", 1)[1].strip()
            continue
        if section is None and line.startswith("customer_zone: ") and not customer_zone:
            customer_zone = line.split(":", 1)[1].strip()
            continue
        if line.startswith("## "):
            close_section()
            buf = []
            heading = line[3:].strip()
            if heading == "Requirements":
                section = "requirements"
            elif heading == "Customer issue":
                section = "issue"
            elif heading == "Previous issues and fixes":
                section = "prior"
            elif heading == "Webhook summary":
                section = "webhook"
            elif heading == "Devices and connections":
                section = "connections"
            elif heading == "Normalization":
                section = "normalization"
            elif heading in {"Sequence of events", "Diagram"}:
                section = "sequence"
            elif heading == "GPS tracking":
                section = "ignored"
            elif heading in {"Analysis reply", "Analysis", "Mentioned", "Network", "Ask", "Required data", "Failures"}:
                section = "ignored"
            elif heading == "Steps":
                section = "steps"
            elif heading.startswith("Point "):
                finish_current()
                section = "point"
                current = empty_point()
                current["_kind"] = "point"
            elif heading.startswith("Hops "):
                section = "hops"
            elif heading.startswith("Previous updates "):
                section = "prior_hop"
            elif heading.startswith("Definition "):
                section = "definition"
            elif heading.startswith("Functioning "):
                section = "functioning"
            elif heading.startswith("Failed "):
                section = "failed"
            elif heading.startswith("Not the issue "):
                section = "not_issue"
            elif heading.startswith("Peer "):
                section = "peer"
            elif heading.startswith("Causes "):
                section = "causes"
            elif heading.startswith("Sequence "):
                section = "sequence_point"
            elif heading.startswith("To confirm ") or heading.startswith("Fix "):
                section = "fix"
            elif heading.startswith("Theory "):
                finish_current()
                section = "theory"
                current = {"text": "", "proves": "", "disproves": "", "outcome": "open", "_kind": "theory"}
            elif heading.startswith("Proves "):
                section = "proves"
            elif heading.startswith("Disproves "):
                section = "disproves"
            elif heading.startswith("Evidence "):
                section = "evidence"
            elif heading == "Tables":
                finish_current()
                section = "tables"
            else:
                section = None
            continue
        if section == "point" and current is not None and not any(part.strip() for part in buf):
            if line.startswith("status: "):
                current["status"] = line.split(":", 1)[1].strip().lower()
                continue
            if line.startswith("peer_same: "):
                current["peer_same"] = line.split(":", 1)[1].strip().lower() == "yes"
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
        if section == "tables" and line.startswith("- "):
            parts = [part.strip() for part in line[2:].split("|")]
            rows = 0
            if len(parts) > 1:
                token = parts[1].split()
                if token and token[0].isdigit():
                    rows = int(token[0])
            tables.append({"file": parts[0] if parts else "", "rows": rows, "note": parts[2] if len(parts) > 2 else ""})
            continue
        if section in {"requirements", "normalization", "issue", "prior", "webhook", "connections", "sequence", *point_sections}:
            buf.append(line)
    close_section()
    finish_current()
    if not points and theories:
        points = points_from_legacy(theories, sequence)
    return {
        "name": name,
        "date": date_value,
        "file_zone": file_zone,
        "customer_zone": customer_zone,
        "requirements": requirements,
        "normalization": normalization,
        "issue": issue,
        "prior": prior,
        "webhook": webhook,
        "connections": connections,
        "steps": steps,
        "points": [clean_point(item) for item in points],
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


def evidence_lines(text: str) -> list[str]:
    rows = []
    for line in str(text or "").splitlines():
        line = re.sub(r"^[-*]\s+", "", line).strip()
        if not line or re.fullmatch(r"[-*\s]+", line):
            continue
        for part in EVIDENCE_BREAK.split(line):
            part = part.strip()
            if part:
                rows.append(part)
    return rows


def evidence_to_text(lines) -> str:
    items = [str(item or "").strip() for item in lines if str(item or "").strip()]
    return "\n".join(f"- {item}" for item in items)


def steps_from_text(text: str) -> list[str]:
    rows = []
    for line in str(text or "").splitlines():
        line = re.sub(r"^\d+\.\s*", "", line).strip()
        if line:
            rows.append(line)
    return rows


def steps_to_text(steps) -> str:
    lines = [str(item or "").strip() for item in steps if str(item or "").strip()]
    return "\n".join(f"{index}. {line}" for index, line in enumerate(lines, start=1))


def steps_from_points(points: list[dict]) -> list[str]:
    rows = []
    for point in points:
        name = " ".join(str(point.get("name") or "").split())
        confirm = " ".join(str(point.get("fix") or "").split())
        if not confirm:
            continue
        rows.append(f"{name}: {confirm}" if name else confirm)
    return rows


def ensure_steps_from_points():
    if str(st.session_state.get("steps_text") or "").strip():
        return
    points = [point_from_state(index) for index in range(len(st.session_state.get("points") or []))]
    text = steps_to_text(steps_from_points(points))
    if not text:
        return
    st.session_state.steps_text = text
    st.session_state.steps = steps_from_text(text)
    saved = st.session_state.get("saved_case_fields")
    folder_name = st.session_state.get("open_case_folder", "")
    path = CASES_DIR / folder_name / "case.md" if folder_name else None
    file_steps = ""
    if path is not None and path.is_file():
        file_steps = steps_to_text(parse_case_md(path.read_text(encoding="utf-8")).get("steps") or [])
    if isinstance(saved, dict) and not str(saved.get("steps") or "").strip() and file_steps == text:
        saved["steps"] = text
        st.session_state.saved_case_fields = saved


def current_steps() -> list[str]:
    if "steps_text" in st.session_state:
        return steps_from_text(st.session_state.steps_text)
    if any(isinstance(item, str) for item in st.session_state.steps):
        return steps_from_text("\n".join(str(item or "") for item in st.session_state.steps))
    return steps_from_text(
        "\n".join(str(st.session_state.get(f"step_{index}", "") or "") for index in range(len(st.session_state.steps)))
    )


def point_from_state(index: int) -> dict:
    return clean_point(
        {
            "name": st.session_state.get(f"point_name_{index}", ""),
            "hops": st.session_state.get(f"hops_{index}", ""),
            "definition": st.session_state.get(f"definition_{index}", ""),
            "prior_hop": st.session_state.get(f"prior_hop_{index}", ""),
            "functioning": st.session_state.get(f"functioning_{index}", ""),
            "failed": st.session_state.get(f"failed_{index}", ""),
            "not_issue": st.session_state.get(f"not_issue_{index}", ""),
            "peer": st.session_state.get(f"peer_{index}", ""),
            "peer_same": st.session_state.get(f"peer_same_{index}", False),
            "status": st.session_state.get(f"status_{index}", "Unknown"),
            "sequence": st.session_state.get(f"sequence_{index}", ""),
            "causes": st.session_state.get(f"causes_{index}", ""),
            "fix": st.session_state.get(f"fix_{index}", ""),
        }
    )


def case_from_state() -> dict:
    folder = st.session_state.get("open_case_folder", "")
    saved_date, saved_name = split_case_folder(folder) if folder else ("", "")
    points = [point_from_state(index) for index in range(len(st.session_state.points))]
    return {
        "name": st.session_state.get("case_name", "").strip(),
        "date": saved_date,
        "saved_name": saved_name,
        "file_zone": st.session_state.get("file_zone", ""),
        "customer_zone": st.session_state.get("customer_zone", ""),
        "requirements": st.session_state.get("requirements", ""),
        "normalization": st.session_state.get("normalization", ""),
        "issue": st.session_state.get("customer_issue", ""),
        "prior": st.session_state.get("previous_fixes", ""),
        "webhook": st.session_state.get("webhook_summary", ""),
        "connections": st.session_state.get("connections", ""),
        "steps": current_steps(),
        "points": points,
        "tables": list(st.session_state.get("case_files") or []),
    }


def comparable_point(point: dict) -> dict:
    row = clean_point(point)
    return {
        "name": row["name"].strip(),
        "hops": row["hops"].strip(),
        "definition": row["definition"].strip(),
        "prior_hop": row["prior_hop"].strip(),
        "functioning": row["functioning"].strip(),
        "failed": row["failed"].strip(),
        "not_issue": row["not_issue"].strip(),
        "peer": row["peer"].strip(),
        "peer_same": bool(row["peer_same"]),
        "status": row["status"],
        "sequence": diagram_source(row["sequence"]),
        "causes": row["causes"].strip(),
        "fix": row["fix"].strip(),
    }


def saved_fields_from_case(case: dict) -> dict:
    steps = [str(item or "").strip() for item in case.get("steps", []) if str(item or "").strip()]
    return {
        "requirements": str(case.get("requirements", "") or "").strip(),
        "normalization": str(case.get("normalization", "") or "").strip(),
        "issue": str(case.get("issue", "") or "").strip(),
        "prior": str(case.get("prior", "") or "").strip(),
        "webhook": str(case.get("webhook", "") or "").strip(),
        "connections": diagram_source(case.get("connections", "")),
        "file_zone": str(case.get("file_zone") or "").strip(),
        "customer_zone": str(case.get("customer_zone") or "").strip(),
        "steps": steps_to_text(steps),
        "points": [comparable_point(item) for item in case.get("points") or []],
    }


def remember_saved_fields(case: dict):
    st.session_state.saved_case_fields = saved_fields_from_case(case)


def screen_fields() -> dict:
    points = [comparable_point(point_from_state(index)) for index in range(len(st.session_state.get("points") or []))]
    return {
        "requirements": str(st.session_state.get("requirements", "") or "").strip(),
        "normalization": str(st.session_state.get("normalization", "") or "").strip(),
        "issue": str(st.session_state.get("customer_issue", "") or "").strip(),
        "prior": str(st.session_state.get("previous_fixes", "") or "").strip(),
        "webhook": str(st.session_state.get("webhook_summary", "") or "").strip(),
        "connections": diagram_source(st.session_state.get("connections", "")),
        "file_zone": str(st.session_state.get("file_zone", "") or "").strip(),
        "customer_zone": str(st.session_state.get("customer_zone", "") or "").strip(),
        "steps": steps_to_text(current_steps()),
        "points": points,
    }


def fields_differ(saved: dict | None, current: dict) -> bool:
    if not saved:
        return False
    for key in ("requirements", "normalization", "issue", "prior", "webhook", "connections", "file_zone", "customer_zone", "steps"):
        if saved.get(key, "") != current.get(key, ""):
            return True
    saved_points = saved.get("points") or []
    current_points = current.get("points") or []
    if len(saved_points) != len(current_points):
        return True
    for saved_row, current_row in zip(saved_points, current_points):
        for key in ("name", "hops", "definition", "prior_hop", "functioning", "failed", "not_issue", "peer", "peer_same", "status", "sequence", "causes", "fix"):
            if saved_row.get(key, "") != current_row.get(key, ""):
                return True
    return False


def saved_border_keys(saved: dict | None, current: dict) -> list[str]:
    if not saved:
        return []
    keys = []
    named = (
        ("requirements", "requirements"),
        ("normalization", "normalization"),
        ("issue", "customer_issue"),
        ("prior", "previous_fixes"),
        ("webhook", "webhook_summary"),
        ("connections", "connections"),
        ("file_zone", "file_zone"),
        ("customer_zone", "customer_zone"),
        ("steps", "steps_text"),
    )
    for field, widget in named:
        text = current.get(field, "")
        if text and text == saved.get(field, ""):
            keys.append(widget)
    for index, current_row in enumerate(current.get("points") or []):
        saved_rows = saved.get("points") or []
        saved_row = saved_rows[index] if index < len(saved_rows) else {}
        for field, prefix in (
            ("name", "point_name"),
            ("hops", "hops"),
            ("definition", "definition"),
            ("prior_hop", "prior_hop"),
            ("functioning", "functioning"),
            ("failed", "failed"),
            ("not_issue", "not_issue"),
            ("peer", "peer"),
            ("sequence", "sequence"),
            ("causes", "causes"),
            ("fix", "fix"),
        ):
            text = current_row.get(field, "")
            if text and text == saved_row.get(field, ""):
                keys.append(f"{prefix}_{index}")
    return keys


def show_saved_borders(keys: list[str]):
    if not keys:
        return
    rules = [
        f".st-key-{key} textarea, .st-key-{key} input {{ border: 2px solid #2e7d32 !important; outline: 2px solid #2e7d32 !important; }}"
        for key in keys
    ]
    st.markdown(f"<style>{' '.join(rules)}</style>", unsafe_allow_html=True)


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
        old_notes = old / "table-descriptions.md"
        if old_notes.is_file():
            dest = folder / "table-descriptions.md"
            if old_notes.resolve() != dest.resolve():
                dest.write_bytes(old_notes.read_bytes())
        old_merged = old / "merged"
        if old_merged.is_dir():
            (folder / "merged").mkdir(exist_ok=True)
            for src in old_merged.iterdir():
                if not src.is_file():
                    continue
                dest = folder / "merged" / src.name
                if src.resolve() != dest.resolve():
                    dest.write_bytes(src.read_bytes())
    payload = {
        "name": case["name"].strip(),
        "date": case_date,
        "requirements": case.get("requirements", ""),
        "normalization": case.get("normalization", ""),
        "issue": case.get("issue", ""),
        "prior": case.get("prior", ""),
        "webhook": case.get("webhook", ""),
        "file_zone": case.get("file_zone", ""),
        "customer_zone": case.get("customer_zone", ""),
        "connections": case.get("connections", ""),
        "steps": case.get("steps", []),
        "points": case.get("points", []),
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


def write_point_widgets(index: int, row: dict):
    st.session_state[f"point_name_{index}"] = row["name"]
    st.session_state[f"hops_{index}"] = row["hops"]
    st.session_state[f"definition_{index}"] = row["definition"]
    st.session_state[f"prior_hop_{index}"] = row["prior_hop"]
    st.session_state[f"functioning_{index}"] = row["functioning"]
    st.session_state[f"failed_{index}"] = row["failed"]
    st.session_state[f"not_issue_{index}"] = row["not_issue"]
    st.session_state[f"peer_{index}"] = row["peer"]
    st.session_state[f"peer_same_{index}"] = bool(row["peer_same"])
    st.session_state[f"status_{index}"] = point_status_label(row["status"])
    st.session_state[f"sequence_{index}"] = row["sequence"]
    st.session_state[f"causes_{index}"] = row["causes"]
    st.session_state[f"fix_{index}"] = row["fix"]


def remove_point(index: int):
    remove_indexed(
        "points",
        index,
        (
            "point_name",
            "hops",
            "definition",
            "prior_hop",
            "functioning",
            "failed",
            "not_issue",
            "peer",
            "peer_same",
            "status",
            "sequence",
            "causes",
            "fix",
            "remove_point",
            "save_point",
        ),
        point_from_state,
        write_point_widgets,
    )


def apply_case_state(case: dict):
    st.session_state.case_name = case.get("name", "")
    st.session_state.requirements = case.get("requirements", "")
    st.session_state.normalization = case.get("normalization", "")
    st.session_state.customer_issue = case.get("issue", "")
    st.session_state.previous_fixes = case.get("prior", "")
    st.session_state.webhook_summary = case.get("webhook", "")
    st.session_state.connections = diagram_source(case.get("connections", ""))
    st.session_state.file_zone = str(case.get("file_zone") or "")
    st.session_state.customer_zone = str(case.get("customer_zone") or "")
    steps = [str(item or "").strip() for item in case.get("steps", []) if str(item or "").strip()]
    points = [clean_point(item) for item in case.get("points", [])]
    if not steps:
        steps = steps_from_points(points)
    st.session_state.steps = steps
    st.session_state.steps_text = steps_to_text(steps)
    st.session_state.points = [{} for _ in points]
    st.session_state.case_files = list(case.get("tables", []))
    st.session_state.open_case_folder = case.get("folder", "")
    st.session_state.points_hydrated = True
    clear_indexed(("step",), 0)
    clear_indexed(("failure", "failure_status"), 0)
    clear_indexed(("ask",), 0)
    for index, row in enumerate(points):
        write_point_widgets(index, row)
    clear_indexed(
        (
            "point_name",
            "hops",
            "definition",
            "prior_hop",
            "functioning",
            "failed",
            "not_issue",
            "peer",
            "peer_same",
            "status",
            "sequence",
            "causes",
            "fix",
            "theory",
            "proves",
            "disproves",
            "outcome",
            "fixes",
            "evidence",
        ),
        len(points),
    )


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


def clear_case_views():
    for key in ("gps_table", "series_table", "series_metric", "view_name", "left_name", "right_name", "match_on"):
        st.session_state.pop(key, None)
    for key in list(st.session_state.keys()):
        if str(key).startswith("gps_vehicles_"):
            st.session_state.pop(key, None)


def absorb_case_data(folder_name: str, cases_dir: Path = CASES_DIR):
    data_dir = cases_dir / folder_name / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    loaded, skipped, errors = load_folder(data_dir)
    tables, paths, entries = place_tables({}, {}, loaded, data_dir, True)
    previous = st.session_state.get("tables_case")
    st.session_state.tables = tables
    st.session_state.table_paths = paths
    st.session_state.skipped = skipped
    st.session_state.errors = errors
    st.session_state.tables_case = folder_name
    if previous != folder_name:
        clear_case_views()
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
        "normalization": case.get("normalization", ""),
        "issue": case["issue"],
        "prior": case.get("prior", ""),
        "webhook": case.get("webhook", ""),
        "file_zone": case.get("file_zone", ""),
        "customer_zone": case.get("customer_zone", ""),
        "connections": case.get("connections", ""),
        "steps": case.get("steps", []),
        "points": case.get("points", []),
        "tables": files,
    }
    (folder / "case.md").write_text(render_case_md(payload), encoding="utf-8")
    remember_saved_fields(payload)
    st.success(f"Saved {file_name}")


def draft_from_state() -> dict:
    case = case_from_state()
    return {
        "folder": st.session_state.get("open_case_folder", ""),
        "name": case["name"],
        "requirements": case["requirements"],
        "normalization": case.get("normalization", ""),
        "issue": case["issue"],
        "prior": case.get("prior", ""),
        "webhook": case.get("webhook", ""),
        "connections": case.get("connections", ""),
        "file_zone": case.get("file_zone", ""),
        "customer_zone": case.get("customer_zone", ""),
        "steps": case["steps"],
        "points": case.get("points", []),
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
            "points": [],
            "tables": [],
            "folder": "",
        }
    apply_case_state(parsed)
    if choice:
        remember_saved_fields(parsed)
        absorb_case_data(choice)
        ensure_webhook_summary()
    else:
        st.session_state.saved_case_fields = None
    queue_case_descriptions()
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
    raw_points = draft.get("points")
    if isinstance(raw_points, list) and raw_points:
        points = [clean_point(item if isinstance(item, dict) else {}) for item in raw_points]
    else:
        points = points_from_legacy(draft.get("theories") or [], draft.get("sequence") or draft.get("diagram") or "")
    if "steps" in draft:
        steps = [str(item or "") for item in draft.get("steps") or []]
    else:
        steps = [
            str(item.get("text") or "")
            for item in draft.get("statements") or []
            if isinstance(item, dict) and str(item.get("text") or "").strip()
        ]
    tables = []
    connections = str(draft.get("connections") or "")
    file_zone = str(draft.get("file_zone") or "")
    customer_zone = str(draft.get("customer_zone") or "")
    parsed = None
    if folder:
        parsed = parse_case_md((CASES_DIR / folder / "case.md").read_text(encoding="utf-8"))
        tables = list(parsed.get("tables") or [])
        connections = parsed.get("connections", "")
        points = [clean_point(item) for item in parsed.get("points") or []]
        file_zone = str(parsed.get("file_zone") or "")
        customer_zone = str(parsed.get("customer_zone") or "")
    apply_case_state(
        {
            "name": str(draft.get("name") or ""),
            "requirements": str(draft.get("requirements") or ""),
            "normalization": str((parsed or {}).get("normalization") or draft.get("normalization") or ""),
            "issue": str(draft.get("issue") or ""),
            "prior": str((parsed or {}).get("prior") or draft.get("prior") or ""),
            "webhook": str((parsed or {}).get("webhook") or draft.get("webhook") or ""),
            "connections": connections,
            "file_zone": file_zone,
            "customer_zone": customer_zone,
            "steps": steps,
            "points": points,
            "tables": tables,
            "folder": folder,
        }
    )
    st.session_state.case_choice = folder
    st.session_state.loaded_case = folder
    if parsed is not None:
        remember_saved_fields(parsed)
        absorb_case_data(folder)
        ensure_webhook_summary()
    else:
        st.session_state.saved_case_fields = None
    queue_case_descriptions()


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
        save_point(request["index"], request.get("point") if isinstance(request.get("point"), dict) else request.get("theory") or {})


def save_point(index: int, point: dict | None = None):
    folder_name = st.session_state.get("open_case_folder", "")
    folder = CASES_DIR / folder_name if folder_name else None
    if folder is None or not (folder / "case.md").is_file():
        st.error("Save the case first.")
        return
    parsed = parse_case_md((folder / "case.md").read_text(encoding="utf-8"))
    case_date, saved_name = split_case_folder(folder_name)
    points = list(parsed.get("points") or [])
    while len(points) < index:
        points.append(empty_point())
    source = point or {}

    def picked(key: str, widget: str):
        if key in source and source.get(key) is not None:
            return source.get(key)
        return st.session_state.get(widget, "")

    current = clean_point(
        {
            "name": picked("name", f"point_name_{index}"),
            "hops": picked("hops", f"hops_{index}"),
            "definition": picked("definition", f"definition_{index}"),
            "prior_hop": picked("prior_hop", f"prior_hop_{index}"),
            "functioning": picked("functioning", f"functioning_{index}"),
            "failed": picked("failed", f"failed_{index}"),
            "not_issue": picked("not_issue", f"not_issue_{index}"),
            "peer": picked("peer", f"peer_{index}"),
            "peer_same": source.get("peer_same", st.session_state.get(f"peer_same_{index}", False)),
            "status": picked("status", f"status_{index}") or "Unknown",
            "sequence": picked("sequence", f"sequence_{index}"),
            "causes": picked("causes", f"causes_{index}"),
            "fix": picked("fix", f"fix_{index}"),
        }
    )
    if index == len(points):
        points.append(current)
    else:
        points[index] = current
    payload = {
        "name": parsed.get("name") or saved_name,
        "date": parsed.get("date") or case_date,
        "file_zone": parsed.get("file_zone", ""),
        "customer_zone": parsed.get("customer_zone", ""),
        "requirements": parsed.get("requirements", ""),
        "normalization": parsed.get("normalization", ""),
        "issue": parsed.get("issue", ""),
        "prior": parsed.get("prior", ""),
        "webhook": parsed.get("webhook", ""),
        "connections": parsed.get("connections", ""),
        "steps": parsed.get("steps", []),
        "points": points,
        "tables": list(parsed.get("tables") or []),
    }
    (folder / "case.md").write_text(render_case_md(payload), encoding="utf-8")
    remember_saved_fields(payload)
    st.success(f"Saved point {index + 1}")


def backfill_definitions():
    if st.session_state.get("definitions_ready"):
        return
    folder_name = st.session_state.get("open_case_folder", "")
    path = CASES_DIR / folder_name / "case.md" if folder_name else None
    if path is not None and path.is_file():
        parsed = parse_case_md(path.read_text(encoding="utf-8"))
        for index, point in enumerate(parsed.get("points") or []):
            key = f"definition_{index}"
            if key not in st.session_state:
                st.session_state[key] = clean_point(point)["definition"]
    st.session_state.definitions_ready = True


def show_status(index: int) -> str:
    current = st.session_state.get(f"status_{index}") or "Unknown"
    if current not in STATUS_HELP:
        current = "Unknown"
        st.session_state[f"status_{index}"] = current
    st.caption("Status")
    row = st.container(horizontal=True, key=f"status_row_{index}")
    for label, tip in STATUS_HELP.items():
        if row.button(
            label,
            key=f"status_choice_{label}_{index}",
            type="primary" if label == current else "secondary",
            help=tip,
        ):
            st.session_state[f"status_{index}"] = label
            st.rerun()
    return current


def render_points():
    backfill_definitions()
    st.markdown("**Points of failure**")
    st.caption(
        "Order points along the path. Under hops, put one point name per line. "
        "A changed or failed point is the cause when those hops are functioning and a peer succeeded at this hop."
    )
    if "pending_remove_point" in st.session_state:
        remove_point(st.session_state.pop("pending_remove_point"))
        queue_draft_replace()
    show_points_diagram([point_from_state(index) for index in range(len(st.session_state.points))])
    if st.button("Add point of failure"):
        index = len(st.session_state.points)
        st.session_state.points.append({})
        write_point_widgets(index, empty_point())
        queue_draft_replace()
        st.rerun()
    evidence_rewrite = False
    for index in range(len(st.session_state.points)):
        st.session_state.setdefault(f"status_{index}", "Unknown")
        st.session_state.setdefault(f"peer_same_{index}", False)
        for field in ("functioning", "failed"):
            pending_key = f"pending_{field}_{index}"
            if pending_key in st.session_state:
                st.session_state[f"{field}_{index}"] = st.session_state.pop(pending_key)
        with st.container(border=True):
            fields, actions = st.columns([5, 1], vertical_alignment="top")
            with fields:
                st.text_input("Point", key=f"point_name_{index}")
                spoken_text_area(
                    "Definition",
                    key=f"definition_{index}",
                    height="content",
                    placeholder="One sentence that says what this point is",
                )
                st.text_area(
                    "Hops that feed this point",
                    key=f"hops_{index}",
                    height="content",
                    placeholder="One point name per line",
                )
                spoken_text_area(
                    "Previous updates and fixes",
                    key=f"prior_hop_{index}",
                    height="content",
                    placeholder="Earlier work on this hop",
                )
                functioning = spoken_text_area(
                    "Evidence it is functioning",
                    key=f"functioning_{index}",
                    height="content",
                    placeholder="File name: one piece of evidence",
                )
                failed = spoken_text_area(
                    "Evidence it failed",
                    key=f"failed_{index}",
                    height="content",
                    placeholder="File name: one piece of evidence",
                )
                for field, body in (("functioning", functioning), ("failed", failed)):
                    canonical = evidence_to_text(evidence_lines(body or ""))
                    if (body or "").strip() != canonical:
                        st.session_state[f"pending_{field}_{index}"] = canonical
                        evidence_rewrite = True
                spoken_text_area("Peer that succeeded", key=f"peer_{index}")
                shown = show_status(index)
                if shown == "Functioning" and not evidence_lines(functioning or ""):
                    shown = "Unknown"
                    st.caption("Functioning needs evidence. This point stays unknown.")
                if shown == "Functioning":
                    st.caption("This hop worked during the time this case covers, so it has no sequence.")
                else:
                    show_diagram(
                        "Sequence of events",
                        f"sequence_{index}",
                        "flowchart TD\n  Before --> After",
                        f"Sequence for {st.session_state.get(f'point_name_{index}', '') or f'point {index + 1}'}",
                    )
                if shown in {"Failed", "Changed"}:
                    spoken_text_area("To confirm", key=f"fix_{index}", height="content", persist_state="session")
            with actions:
                st.button("Save point", key=f"save_point_{index}")
                if st.button("Remove point", key=f"remove_point_{index}"):
                    st.session_state.pending_remove_point = index
                    st.rerun()
    if evidence_rewrite:
        st.rerun()


def hydrate_points():
    if st.session_state.get("points_hydrated"):
        return
    folder_name = st.session_state.get("open_case_folder", "")
    path = CASES_DIR / folder_name / "case.md" if folder_name else None
    if path is not None and path.is_file() and not st.session_state.points:
        parsed = parse_case_md(path.read_text(encoding="utf-8"))
        points = [clean_point(item) for item in parsed.get("points") or []]
        st.session_state.points = [{} for _ in points]
        for index, row in enumerate(points):
            write_point_widgets(index, row)
        if not str(st.session_state.get("file_zone") or "").strip():
            st.session_state.file_zone = str(parsed.get("file_zone") or "")
        if not str(st.session_state.get("customer_zone") or "").strip():
            st.session_state.customer_zone = str(parsed.get("customer_zone") or "")
    st.session_state.points_hydrated = True


def render_investigation():
    hydrate_points()
    cases = list_cases()
    if "pending_case_choice" in st.session_state:
        st.session_state.case_choice = st.session_state.pop("pending_case_choice")
    render_sample_layouts()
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
    folder_name = st.session_state.get("open_case_folder", "")
    saved = st.session_state.get("saved_case_fields")
    if isinstance(saved, dict) and "points" not in saved:
        saved = None
        st.session_state.saved_case_fields = None
    if folder_name and saved is None and (CASES_DIR / folder_name / "case.md").is_file():
        saved = saved_fields_from_case(
            parse_case_md((CASES_DIR / folder_name / "case.md").read_text(encoding="utf-8"))
        )
        st.session_state.saved_case_fields = saved
    current = screen_fields()
    updates_ready = bool(folder_name) and fields_differ(saved, current)
    if st.button(
        "Apply Updates" if updates_ready else "Save case",
        type="primary" if updates_ready else "secondary",
        key="save_case",
    ):
        previous = folder_name
        try:
            written = case_from_state()
            folder_name = write_case_folder(
                written,
                previous=previous,
            )
        except ValueError as exc:
            st.error(str(exc))
        else:
            _, old_name = split_case_folder(previous) if previous else ("", "")
            _, new_name = split_case_folder(folder_name)
            st.session_state.open_case_folder = folder_name
            st.session_state.loaded_case = folder_name
            st.session_state.pending_case_choice = folder_name
            remember_saved_fields(written)
            if old_name != new_name:
                queue_case_descriptions()
            queue_draft_replace(None if previous == folder_name else previous)
            st.success(f"Saved {folder_name}")
            st.rerun()
    show_saved_borders(saved_border_keys(saved, current))
    spoken_text_area("Requirements", key="requirements")
    spoken_text_area("Customer issue", key="customer_issue")
    spoken_text_area(
        "Previous issues and fixes",
        key="previous_fixes",
        placeholder="Earlier tickets on these subjects, and what was done",
    )
    spoken_text_area(
        "Webhook summary",
        key="webhook_summary",
        height="content",
        placeholder="Info sent, response types, and errors",
    )
    case_folder = st.session_state.get("open_case_folder", "")
    if case_folder:
        st.markdown(
            "<style>"
            ".st-key-add_data, .st-key-evidence_viewer, .st-key-merge_panel "
            "{ background: #e8f1fb; border-radius: 8px; padding: 0.4rem 0.6rem 0.6rem 0.6rem; }"
            "</style>",
            unsafe_allow_html=True,
        )
        with st.expander("Add data", key="add_data"):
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
            st.text_input("API address", key="api_url", placeholder="https://example.com/readings")
            st.text_input("Header name", key="api_header_name")
            st.text_input("Header value", key="api_header_value", type="password")
            api_url = st.session_state.get("api_url", "").strip()
            if api_url and st.button("Fetch", type="primary", key="fetch_api"):
                if not api_url.startswith(("http://", "https://")):
                    st.error("The API address must start with http:// or https://.")
                else:
                    try:
                        status, text = fetch_api_response(
                            api_url,
                            st.session_state.get("api_header_name", "").strip(),
                            st.session_state.get("api_header_value", ""),
                        )
                    except ValueError as exc:
                        st.error(str(exc))
                    else:
                        st.session_state.api_preview_status = status
                        st.session_state.api_response_view = text
            if "api_response_view" in st.session_state:
                status = st.session_state.get("api_preview_status")
                if status != 200:
                    st.error(f"The API returned {status}.")
                st.text_area("Response", height=220, disabled=True, key="api_response_view")
                table_payload = None
                table_suffix = ""
                if status == 200:
                    try:
                        table_suffix, table_payload = api_table_body(
                            st.session_state.api_response_view.encode("utf-8"),
                            "",
                        )
                    except ValueError:
                        st.caption("This response is not a table.")
                if table_payload is not None:
                    api_file_name = st.text_input(
                        "File name",
                        key="api_file_name",
                        placeholder="readings.json",
                    ).strip()
                    if api_file_name and st.button("Save", key="save_api_response"):
                        data_dir.mkdir(parents=True, exist_ok=True)
                        saved_name = api_save_name(api_file_name, table_suffix)
                        (data_dir / saved_name).write_text(table_payload, encoding="utf-8")
                        count = absorb_case_data(case_folder)
                        st.success(f"Saved {saved_name}. Loaded {count} tables.")
            if st.button("Reload data"):
                count = absorb_case_data(case_folder)
                st.success(f"Loaded {count} tables from data.")
            if st.session_state.tables:
                st.caption("Available data")
                st.markdown(
                    ("&nbsp;" * 5).join(html.escape(name) for name in st.session_state.tables),
                    unsafe_allow_html=True,
                )
        tables = st.session_state.tables
        viewer = st.expander("Evidence Table Viewer", key="evidence_viewer", on_change="rerun")
        if viewer.open:
            with viewer:
                if not tables:
                    st.info("Choose a folder, or paste a path and click Load.")
                else:
                    show_evidence_table(tables, list(tables))
        merge = st.expander("Merge", key="merge_panel", on_change="rerun")
        if merge.open:
            with merge:
                show_merge_tables(tables)
    show_clocks()
    show_gps_map()
    series = st.expander("Series", key="series_panel", on_change="rerun")
    if series.open:
        with series:
            show_series_chart()
    show_subjects()
    show_diagram(
        "Devices and connections",
        "connections",
        "flowchart LR\n  Device --> Server",
        "Devices and the links between them",
        edit=False,
    )
    render_points()
    ensure_steps_from_points()
    if "pending_steps_text" in st.session_state:
        st.session_state.steps_text = st.session_state.pop("pending_steps_text")
    elif "steps_text" not in st.session_state:
        st.session_state.steps_text = steps_to_text(current_steps())
    steps_body = spoken_text_area("Steps", key="steps_text", height="content", placeholder="1. First step")
    steps_canonical = steps_to_text(steps_from_text(steps_body or ""))
    if (steps_body or "").strip() != steps_canonical:
        st.session_state.pending_steps_text = steps_canonical
        st.rerun()
    st.session_state.steps = steps_from_text(steps_body or "")


def main():
    st.set_page_config(page_title="Customer Issue", layout="wide")
    init_state()
    sync_case_draft(final=False)

    with st.sidebar:
        if "pending_folder" in st.session_state:
            st.session_state.folder_path = st.session_state.pop("pending_folder")
            st.session_state.load_now = st.session_state.pop("pending_mode", "replace")
        folder = st.text_input("Folder", key="folder_path", placeholder="Load case folder")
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
        folder_ready = bool(folder.strip())
        prompt = st.session_state.get("load_prompt")
        if prompt == "path" or (prompt == "replace" and not folder_ready):
            st.session_state.pop("load_prompt", None)
            prompt = None
        if folder_ready and st.button("Load", type="primary", key="load_tables"):
            if st.session_state.tables:
                st.session_state.load_prompt = "replace"
                prompt = "replace"
            else:
                st.session_state.pop("load_prompt", None)
                prompt = None
                load_now = "replace"
        if prompt == "replace":
            st.warning("Do you want to replace the tables already loaded?")
            with st.container(horizontal=True):
                if st.button("Replace", key="confirm_replace"):
                    st.session_state.pop("load_prompt", None)
                    load_now = "replace"
                if st.button("Cancel", key="cancel_replace"):
                    st.session_state.pop("load_prompt", None)
                    st.rerun()
        if load_now:
            st.session_state.pop("load_prompt", None)
            store_loaded(folder, replace=load_now != "add")
        if st.session_state.skipped:
            st.caption("Skipped")
            st.write("\n".join(st.session_state.skipped))
        if st.session_state.errors:
            st.caption("Errors")
            for message in st.session_state.errors:
                st.error(message)
        show_latest_reply()

    render_investigation()
    sync_case_draft(final=True)


if __name__ == "__main__":
    main()
