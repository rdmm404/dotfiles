#!/usr/bin/env python3
# flat-launch: lists resumable agent sessions as JSON.
#   sessions.py [LIMIT]
# Claude: ~/.claude/projects/*/<id>.jsonl, title = last custom-title, else ai-title.
# pi: ~/.pi/agent/sessions/*/<ts>_<id>.jsonl, title = last session_info name.
# OpenCode: ${XDG_DATA_HOME:-~/.local/share}/opencode/opencode.db (session_v2),
#   title = title.
# All fall back to the first real user message. Newest first.
#
# JSONL session files are append-only logs, so each one is read once: the cache
# keeps, per file, the byte offset read up to (always a line end) and what was
# found so far. A later run reads only the lines added since. A file smaller than
# its offset was rewritten, and is read again in full. OpenCode's SQLite DB is
# queried directly (read-only). The cache also holds the last merged list printed,
# which the launcher shows before this script finishes.
import glob, json, os, sqlite3, sys
from pathlib import Path

home = os.path.expanduser("~")
limit = int(sys.argv[1]) if len(sys.argv) > 1 else 120
cache_dir = f"{home}/.cache/flat-launch"  # main.js reads the list from here too
cache_path = f"{cache_dir}/sessions.json"
list_path = f"{cache_dir}/sessions-list.json"
VERSION = 1


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        for c in content:
            if isinstance(c, dict) and c.get("type") == "text":
                return c.get("text", "")
    return ""


def first_line(s):
    s = " ".join(s.split())
    return s[:120]


def lines(path, st):
    """Yields (first, text) for complete lines past st["offset"], advancing it."""
    with open(path, "rb") as f:
        f.seek(st["offset"])
        for raw in f:
            if not raw.endswith(b"\n"):
                return  # still being written: read it next time
            first = st["offset"] == 0
            st["offset"] += len(raw)
            yield first, raw.decode("utf-8", "replace")


def claude(path, st):
    for _, line in lines(path, st):
        if '"custom-title"' in line or '"ai-title"' in line or (st.get("cwd") is None and '"cwd"' in line) \
                or (st.get("prompt") is None and '"type":"user"' in line):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            t = d.get("type")
            if t == "custom-title":
                st["custom"] = d.get("customTitle") or st.get("custom")
            elif t == "ai-title":
                st["ai"] = d.get("aiTitle") or st.get("ai")
            if st.get("cwd") is None and d.get("cwd"):
                st["cwd"] = d["cwd"]
            if st.get("prompt") is None and t == "user" and not d.get("isMeta"):
                s = text_of((d.get("message") or {}).get("content")).strip()
                if s and not s.startswith("<"):
                    st["prompt"] = first_line(s)


def claude_entry(path, st):
    title = st.get("custom") or st.get("ai") or st.get("prompt")
    if not st.get("cwd") or not title:
        return None
    sid = os.path.basename(path)[:-6]
    return {"agent": "claude", "id": sid, "folder": st["cwd"], "title": title,
            "titled": bool(st.get("custom") or st.get("ai")), "argv": ["claude", "--resume", sid]}


def pi(path, st):
    for first, line in lines(path, st):
        if first or '"session_info"' in line or (st.get("prompt") is None and '"role":"user"' in line):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("type") == "session":
                st["cwd"] = d.get("cwd")
            elif d.get("type") == "session_info":
                st["name"] = d.get("name") or st.get("name")
            elif st.get("prompt") is None and (d.get("message") or {}).get("role") == "user":
                s = text_of(d["message"].get("content")).strip()
                if s:
                    st["prompt"] = first_line(s)


def pi_entry(path, st):
    title = st.get("name") or st.get("prompt")
    if not st.get("cwd") or not title:
        return None
    return {"agent": "pi", "id": os.path.basename(path), "folder": st["cwd"], "title": title,
            "titled": bool(st.get("name")), "argv": ["pi", "--session", path]}


def opencode_db_path():
    data = os.environ.get("XDG_DATA_HOME") or f"{home}/.local/share"
    override = os.environ.get("OPENCODE_DB")
    if override:
        if override == ":memory:":
            return None
        return override if os.path.isabs(override) else os.path.join(data, "opencode", override)
    return os.path.join(data, "opencode", "opencode.db")


def opencode_sessions(limit):
    if limit <= 0:
        return []
    db = opencode_db_path()
    if not db or not os.path.isfile(db):
        return []
    try:
        con = sqlite3.connect(f"{Path(db).as_uri()}?mode=ro", uri=True, timeout=1.0)
    except sqlite3.Error:
        return []
    found = []
    try:
        rows = con.execute(
            "SELECT id, directory, title, time_updated FROM session_v2 "
            "WHERE parent_id IS NULL AND time_archived IS NULL "
            "ORDER BY time_updated DESC"
        )
        for sid, directory, title, updated in rows:
            if len(found) >= limit:
                break
            if not directory:
                continue
            folder = directory.rstrip("/") or "/"
            if not os.path.isdir(folder):
                continue
            titled = bool(title and title.strip())
            if titled:
                shown = first_line(title)
            else:
                msg = con.execute(
                    "SELECT data FROM session_message "
                    "WHERE session_id = ? AND type = 'user' "
                    "ORDER BY seq ASC LIMIT 1",
                    (sid,),
                ).fetchone()
                if not msg:
                    continue
                try:
                    d = json.loads(msg[0])
                except (ValueError, TypeError):
                    continue
                s = (d.get("text") or "").strip() if isinstance(d, dict) else ""
                if not s:
                    continue
                shown = first_line(s)
            mtime = int(updated // 1000) if updated and updated > 10**11 else int(updated or 0)
            found.append({
                "agent": "opencode",
                "id": sid,
                "folder": folder,
                "title": shown,
                "titled": titled,
                "argv": ["opencode", "--session", sid],
                "mtime": mtime,
            })
    except sqlite3.Error:
        return []
    finally:
        con.close()
    return found


def load_cache():
    try:
        with open(cache_path) as f:
            c = json.load(f)
        return c["files"] if c.get("v") == VERSION else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def save(path, data):
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


cache = load_cache()
files = [(p, claude, claude_entry) for p in glob.glob(f"{home}/.claude/projects/*/*.jsonl")]
files += [(p, pi, pi_entry) for p in glob.glob(f"{home}/.pi/agent/sessions/*/*.jsonl")]
stats = []
for p, read, entry in files:
    try:
        s = os.stat(p)
    except OSError:
        continue
    stats.append((s.st_mtime, s.st_size, p, read, entry))
stats.sort(reverse=True)

out, kept = [], {}
for mtime, size, p, read, entry in stats:
    st = cache.get(p)
    if len(out) >= limit:
        if st:
            kept[p] = st  # past the limit: keep what we know, read nothing
        continue
    if not st or size < st.get("offset", 0):
        st = {"offset": 0}
    if size > st["offset"]:
        try:
            read(p, st)
        except OSError:
            continue
    kept[p] = st
    s = entry(p, st)
    if s and os.path.isdir(s["folder"]):
        s["mtime"] = int(mtime)
        out.append(s)

out.extend(opencode_sessions(limit))
out.sort(key=lambda s: s["mtime"], reverse=True)
out = out[:limit]

try:
    os.makedirs(cache_dir, exist_ok=True)
    save(cache_path, {"v": VERSION, "files": kept})
    save(list_path, out)
except OSError:
    pass
json.dump(out, sys.stdout)
