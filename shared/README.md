# shared

Code used by more than one project. Nothing here yet; the first piece will be the audio endpoint interface (decision D-006).

```python
from typing import Iterator, Optional, Protocol
import numpy as np

class AudioEndpoint(Protocol):
    name: str                      # "room" or "wear"
    capture_rate: int              # 16000
    def frames(self) -> Iterator[np.ndarray]: ...          # mono float32, 20 ms per frame
    def play(self, pcm: np.ndarray, rate: int) -> None: ... # blocking until queued
    def echo_reference(self) -> Optional[Iterator[np.ndarray]]: ...  # what was played, aligned to capture
```

Planned modules: `endpoints/` (room, wear), `timing/` (per-stage timestamps and reports), `eval/` (word error rate with one text normaliser for every project).
