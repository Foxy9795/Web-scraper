"""
Trafilatura Parser
Extracts clean, readable, LLM-ready Markdown from raw HTML.
Strips boilerplate, navigation bars, footers, cookie banners, and advertisements.
"""

from typing import Optional, Dict, Any
import trafilatura


def html_to_markdown(html_content: str, url: Optional[str] = None) -> str:
    """Convert raw HTML into clean structured Markdown."""
    extracted = trafilatura.extract(
        html_content,
        url=url,
        output_format="markdown",
        include_links=True,
        include_images=False,
        include_formatting=True,
        favor_recall=True,
    )
    return extracted or ""


def html_to_metadata(html_content: str, url: Optional[str] = None) -> Dict[str, Any]:
    """Extract metadata (title, author, date, description) from HTML."""
    metadata = trafilatura.extract_metadata(html_content)
    if not metadata:
        return {}
    return {
        "title": metadata.title,
        "author": metadata.author,
        "date": metadata.date,
        "description": metadata.description,
        "sitename": metadata.sitename,
        "url": metadata.url or url,
    }
