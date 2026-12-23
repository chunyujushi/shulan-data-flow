"""End-to-end analysis functions with isolated, in-memory datasets."""

from unittest.mock import patch

import pandas as pd
import main


def test_binary():
    for target, yes, no in [
        ("流失情况new", "流失", "留存"),
        ("是否转化", 1, 0),
        ("质检结果", "不合格", "合格"),
        ("fault", True, False),
        ("自定义结果", "乙", "甲"),
    ]:
        frame = pd.DataFrame(
            {
                target: [yes, no, no, no] * 30,
                "渠道": ["A", "B", "C", "A"] * 30,
                "金额": range(120),
                "是否续费": ["是", "否"] * 60,
                "稀少事件": [1] + [0] * 119,
            }
        )
        info = dict(fields=main.profile(frame)["fields"], rows=len(frame))
        with (
            patch.object(main, "get", return_value=info),
            patch.object(
                main.pd,
                "read_parquet",
                side_effect=lambda path, columns: frame[columns],
            ),
        ):
            options = main.analysis_options("sample")
            assert {target, "是否续费"} <= set(options["treeTargets"])
            assert (
                "稀少事件" in options["binary"]
                and "稀少事件" not in options["treeTargets"]
            )
            assert "渠道" not in options["binary"]
            for dim in ["渠道", "金额"]:
                stats = main.churn("sample", target, dim, str(yes))
                assert sum(r["lost"] for r in stats["rows"]) == 30
                assert main.churn("sample", target, dim, str(no))["lost"] == 90
            assert (
                main.tree("sample", target, 2, str(yes), True)["ensemble"]["trees"]
                == 15
            )


if __name__ == "__main__":
    test_binary()
    print("PASS binary scenarios")
