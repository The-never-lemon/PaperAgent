# 文件作用：估算文本占用多少模型额度，并判断对话内容是否超过预算。
"""上下文预算小工具（主 Agent 与各子 Agent 共用）。

中文注释：对话历史、问答材料、精读笔记汇总都要回答同一个问题——
「这些内容发给模型大概占多少 token？超没超过预算？」。这里放一个
不依赖第三方库的粗估实现：

- 不做精确 token 计数（中文/英文混合没有免费又准的本地 tokenizer）；
- 用「字符数 ÷ 字符率」近似，字符率默认 4.5 字符 ≈ 1 token（中文场景
  1 token ≈ 1.5~2 字符、英文场景 ≈ 4~5 字符，混合文本取一个偏保守的
  中间值），主 Agent 每轮调用后可以用真实 usage 回填修正；
- 所有调用方只做「超没超预算」的粗判断，就算是误差 ±20% 也不影响
  正确性——真正的兜底（LLM 压缩历史、按需取原文）在各自的模块里。

这一个文件不 import 任何业务模块，保证谁都能安全引用。

窗口按三级顺序读取：供应商报的窗口 → 用户配的窗口 → 项目默认的 1M。
当前项目的模型档位、系统配置和缺省值统一使用 1048576 token，避免配置为空时
突然按 32k 计算，把实际可以发出的长对话提前拦下。
另外这里多了一个 ContextCalibration 小对象：字符率这类"实测校准值"以前放在
主 Agent 的模块级变量里，同一进程里所有会话、所有模型共用一份，会互相污染。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Sequence


# 首轮没有任何实测数据时用的保守字符率（1 token ≈ 4.5 字符）。
INITIAL_CHARS_PER_TOKEN = 4.5

# 中文注释：预算占模型上下文窗口的比例。留 20% 给本轮输出、思考块和
# 供应商统计出入，日常会话基本不会触发压缩。
HISTORY_BUDGET_RATIO = 0.8

# 中文注释：项目当前统一使用 1M 上下文窗口，按 1024 × 1024 记为 1048576。
# 模型没有上报窗口、配置也没有填写时仍使用同一大小，避免空配置退回 32k，
# 让长对话在请求发出之前就被误判为超限。显式窗口和上报值仍按原顺序读取。
DEFAULT_CONTEXT_WINDOW_TOKENS = 1048576

# 中文注释：一次性交给模型的大材料（精读汇总、论文问答的全文）能占多大比例。
# 比历史预算更保守：这类请求是"材料 + 提示词"一股脑发过去，还要留出足够空间
# 让模型把完整回答写出来。
MATERIAL_BUDGET_RATIO = 0.5


@dataclass
class ContextCalibration:
    """一次运行内的上下文估算校准值。

    中文说明：字符率（多少字符算一个 token）和上一轮实测到的 prompt_tokens
    都是跟着"这次用的是哪个模型、说的是中文还是英文"走的。以前它们放在主
    Agent 的模块级变量里，同一进程里所有会话共用一份——A 会话用中文长文本
    校准出来的比例，会被拿去给 B 会话的英文短对话估预算。
    现在每次运行新建一份、用完就丢，互不影响。
    """

    # 当前认为"多少字符算一个 token"，随着实测结果自动逼近真实值。
    chars_per_token: float = INITIAL_CHARS_PER_TOKEN
    # 上一次请求供应商实际数出来的 prompt_tokens；0 表示还没测到过。
    last_prompt_tokens: int = 0


def estimate_tokens(text: str, chars_per_token: float = INITIAL_CHARS_PER_TOKEN) -> int:
    """把一段文本按「字符数 ÷ 字符率」粗估成 token 数。

    中文注释：chars_per_token 是「多少个字符算一个 token」，主 Agent
    每轮拿到真实 usage 后会回填更准的值；子 Agent 没有实测渠道，就一直
    用保守默认值。估算只用于判断超没超预算，不追求精确。
    """

    try:
        rate = float(chars_per_token)
    except (TypeError, ValueError):
        rate = INITIAL_CHARS_PER_TOKEN
    if rate <= 0:
        rate = INITIAL_CHARS_PER_TOKEN
    return max(1, int(len(text or "") / rate))


def estimate_messages_tokens(
    messages: Sequence[Any],
    chars_per_token: float = INITIAL_CHARS_PER_TOKEN,
) -> int:
    """粗估一整组消息（system/user/assistant/tool 混合）的总 token 占用。

    中文注释：每条消息取 role + content（assistant 带 tool_calls 时再把
    工具名和参数也算上）拼成文本估算。中英文混合下这个估算偏保守
    （把 JSON 结构也算进去了），宁可高估也别低估——低估会让超预算的
    请求直接被供应商拒绝，高估只是早一点触发压缩。
    """

    total_chars = 0
    for message in messages or []:
        if not isinstance(message, dict):
            continue
        role = str(message.get("role") or "")
        total_chars += len(role) + 8  # 角色名和消息框架本身的固定开销
        content = str(message.get("content") or "")
        total_chars += len(content)
        # 中文注释：推理模型的 thinking 块也会原样回传给供应商（anthropic 后端
        # 会把整个块发上去），它恰恰是历史里最占空间的部分，必须计入。
        thinking = message.get("thinking_blocks")
        if isinstance(thinking, list):
            for block in thinking:
                if isinstance(block, dict):
                    total_chars += len(str(block.get("thinking") or block.get("text") or ""))
                elif isinstance(block, str):
                    total_chars += len(block)
        reasoning = str(message.get("reasoning_content") or "")
        total_chars += len(reasoning)
        # assistant 带 tool_calls 的消息：工具名和参数 JSON 也是上下文的一部分。
        tool_calls = message.get("tool_calls")
        if isinstance(tool_calls, list):
            for call in tool_calls:
                if not isinstance(call, dict):
                    continue
                total_chars += len(str(call.get("name") or ""))
                total_chars += len(str(call.get("arguments") or ""))
    return estimate_tokens("a" * total_chars, chars_per_token)


def estimate_tools_tokens(
    tools: Sequence[Any] | None,
    chars_per_token: float = INITIAL_CHARS_PER_TOKEN,
) -> int:
    """粗估工具定义（function schema）占用的 token。

    中文注释：工具定义每轮请求都要原样发给供应商，工具多了、参数说明写得细了，
    它自己就能占掉几千 token。以前算预算时完全没把它算进去，于是"估算没超、
    实际超了"，请求被供应商拒掉。
    """

    total_chars = 0
    for tool in tools or []:
        try:
            total_chars += len(json.dumps(tool, ensure_ascii=False, default=str))
        except (TypeError, ValueError):
            total_chars += len(str(tool))
    return estimate_tokens("a" * total_chars, chars_per_token)


def estimate_request_tokens(
    messages: Sequence[Any],
    tools: Sequence[Any] | None = None,
    chars_per_token: float = INITIAL_CHARS_PER_TOKEN,
) -> int:
    """粗估"这一次请求的完整输入"占多少 token：消息 + 工具定义。

    中文注释：这是每次真正发请求前该核对的数字。只算历史、不算系统提示和工具定义，
    就会低估；低估的后果不是"少压缩一点"，而是请求直接被供应商拒绝。
    """

    return estimate_messages_tokens(messages, chars_per_token) + estimate_tools_tokens(tools, chars_per_token)


def _positive_int_or_zero(value: Any) -> int:
    """把任意输入整理成正整数，整理不出来就返回 0。

    中文注释：两种容易被忽略的输入要挡掉——
      * 布尔值：True 是 int 的子类，int(True) 等于 1，等于把窗口当成 1 个 token，
        预算直接归零，之后每个会话都会判超预算；
      * 无穷大：float('inf') 走 int() 会抛 OverflowError，而它是 ValueError 的
        兄弟不是子类，只 catch ValueError 会让异常一路冒到调用方。
    遇到这两种都按"没配"处理，交给下一级来源或项目默认窗口。
    """

    if isinstance(value, bool):
        return 0
    try:
        resolved = int(value)
    except (TypeError, ValueError, OverflowError):
        return 0
    return resolved if resolved > 0 else 0


def resolve_context_window(
    configured_tokens: int | None,
    reported_tokens: int | None = None,
) -> int:
    """决定这次请求按多大的上下文窗口算预算。

    中文说明：按可靠性从高到低依次尝试三个来源——
      1. 供应商自己报的窗口（有些 OpenAI 兼容网关在模型目录里带 context_window）；
      2. 用户在设置页配置的窗口；
      3. 两个都没有时，用项目统一的 1M 默认窗口。
    中文说明：当前使用的模型按 1M 配置。显式值缺失时也保持同一大小，
    主对话、精读汇总和论文问答会按一致的默认窗口计算预算。
    """

    for value in (reported_tokens, configured_tokens):
        resolved = _positive_int_or_zero(value)
        if resolved > 0:
            return resolved
    return DEFAULT_CONTEXT_WINDOW_TOKENS


def budget_tokens(context_window_tokens: int | None, reported_tokens: int | None = None) -> int:
    """根据模型上下文窗口算出历史允许占用的 token 预算。

    中文注释：窗口按 resolve_context_window 的三级回退决定，再乘
    HISTORY_BUDGET_RATIO 留出本轮输出的余量。
    """

    return int(resolve_context_window(context_window_tokens, reported_tokens) * HISTORY_BUDGET_RATIO)


def llm_material_char_limit(llm: Any) -> int:
    """按某个模型快照算出"一次性大材料"最多允许多少字符。

    中文说明：精读汇总、论文问答的全文都是"把材料一次性塞给模型"的场景，该给
    多少额度取决于这次用的是哪个模型、窗口多大。统一从这里取，免得每个入口各写
    一个固定字符数。当前缺省窗口统一为 1M，有明确的模型窗口时仍使用该值。
    """

    return material_char_limit(
        getattr(llm, "context_window_tokens", None),
        reported_tokens=getattr(getattr(llm, "provider", None), "context_window_tokens", None),
    )


def material_char_limit(
    context_window_tokens: int | None,
    chars_per_token: float = INITIAL_CHARS_PER_TOKEN,
    reported_tokens: int | None = None,
) -> int:
    """算出一次性交给模型的大材料（精读汇总、问答全文）最多允许多少字符。

    中文注释：这类入口以前各自写死一个字符上限（比如精读汇总 15 万字符），
    注释里还写着"1M 窗口下直接放宽"——窗口一换就完全不成立了。现在统一按
    实际窗口的一半换算成字符数，窗口未知时使用项目统一的 1M 默认值。
    """

    window = resolve_context_window(context_window_tokens, reported_tokens)
    tokens = int(window * MATERIAL_BUDGET_RATIO)
    return max(1, int(tokens * float(chars_per_token or INITIAL_CHARS_PER_TOKEN)))
