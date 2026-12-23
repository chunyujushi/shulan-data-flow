import pandas as pd
from churn_tree import allowed, fit


def test_tree():
    data = pd.DataFrame(
        {
            "状态": ["流失", "留存"] * 100 + [None],
            "消费类别": ["A", "B"] * 100 + ["C"],
            "金额": [None, 1, 2, 3] * 50 + [0],
        }
    )
    assert not any(allowed(c) for c in ["会员ID", "流失情况new", "住址"])
    features = {"消费类别": "类别", "金额": "数值"}
    tree = fit(data, "状态", features, 3)
    assert tree == fit(data, "状态", features, 3)
    assert tree["accuracy"] == tree["recall"] == 1
    assert tree["test"] == 40 and tree["excluded"] == 1
    root = tree["root"]
    assert root["field"] == "消费类别" and root["n"] == 160
    for key in ("n", "lost"):
        assert root[key] == sum(c[key] for c in root["children"])
    assert tree["importance"][0]["share"] == 1
    assert tree["imputed"] == ["金额"]
    expanded = data.assign(常量=1, 空值=None, 重复=data["金额"], 结果=data["状态"])
    check = fit(
        expanded,
        "状态",
        {**features, "常量": "数值", "空值": "数值", "重复": "数值", "结果": "类别"},
        3,
        ensemble=True,
    )
    assert set(check["filtered"]) == {"常量", "空值", "重复", "结果"}
    assert check["root"] == root and check["ensemble"]["accuracy"] == 1
    data["消费类别"] = "单一类别"
    assert "children" not in fit(data, "状态", {"消费类别": "类别"}, 3)["root"]
    ages = pd.DataFrame(
        {"年龄": [20, 30, 40] * 100, "状态": ["流失", "留存", "流失"] * 100}
    )
    result = fit(ages, "状态", {"年龄": "数值"}, 3)

    def leaves(node):
        if "children" not in node:
            return [node]
        left, right = node["children"]
        for k in ("n", "lost", "validationN", "validationPositive"):
            assert node[k] == left[k] + right[k]
        return leaves(left) + leaves(right)

    nodes = leaves(result["root"])
    assert [n["condition"] for n in nodes] == [
        "年龄 · 25 岁及以下",
        "年龄 · 26–35 岁",
        "年龄 · 36 岁及以上",
    ]
    assert sum(n["validationN"] for n in nodes) == result["test"]


if __name__ == "__main__":
    test_tree()
    print("PASS CART")
