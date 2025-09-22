# small optional dataclasses, not strictly necessary
from dataclasses import dataclass

@dataclass
class Source:
    title: str
    url: str
    snippet: str = ""
    text: str = None
    error: str = None
