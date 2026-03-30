import re
from typing import Optional, Tuple, List


class HeaderProcessor:
    @staticmethod
    def is_chinese(text: str) -> bool:
        return bool(re.search(r'[\u4e00-\u9fa5]', text))

    def _extract_numbering_level(self, text: str) -> Optional[int]:
        if self.is_chinese(text):
            if re.match(r"^\d+\s+[\u4e00-\u9fa5]{1,10}$", text):
                return 1
        match = re.match(r"^(\d+(?:\s*\.\s*\d+)*)(?=\.?\s*[\u4e00-\u9fa5a-z-Z])", text)
        if not match:
            return None
        num_str = match.group(1)
        parts = [p for p in num_str.split('.') if p]
        level = len(parts)
        if level == 1 and self.is_chinese(text):
            return None
        return min(level, 4) if level > 0 else None

    def process(self, text: str) -> Optional[int]:
        if not text:
            return None
        text = text.strip()
        if self._is_garbage(text):
            return None

        # struct_level = self._extract_numbering_level(text)
        # if struct_level:
        #     return struct_level

        return self._refine_zh(text) if self.is_chinese(text) else self._refine_en(text)

    def _is_garbage(self, text: str) -> bool:
        if len(text) > 50:
            return True
        if text.endswith(("。", "；", ";", "，", ",")):
            return True
        if re.match(r"^[。；;，、：\.\s]+$", text):
            return True

        if "适用" in text and "不适用" in text:
            return True
        if re.search(r'[□☑☐]', text):
            return True

        bad_starts = ["注：", "特别提醒", "例如", "正本", "副本", "Note:", "Figure", "Table"]
        if any(text.startswith(x) for x in bad_starts):
            return True
        if re.match(r"^(Figure|Table|Fig\.|Tab\.)\s+\d+", text, re.I):
            return True
        return False

    def _refine_en(self, text: str) -> Optional[int]:
        if re.match(r"^([A-Z]\.|\d+\.)", text):
            return 2
        return None

    def _refine_zh(self, text: str) -> Optional[int]:
        clean_text = text.replace(" ", "")

        # Level 1: 第一节 / 释义 / 目录
        if re.match(r"^(第[一二三四五六七八九十百]+[章节部分篇]|目录|释义|前言|致股东|董事长致辞|重要提示)",
                    clean_text):
            return 1
        # Level 2: 一、
        if re.match(r"^[一二三四五六七八九十百]+、", clean_text):
            return 2
        # Level 3: （一）
        if re.match(r"^[（\(][一二三四五六七八九十百]+[）\)]", clean_text):
            return 3
        # Level 4: 1、 / 1. / 1.1
        if re.match(r"^(\d+[、\.]|\d+\.\d+)", clean_text):
            return 4
        # Level 5: （1）
        if re.match(r"^[（\(]\d+[）\)]", clean_text):
            return 5

        return None
