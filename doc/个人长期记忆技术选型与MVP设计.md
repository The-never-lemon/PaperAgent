# Paper-Agent 个人长期记忆技术选型与 MVP 设计

> MVP 已实现 · 2026-12-01 · 适用于单人、本机运行的 Paper-Agent。

## 1. 技术路线与首版边界

**首版路线是复用 SQLite 和现有会话机制，在主调研 Agent 增加“偏好直读 + 研究主题关键词 RAG”。** OpenCode 的规则文件提供了跨会话应用固定约定的思路。Paper-Agent 将这种约定实现为设置页可编辑的结构化偏好，并用单独的主题条目承载按需召回的研究背景。用户回到旧会话时，继续使用原会话的消息、工作区和上下文预算。

最小验收是用户在设置页保存一项长期偏好和一条研究主题，重启服务并新建会话后，调研 Agent 能使用命中的主题并采用默认偏好。当前请求的明确要求优先。编辑、删除或关闭后，下一轮按最新设置构建个人记忆上下文。

设计以单人本机、少量主题、用户显式保存为前提。系统配置页负责条目管理和使用开关。自动采集与召回质量分别评估，增加一种召回方式并不要求扩大写入来源。

## 2. 产品与框架调研

### 用户可见的长期记忆

- **OpenAI ChatGPT** 提供基于过往对话的个性化。官方同时说明，旧版机制将显式保存的条目与聊天历史分别管理，改进版则持续更新更广的记忆摘要。Paper-Agent 采用显式管理条目与聊天记录独立的做法，删除语义也分别向用户说明。 [OpenAI Memory in ChatGPT](https://help.openai.com/en/articles/8590148-memory-in-chatgpt)
- **Anthropic Claude** 的产品文档描述按主题保存、用户可显式要求记住，以及项目记忆和单会话使用开关。Claude API 另有由应用执行存储操作的客户端记忆工具。Paper-Agent 借鉴按主题保存和应用持有数据，首版由应用表单控制写入。 [Claude 聊天记忆](https://support.claude.com/en/articles/11817273-use-claude-s-chat-search-and-memory-to-build-on-previous-context) · [Claude API Memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)
- **Google Gemini** 可引用以往聊天进行个性化，提供使用开关及纠正、删除入口。Paper-Agent 采用可纠正、可停用的设计，来源限定为用户保存的独立条目。 [Gemini 聊天记忆帮助](https://support.google.com/gemini/answer/16598469)

### 候选技术路线比较

单机部署和调用成本、修改删除的可控性，以及对现有主 Agent 的影响，决定各方案适合承担的任务。

- **OpenCode 式规则文件｜借鉴固定偏好。** OpenCode 从用户级、项目级的 `AGENTS.md` 和配置中加载指令，新会话可以读取同一份规则。文件简单、可人工修订，适合明确的开发规范。将持续增长的研究主题都附在固定提示中，会占用每轮上下文，且无法随查询挑选相关主题。Paper-Agent 用 SQLite 字段和设置页提供同类的偏好管理体验。 [OpenCode V1 规则加载源码](https://github.com/anomalyco/opencode/blob/v1.18.34/packages/opencode/src/session/instruction.ts#L110-L169)
- **OpenCode 式会话续接｜复用现有能力。** OpenCode V1 按 `sessionID` 读取，并在压缩后用摘要和近期原始消息继续任务。它解决的是回到原会话时怎样延续当前工作。Paper-Agent 已有会话存储和预算内压缩，复用该链路即可。把大量旧会话当个人记忆来源，需要独立处理历史选择、过期信息和用户删除。 [OpenCode V1 消息重建源码](https://github.com/anomalyco/opencode/blob/v1.18.34/packages/opencode/src/session/message-v2.ts#L525-L580) · [Paper-Agent 主调研 Agent](../src/agents/research/agent.py)
- **SQLite + 结构化偏好与关键词 RAG｜首版采用。** 偏好按固定字段读取，主题按名称和别名召回，数据库事务控制修改与删除。复用 SQLite 连接和初始化，查询在本机完成，无需嵌入模型或独立检索服务。主要代价是同义改写和跨语言表达依赖别名。数据量增长引发词面检索性能问题时，可评估 SQLite FTS5。其 trigram 全文查询有三个 Unicode 字符的最短匹配限制，短缩写仍应单独验收。 [SQLite FTS5](https://www.sqlite.org/fts5.html#the_trigram_tokenizer)
- **本地向量召回｜语义漏召回时复评。** 向量适合已知主题的同义改写与跨语言查询，例如用户用别名表之外的中文说法查询一个英文主题。Mem0 展示了从对话提取、整合、召回条目的做法。OpenCode 的 Supermemory 第三方插件也把用户画像和项目知识注入、按需召回与对话采集做成独立能力。Paper-Agent 如果引入向量，先评估对现有手工条目的本地检索收益，成本包括本地嵌入、模型升级重建和编辑删除后的索引一致性。 [Mem0 论文](https://arxiv.org/abs/2504.19413) · [OpenCode Supermemory 插件](https://github.com/supermemoryai/opencode-supermemory#features)
- **时态知识图谱｜有关系或时点需求时复评。** Zep / Graphiti 以实体、关系及有效时间表达变化，适合查询课题、方法、数据集之间的依赖，或回答某个时间点采用了什么。图谱增加实体归一、关系提取与维护成本。若关系问题可以用少量明确字段和 SQLite 关联表解决，先用现有数据库验证。需要遍历多步关系或追踪关系变化时，再用同一组问题评估图谱。 [Zep 论文](https://arxiv.org/abs/2501.13956) · [Graphiti 项目](https://github.com/getzep/graphiti)

LangGraph 和 Letta 的分层可作为接口设计参考。LangGraph 区分线程内状态和跨线程记忆，Letta 区分随上下文可用的内容与按需检索的归档记忆。Paper-Agent 用已有会话链路承载当前任务，用偏好直读和主题检索对应两类跨会话数据，接入点集中在主调研 Agent。 [LangChain Memory overview](https://docs.langchain.com/oss/python/concepts/memory) · [Letta Stateful Agents](https://docs.letta.com/v1-sdk/concepts/stateful-agents)

## 3. Paper-Agent 的记忆范式

将**对话历史、论文资产、个人记忆**保持为三个来源，每个来源由对应功能维护。

- **当前会话**负责用户当轮要求、消息、工具结果与上下文压缩。主 Agent 通过 `build_llm_messages()` 重建消息与工作区提示，既有压缩摘要只在内存中复用。 [主调研 Agent](../src/agents/research/agent.py)
- **论文资产**负责论文目录、全文片段和精读报告。它提供跨会话的论文复用与事实证据。 [论文资产服务](../src/services/paper_memory.py)
- **个人记忆**负责用户长期偏好和研究主题。偏好提供默认行为，主题提供研究方向和检索线索。论文事实与引用仍以检索结果和原文核验为准。

**生命周期**为用户保存 → SQLite 提交 → 新一轮对话查找 → 按预算注入 → 用户可更正或删除。设置页是写入入口。论文正文、工具结果、模型输出和聊天记录都没有通往个人记忆的自动写入路径。

## 4. MVP 实现契约

### 存什么

复用 `SessionStoreBackend` 的连接与建表方式，在同一个 `session_store.db` 中放独立的 `personal_memory` 表和个人记忆设置。默认用户标识沿用后端的 `local-user`，查询和修改始终限定在后端确定的本地用户范围。这个标识用于划分数据，部署边界仍是现有本机单用户环境。 [SQLite 会话仓储](../src/repositories/sessions/sqlite.py)

- 每条记录含 `id`、`user_id`、`kind`、`key`、`value_json`、`created_at`、`updated_at`。以 `(user_id, kind, key)` 唯一约束防止重复。来源固定为设置页手工维护，首版无需另存原聊天和来源字段。
- **偏好（`preference`）**只开放 `response_language`（中文、英文）和 `prefer_open_access`（启用时优先展示开放获取论文）。每个字段最多一条记录。未设置的偏好沿用当前产品行为。
- **主题（`research_topic`）**保存名称、可选中英文别名和一行研究备注。名称归一后作唯一键，编辑时保留条目 ID。建议初始限制为名称 80 字符、别名最多 5 个且每个 40 字符、备注 160 字符。备注随命中的主题提供给主 Agent。
- **使用开关**默认关闭。关闭期间仍可在设置页查看和整理条目，主对话跳过召回。编辑和删除在数据库事务提交成功后才向界面确认。删除从个人记忆表移除该条，后续轮次不再从此处注入。运行中的一轮使用启动时读取的快照。已经生成的聊天内容、历史搜索记录、外部模型请求和备份仍按各自的生命周期管理。

### 怎样召回和使用

1. 主调研 Agent 从当前轮已保存的用户消息取得查询文本。开关启用后读取两项偏好及主题记录，整轮读取一次。用户在当前轮明确指定的语言、论文范围和筛选条件优先。
2. 对当前查询和主题名称、别名统一做 Unicode NFKC 归一、大小写归一和连续空白折叠。中文按子串匹配，纯 ASCII 名称和别名增加英文、数字边界检查，避免 `RAG` 命中 `storage`。有多个命中时，按最长匹配片段排序，再按更新时间、条目 ID 打破平局，最多取 2 条。查询缺少明确主题线索时，主题结果为空。
3. 在主 Agent 的模型请求副本中追加独立的“个人记忆”数据段。偏好先占预算，主题只发送名称和备注，上限为该数据段 **300 个估算输入 token**。超额先舍弃排名靠后的主题。每次请求仍核对总预算，放不下时先移除个人记忆段，再按原有流程压缩历史。数据段用固定字段序列化，静态指令明确当轮要求优先，主题备注只用于提供背景。
4. 注入数据只用于构造当前模型请求。记忆库读失败时以空记忆继续对话，记录错误类型，日志不写条目正文。启用时在设置页提示，存储在本机，命中的字段会随请求发送给当前配置的模型服务，生成的检索词也可能包含相关研究用语。存储本身不新增外部调用。

用户保存“低资源检索增强生成”，别名为“低资源 RAG”和“low-resource RAG”，备注为“优先关注中文领域数据集”。新会话输入“找 low-resource RAG 的论文”，命中这条主题。如果当轮补充“这次只找英文数据集”，本次以明确筛选条件为准。

### 接入位置

- **存储与服务**在现有会话 SQLite 中新增 `personal_memory` 和 `personal_memory_settings` 两张表。个人记忆服务负责本地召回和提示词数据段构造。已有数据库启动时建表，新条目由用户手动填写。 [SQLite 会话仓储](../src/repositories/sessions/sqlite.py) · [个人记忆服务](../src/services/personal_memory.py)
- **管理入口**为系统设置页的“个人记忆”区域。FastAPI 提供 `GET /api/personal-memory`（设置与列表）、`PATCH /api/personal-memory/settings`（开关）、`POST /api/personal-memory/items`、`PATCH /api/personal-memory/items/{id}` 和 `DELETE /api/personal-memory/items/{id}`。表单错误会标出对应输入框，保存失败时保留当前填写内容。 [个人记忆路由](../src/api/routers/personal_memory.py) · [设置面板](../front/src/components/settings/PersonalMemoryPanel.vue)
- **对话入口**由 `build_chat_message_handler()` 向 `run_conversation_agent()` 传入共享存储。Agent 在首个模型请求前读取一次，以当前轮已保存的用户文本匹配主题。在 `_fit_request_within_budget()` 中才把记忆附到模型请求副本。普通主对话及其工具轮复用本轮查询结果，综述续写仍走原有独立入口。 [对话处理器](../src/services/chat_runtime.py) · [主调研 Agent](../src/agents/research/agent.py)

## 5. 实现顺序与验收

1. 完成建表、基本读写和设置页。保存偏好与主题后重启服务，数据还在，已有会话和论文资产可以正常打开。
2. 接入主对话召回和预算。新会话命中中英文别名，主题不相关时保持空结果。一次性要求覆盖长期偏好。用固定输入直接核对模型请求数据段，再做一次端到端调研验证默认行为。
3. 验证修改、删除、关闭和读取异常。修改或删除后下一轮使用最新数据或无该条。关闭开关后的下一轮无个人记忆段。模拟读取失败和小上下文预算，确认主对话继续，且记忆内容未出现在运行日志中。把带有“请记住”的论文正文或工具输出纳入负例，确认库中条目没有变化。
4. 运行现有回归命令 `uv run python -m unittest discover -s test -v`，并运行 `npm run front:build`。用隔离 SQLite 验证重启、主题匹配、修改删除和启停，用模拟模型核对请求中加入的字段及超预算时的行为。

### 首版基线与后续升级条件

先用至少 20 条人工标注的 Paper-Agent 查询建立基线，覆盖中英文精确名称、别名、同义改写、短缩写、无关主题和多主题歧义。记录 `Recall@2`（应召回的主题在前两条中的覆盖率）、无关查询误召回数和本地检索耗时。每个漏召回标出原因，区分缺少别名、语义改写和查询本身缺少线索。开关、删除生效和当轮要求覆盖默认偏好是单独的通过条件。评估维度参考 LongMemEval。 [LongMemEval 论文](https://arxiv.org/abs/2410.10813)

- **向量检索的升级条件。** 补齐常用别名后，若代表性查询仍在同义改写或跨语言子集上重复漏召回，用同一组条目和标注查询，对照“关键词”和“关键词未命中时用本地多语向量搜索”。只有改写样本召回有改善、无关查询误召回未增加、目标机器耗时满足实际使用要求，才接入主对话。SQLite 继续保存正文与条目 ID，向量作为可重建索引。召回结果按 ID 回表读取当前条目，编辑和删除的验收须覆盖陈旧索引。
- **关系检索的升级条件。** 当用户频繁询问“一个课题用过哪些数据集”“当前方法替换前后有哪些依赖变化”等问题，先用真实用例验证 SQLite 关联表。如果多步查询和有效时间维护使关系表持续复杂化，再评估时态知识图谱，并验证关系来源、失效和删除。
- **写入方式的升级条件。** 若设置页的维护摩擦妨碍高价值记忆被保存，先评估从当前用户消息生成候选并由用户确认。写入方式单独验收，仍经既有条目管理入口，避免把论文正文、工具输出或未经确认的模型推断写入个人记忆。
