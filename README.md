# 数澜 DataFlow · 大数据分析与可视化平台

**数澜 DataFlow** 是一个可在本地部署的开源数据分析平台，适合大数据课程设计、Python 数据分析课程设计和流式计算实验。你可以从一份 CSV 开始，完成数据清洗、联合分析和可视化，也可以用 20 万条分时用电记录复现 Kafka → PyFlink → MySQL 实时监测。

[平台预览](#平台预览) · [快速启动](#启动与停止) · [测试数据](#测试数据) · [用电监测实践](#用电监测实践) · [作者主页 · 淳雨居士](https://gitee.com/chunyu-jushi)

## 平台预览

![数澜 DataFlow 欢迎页](docs/screenshots/welcome.png)

### 工作台与 AI 助手

按日期查看数据量变化，打开「小澜」检查当前数据集的质量、获取图表建议或生成报告。

![工作台展示分时用电记录的七天趋势与小澜助手](docs/screenshots/workspace.png)

### 会员流失决策树

沿分支查看消费类别、年龄和客单价等分组条件，对比各组的样本量与流失率。

![会员流失分析决策树及各节点的分组条件](docs/screenshots/decision-tree.png)

### 实时大屏

通过 Kafka 与 Flink SQL 回放静态数据，对比每秒发送速率、最近 5 秒的类别分布与累计占比。横轴表示回放时间。

![实时大屏展示会员数据回放进度、发送速率与流失占比](docs/screenshots/streaming.png)

## 课程设计选题与实践

| 选题 | 可以解决的问题 | 从哪里开始 |
| --- | --- | --- |
| 城市居民用电负荷监测与异常分析 | 哪些小区持续高负荷？用电突增和电表缺报如何区分？ | 导入两张用电表，在探索分析中打开「用电负荷监测」 |
| 会员流失分析与机器学习 | 哪些会员分组的流失率更高？如何解读决策树的分组条件？ | 导入会员流失示例，查看二分类分析和决策树 |
| 新闻热点分析与数据可视化 | 报道量与点击量有什么区别？不同主题的热度如何变化？ | 导入新闻示例，在新闻模式中比较主题和时间分布 |
| 可视化数据处理工作流 | 如何让同一份数据经过多条清洗、统计分支并生成图表？ | 在任务中心打开流程画布，运行气象双分支示例 |

## 技术栈

- **数据处理与实时计算**　Python、Pandas、Apache Spark、Apache Kafka、Apache Flink（PyFlink）
- **前端与可视化**　React、TypeScript、Ant Design、Apache ECharts、React Flow
- **后端与存储**　FastAPI、PostgreSQL、MySQL、Parquet
- **部署与辅助分析**　Docker Compose、可选的 DeepSeek AI 助手

原创代码按 [MIT](LICENSE) 开源，二次分发请保留版权与许可声明。需要 Docker Desktop 使用 Linux 容器。建议给 Docker 分配至少 8 GB 内存。所有发布端口仅绑定本机，系统没有登录鉴权，请勿将端口对外转发。

## 启动与停止

Windows 下双击 `start.bat`，或在项目根目录执行以下命令。首次构建需要联网下载镜像、Python/npm 依赖和 Flink Kafka 连接器。

```powershell
# 手动部署前在本地 .env 设置随机 ENERGY_PASSWORD，妥善保留，勿提交
docker compose build api collector flink-jobmanager web
docker compose build energy
docker compose up -d --no-build
docker compose ps -a
```

访问 [工作台](http://127.0.0.1:3000)、[接口文档](http://127.0.0.1:8000/docs)、[Spark Master](http://127.0.0.1:8080)、[Spark Worker](http://127.0.0.1:8082)、[Flink](http://127.0.0.1:8081)。等 Flink 显示一个 RUNNING 作业后再开始回放。提交器 flink-submit 成功后会正常退出，状态为 Exited (0)。如果 Docker Desktop 重启后没有运行中的作业，重新执行启动命令。

双击 `stop.bat` 或执行 `docker compose down` 停止本项目，保留 PostgreSQL 和文件卷。不要附加 -v，否则会删除持久化数据。正在运行的任务会中断。单实例 Worker 会在下次启动时标记中断任务。

## 测试数据

| 文件 | 行数 | 用途 |
| --- | ---: | --- |
| 电表信息.csv | 300 | 按电表编号关联小区 |
| 分时用电记录.csv | 200,000 | 计算每 15 分钟的平均负荷 |
| 会员流失示例.csv | 400 | 二分类和决策树 |
| 新闻示例.csv | 96 | 主题和点击量分析 |

[打开测试数据目录](https://gitee.com/chunyu-jushi/shulan-data-flow/tree/master/examples) · 也可下载仓库 ZIP，解压后打开 `examples` 文件夹。

## 用电监测实践

1. 启动平台，在数据中心分别导入电表信息和分时用电记录。
2. 打开探索分析，选中分时用电记录，切换到「用电负荷监测」，检查电表档案是否匹配。
3. 选择「流式监测」，点击「启动监测」。使用完整示例时，预计 198,800 条有效读数，核验 6,720 个小区时段。
4. 切换「负荷突增」「持续高负荷」或「缺报」，点击记录定位对应时间与小区。

两份课程测试表替换了编号和小区名称，保留原始时段与电量，供测试使用。详见 [Kafka → PyFlink → MySQL](https://gitee.com/chunyu-jushi/shulan-data-flow/blob/master/energy/README.md)。会员流失与新闻示例为合成数据。

Windows 日常使用 start.bat，更新源码后运行 rebuild.bat。首次启动自动设置本机数据库密码。AI 密钥可选，仅在本机配置。

## 演示路径

使用 DeepSeek 时双击 `configure-ai.bat`，在本机窗口粘贴 API Key 并按回车。脚本预设 deepseek-flash，写入项目 .env 后重新加载 API 容器。密钥在文件中为明文，请勿打包、上传或分享 .env。此操作适用于已启动的完整版。

点击右下角“小澜”即可边操作页面边提问。桌面端拖动标题栏可移动窗口，右上角按钮可放大或收起。在输入框内按 Enter 发送、Shift + Enter 换行、Esc 收起。模型名称表示已加载配置，不代表实时网络连接状态。

1. 首页内置招聘、电商、气象三份模拟数据，共 115,680 行。趋势图优先按时间字段逐日计数。累计量包含清洗和字段修改产生的版本。服务在线指标仅检查组件端口。
2. 在数据中心导入 CSV、TSV、XLS、XLSX、JSON、JSONL、XML、Parquet 或逐行日志。上限 128 MB、500 列。文件在内存解析，建议先使用小文件。CSV 默认尝试 UTF-8 和 GB18030。嵌套对象展开，数组保留为字符串。预览最多 50 行。时间戳存储精度为微秒。
3. 数据治理可查看缺失值和重复行，另存字段类型，去重、按均值补数值或使用四分位距截尾。原数据保留，清洗由 Pandas 执行。
4. 探索分析选择招聘样例，维度选城市，指标选月薪，聚合选平均值，点击运行分析。可按维度文字筛选、排序，导出 JSON，保存图表到当前浏览器。任务中心可查看参数、耗时、结果和失败原因。
5. 实时计算选择城市，设为每秒 1,000 条，开始回放并切换大屏。支持暂停、恢复、停止、循环。趋势为发送端每批条数，正常每秒一批。排名和处理量取最近完成的 5 秒滚动窗口，窗口按 Flink 处理时间对齐。最后一个窗口可能在发送结束后才更新。页面跟踪最近创建的一条流。
6. 小澜支持本地规则提问，如“按城市统计数量”“检查数据质量”“生成报告”。报告按当前数据集和最近成功分析生成，可导出 Markdown。

## 从网址采集

从工作台或数据中心点击「从网址采集」。选择推荐模板或粘贴合规接口地址，依次点击「开始检查」「生成预览」「下一步 · 确认保存」。保存到数据中心后点击数据集名称，可查看来源、分页搜索和排序。导出 ZIP 内含 data.csv、data.json 或 data.parquet 之一，以及记录出处、字段映射和许可的 source.json。请保留来源说明。

### 通用采集

粘贴公网 HTTPS 地址后，系统先检查网址与站点访问规则，再按内容识别数据。模板之外的域名也能使用。可用 [Scrape This Site 表格](https://www.scrapethissite.com/pages/forms/) 或 [Quotes to Scrape 名言列表](https://quotes.toscrape.com/) 练习。

- 自动识别会检查响应的许可链接（CC BY 3.0、4.0 或 CC0 1.0）与练习声明。页面缺少依据时，先核对站点条款。仅在条款明确允许所选范围内的自动访问、保存和导出时选择「已核对条款」。也可使用自有数据或提供单独授权的 HTTPS 链接。系统会记录声明，无法独立验证权属和条款。声明不会解除站点访问限制。
- 静态 HTML 支持规则表格、多层合并表头、横向重复列组、带语义标记的重复卡片和部分 JSON-LD ItemList。可识别价格、面积、评分、日期和播放量等字段。单位一致的卡片数值可转换为数值列，单位保留在列名。多组数据可切换，切换会重新检查并替换预览。
- 文件和接口支持 CSV、TSV、JSON 记录数组、等长列数组及 data、result、response、payload 等常见嵌套结构。
- 通用资源每页上限 2 MiB，合并后限 1 万行、100 列、20 万个单元格。仅支持公网 IPv4 HTTPS，不跟随跳转，不发送登录凭据，不执行脚本。遇到明确限制、验证码或登录表单时停止。疑似隐私字段按规则排除，保存前仍需人工复核。来源网址会随数据集保存，请勿提交含账号、密钥或个人信息的链接。
- 采集接口可传 pages（1 至 3，默认 1）、table（从 0 开始）和 proof（默认空，核对条款为 terms，自有数据为 owner，单独授权为条款链接）。本地回归测试可运行 `docker run --rm dataflow-api python test_public.py`。

### 推荐模板

| 模板 | 可修改项 | 保留字段 |
|---|---|---|
| [Books to Scrape](https://books.toscrape.com/) | 首页、分类列表、分页，例如 /catalogue/page-2.html | 完整书名、价格（英镑）、星级、库存状态。支持最多 3 页，模拟数据仅供练习 |
| [世界银行人口](https://data.worldbank.org/indicator/SP.POP.TOTL)、[GDP](https://data.worldbank.org/indicator/NY.GDP.MKTP.CD) | 单个国家或经济体代码、date、page、per_page，JSON 格式 | 经济体代码、年份和指标值 |
| [USGS 公开订阅](https://earthquake.usgs.gov/earthquakes/feed/) | CSV 或 GeoJSON，hour、day、week，all、significant、1.5、2.5、4.5 | 仅 us 网络的 earthquake 事件，保留 UTC 时间、震级和深度 |
| 本地教学样例 | demo://dataflow/weather，不联网 | 168 行模拟气象数据 |

示例地址

    https://api.worldbank.org/v2/country/CHN/indicator/SP.POP.TOTL?format=json&per_page=100
    https://api.worldbank.org/v2/country/JPN/indicator/NY.GDP.MKTP.CD?format=json&date=2010:2023
    https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.csv
    https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_week.geojson

默认仅处理当前页。可选最多 2 页或 3 页，仅跟随网页标出的同站下一页，逐页检查。通用网页要求连续的分页路径或页码参数。后续页面受限、字段或许可变化时停止，预览会说明实际页数与停止原因。文件与数据接口只读取一次。采集容器对同一主机限制请求频率，检查访问规则后至少等待 5 秒。若提示限流，等待一段时间再试。Open-Meteo 的 API 主机在本次核验时禁止自动访问，未纳入模板。

访问规则与许可分开检查。来源规则以 api/sources.py 为准，复核期限为 2027-03-15。到期后应重新核对并更新配置和镜像。独立 collector 进程不挂载数据卷、模型密钥和数据库凭据，连接前检查地址并固定实际目标 IP。不要将本项目暴露到公网。

临时预览按浏览器标签页隔离，存留 15 分钟，取消或 API 重启即失效。已发出的网络请求可能完成，但取消后不保存结果。网址数据默认由本地规则助手处理。在新闻模式中，只有主动点击发送汇总时，才会向已配置模型提供统计汇总，不发送新闻标题或正文。删除采集版本需确认，存在派生版本或进行中的任务会阻止删除。删除不会清理用户已下载的文件或消息队列历史消息。

接口设计见 /docs。调用 collections 接口时携带 X-Flow-Session 请求头（随机 32 位小写十六进制），POST /api/v1/collections 传入 url，再轮询任务 ID，提交预览字段并用返回的 token 确认保存。会话标识仅保护临时预览，不提供多用户账户隔离。

离线测试命令为 `docker run --rm -e DATA_DIR=/tmp/check dataflow-api python test_collection.py`。

## 导入检查和本地摘要

上传向导会先验证结构，再预览前 50 行。修改字段类型后还会以选定类型重新验证完整文件。最后一步确认才保存。可按需指定编码、分隔符、工作表和 XML 记录节点。表头选项适用于分隔文本和 Excel。

- 发现空名、重名或短行时，点击「修复并预览」可生成唯一列名、在缺列行的末尾补空，并把纯空白单元格置为缺失。此选项同时执行三项规则。若缺的是中间列，请先在原文件中补充分隔符。辅助修复不会删掉多余列或自动删除重复记录。
- CSV 和 TSV 中的纯数字前导零编号按字符串保留。部分无效日期保留为文本。字段转换失败时按数据序号定位，不包含表头。JSON 重键、展开后重名、XML 重复子字段和超宽记录会被拒绝，以免覆盖数据。
- 数据中心展示完整率、缺失、重复和处理建议。任务中心展示清洗前后数量与调整次数。分析摘要仅比较当前返回的分组，受筛选和分组上限影响。摘要由本地统计规则计算，不请求外部模型。
- 上传接口 `POST /api/v1/datasets/upload` 使用 multipart 的 file 字段。查询参数 `preview=true` 只预览，`repair=true` 开启辅助修复，`delimiter` 支持 comma、tab、semi 和 pipe。字段类型映射用 `types` 传 JSON 对象。预览和正式提交需传相同的文件和解析选项。文件校验错误会返回 code、detail、suggestion、repairable。超限为 413，格式不支持为 415，内容或配置无效为 422。网关拒绝超大请求时可能返回原生 413 页面。

在项目目录执行 `docker run --rm -e DATA_DIR=/tmp/check dataflow-api python test_imports.py` 可在临时容器复测格式和异常样例。导入检查仅覆盖结构、类型与常见质量问题，不验证业务含义，例如金额是否合理或身份证号码是否真实。

## 结构和配置

- web 使用 React、TypeScript、Ant Design、Tailwind、Motion、Zustand 和 ECharts。Nginx 代理 /api 与 /ws。开发时在 web 下运行 npm ci 和 npm run dev -- --port 3001，代理指向本机 8000。
- api/main.py 提供 FastAPI 接口和 WebSocket。api/core.py 管理文件解析及 SQLAlchemy 存储。PostgreSQL records 表按 kind 区分数据集、任务、回放、窗口、聊天等，原文件和标准化 Parquet 存在 files 卷。
- api/compute.py 运行独立 Worker，PySpark 3.5.3 连接 Standalone 执行分组聚合和相关性。回放线程将所选字段与流 ID 写入 Kafka 3.8.1 的 flow-in。infra/stream.sql 用 Flink 1.19.1 SQL 实现窗口聚合，输出到 flow-out，由 Worker 写回数据库。项目使用单 Broker 与单 Worker，未配置高可用和精确一次恢复。
- 复制 .env.example 为 .env，填写 AI_BASE、AI_KEY、AI_MODEL 后重新运行启动命令。兼容模型需要支持 Chat Completions 工具调用。模型会接收问题、字段名和字段统计，请只使用允许分享的元数据。服务端限制可用算子并验证字段，模型不执行任意代码。未配置时使用本地规则。不要提交 .env。
- 轻量模式可单独运行 `docker compose -f compose.local.yaml up -d --build`，访问 http://127.0.0.1:13000 。该模式使用 SQLite、Pandas 和本地模拟窗口，独立存储，不启动 Spark、Kafka、Flink。停止时使用 `docker compose -f compose.local.yaml down`。

## 验证

```powershell
docker run --rm -e DATA_DIR=/tmp/check dataflow-api python test_flow.py
python verify.py
docker compose logs --tail 50 worker flink-submit
```

第一条在临时容器内测试多格式解析、导入、清洗、分析、报告和助手。第二条要求完整集群已启动和 Python 3，使用内置样例新增一次分析和回放。它校验分组总数、发送总数和是否收到非空窗口，不代表逐窗口一致性或性能压测。可选的 browser-check.cjs 需要 Node 能加载 playwright 且本机装有 Edge，会逐页检查并生成 workspace.png。联调记录包含早期测试失败和之后成功的任务。

## 实现范围

当前版本面向本地单用户，采用固定五秒窗口和五类图表。暂未支持浏览器动态渲染、自动翻页、日志正则模板、机器学习、地图和词云等高级图表、可拖放仪表盘、动态窗口与阈值告警、自动性能实验。未使用可选的 Redis、MinIO 和 Hadoop。


### 新闻模式

在探索分析中选择新闻模式，指定标题、发布时间、点击或阅读量及地区标记。明确的热度字段才会进入热度统计，不能将接口的通用 count 当作点击量。缺失时按报道篇数展示。发布时段合计表示该时段发布的文章累计获得的热度，不代表该时段产生的点击量。地区与主题依赖关键词初筛，不能确定的地区单列。时间轴显示最近 60 个有记录的时段，模型解读使用最后 12 个时段。没有配置模型也可在小澜中使用本地解读。

