import os
from unittest.mock import patch
import pandas as pd
from news import analyze, explain, classify, PENDING, region_reason


def test_news():
    for t, expected in [
        ("G20峰会开幕", "国际事务"),
        ("乘机新规公开征求意见", "交通运输"),
        ("定位信息泄露引关注", "网络安全"),
        ("用电负荷创历史新高", "能源资源"),
        ("旧石器时代遗址被发现", "文化教育"),
        ("多项重大工程加速推进", "工程建设"),
        ("地震灾害引发金融风险", PENDING),
    ]:
        assert classify(t)[0] == expected, t
    assert classify("贸发会议发布G20投资报告", "二十国集团领导人峰会")[0] == "经济金融"
    for title, summary, expected in [
        ("会宁5.8级地震", "", "国内"),
        ("习近平出席二十国集团领导人峰会", "", "跨境"),
        ("中美洲多地发生洪涝", "", "国际"),
        ("其中美国占比最高", "", "国际"),
        ("今日本地天气预报", "", "未判定"),
        ("今日发布最新消息", "中国新闻网报道", "未判定"),
        ("现场直击", "新华社北京12月1日电 现场有多人参加", "未判定"),
        ("事故通报", "事故发生在山西省太原市", "国内"),
        ("事故通报", "北京与巴黎发布联合声明", "未判定"),
        ("G20高速封闭施工", "", "未判定"),
        ("北京时间今晚，日本举行比赛", "", "国际"),
    ]:
        assert region_reason("", title, summary)[0] == expected, title
    assert region_reason("国内", "美国市场", "")[0] == "国内"
    for t in [
        "预警发布",
        "市场出现新变化",
        "冠军企业发展迅速",
        "MAIL 平台发布通知",
        "高校冷门运动持续升温",
        "人工智能与房地产发展论坛",
        "这个故事很暖心",
    ]:
        assert classify(t)[0] == PENDING, t
    assert classify("高校冷门运动持续升温", "高考结束后，学生来到球场")[0] == PENDING
    assert classify("一审被判无期徒刑")[0] == "法治监管"
    assert classify("新一轮冻雨来袭")[0] == "环境气象"
    assert classify("如何使用住房公积金")[0] == "社会民生"
    assert classify("血脂、血压都受益")[0] == "医疗健康"
    assert classify("新技术引发热议", "人工智能应用")[0] == PENDING
    assert classify("科技领域最新消息", "算力提升")[0] == "科技创新"
    d = pd.DataFrame(
        {
            "标题": ["北京银行发布动态", "美国科技新闻", "中美外交", "未标记标题"],
            "点击量": ["1.2万", "300", None, 0],
            "发布时间": ["2026-12-01", "2026-12-02", None, "2026-12-02"],
        }
    )
    opts = dict(title="标题", date="发布时间", click="点击量")
    r = analyze(d, opts)
    assert r["clicks"] == 12300 and r["coverage"] == 3 and r["periods"] == 2
    assert len(r["regions"]) == 4 and r["missingTime"] == 1
    assert r["articles"][0]["click"] == 12000
    assert sum(g["n"] for g in r["topics"]) + r["pending"] == r["n"]
    with (
        patch.dict(os.environ, AI_KEY="test", AI_MODEL="test"),
        patch("news.httpx.post") as post,
    ):
        assert "报道数量" in explain(analyze(d, {"title": "标题"}), False)
        post.assert_not_called()
        post.return_value.json.return_value = {
            "choices": [{"message": {"content": "ok"}}]
        }
        assert "ok" in explain(r, True)
        assert "北京银行" not in str(post.call_args)
        assert "articles" not in str(post.call_args)
        assert "review" not in str(post.call_args)


if __name__ == "__main__":
    test_news()
    print("PASS news")
