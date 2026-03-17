# agent/utils.py

import re
from typing import List, Dict, Any, Optional, Union
from dataclasses import dataclass

# ============== 保留：get_research_topic ==============

def get_research_topic(messages: List[Any]) -> str:
    """从消息中提取研究主题（无需修改）"""
    # 实现保持不变...
    if not messages:
        return ""
    # 通常取最后一条用户消息
    last_message = messages[-1]
    if hasattr(last_message, "content"):
        return last_message.content
    return str(last_message)


# ============== 修改：get_citations ==============

def get_citations(
    search_results: List[Dict[str, Any]], 
    response_text: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    从外部搜索工具的结果构建引用信息
    
    替代原 Gemini grounding_metadata 的处理
    """
    citations = []
    
    for idx, result in enumerate(search_results, 1):
        # 统一处理不同搜索工具的字段差异
        title = result.get("title") or result.get("name", "Unknown Source")
        url = result.get("url") or result.get("link", "")
        snippet = result.get("content") or result.get("snippet") or result.get("body", "")
        
        citation = {
            "id": idx,
            "short_url": f"[{idx}]",  # 简化的引用标记
            "value": url,  # 完整 URL
            "title": title,
            "snippet": snippet[:200] if snippet else "",  # 摘要片段
            "segments": [{"short_url": f"[{idx}]", "value": url}]
        }
        citations.append(citation)
    
    return citations


# 保留旧签名用于兼容（如果其他地方还在用）
def get_citations_legacy(response: Any, resolved_urls: Dict[str, str]) -> List[Dict[str, Any]]:
    """兼容旧代码的签名，实际调用新实现"""
    # 如果传入的是搜索结果列表，直接处理
    if isinstance(response, list):
        return get_citations(response)
    # 否则返回空列表，避免崩溃
    return []


# ============== 修改：resolve_urls ==============

def resolve_urls(
    sources: Union[List[Dict], List[Any]], 
    base_id: int = 0,
    url_shortener: Optional[Any] = None  # 可选的外部短链服务
) -> Dict[str, str]:
    """
    为 URL 生成短标识符
    
    简化版：不再依赖 Gemini 的 grounding_chunks 格式
    """
    resolved = {}
    
    for idx, source in enumerate(sources, start=base_id + 1):
        # 处理不同输入格式
        if isinstance(source, dict):
            url = source.get("url") or source.get("value") or source.get("link", "")
            title = source.get("title", f"Source {idx}")
        else:
            # 假设是对象
            url = getattr(source, "url", str(source))
            title = getattr(source, "title", f"Source {idx}")
        
        if url:
            # 生成短标识符 [1], [2], ...
            short_key = f"[{idx}]"
            resolved[short_key] = {
                "short_url": short_key,
                "value": url,
                "title": title,
                "id": idx
            }
    
    return resolved


# ============== 修改：insert_citation_markers ==============

def insert_citation_markers(
    text: str, 
    citations: List[Dict[str, Any]],
    mode: str = "append"  # "inline" 或 "append"
) -> str:
    """
    在文本中插入或附加引用标记
    
    由于外部搜索无法像 Gemini 那样自动标注引用位置，
    主要采用 "append" 模式在文末添加来源列表
    """
    if not citations:
        return text
    
    if mode == "append":
        # 在文末添加来源列表（最可靠的方式）
        sources_text = "\n\n---\n**Sources:**\n" + "\n".join([
            f"{c['short_url']} {c.get('title', 'Source')} - {c['value']}"
            for c in citations
        ])
        return text + sources_text
    
    elif mode == "inline":
        # 尝试在文本中查找 URL 并替换为短标记（效果有限）
        modified = text
        for c in citations:
            url = c.get("value", "")
            short = c.get("short_url", "")
            if url and short and url in modified:
                modified = modified.replace(url, f"{short} {url[:50]}...")
        return modified
    
    else:
        return text


# ============== 新增：辅助工具 ==============

def format_search_results_for_prompt(results: List[Dict[str, Any]]) -> str:
    """
    将搜索结果格式化为 LLM prompt 可用的文本
    """
    if not results:
        return "No search results available."
    
    formatted = []
    for idx, r in enumerate(results, 1):
        title = r.get("title", r.get("name", "Unknown"))
        url = r.get("url", r.get("link", "N/A"))
        content = r.get("content", r.get("snippet", r.get("body", "No content")))
        
        # 截断过长内容
        content = content[:500] + "..." if len(content) > 500 else content
        
        formatted.append(
            f"[{idx}] **{title}**\n"
            f"URL: {url}\n"
            f"Content: {content}\n"
        )
    
    return "\n---\n".join(formatted)


def extract_citations_from_llm_response(
    response_text: str,
    available_sources: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """
    尝试从 LLM 的回复中提取使用的引用
    
    例如检测 [1], [2] 等标记
    """
    used_citations = []
    pattern = r'\[(\d+)\]'
    matches = set(re.findall(pattern, response_text))
    
    for match in matches:
        idx = int(match)
        for source in available_sources:
            if source.get("id") == idx:
                used_citations.append(source)
                break
    
    return used_citations


def deduplicate_sources(sources: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """去重来源，基于 URL"""
    seen = set()
    unique = []
    for s in sources:
        url = s.get("value", s.get("url", ""))
        if url and url not in seen:
            seen.add(url)
            unique.append(s)
    return unique