from .log import Log
from .mem0 import Mem0
from .memgpt import MemGPT
from .memtool import MemTool
from .refs import LongContext, NoMemory, Oracle

SYSTEMS = {c.name: c for c in (Log, Mem0, MemGPT, MemTool, LongContext, Oracle, NoMemory)}
MEMORY_SYSTEMS = ["log", "mem0", "memgpt", "memtool"]
REFERENCES = ["long_context", "oracle", "no_memory"]
