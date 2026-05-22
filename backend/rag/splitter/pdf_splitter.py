from backend.core.logger import get_logger
from typing import List, Dict, Any
from llama_index.core.schema import TextNode
from llama_index.core.node_parser import SentenceSplitter
from backend.core.settings import settings

logger = get_logger(__name__)


class LlamaNodeChunker:

    def __init__(self):
        self.chunk_size = settings.chunk_size
        self.overlap = settings.chunk_overlap

        self.splitter = SentenceSplitter(
            chunk_size=self.chunk_size,
            chunk_overlap=self.overlap,
        )

    def chunk(self, parsing_results: List[Dict]) -> List[TextNode]:
        final_nodes: List[TextNode] = []

        # Header 层级栈
        header_stack: List[Dict[str, Any]] = []

        # 正文缓冲区
        text_buffer: List[str] = []
        buffer_page_nums = set()

        def _hierarchy() -> str:
            return " > ".join(h["text"] for h in header_stack)

        def _flush_text_buffer():
            nonlocal text_buffer, buffer_page_nums

            if not text_buffer:
                return

            full_text = "\n".join(text_buffer)

            pages = sorted(buffer_page_nums)
            page_str = (
                f"{pages[0]}-{pages[-1]}"
                if len(pages) > 1
                else str(pages[0]) if pages else "unknown"
            )

            chunks = self.splitter.split_text(full_text)

            for chunk in chunks:
                if not chunk.strip():
                    continue

                node = TextNode(
                    text=chunk,
                    metadata={
                        "type": "text",
                        "hierarchy": _hierarchy(),
                        "page_numbers": page_str,
                        "file_name": file_name,
                        "company": company,
                        "year": year
                    },
                )
                node.excluded_embed_metadata_keys = ["type", "page_numbers"]
                node.excluded_llm_metadata_keys = ["type", "page_numbers"]
                final_nodes.append(node)

            text_buffer = []
            buffer_page_nums = set()

        for item in parsing_results:

            itype = item.get("type")
            content = item.get("content")
            meta = item.get("metadata", {})
            page_num = item.get("page_number", 0)
            file_name = meta.get("file_name", "")
            company = meta.get("company", "")
            year = meta.get("year", "")

            if itype == "header":
                level = meta.get("level", 99)
                text = str(content).strip()

                _flush_text_buffer()

                while header_stack and header_stack[-1]["level"] >= level:
                    header_stack.pop()

                header_stack.append({"level": level, "text": text})
                continue

            if itype == "text":
                text = str(content).strip()
                if not text:
                    continue

                text_buffer.append(text)
                buffer_page_nums.add(page_num)

                continue

            if itype == "table":

                _flush_text_buffer()

                node = TextNode(
                    text=str(content),
                    metadata={
                        "type": "table",
                        "hierarchy": _hierarchy(),
                        "page_numbers": str(page_num),
                        "caption": meta.get("caption", ""),
                        "html_context": meta.get("html_context", ""),
                        "file_name": file_name,
                        "company": company,
                        "year": year
                    },
                )
                node.excluded_embed_metadata_keys = ["type", "page_numbers", "html_context"]
                node.excluded_llm_metadata_keys = ["type", "page_numbers"]
                final_nodes.append(node)
                continue

            # 图片
            if itype == "image":
                _flush_text_buffer()

                image_id = meta.get("image_id")
                caption = meta.get("caption", "")

                if not image_id:
                    continue

                img_text = f"[Image: {image_id}]"
                if caption:
                    img_text += f"\nImage Caption: {caption}"

                node = TextNode(
                    text=content,
                    metadata={
                        "type": "image",
                        "hierarchy": _hierarchy(),
                        "page_numbers": str(page_num),
                        "image_id": image_id,
                        "caption": caption,
                        "file_name": file_name,
                        "company": company,
                        "year": year
                    },
                )
                node.excluded_embed_metadata_keys = ["type", "page_numbers", "image_id"]
                node.excluded_llm_metadata_keys = ["type", "page_numbers"]
                final_nodes.append(node)

        # 文档结束，提交最后一段正文
        _flush_text_buffer()

        return final_nodes


