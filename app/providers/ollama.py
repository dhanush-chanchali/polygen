import re
from ..compat import Compat


class Adapter(Compat):
    extra = {"reasoning_effort": "none"}

    def caps(self, m):
        if re.search(r"moondream|llava|vision|-vl|vl:", m["id"]): return {"vision"}
        return {"text"}
