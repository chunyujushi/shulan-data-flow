import pandas as pd
from core import profile
from discovery import explore, model
from churn_tree import fit
from ingest import Problem

frame = pd.DataFrame(
    {"x": range(100), "y": [2 * x + 5 for x in range(100)], "flag": [0, 1] * 50}
)
out = explore(frame, ["x", "y"], profile(frame))
assert out["score"] == 100 and out["pairs"][0]["相关系数"] == 1
result = model(frame, ["x", "y"], "regression")
assert result["r2"] == 1 and result["slope"] == 2 and result["mae"] == 0
clusters = model(frame, ["x", "y"], "cluster", 3)
assert len(clusters["rows"]) == 3 and sum(v["记录数"] for v in clusters["rows"]) == 100
frame.loc[0, "x"] = None
frame.loc[1, "x"] = 1e6
frame.loc[4] = frame.loc[3]
out = explore(frame, ["x", "y"], profile(frame))
assert len(out["issues"]) == 3 and out["score"] < 100
try:
    model(frame.head(10), ["x", "y"], "regression")
    raise AssertionError()
except Problem:
    pass
tree = fit(frame, "flag", {"x": "数值"}, 3, ensemble=True)
e = tree["evaluation"]
assert 0 <= e["auc"] <= 1 and sum(map(sum, e["matrix"])) == tree["test"]
assert e["roc"][0] == [0, 0] and e["roc"][-1] == [1, 1]
print("PASS discovery, regression, clustering and binary evaluation")
