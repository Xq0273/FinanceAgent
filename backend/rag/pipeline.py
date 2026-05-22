import os
import time
from backend.core.logger import get_logger
from typing import Optional
from backend.core.settings import settings
from backend.rag.parser.pdf_parser import PdfParser
from backend.rag.splitter.pdf_splitter import LlamaNodeChunker
from backend.rag.models.embedding_model import get_embedding_model
from backend.rag.store import EnterpriseStore, IngestResult
from backend.rag.processor.vision_processor import VisionProcessor

os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
logger = get_logger(__name__)


class DocumentIngestionPipeline:
    def __init__(self):
        logger.info("正在初始化流水线基础组件...")

        # 基础组件初始化
        self.parser = PdfParser()
        self.vision_processor = VisionProcessor()
        self.chunker = LlamaNodeChunker()

        self.embed_model = None
        self.ingestor = None

        logger.info("流水线基础组件初始化完毕。")

    def _get_ingestor(self) -> EnterpriseStore:
        if self.ingestor is None:
            logger.info("正在按需加载向量模型与 Milvus 客户端...")
            self.embed_model = get_embedding_model()
            self.ingestor = EnterpriseStore(embed_model=self.embed_model)
        return self.ingestor

    def _prepare_nodes(self, file_path: str, file_name: str, total_start_time: float) -> Optional[list]:
        """执行前 3 个阶段 (解析 -> 视觉 -> 切分)"""
        try:
            logger.info(f"阶段1: 开始解析文档...")
            s1_time = time.time()
            raw_elements = self.parser(file_path)
            logger.info(f"阶段1完成: 解析 | 元素数: {len(raw_elements)} | 耗时: {round(time.time() - s1_time, 2)}s")

            logger.info(f"阶段2: 开始视觉增强...")
            if settings.visual_enhance_enabled:
                s2_time = time.time()
                raw_elements = self.vision_processor.process(raw_elements)
                logger.info(
                    f"阶段2完成: 视觉增强 | 元素数: {len(raw_elements)} | 耗时: {round(time.time() - s2_time, 2)}s")
            else:
                logger.info("视觉增强已在配置中禁用，跳过该阶段。")

            logger.info(f"阶段3: 开始切分文档...")
            s3_time = time.time()
            nodes = self.chunker.chunk(raw_elements)
            logger.info(f"阶段3完成: 切分 | 节点数: {len(nodes)} | 耗时: {round(time.time() - s3_time, 2)}s")

            return nodes

        except Exception as e:
            total_duration = time.time() - total_start_time
            logger.error(
                f"文档处理失败 | 文件名: {file_name} | 错误: {type(e).__name__}: {str(e)} | 耗时: {round(total_duration, 2)}s",
                exc_info=True
            )
            return None

    def run(self, file_path: str) -> Optional[IngestResult]:
        """生产模式：完整执行 4 个阶段并入库"""
        if not os.path.exists(file_path):
            logger.error(f"文件不存在: {file_path}")
            return None

        total_start_time = time.time()
        file_name = os.path.basename(file_path)
        logger.info(f"开始处理文档(生产模式) | 文件名: {file_name}")

        nodes = self._prepare_nodes(file_path, file_name, total_start_time)
        if not nodes:
            return None

        try:
            logger.info(f"阶段4: 开始导入向量数据库...")
            ingestor = self._get_ingestor()
            result = ingestor.ingest_nodes(nodes)

            total_duration = time.time() - total_start_time
            logger.info(f"文档入库完整流完成 | 文件名: {file_name} | 总耗时: {round(total_duration, 2)}s")
            return result

        except Exception as e:
            logger.error(f"阶段4入库失败 | 文件名: {file_name} | 错误: {e}", exc_info=True)
            return None

    def run_test(self, file_path: str) -> Optional[list]:
        """测试模式：只执行前 3 个阶段，不入库，不加载大模型"""
        if not os.path.exists(file_path):
            logger.error(f"文件不存在: {file_path}")
            return None

        total_start_time = time.time()
        file_name = os.path.basename(file_path)
        logger.info(f"开始处理文档(测试模式) | 文件名: {file_name}")

        nodes = self._prepare_nodes(file_path, file_name, total_start_time)

        if nodes:
            total_duration = time.time() - total_start_time
            logger.info(f"文档测试流完成 | 文件名: {file_name} | 总耗时: {round(total_duration, 2)}s")

        return nodes


if __name__ == "__main__":
    """
    文档处理流水线 - 测试模式启动入口
    功能：仅执行 解析→视觉增强→文本切分，不入库、不加载向量模型
    """

    pipeline = DocumentIngestionPipeline()

    TEST_PDF_PATH = r"D:\pyproject\Finance-agent - opencode\backend\data\6f65c8d9_长安汽车：2023年年度报告-pages-1.pdf"

    nodes_result = pipeline.run(TEST_PDF_PATH)

