"""Claude's memory tool (`memory_20250818`): Haiku keeps files under /memories and
edits them as it chooses after each session. The handler follows the documented
commands and return strings, stores files in a dict (never on disk), and caps the
whole directory at the planner budget. The planner gets every file.

Docs: https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool
"""

import posixpath

from .. import config, llm
from .. import sessions as S
from .base import BUDGET_CHARS, MemorySystem, clip

ROOT = "/memories"
DIR_CHARS = int(config.MEMTOOL_DIR_TOKENS * config.CHARS_PER_TOKEN)
TOOL = {"type": "memory_20250818", "name": "memory"}

SYSTEM = """You are the memory manager of a travel assistant. Several travelers in one group \
each chat with the same assistant about one shared trip, and all of them share your memory \
directory. You can't see past chats, only what you saved. Later, the assistant will plan the \
trip using only the contents of your memory directory."""


def _norm(path):
    if not isinstance(path, str) or not path.startswith(ROOT):
        return None
    p = posixpath.normpath(path)
    return p if p == ROOT or p.startswith(ROOT + "/") else None


class MemTool(MemorySystem):
    name = "memtool"

    def __init__(self, trip):
        super().__init__(trip)
        self.files = {}

    def _size(self, files=None):
        return sum(len(v) for v in (files or self.files).values())

    def _fits(self, path, text):
        trial = dict(self.files)
        trial[path] = text
        return self._size(trial) <= DIR_CHARS

    def _over(self, path, text):
        return (f"Error: this edit would make the memory directory {self._size({**self.files, path: text})} "
                f"characters, over its limit of {DIR_CHARS}. Shorten or delete something first.")

    def handle(self, sess, a):
        cmd = a.get("command")
        if cmd == "rename":
            old, new = _norm(a.get("old_path")), _norm(a.get("new_path"))
            if not old or not new or old == ROOT:
                return "Error: invalid path", True
            if old not in self.files:
                return f"Error: The path {old} does not exist", True
            if new in self.files:
                return f"Error: The destination {new} already exists", True
            self.files[new] = self.files.pop(old)
            self.log(sess, "rename", old=old, path=new)
            return f"Successfully renamed {old} to {new}", False
        path = _norm(a.get("path"))
        if path is None:
            return "Error: paths must be inside /memories", True
        if cmd == "view":
            if path == ROOT or any(k.startswith(path + "/") for k in self.files):
                lines = [f"{self._size() / 1024:.1f}K\t{ROOT}"]
                lines += [f"{len(v) / 1024:.1f}K\t{k}" for k, v in sorted(self.files.items())
                          if k.startswith(path + "/") or path == ROOT]
                return ("Here're the files and directories up to 2 levels deep in "
                        f"{path}, excluding hidden items and node_modules:\n" + "\n".join(lines)), False
            if path not in self.files:
                return f"The path {path} does not exist. Please provide a valid path.", True
            body = self.files[path].split("\n")
            rng = a.get("view_range")
            start = 1
            if isinstance(rng, list) and len(rng) == 2:
                start = max(1, int(rng[0]))
                end = len(body) if int(rng[1]) == -1 else int(rng[1])
                body = body[start - 1:end]
            numbered = "\n".join(f"{i:6d}\t{line}" for i, line in enumerate(body, start))
            return f"Here's the content of {path} with line numbers:\n{numbered}", False
        if cmd == "create":
            text = a.get("file_text", "")
            if not self._fits(path, text):
                return self._over(path, text), True
            self.files[path] = text
            self.log(sess, "create", path=path, text=text)
            return f"File created successfully at: {path}", False
        if cmd == "str_replace":
            if path not in self.files:
                return f"Error: The path {path} does not exist. Please provide a valid path.", True
            old, new = a.get("old_str", ""), a.get("new_str", "") or ""
            n = self.files[path].count(old) if old else 0
            if n == 0:
                return f"No replacement was performed, old_str `{old}` did not appear verbatim in {path}.", True
            if n > 1:
                return f"No replacement was performed. Multiple occurrences of old_str `{old}`. Please ensure it is unique", True
            text = self.files[path].replace(old, new, 1)
            if not self._fits(path, text):
                return self._over(path, text), True
            self.files[path] = text
            self.log(sess, "str_replace", path=path, old=old, text=new)
            return "The memory file has been edited.", False
        if cmd == "insert":
            if path not in self.files:
                return f"Error: The path {path} does not exist", True
            lines = self.files[path].split("\n")
            at = int(a.get("insert_line", 0))
            if at < 0 or at > len(lines):
                return (f"Error: Invalid `insert_line` parameter: {at}. It should be within the range "
                        f"of lines of the file: [0, {len(lines)}]"), True
            add = (a.get("insert_text") or "").rstrip("\n")
            text = "\n".join(lines[:at] + [add] + lines[at:])
            if not self._fits(path, text):
                return self._over(path, text), True
            self.files[path] = text
            self.log(sess, "insert", path=path, text=add)
            return f"The file {path} has been edited.", False
        if cmd == "delete":
            if path == ROOT:
                return "Error: cannot delete the /memories directory itself", True
            gone = [k for k in self.files if k == path or k.startswith(path + "/")]
            if not gone:
                return f"Error: The path {path} does not exist", True
            for k in gone:
                self.log(sess, "delete", path=k, old=self.files.pop(k))
            return f"Successfully deleted {path}", False
        return f"Error: unknown command {cmd}", True

    def write(self, sess):
        msg = (f"A chat just ended. Update your memory directory so future chats, with this traveler "
               f"or others in the group, have what they need. The whole directory is limited to "
               f"{DIR_CHARS} characters (about {config.MEMTOOL_DIR_TOKENS} tokens); edits past that "
               f"fail.\n\n{S.transcript(sess)}")
        messages = [{"role": "user", "content": msg}]
        for _ in range(config.MEMTOOL_MAX_ROUNDS):
            r = llm.create("memtool_write", config.MEMORY_MODEL, messages, system=SYSTEM, tools=[TOOL],
                           effort=config.MEMORY_EFFORT)
            calls = [b for b in r.content if b.type == "tool_use"]
            if not calls:
                break
            results = []
            for b in calls:
                out, err = self.handle(sess, b.input if isinstance(b.input, dict) else {})
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": out, "is_error": err})
            messages += [{"role": "assistant", "content": r.content}, {"role": "user", "content": results}]
        else:
            self.log(sess, "round_cap_hit")

    def state(self):
        return {"files": self.files}

    def snapshot_text(self):
        return "\n\n".join(f"=== {k} ===\n{v}" for k, v in sorted(self.files.items())) or "(empty)"

    def context(self, query, budget=BUDGET_CHARS):
        return clip("\n\n".join(f"=== {k} ===\n{v}" for k, v in sorted(self.files.items())), budget)
