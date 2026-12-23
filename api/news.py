"""Local news summaries. No article text in the optional model payload."""

import json
import os
import re
import httpx
import pandas as pd
from ingest import Problem

REGIONS = ["国内", "国际", "跨境", "未判定"]
DOM = re.compile(
    r"中国(?!际|家)|我国|国务院|国新办|全国人大|全国政协|中央经济工作会议|中共中央|中央气象台|中国人民银行|国家金融监督管理总局|国家能源局|中方(?!案|法)|国产大飞机|北京|上海|天津|重庆|广东|广西|新疆|内蒙古|浙江|福建|河北|河南|湖北|湖南|山东|山西|陕西|海南|西藏|云南|江苏|甘肃|黑龙江|辽宁|吉林|贵州|四川|青海|宁夏|江西|安徽|香港|澳门|台湾|深圳|广州|成都|武汉|杭州|南京|雄安|济南|长春|哈尔滨|沈阳|大连|西安|兰州|郑州|长沙|青岛|宁波|昆明|合肥|南昌|厦门|苏州|福州|石家庄|乌鲁木齐|拉萨|太原|贵阳|呼和浩特|银川|西宁|南宁|渝万高铁|会宁(?=县|[0-9.级]*地震)|(?<![a-z])China(?![a-z])",
    re.I,
)
INTL = re.compile(
    r"国际事务|联合国|欧盟|欧洲|非洲|美洲|中东|东盟|美国|白宫|(?<![今昨明近每日])日本(?!地|市|次|报)|韩国|朝鲜|英国|法国|德国|意大利|加拿大|澳大利亚|印度|俄罗斯|乌克兰|俄乌|巴西|越南|以色列|巴勒斯坦|加沙|伊朗|泰国|巴基斯坦|菲律宾|叙利亚|印尼|墨西哥|东京|纽约|华盛顿|巴黎|伦敦|哥伦比亚|古巴|尼加拉瓜|也门|沙特|利雅得|基辅|迈阿密|布里斯班|莫斯科|首尔|马尼拉|新加坡|马来西亚|缅甸|柬埔寨|土耳其|埃及|阿根廷|西班牙|葡萄牙|瑞士|瑞典|挪威|芬兰|波兰|比利时|荷兰|委内瑞拉|伊拉克|阿富汗|黎巴嫩|胡塞武装|二十国集团|(?<![a-z0-9])G20(?![a-z0-9高速])|贸发会议|(?<![a-z])(?:USA|Japan|Russia|Europe)(?![a-z])",
    re.I,
)
CROSS = re.compile(
    r"(?<!其)中(?:美(?!洲|国)|欧(?!洲|盟)|俄(?!罗斯)|日(?!期|本)|韩(?!国)|法(?!院|国)|英(?!国)|非(?!洲|共和国))(?:双方|关系|合作|友好|会谈|对话|经贸|贸易|领导人|外交|两国|班列|联合|峰会|代表团)|旅(?:韩|美|日|英|法|德).{0,24}回国"
)
CHINA_ROLE = re.compile("习近平|李强总理|中国代表团")
PENDING = "待判定"
# Distinct cues only. Repeating a generic word never promotes it to a topic.
TOPICS = {
    "经济金融": (
        "经济增长|经济运行|中国经济|宏观经济|经济治理|经济工作会议|金融|银行|利率|股市|房地产|房价|商品住宅|消费税|消费扩容|贸易|贸发会议|工业增加值|产业体系|跨境支付|国内生产总值|通货膨胀|货币政策|信贷|证券交易|人民币汇率",
        "经济|消费(?!者)|市场|投资|企业|股价|房贷|增速|产业|增长|进出口|物价",
    ),
    "科技创新": (
        r"人工智能|芯片|航天|机器人|卫星发射|算力|大模型|量子计算|半导体|装备研制|探测器|(?<![a-z0-9])AI(?![a-z0-9])",
        "科技|专利|研发|技术突破|实验室|科研|创新|研制",
    ),
    "环境气象": (
        "寒潮|冻雨|暴雨|台风|气象局|气象台|暴雪|冰冻天气|气候变化|碳排放|空气质量|高温预警|大气污染",
        "气温|降温|气象|降水|预警|天气|雨雪|降雪|气候|减排",
    ),
    "灾害救援": (
        "地震|震后|震区|抗震救灾|救灾|抢险救援|救援物资|洪涝|泥石流|山体滑坡|洪水|森林火灾扑救",
        "救援|安置点|受灾|灾区|搜救|防汛|险情|受困",
    ),
    "体育赛事": (
        "世界杯|奥运会|足球|篮球|排球|网球|乒乓球|羽毛球|马拉松赛|全运会|亚运会|中超联赛",
        "赛事|运动员|冷门运动|球场|决赛|冠军|联赛|球员|球队|夺冠|比赛|金牌",
    ),
    "社会民生": (
        "就业|民生|养老金|医保|社保|公积金|保障房|最低工资|失业保险|消费者权益|消费维权|志愿服务",
        "劳动者|社区|便民|服务|补贴|养老|困难群众|消费者|维权|纠纷",
    ),
    "医疗健康": (
        "医疗|疫苗|传染病|疾病预防|临床试验|高血压|糖尿病|流感病毒|肿瘤治疗|药品监管",
        "血脂|血压|营养|医院|医生|患者|诊疗|健康|疾病|手术",
    ),
    "文化教育": (
        "学校建设|文化遗产|文化中国行|博物馆|非遗|高考|中考|义务教育|教育部|高校招生|研究生考试|古籍|纪念馆|图片展|文物保护|考古发现",
        "高校|大学|中学|文化|教育|学校|学生|课程|育人|教师|课堂|展览",
    ),
    "影视文娱": (
        "电影票房|电视剧|纪录片|院线|影展|演唱会|黄金档|综艺节目",
        "首播|电影|导演|上映|票房|剧集|收视率",
    ),
    "国际事务": (
        "外交|联合国|领导人峰会|战俘交换|停火协议|断交|驻.{1,10}使馆|双边关系|国事访问|双边友好|会见.{0,10}(?:首相|总统|外长|总理)",
        "峰会|总统|总理|停火|谈判|制裁|大使|首相|会晤|外长|中美友好",
    ),
    "法治监管": (
        "一审|二审|被判处|无期徒刑|有期徒刑|获刑|检察院|法院|出庭|提起公诉|行政处罚|法治在线|立案侦查|刑事拘留|生产安全事故隐患",
        "条例|施行|拘留|嫌犯|骗保|立法|判决|违法|诉讼|起诉|罪名",
    ),
    "国防军事": (
        "国防部|人民军队|解放军|军事演习|军事训练|国防建设|军国主义|军事行动",
        "国防|军队|部队|军演|军事",
    ),
    "交通运输": (
        "高铁|铁路|中欧班列|民航|航班|高速铁路|地铁线路|航运|机场通航|客运量",
        "交通|通车|列车|公路|通行|出行|车站|船舶|通航",
    ),
    "能源资源": (
        "石油储备|矿业权|矿产资源|地下矿藏|水电站|核电站|发电量|天然气储量|原油产量|风力发电",
        "石油|天然气|煤炭|能源|矿山|电网|供电|发电|油价",
    ),
    "农业农村": (
        "设施农业|农业丰收|粮食生产|粮食产量|农业农村部|春耕|秋收|农作物|高标准农田|乡村振兴",
        "农业|农民|农田|丰收|果蔬|农产品|菜篮子|种植",
    ),
    "自然科学": (
        "流星雨|日全食|月全食|天文观测|恐龙化石|黑洞成像|物种发现",
        "天文|行星|星系|化石|物种|野生动物",
    ),
    "生态文旅": (
        "国家森林公园|国家公园|自然保护区|旅游景区|文化旅游|景区客流",
        "景观|观赏期|风光|盛开|游客|景区|旅游|文旅|花期",
    ),
}
# Add only compound expressions with a clear domain. Broad terms remain weak cues.
EXTRA = {
    "经济金融": "六大行|存款利率|贷款利率|货币供应量|社会融资规模|工业企业利润|固定资产投资|居民消费价格|国民经济|资产负债率|增值税|个人所得税",
    "交通运输": "乘机新规|乘机规定|国产客机|客机.{0,8}启航|铁路调图|远洋航行|矿砂船交付|集装箱吞吐量|客运班线|高速公路",
    "文化教育": "文保单位|文博日历|石器时代遗址|考古遗址|公共文化服务|阅读推广|文物修复|高校招生考试",
    "科技创新": "太空实验|太空养殖|太空养鱼|载人飞船|空间站实验|运载火箭|量子通信|智能驾驶|自动驾驶|车企.{0,8}智驾",
    "国防军事": "弹道导弹|导弹袭击|侦察兵.{0,6}训练|胡塞武装.{0,16}(打击|袭击)|联军.{0,16}袭击|海空联合演训",
    "国际事务": "二十国集团.{0,16}峰会|(?<![a-z0-9])G20.{0,4}峰会|中美友好|(?:总理|总统|首相|外长).{0,12}访(?:美|英|华|日|俄|法|德)",
    "公共安全": "恐怖袭击|爆炸袭击|燃气爆炸|重大火灾|踩踏事故|公共安全事故",
    "网络安全": "隐私泄露|个人信息泄露|定位信息泄露|数据泄露|网络诈骗|电信诈骗|勒索软件",
    "能源资源": "能源供给|能源合作|能源转型|用电负荷|用电量|新能源发电|风电场|光伏电站|燃料供应",
    "医疗健康": "心脑血管|心肌梗死|降压降脂|疫苗接种|呼吸道感染|慢性病|免疫接种|肿瘤筛查",
    "环境气象": "寒夜光柱|强对流天气|大雾预警|道路结冰|冷空气来袭|沙尘暴|雷暴大风",
    "体育赛事": "大冬会|冬奥会|冬运会|世锦赛|世乒赛|大运会|火炬传递|世界田联",
    "影视文娱": "贺岁档|春节档|院线电影|新片上映|观影人次",
    "时政": "党的.{2,8}全会精神|中央政治局会议|全国两会|全国人大常委会会议|政协全体会议",
    "工程建设": "重大工程.{0,12}(推进|节点|开工|竣工)|基础设施建设|水利工程建设",
}
for category, extra in EXTRA.items():
    strong, weak = TOPICS.get(category, ("", "(?!)"))
    TOPICS[category] = ("|".join(filter(None, (strong, extra))), weak)

RULES = {k: (re.compile(a, re.I), re.compile(b, re.I)) for k, (a, b) in TOPICS.items()}


def classify(title, summary=""):
    title = title[:300]
    context = summary[:320].replace(title, "") if summary else ""
    candidates = {}
    hints = set()
    for name, (specific, general) in RULES.items():
        strong = specific.search(title)
        weak = list(dict.fromkeys(m.group() for m in general.finditer(title)))
        if weak:
            hints.add(name)
        if strong:
            candidates[name] = "标题明确词 · " + strong.group()
        elif len(weak) >= 2 and not (
            name == "经济金融" and set(weak) <= {"市场", "消费", "企业"}
        ):
            candidates[name] = "标题组合 · " + "、".join(weak[:3])
        elif weak and context:
            support = specific.search(context)
            if support and support.group() not in title:
                candidates[name] = (
                    "标题「" + weak[0] + "」与简介「" + support.group() + "」相互印证"
                )
    if (
        candidates
        and len(hints | set(candidates)) > 1
        and not any("标题明确词" in v for v in candidates.values())
    ):
        return PENDING, "多领域线索 · " + "、".join(sorted(hints | set(candidates)))
    if len(candidates) == 1:
        return next(iter(candidates.items()))
    if candidates:
        return PENDING, "主题冲突 · " + "、".join(candidates)
    return PENDING, "缺少明确主题线索"


def region_reason(tag, title, summary=""):
    tag = tag.strip().lower()
    for label, values in [
        ("国内", ("国内", "国内新闻", "中国", "内地", "cn", "china", "domestic")),
        (
            "国际",
            ("国际", "国际新闻", "国外", "海外", "world", "international", "foreign"),
        ),
        ("跨境", ("跨境", "中外", "跨国")),
    ]:
        if tag in values:
            return label, "地区字段 · " + tag
    if tag and DOM.fullmatch(tag):
        return "国内", "地区字段 · " + tag
    if tag and INTL.fullmatch(tag):
        return "国际", "地区字段 · " + tag
    for source, text in [("标题", title[:300]), ("简介", summary[:240])]:
        text = re.sub(
            r"(?:新华社|中新社|央视网|总台记者)[^，。]{0,18}?(?:日电|消息[：:]|报道[：:])",
            "",
            text,
        )
        text = re.sub(
            r"中国新闻网|中国青年报|中国日报|中国网讯|北京时间|中国之声|中国中央电视台",
            "",
            text,
        )
        pair = CROSS.search(text)
        if pair:
            return "跨境", source + " · " + pair.group()
        a, b = DOM.search(text), INTL.search(text)
        if b and not a:
            a = CHINA_ROLE.search(text)
        if a and b:
            if source == "简介":
                return "未判定", "简介含多个地区，无法确认主体"
            return "跨境", source + " · " + a.group() + "、" + b.group()
        if a or b:
            return ("国内" if a else "国际"), source + " · " + (a or b).group()
    return "未判定", "缺少明确地区线索"


def region(tag, title):
    return region_reason(tag, title)[0]


def number(x):
    m = re.fullmatch(
        r"(\d+(?:\.\d+)?)\s*([万亿kKmM]?)\s*(?:次)?",
        str(x).strip().replace(",", "").replace("，", ""),
    )
    if not m:
        return None
    v = (
        float(m[1])
        * {"": 1, "万": 10000, "亿": 100000000, "k": 1000, "m": 1000000}[m[2].lower()]
    )
    return round(v) if v <= 1e15 else None


def analyze(df, opts):
    summary = opts.get("summary")
    title, date, click, area = [opts.get(k) for k in ("title", "date", "click", "area")]
    span = opts.get("span", "day")
    if (
        not title
        or span not in ("hour", "day", "month")
        or any(k and k not in df for k in (title, date, click, area, summary))
    ):
        raise Problem(
            "NEWS", "新闻字段配置无效。", "请选择标题和对应的时间、热度字段。"
        )
    df = df.reset_index(drop=True)
    a = pd.DataFrame({"title": df[title].astype("string").fillna("").str.strip()})
    a["place"] = df[area].astype("string").fillna("") if area else ""
    a["click"] = df[click].map(number) if click else None
    if date:
        dt = pd.to_datetime(df[date].astype("string"), format="mixed", errors="coerce")
        if not pd.api.types.is_datetime64_any_dtype(dt):
            dt = pd.to_datetime(
                df[date].astype("string"), format="mixed", errors="coerce", utc=True
            ).dt.tz_convert("Asia/Shanghai")
        a["time"] = dt.dt.strftime("%Y-%m-%d %H:%M")
    else:
        a["time"] = None
    a = a[a.title != ""].copy()
    if a.empty:
        raise Problem("NEWS", "没有有效新闻标题。", "请重新选择标题字段。")

    summaries = (
        df.loc[a.index, summary].astype("string").fillna("")
        if summary and summary != title
        else [""] * len(a)
    )
    a["region"], a["regionEvidence"] = zip(
        *(region_reason(p, t, s) for p, t, s in zip(a.place, a.title, summaries))
    )
    a["topic"], a["evidence"] = zip(
        *(classify(t, s) for t, s in zip(a.title, summaries))
    )
    a["period"] = (
        a.time.fillna("").astype(str).str[: {"hour": 13, "day": 10, "month": 7}[span]]
    )

    def stats(group):
        n = int(group.click.count())
        return dict(
            n=len(group), coverage=n, clicks=int(group.click.sum()) if n else None
        )

    def groups(field):
        return [dict(label=k, **stats(g)) for k, g in a.groupby(field)]

    topics = [g for g in groups("topic") if g["label"] != PENDING]
    regions = groups("region")
    timeline = []
    last = sorted(set(a.period) - {""})[-60:]
    for key, g in a[a.period.isin(last)].groupby("period"):
        timeline.append(
            dict(label=key, regions={k: stats(v) for k, v in g.groupby("region")})
        )
    ranked = (
        a[a.click.notna()].sort_values("click", ascending=False)
        if a.click.count()
        else a.sort_values("time", ascending=False)
    )
    articles = ranked.head(20)[
        ["title", "region", "topic", "time", "click", "evidence"]
    ].astype(object)
    review = a[["title", "topic", "evidence", "region", "regionEvidence"]].head(1000)
    return dict(
        **stats(a),
        pending=int((a.topic == PENDING).sum()),
        review=review.to_dict("records"),
        missingTime=int((a.period == "").sum()),
        periods=len(set(a.period) - {""}),
        topics=topics,
        regions=regions,
        timeline=timeline,
        articles=articles.where(articles.notna(), None).to_dict("records"),
    )


def explain(result, external):
    metric = "clicks" if result["coverage"] else "n"
    ordered = sorted(result["topics"], key=lambda x: x[metric] or 0, reverse=True)
    unit = "次" if metric == "clicks" else "篇"

    def brief(rows):
        return "，".join(
            f"{r['label']} {r[metric]:,}{unit}" for r in rows if r[metric] is not None
        )

    local = (
        "按"
        + ("有效点击或阅读量" if metric == "clicks" else "报道数量")
        + "统计，"
        + (brief(ordered[:3]) or "没有足够依据进行主题排名")
        + "。\n"
        + brief(result["regions"])
        + "。"
    )
    times = result["timeline"]
    if len(times) > 1:
        for k in REGIONS[:2]:
            series = [(t["label"], t["regions"].get(k, {}).get(metric)) for t in times]
            series = [v for v in series if v[1] is not None]
            if series:
                peak = max(series, key=lambda v: v[1])
                local += f"\n{k}在 {peak[0]} 达到所示时段最高值 {peak[1]:,}{unit}。"
    else:
        local += "\n有效时段不足两个，无法判断变化方向。"
    local += (
        f"\n地区和主题由规则初分，{result['pending']} 篇主题待判定，未参与主题排名。"
    )
    if metric == "n":
        local += "缺少有效点击量，报道多不代表读者关注度高。"
    else:
        local += f"热度覆盖 {result['coverage']}/{result['n']} 条。按发布时间归组，不代表点击发生时间。"
    if not external:
        return "本地统计\n" + local
    if not os.getenv("AI_KEY") or not os.getenv("AI_MODEL"):
        return "模型未配置，已切换为本地统计。\n" + local
    payload = {
        k: result[k]
        for k in (
            "topics",
            "regions",
            "coverage",
            "clicks",
            "n",
            "pending",
            "missingTime",
            "periods",
        )
    }
    payload["timeline"] = times[-12:]
    try:
        r = httpx.post(
            os.getenv("AI_BASE", "https://api.openai.com/v1").rstrip("/")
            + "/chat/completions",
            headers={"Authorization": "Bearer " + os.environ["AI_KEY"]},
            timeout=35,
            json=dict(
                model=os.environ["AI_MODEL"],
                messages=[
                    dict(
                        role="user",
                        content="根据新闻汇总用中文简述热点、国内外趋势和数据限制。n为报道量，coverage为有点击或阅读量的记录数，clicks为其合计。时间按发布时段，最多末12期。无点击量不能推断读者热度，缺失不等于零。分类是粗略规则，不推断因果或补充外部事实。"
                        + json.dumps(payload, ensure_ascii=False),
                    )
                ],
            ),
        )
        r.raise_for_status()
        answer = r.json()["choices"][0]["message"]["content"]
        if answer:
            return "模型解读 · 仅使用汇总统计\n" + answer
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        pass
    return "模型暂不可用，已切换为本地统计。\n" + local
