import base64
import io
import os
import re
import uuid
import logging
import tempfile
from io import BytesIO
from pathlib import Path
from typing import List, Dict, Any, Union, Optional, Tuple
from docling.backend.pypdfium2_backend import PyPdfiumDocumentBackend
from backend.rag.processor.header_processor import HeaderProcessor
from backend.core.settings import settings
from backend.rag.schema import PdfParserElement

# 依赖检查
try:
    from docling.document_converter import DocumentConverter
    from docling.document_converter import PdfFormatOption
    from docling.datamodel.document import (
        SectionHeaderItem,
        TextItem,
        TableItem,
        PictureItem,
        ListItem,
        DocItemLabel
    )
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import (
        PdfPipelineOptions,
        EasyOcrOptions
    )

    DOCLING_AVAILABLE = True
except ImportError:
    DOCLING_AVAILABLE = False

logger = logging.getLogger(__name__)


class PdfParser:
    def __init__(self):
        self._docling_converter = None
        self.header_processor = HeaderProcessor()

    def _extract_company_and_year(self, file_name: str) -> tuple[str, str]:
        """
        从文件名中提取公司名和年份。
        """

        # 提取年份
        year_match = re.search(r'(19\d{2}|20\d{2})', file_name)
        year = year_match.group(1) if year_match else ""

        company = file_name
        if year:
            parts = re.split(r'(19\d{2}|20\d{2})', file_name)
            if parts:
                company = parts[0]

        company = re.sub(r'^[a-zA-Z0-9]+[-_]+', '', company)

        company = re.sub(r'[(（][a-zA-Z0-9\.]+[)）]', '', company)

        report_keywords = [
            "年度报告", "半年度报告", "季度报告", "财报",
            "审计报告", "业绩报告", "年报", "报告", "摘要", "正文"
        ]
        for kw in report_keywords:
            company = company.replace(kw, "")

        company = re.sub(r'^[-_~—\s:：【】\[\]]+|[-_~—\s:：【】\[\]]+$', '', company)

        return company.strip(), year.strip()

    def _get_md_column_count(self, md_str: str) -> int:
        """
        计算Markdown表格的列数
        """
        lines = md_str.strip().split('\n')
        if not lines:
            return 0
        parts = [x for x in lines[0].split('|') if x.strip() or x == '']
        return len(parts)

    def _concat_md_tables(self, md1: str, md2: str) -> str:
        """
        拼接两个Markdown表格
        """
        lines1 = md1.strip().split('\n')
        lines2 = md2.strip().split('\n')

        # 规避非标准表格
        if len(lines2) < 2:
            return md1

        # 检查是否为重复表头
        if lines1[0].strip() == lines2[0].strip():
            data_lines = lines2[2:]
        else:
            data_lines = [lines2[0]] + (lines2[2:] if len(lines2) > 2 else [])

        return "\n".join(lines1 + data_lines)

    def _merge_cross_page_tables(self, elements: List[Dict]) -> List[Dict]:
        """
        合并相邻的跨页表格
        """
        if not elements:
            return []

        merged_elements = []
        i = 0

        while i < len(elements):
            current = elements[i]

            if current['type'] != 'table':
                merged_elements.append(current)
                i += 1
                continue

            merged_pages = [current['page_number']]
            # 遇到表格，开始向后探查
            j = i + 1
            while j < len(elements):
                next_elem = elements[j]

                if next_elem['type'] == 'text':
                    text_content = str(next_elem['content']).strip()
                    if re.match(r"^(续表|表续|\(续\)|continued)", text_content, re.I):
                        j += 1
                        continue
                    break

                if next_elem['type'] == 'table':
                    cols_curr = self._get_md_column_count(str(current['content']))
                    cols_next = self._get_md_column_count(str(next_elem['content']))

                    # 如果列数大于0且列数一致，执行合并
                    if cols_curr > 0 and cols_curr == cols_next:
                        current['content'] = self._concat_md_tables(
                            str(current['content']),
                            str(next_elem['content'])
                        )
                        merged_pages.append(next_elem['page_number'])
                        j += 1
                        continue
                break

            if len(merged_pages) > 1:
                current['metadata']['cross_page'] = True
                current['metadata']['merged_pages'] = merged_pages
                current['metadata']['end_page'] = merged_pages[-1]

            merged_elements.append(current)
            i = j

        return merged_elements

    # def _clean_financial_report_noise(self, elements: List[Dict]) -> List[Dict]:
    #     """财报专用数据清洗"""
    #     clean_elements = []
    #     skip_mode = True
    #
    #     for el in elements:
    #         if el['type'] == 'header':
    #             raw_text = str(el['content']).strip()
    #             clean_header = re.sub(r'\s+', '', raw_text)
    #
    #             if "目录" in clean_header or clean_header.startswith("重要提示"):
    #                 skip_mode = True
    #                 continue
    #
    #             elif clean_header.startswith(("释义", "第二节", "公司简介", "致股东", "董事长致辞")):
    #                 skip_mode = False
    #
    #             elif clean_header.startswith("第一节") and "目录" not in clean_header:
    #                 skip_mode = False
    #
    #         if not skip_mode:
    #             clean_elements.append(el)
    #
    #     return clean_elements

    def _normalize_bbox(self, raw: Any, src: str, h: float) -> Tuple[float, float, float, float]:
        if src == "docling" and hasattr(raw, 'l'):
            x0, x1 = raw.l, raw.r
            y0, y1 = min(h - raw.t, h - raw.b), max(h - raw.t, h - raw.b)
            return max(0.0, float(x0)), max(0.0, float(y0)), float(x1), float(y1)
        return 0.0, 0.0, 0.0, 0.0

    def _prepare_file(self, input_source: Union[str, bytes, BytesIO]) -> Tuple[Optional[str], str]:
        if isinstance(input_source, str) and os.path.exists(input_source):
            return None, input_source
        tf = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
        content = input_source.getvalue() if isinstance(input_source, BytesIO) else input_source
        tf.write(content)
        tf.close()
        return tf.name, tf.name

    def _get_docling(self):
        if not DOCLING_AVAILABLE:
            raise ImportError("Docling库未安装")

        if self._docling_converter is None:

            from docling.datamodel.pipeline_options import AcceleratorOptions, AcceleratorDevice

            pipeline_options = PdfPipelineOptions()
            pipeline_options.generate_picture_images = True
            pipeline_options.generate_table_images = True
            pipeline_options.do_table_structure = True

            # 关闭 OCR
            pipeline_options.do_ocr = False

            pipeline_options.accelerator_options = AcceleratorOptions(
                num_threads=4,
                device=AcceleratorDevice.AUTO
            )

            self._docling_converter = DocumentConverter(
                format_options={InputFormat.PDF: PdfFormatOption(
                    pipeline_options=pipeline_options,
                    backend=PyPdfiumDocumentBackend
                )}
            )
        return self._docling_converter

    def _execute(self, file_path: str) -> List[Dict]:
        logger.info("解析模式：(Docling)")
        path_obj = Path(file_path)
        file_stem = path_obj.stem
        converter = self._get_docling()
        doc_result = converter.convert(file_path)
        doc = doc_result.document
        results = []
        company, year = self._extract_company_and_year(file_stem)

        def get_prov_info(prov_attr, pages):
            if not prov_attr:
                return 1, (0, 0, 0, 0)
            first_prov = prov_attr[0] if isinstance(prov_attr, list) and len(prov_attr) > 0 else (
                prov_attr if not isinstance(prov_attr, list) else None)
            if first_prov:
                p_no = first_prov.page_no
                page_obj = pages.get(p_no)
                return p_no, self._normalize_bbox(first_prov.bbox, "docling", page_obj.size.height if page_obj else 0)
            return 1, (0, 0, 0, 0)

        for item, level in doc.iterate_items():
            page_no, bbox = get_prov_info(item.prov, doc.pages)

            # 标题
            if isinstance(item, SectionHeaderItem):
                # 判断标题等级
                custom_level = self.header_processor.process(item.text)
                if custom_level is None:
                    results.append({"type": "text",
                                    "content": item.text,
                                    "page_number": page_no,
                                    "bbox": bbox,
                                    "metadata": {
                                        "source": "docling",
                                        "original_type": "header_downgraded",
                                        "file_name": file_stem,
                                        "company": company,
                                        "year": year
                                    }})
                else:
                    results.append({"type": "header",
                                    "content": item.text,
                                    "page_number": page_no,
                                    "bbox": bbox,
                                    "metadata": {
                                        "source": "docling",
                                        "level": custom_level,
                                        "file_name": file_stem,
                                        "company": company,
                                        "year": year
                                    }})

            # 表格
            elif isinstance(item, TableItem):
                # 将表格转成md格式
                md_str = item.export_to_markdown(doc)

                results.append({
                    "type": "table",
                    "content": md_str,
                    "page_number": page_no,
                    "bbox": bbox,
                    "metadata": {
                        "source": "docling",
                        "html_context": item.export_to_html(doc),
                        "file_name": file_stem,
                        "company": company,
                        "year": year
                    }
                })

            # 图片
            elif isinstance(item, PictureItem):
                if hasattr(item, "image") and item.image:
                    pil_image = item.get_image(doc)
                    if pil_image:
                        img_id = f"img_{uuid.uuid4().hex[:8]}"
                        meta = {
                            "source": "docling",
                            "image_id": img_id,
                            "file_name": file_stem,
                            "company": company,
                            "year": year
                        }
                        if settings.visual_enhance_enabled:
                            img_byte_arr = io.BytesIO()
                            if pil_image.mode in ("RGBA", "P"):
                                pil_image = pil_image.convert("RGB")
                            pil_image.save(img_byte_arr, format='JPEG')
                            image_base64 = base64.b64encode(img_byte_arr.getvalue()).decode('utf-8')
                            meta["image_base64"] = image_base64
                            # image_payload = img_byte_arr.getvalue()

                            results.append({"type": "image",
                                            "content": f"[Image: {img_id}]",
                                            "page_number": page_no,
                                            "bbox": bbox,
                                            # "image_bytes": image_payload,
                                            "metadata": meta
                                            })
                        else:

                            results.append({"type": "image",
                                            "content": f"[Image: {img_id}]",
                                            "page_number": page_no,
                                            "bbox": bbox,
                                            "metadata": {
                                                "source": "docling",
                                                "image_id": img_id,
                                                "file_name": file_stem,
                                                "company": company,
                                                "year": year
                                            }
                                            })

            # 文本
            elif isinstance(item, (TextItem, ListItem)):
                if item.text and item.text.strip():

                    clean_text = item.text
                    clean_text = clean_text.replace("", "☑").replace("□", "☐")

                    meta = {"source": "docling", "file_name": file_stem,"company": company, "year": year}
                    if hasattr(item, 'label') and item.label == DocItemLabel.CAPTION:
                        meta['role'] = 'caption'
                    results.append({
                        "type": "text",
                        "content": clean_text,
                        "page_number": page_no,
                        "bbox": bbox,
                        "metadata": meta,

                    })

        return results

    def _bind_captions_semantic(self, elements: List[Dict]) -> List[Dict]:
        """题注绑定"""
        if not elements:
            return []

        used_indices = set()

        for i, elem in enumerate(elements):
            if elem['type'] in ['table', 'image']:
                candidates = []

                if elem['type'] == 'table':
                    if i > 0:
                        candidates.append(i - 1)
                    if i < len(elements) - 1:
                        candidates.append(i + 1)
                elif elem['type'] == 'image':
                    if i < len(elements) - 1:
                        candidates.append(i + 1)
                    if i > 0:
                        candidates.append(i - 1)

                for idx in candidates:
                    if idx in used_indices:
                        continue

                    target = elements[idx]

                    if target['type'] != 'text':
                        continue

                    is_caption_label = target.get('metadata', {}).get('role') == 'caption'
                    is_regex_match = re.match(
                        r"^((?:Fig\.?|Figure|Tab\.?|Table|图|表|图表)\s*(\d+|[一二三四五六七八九十]+)|注[:：].*)",
                        str(target['content']),
                        re.I
                    )

                    if is_caption_label or is_regex_match:
                        elem.setdefault('metadata', {})['caption'] = target['content']
                        used_indices.add(idx)
                        break

        return [e for i, e in enumerate(elements) if i not in used_indices]

    def __call__(self, input_source: Union[str, bytes, BytesIO]) -> List[PdfParserElement]:
        temp_path, file_path = self._prepare_file(input_source)
        elements = []
        try:
            if DOCLING_AVAILABLE:

                # 执行解析
                raw_elements = self._execute(file_path)
                # 合并跨页表格
                merged_tables_elements = self._merge_cross_page_tables(raw_elements)
                # 语义绑定题注
                elements = self._bind_captions_semantic(merged_tables_elements)

                # 财报专用数据格式清洗
                # elements = self._clean_financial_report_noise(elements)

                # elements.sort(key=lambda x: (x['page_number'], x['bbox'][1]))

            else:
                logger.info("请安装 docling 库")
        except Exception as e:
            logger.error(f"解析错误: {e}", exc_info=True)
        finally:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)
        return elements

