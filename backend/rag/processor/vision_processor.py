import base64
import io
import os
import time
from backend.core.logger import get_logger
import requests
from langchain_core.messages import HumanMessage
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Any, Optional, Union, Callable
from backend.core.settings import settings
from backend.core.factory import get_chat_model

try:
    from PIL import Image
except ImportError:
    Image = None

logger = get_logger(__name__)


class VisionProcessor:
    DEFAULT_PROMPT = (
        "你是一个文档助手。请分析这张图片：\n"
        "1. 如果包含文字，请进行 OCR 转录（保留关键数据）。\n"
        "2. 如果是图表，请描述趋势、极值和图例含义。\n"
        "3. 如果是流程图，请描述关键步骤。\n"
        "4. 忽略无意义的装饰性元素。\n"
        "请直接输出描述内容，不要包含'这张图片展示了'等废话。"
    )

    def __init__(
            self,
            max_workers: int = 2,
            context_window: int = 2,
            timeout_seconds: int = 30,
            min_image_width: int = 10,
            min_image_height: int = 10,
            max_retries: int = 3
    ):
        self._vision_model = None
        self._executor = None
        self.max_workers = max_workers
        self.context_window = context_window
        self.timeout = timeout_seconds
        self.min_w = min_image_width
        self.min_h = min_image_height
        self.max_retries = max_retries

    def _get_model(self):
        if self._vision_model is None:
            self._vision_model = get_chat_model(settings.vision_model_name, settings.vision_base_url, settings.vision_api_key)
        return self._vision_model

    def _get_executor(self):
        if self._executor is None:
            self._executor = ThreadPoolExecutor(max_workers=self.max_workers)
        return self._executor

    def _load_and_validate_image(self, data: Union[bytes, str]) -> Optional[Any]:
        """
        加载并验证图片。支持 bytes, 路径, URL, 以及 Base64 字符串。
        如果图片过小（可能是 icon 或 logo），返回 None 以节省 Token。
        """

        if Image is None:
            logger.error("PIL (Pillow) not installed.")
            return None

        img = None
        try:
            # 加载图片
            if isinstance(data, bytes):
                img = Image.open(io.BytesIO(data))

            elif isinstance(data, str):
                if os.path.exists(data):
                    img = Image.open(data)
                elif data.startswith(('http://', 'https://')):
                    for _ in range(3):
                        try:
                            resp = requests.get(data, stream=True, timeout=(3.05, 10))
                            resp.raise_for_status()
                            img = Image.open(resp.raw)
                            img.load()
                            break
                        except Exception:
                            time.sleep(1)
                else:
                    try:
                        b64_str = data.split(",")[-1] if "," in data else data
                        decoded_bytes = base64.b64decode(b64_str)
                        img = Image.open(io.BytesIO(decoded_bytes))
                    except Exception as e:
                        logger.debug(f"String provided is not a valid path, URL, or Base64. Error: {e}")

            if img is None:
                return None

            # 尺寸过滤 (Cost Control)
            w, h = img.size
            if w < getattr(self, 'min_w', 50) or h < getattr(self, 'min_h', 50):
                logger.debug(f"Skipping small image ({w}x{h}): likely an icon or noise.")
                return None

            return img

        except Exception as e:
            logger.error(f"Error loading image: {e}")
            return None

    def _get_context_text(self, elements: List[Dict], idx: int) -> str:
        """获取上下文文本"""
        ctx_above = []
        curr = idx - 1
        found_count = 0
        while curr >= 0 and found_count < self.context_window:
            el = elements[curr]
            if el.get('type') in ['text', 'title', 'header', 'table', 'code', 'caption', 'list']:
                content = str(el.get('content', '')).strip()
                if content and len(content) > 5:
                    ctx_above.insert(0, content[:300])  # 限制每段上下文长度
                    found_count += 1
            curr -= 1
        return "\n".join(ctx_above)

    def _create_pdf_task(self, elements: List[Dict], idx: int, item: Dict) -> Optional[Dict]:
        meta = item.get('metadata', {})
        content = meta.get('image_base64')
        if not isinstance(content, str) or not content:
            return None

        img_id = meta.get('image_id', 'unknown')
        caption = meta.get('caption', '')

        surrounding_text = self._get_context_text(elements, idx)
        full_context = ""
        if caption:
            full_context += f"图片标题: {caption}\n"
        if surrounding_text:
            full_context += f"上下文: {surrounding_text}"

        def callback(desc: str):
            original_content = item.get('content', '')
            item['content'] = f"{original_content}\n[图片解析]: {desc}"
            # item['image_description'] = desc

        return {
            'id': f"pdf_{img_id}",  # 使用 image_id 方便追踪
            'payload': content,
            'ctx': full_context,
            'callback': callback
        }

    def _create_standard_task(self, elements: List[Dict], idx: int, item: Dict) -> Optional[Dict]:
        content = item.get('content')
        if not isinstance(content, bytes): return None

        img_id = item.get('image_id') or item.get('metadata', {}).get('image_id') or f"std_{idx}"

        def callback(desc: str):
            item['image_description'] = desc

        return {
            'id': img_id,
            'payload': content,
            'ctx': self._get_context_text(elements, idx),
            'callback': callback
        }

    def _create_path_ref_task(self, elements: List[Dict], idx: int, item: Dict) -> Optional[Dict]:
        src = item.get('src')
        if not src: return None

        img_id = item.get('image_id') or f"path_{idx}"

        def callback(desc: str):
            item['image_description'] = desc

        return {
            'id': img_id,
            'payload': src,
            'ctx': self._get_context_text(elements, idx),
            'callback': callback
        }

    def _create_excel_tasks(self, idx: int, item: Dict) -> List[Dict]:
        tasks = []
        images = item.get('images', {})
        row_text = str(item.get('content', ''))

        for img_key, img_info in images.items():
            blob = img_info if isinstance(img_info, bytes) else img_info.get('blob')
            if not blob: continue

            def callback(desc: str, key: str = img_key, target_item: Dict = item):
                # 追加到 content，同时也保留在 images 字典中供后续查阅
                if 'content' in target_item:
                    target_item['content'] += f" ; [图片描述: {desc}]"

                # Excel Parser 里的 images 结构可能比较灵活，尝试更新
                if key in target_item.get('images', {}):
                    img_val = target_item['images'][key]
                    if isinstance(img_val, dict):
                        img_val['description'] = desc

            tasks.append({
                'id': f"excel_{idx}_{img_key}",
                'payload': blob,
                'ctx': row_text,
                'callback': callback
            })
        return tasks

    def _collect_tasks(self, elements: List[Dict]) -> List[Dict]:
        tasks = []
        for i, item in enumerate(elements):
            itype = item.get('type')

            if itype == 'image':
                # PDF
                if 'image_base64' in item.get('metadata'):
                    if task := self._create_pdf_task(elements, i, item):
                        tasks.append(task)
                # Standard (bytes)
                elif isinstance(item.get('content'), bytes):
                    if task := self._create_standard_task(elements, i, item):
                        tasks.append(task)
                # Path (src)
                elif 'src' in item:
                    if task := self._create_path_ref_task(elements, i, item):
                        tasks.append(task)

            # Excel
            elif itype == 'table_row' and item.get('images'):
                tasks.extend(self._create_excel_tasks(i, item))

        return tasks

    def _worker(self, task: Dict) -> Optional[str]:
        """工作单元：包含图片校验和重试逻辑"""
        # 加载并校验尺寸
        pil_img = self._load_and_validate_image(task['payload'])
        if not pil_img:
            return None

        # 构造 Prompt
        prompt = self.DEFAULT_PROMPT
        if task['ctx']:
            prompt += f"\n\n辅助上下文:\n{task['ctx']}"

        # 执行推理
        for attempt in range(self.max_retries):
            try:
                buffered = io.BytesIO()
                if pil_img.mode in ("RGBA", "P"):
                    pil_img = pil_img.convert("RGB")
                pil_img.save(buffered, format="JPEG")
                img_b64 = base64.b64encode(buffered.getvalue()).decode("utf-8")
                # import tempfile
                # with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as temp_file:
                #     if pil_img.mode in ("RGBA", "P"):
                #         pil_img = pil_img.convert("RGB")
                #     pil_img.save(temp_file, format="JPEG")
                #     temp_path = temp_file.name
                message = HumanMessage(
                    content=[
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}
                        }
                    ]
                )
                response = self._get_model().invoke([message])
                return response.content
            except Exception as e:
                if attempt == self.max_retries - 1:
                    logger.error(f"Inference failed for {task['id']} after {self.max_retries} attempts: {e}")
                else:
                    logger.warning(f"Retry {attempt + 1}/{self.max_retries} for {task['id']} due to error: {e}")
                    time.sleep(1 * (attempt + 1))  # 指数退避
        return None

    def process(self, elements: List[Dict]) -> List[Dict]:
        """主入口"""
        if not elements:
            return elements

        tasks = self._collect_tasks(elements)
        if not tasks:
            return elements

        logger.info(f"Processing {len(tasks)} candidate images...")

        futures = {self._get_executor().submit(self._worker, t): t for t in tasks}

        success_count = 0
        for future in as_completed(futures):
            task = futures[future]
            try:
                desc = future.result(timeout=self.timeout)
                if desc:
                    task['callback'](desc)
                    success_count += 1
            except TimeoutError:
                logger.warning(f"Task {task['id']} timed out.")
            except Exception as e:
                logger.error(f"Task {task['id']} unexpected error: {e}")

        logger.info(f"Vision processing finished. Annotated {success_count}/{len(tasks)} images.")

        cleaned_count = 0
        for item in elements:
            if 'metadata' in item and 'image_base64' in item['metadata']:
                item['metadata'].pop('image_base64', None)
                cleaned_count += 1

        return elements
