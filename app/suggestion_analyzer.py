"""
买家建议分析模块（意图路由第二阶段）

detect_intent 的本地关键词门控（第一阶段）粗筛出"疑似建议"的消息后，
这里用一次轻量 AI 调用完成：确认是否建议 + 提取摘要 + 功能分类。

设计原则：
- 关键词门控零成本，AI 确认只在命中时触发一次，符合单线程/低延迟约束；
- 返回 JSON 严格解析，解析失败一律按"不是建议"处理，宁可漏记不可误记；
- 本模块只负责"识别与提取"，落库由调用方（reply_server / 引擎）执行。
"""

import json
import re
from typing import Optional, Dict

from loguru import logger

# AI 确认提示词：只回 JSON，不给自由发挥空间
_ANALYZE_PROMPT = """你是电商卖家助手的意图分析器。判断下面这条买家消息是否是对产品/服务提出的建议、改进意见或功能期望。

判断标准：
- 是建议：希望增加/改进某个功能、界面、流程、教程（例："能不能加个十字线标注"、"建议出个视频教程"）
- 不是建议：询价、砍价、问库存、问用法、售后投诉、闲聊

买家消息：{message}

只输出一个 JSON 对象，不要任何其他文字：
{{"is_suggestion": true或false, "summary": "一句话概括建议内容(30字内，不是建议则留空)", "category": "功能改进|教程文档|界面优化|价格策略|其他"五选一}}"""


def _looks_like_suggestion(msg: str) -> bool:
    """本地关键词门控：粗筛疑似建议消息（第一阶段，零成本）。

    只收"建议性"措辞，避免把用法咨询（怎么用/能接入吗）误吞进来。
    """
    text = (msg or "").strip()
    if not text or len(text) < 4:
        return False
    # 建议性措辞
    suggestion_markers = [
        "建议", "最好能", "能不能加", "能不能有", "能不能支持", "能不能显",
        "可以加", "可以加个", "可以支持", "希望有", "希望支持", "希望加",
        "要是能", "如果能", "如果能有", "为什么不", "怎么没有", "没有的话",
        "增加一个", "增加个", "加个功能", "加一个功能", "改进一下", "优化一下",
        "出个教程", "出个视频", "能不能出", "后续会", "会不会出", "考虑一下",
        "反馈一下", "提个意见", "有个意见", "给个意见",
    ]
    if any(m in text for m in suggestion_markers):
        return True
    # "能不能/可以/应该 + 显示/支持/提供/增加" 句式
    # 宽句式：疑问/请求语气 + 功能动词（不限定"能不能"开头，
    # 覆盖「能在XX的时候增加」「可以加吗」「有没有」等真实买家措辞）
    if re.search(r"(能|可以|可以|能否|应该|最好|有没有|可不可以|支持)", text) and \
       re.search(r"(显示|支持|提供|增加|加个|加入|加|带|实现|出|做|开放|设置)", text):
        return True
    return False


def _parse_analyze_json(raw: str) -> Optional[Dict]:
    """从 AI 返回文本里解析 JSON，失败返回 None（宁可漏记不可误记）。"""
    if not raw:
        return None
    text = raw.strip()
    # 剥掉可能的 markdown 代码块围栏
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S).strip()
    # 截取第一个 { 到最后一个 } 之间的内容
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return data


def analyze_suggestion(message: str, call_ai) -> Optional[Dict]:
    """两阶段建议分析。

    参数:
        message: 买家消息原文
        call_ai: 可调用对象 fn(prompt: str) -> str，负责实际 AI 请求
                 （由调用方注入，避免本模块耦合具体 AI 配置）

    返回:
        {"is_suggestion": bool, "summary": str, "category": str} 或 None（不是建议）
    """
    # 第一阶段：本地门控
    if not _looks_like_suggestion(message):
        return None
    logger.info(f"建议门控命中，进入 AI 确认: {message[:50]}")

    # 第二阶段：AI 确认 + 提取
    try:
        raw = call_ai(_ANALYZE_PROMPT.format(message=message))
    except Exception as e:
        logger.warning(f"建议分析 AI 调用失败，按非建议处理: {e}")
        return None

    data = _parse_analyze_json(raw)
    if not data:
        logger.warning(f"建议分析 JSON 解析失败，按非建议处理: {raw[:100]}")
        return None
    if not data.get("is_suggestion"):
        logger.info("AI 确认不是建议，不记录")
        return None

    summary = str(data.get("summary") or "").strip()[:60]
    category = str(data.get("category") or "").strip()[:20] or "其他"
    return {"is_suggestion": True, "summary": summary, "category": category}
def build_fallback_judge_prompt(message: str, item_title: str = "") -> str:
    """构造 AI 兜底判定的提示词（关键词门控未命中时使用）。

    与确认提示词同构：只输出 JSON，判不准就输出 is_suggestion=false。
    """
    item_line = f"商品：{item_title}\n" if item_title else ""
    return f"""你是闲鱼卖家的消息分析助手。判断买家这条消息是否属于「对商品/服务/工具提出的功能建议或改进期望」。

{item_line}买家消息：「{message}」

判定标准：
- 是建议：买家希望商品增加/支持/改进某个功能、特性，或提出产品改进意见（如"能不能加XX""建议支持XX""最好能有XX"）。
- 不是建议：单纯的功能咨询（怎么用、是什么）、砍价、寒暄、催发货、询问物流售后、表达不满投诉。
- 拿不准就判不是建议（宁可漏记不可误记）。

只输出 JSON，不要任何其他文字：
{{"is_suggestion": true或false, "summary": "一句话概括建议内容（不是建议则留空）", "category": "分类：功能增强/使用体验/教程文档/价格优惠/其他（不是建议则留空）"}}"""


def parse_fallback_judge(raw: str) -> dict:
    """解析兜底判定结果，与 parse 同构：任何异常都按非建议处理。"""
    try:
        import json as _json
        import re as _re
        m = _re.search(r'\{.*\}', raw or "", _re.DOTALL)
        if not m:
            return {"is_suggestion": False}
        data = _json.loads(m.group(0))
        if not data.get("is_suggestion"):
            return {"is_suggestion": False}
        return {
            "is_suggestion": True,
            "summary": str(data.get("summary", "")).strip(),
            "category": str(data.get("category", "")).strip(),
        }
    except Exception:
        return {"is_suggestion": False}
