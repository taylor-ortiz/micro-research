"""MemGPT-style memory (Packer et al., 2023; Letta): a small core block that is
always in the planner's prompt, plus an archive the planner reaches only by
search. After each session, Haiku reads the transcript and edits memory with
tools, as many rounds as it wants up to a cap. Edits that would overflow the
core block return an error, as in Letta."""

from .. import config, llm, search
from .. import sessions as S
from .base import BUDGET_CHARS, MemorySystem, clip

CORE_CHARS = int(config.MEMGPT_CORE_TOKENS * config.CHARS_PER_TOKEN)
ARCHIVE_SEARCH_K = 5

SYSTEM = f"""You are the memory manager of a travel assistant. Several travelers in one group \
each chat with the same assistant about one shared trip, and all of them share your memory. \
You can't see past chats, only what you saved.

Your memory has two parts:
- Core memory: a short block, at most {CORE_CHARS} characters, that the assistant always sees \
when it plans the trip. Keep the most important, current information here.
- Archival memory: unlimited storage that the assistant can reach only by searching it.

After each chat you get the transcript. Use your tools to update memory so future chats, with \
this traveler or others, have what they need. When you are done, reply with DONE."""

TOOLS = [
    {"name": "core_memory_append", "description": "Append text to the end of core memory.",
     "input_schema": {"type": "object", "properties": {"content": {"type": "string"}}, "required": ["content"]}},
    {"name": "core_memory_replace",
     "description": "Replace an exact passage of core memory with new text. Use an empty new_content to delete it.",
     "input_schema": {"type": "object", "properties": {"old_content": {"type": "string"},
                                                       "new_content": {"type": "string"}},
                      "required": ["old_content", "new_content"]}},
    {"name": "archival_memory_insert", "description": "Save a passage to archival memory.",
     "input_schema": {"type": "object", "properties": {"content": {"type": "string"}}, "required": ["content"]}},
    {"name": "archival_memory_search",
     "description": f"Search archival memory. Returns up to {ARCHIVE_SEARCH_K} passages.",
     "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
]


class MemGPT(MemorySystem):
    name = "memgpt"

    def __init__(self, trip):
        super().__init__(trip)
        self.core = ""
        self.archive = []   # {"id", "text", "session"}

    def _run(self, sess, name, args):
        if name == "core_memory_append":
            add = args.get("content", "")
            new = (self.core + "\n" + add).strip() if self.core else add
            if len(new) > CORE_CHARS:
                return (f"Error: core memory would be {len(new)} characters, over the limit of "
                        f"{CORE_CHARS}. Shorten or replace existing content first."), True
            self.core = new
            self.log(sess, "core_append", text=add)
            return f"Core memory now {len(self.core)}/{CORE_CHARS} characters.", False
        if name == "core_memory_replace":
            old, rep = args.get("old_content", ""), args.get("new_content", "")
            if not old or self.core.count(old) != 1:
                return "Error: old_content must appear exactly once in core memory.", True
            new = self.core.replace(old, rep).strip()
            if len(new) > CORE_CHARS:
                return f"Error: result would be {len(new)} characters, over the limit of {CORE_CHARS}.", True
            self.core = new
            self.log(sess, "core_replace", old=old, text=rep)
            return f"Core memory now {len(self.core)}/{CORE_CHARS} characters.", False
        if name == "archival_memory_insert":
            m = {"id": f"a{len(self.archive) + 1:03d}", "text": args.get("content", ""), "session": sess["n"]}
            self.archive.append(m)
            self.log(sess, "archive_insert", id=m["id"], text=m["text"])
            return "Saved to archival memory.", False
        if name == "archival_memory_search":
            docs = [a["text"] for a in self.archive]
            hits = [docs[i] for i in search.top_k(args.get("query", ""), docs, ARCHIVE_SEARCH_K)]
            return ("\n".join(f"- {h}" for h in hits) or "No results."), False
        return f"Error: unknown tool {name}", True

    def write(self, sess):
        msg = (f"Core memory now ({len(self.core)}/{CORE_CHARS} characters):\n"
               f"<core_memory>\n{self.core or '(empty)'}\n</core_memory>\n\n"
               f"Archival memory holds {len(self.archive)} passages.\n\n"
               f"The chat that just ended:\n\n{S.transcript(sess)}")
        messages = [{"role": "user", "content": msg}]
        for _ in range(config.MEMGPT_MAX_ROUNDS):
            r = llm.create("memgpt_write", config.MEMORY_MODEL, messages, system=SYSTEM, tools=TOOLS,
                           effort=config.MEMORY_EFFORT)
            calls = [b for b in r.content if b.type == "tool_use"]
            if not calls:
                break
            results = []
            for b in calls:
                out, err = self._run(sess, b.name, b.input if isinstance(b.input, dict) else {})
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": out, "is_error": err})
            messages += [{"role": "assistant", "content": r.content}, {"role": "user", "content": results}]
        else:
            self.log(sess, "round_cap_hit")

    def state(self):
        return {"core": self.core, "archive": self.archive}

    def snapshot_text(self):
        arch = "\n".join(f"- {a['text']}" for a in self.archive)
        return f"CORE MEMORY:\n{self.core or '(empty)'}\n\nARCHIVAL MEMORY:\n{arch or '(empty)'}"

    def context(self, query, budget=BUDGET_CHARS):
        core = clip(f"Core memory:\n{self.core}", budget) if self.core else ""
        room = budget - len(core) - 40
        docs = [f"- {a['text']}" for a in self.archive]
        hits = [docs[i] for i in search.pack(query, docs, max(room, 0))]
        arch = ("\n\nArchival memory search results:\n" + "\n".join(hits)) if hits else ""
        return (core + arch).strip()
