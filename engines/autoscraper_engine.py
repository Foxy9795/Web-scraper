"""
AutoScraper Engine
Smart, automatic, self-learning web scraper that learns scraping rules from sample target text.
Given a sample text you want to extract, it automatically learns the CSS/XPath rules and extracts similar elements.
"""

from typing import List, Optional, Dict, Any, Union
import warnings
warnings.filterwarnings("ignore")

try:
    from autoscraper import AutoScraper
except ImportError:
    AutoScraper = None


class SmartAutoScraperEngine:
    def __init__(self):
        if AutoScraper is None:
            raise ImportError("autoscraper is not installed. Run: pip install autoscraper")
        self.scraper = AutoScraper()

    def build_and_get(
        self,
        url: str,
        wanted_list: List[str],
        request_args: Optional[Dict[str, Any]] = None,
    ) -> List[str]:
        """Learn extraction rules from sample items and return matches."""
        return self.scraper.build(url, wanted_dict=None, wanted_list=wanted_list, request_args=request_args)

    def get_similar(
        self,
        url: str,
        request_args: Optional[Dict[str, Any]] = None,
    ) -> List[str]:
        """Use previously learned rules to extract data from a new URL."""
        return self.scraper.get_result_similar(url, request_args=request_args)

    def save_rules(self, file_path: str) -> None:
        """Save learned rules for future reuse."""
        self.scraper.save(file_path)

    def load_rules(self, file_path: str) -> None:
        """Load previously saved rules."""
        self.scraper.load(file_path)
