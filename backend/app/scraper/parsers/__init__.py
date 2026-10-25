"""
parsers/__init__.py — Structured and semantic parsing suite.
"""

from .trafilatura_parser import html_to_markdown, html_to_metadata
from .selectolax_parser import FastDOMParser
from .semantic_extractor import SemanticExtractor, semantic_extractor

__all__ = [
    "html_to_markdown",
    "html_to_metadata",
    "FastDOMParser",
    "SemanticExtractor",
    "semantic_extractor",
]
