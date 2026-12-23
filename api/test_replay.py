from itertools import chain
from unittest.mock import patch
import pandas as pd
import compute


def check(mode, frame, loop=False, duration=5):
    s = dict(
        mode=mode,
        field="类别",
        timeField="日期",
        duration=duration,
        loop=loop,
        total=0,
        rate=2,
        id="test",
        dataset="fixture",
        history=[],
    )
    stream = compute.replay_batches(*compute.replay_plan(frame, s), s)
    chunks = []
    for chunk in stream:
        chunks.append(chunk)
        s["total"] += len(chunk)
        if loop and len(chunks) >= 10:
            break
    return chunks, s


frame = pd.DataFrame(
    {
        "类别": list("ABCDE"),
        "日期": ["2025-02-01", "2025-01-01", None, "2025-01-01", "bad"],
    }
)
chunks, state = check("timeline", frame)
assert chunks == [["B", "D"], [], [], [], ["A"]] and state["skipped"] == 2
assert check("timeline", frame, True)[0] == chunks * 2
assert check("fixed", frame)[0] == [["A", "B"], ["C", "D"], ["E"]]
assert check("fixed", frame, True)[0][2] == ["E", "A"]
assert check("uniform", frame, True)[0] == [[x] for x in "ABCDE" * 2]
assert len(list(chain.from_iterable(check("uniform", frame, duration=60)[0]))) == 5
times = frame.assign(
    日期=[
        1704067200,
        1704067200000,
        "2024-01-01T00:00:00Z",
        "2024-01-01 08:00:00",
        "2024-01-02",
    ]
)
assert check("timeline", times)[0][0] == list("ABCD")
try:
    check("timeline", frame.assign(日期="2020-01-01"))
    raise AssertionError("constant dates")
except ValueError:
    pass
with (
    patch.object(compute, "read", return_value=frame),
    patch.object(compute, "cluster", False),
    patch.object(compute, "get", return_value={"state": "运行"}),
    patch.object(compute, "save"),
    patch("compute.time.sleep"),
):
    state.update(total=0)
    compute.replay(state)
    assert (
        state["done"] and state["history"] == [2, 0, 0, 0, 1] and state["window"] == 3
    ), state
print("PASS replay")
