import json
import logging
from datetime import datetime
from enum import Enum
from typing import List, Optional

import redis.asyncio as redis
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from backend.core.factory import get_chat_model
from backend.core.factory import get_redis
from backend.core.settings import settings

logger = logging.getLogger(__name__)


class PreferenceCategory(str, Enum):
    """偏好类别"""
    COMPANY = "company"  # 关注的公司
    METRIC = "metric"  # 关注的财务指标


class UserPreference(BaseModel):
    """用户偏好条目"""
    category: PreferenceCategory  # 偏好类别
    value: str  # 偏好值
    confidence: float = Field(ge=0.0, le=1.0)  # 置信度
    last_updated: str  # 最近更新时间
    interaction_count: int = 0  # 互动次数


class ExtractedPreferences(BaseModel):
    companies: List[str] = Field(
        default_factory=list,
        description="用户关注的具体公司名称列表，例如 ['比亚迪', '特斯拉']。"
    )

    metrics: List[str] = Field(
        default_factory=list,
        description="用户关注的财务指标或业务概念列表，例如 ['毛利率', '主营业务']。"
    )


class LongTermMemoryManager:
    def __init__(self):
        self._redis_client: Optional[redis.Redis] = None

    async def initialize(self):
        if not self._redis_client:
            self._redis_client = await get_redis()
            logger.info(
                f"长期记忆Redis连接成功 | 组件: long_term_memory | URL: {settings.redis_url}"
            )

    def _get_preference_key(self, user_id: str) -> str:
        return f"user:{user_id}:preferences"

    async def get_preference_for_context(self, user_id: str) -> str:
        """获取格式化后的偏好信息"""
        key = self._get_preference_key(user_id)
        try:
            data = await self._redis_client.hgetall(key)
            if not data:
                return ""

            parts = []

            def _decode(val):
                return val.decode('utf-8') if isinstance(val, bytes) else val

            company_key = PreferenceCategory.COMPANY.value.encode() if isinstance(list(data.keys())[0],
                                                                                  bytes) else PreferenceCategory.COMPANY.value
            if company_data := data.get(company_key):
                prefs = [UserPreference(**p) for p in json.loads(_decode(company_data))]
                # 只取置信度最高的前5个
                companies = [p.value for p in prefs[:5]]
                if companies:
                    parts.append(f"- 高频关注公司: {', '.join(companies)}")

            # 解析指标偏好
            metric_key = PreferenceCategory.METRIC.value.encode() if isinstance(list(data.keys())[0],
                                                                                bytes) else PreferenceCategory.METRIC.value
            if metric_data := data.get(metric_key):
                prefs = [UserPreference(**p) for p in json.loads(_decode(metric_data))]
                metrics = [p.value for p in prefs[:5]]
                if metrics:
                    parts.append(f"- 常用财务指标: {', '.join(metrics)}")

            return "\n".join(parts)

        except Exception as e:
            logger.error(f"读取长期偏好失败: {str(e)}")
            return ""

    async def extract_and_update_preferences(
            self,
            user_id: str,
            query: str,
    ):
        """从查询和路由计划中提取偏好并更新"""
        if not settings.preference_extraction_enabled:
            return

        skip_keywords = ["你好", "在吗", "你是谁", "谢谢", "再见", "可以"]
        if len(query) < 5 or any(query.strip().startswith(kw) for kw in skip_keywords):
            return

        llm = get_chat_model(settings.preference_model_name, temperature=0.0)
        structured_llm = llm.with_structured_output(ExtractedPreferences)

        prompt = ChatPromptTemplate.from_template("""你是一个专门负责提取用户长期偏好的数据分析师。
        请务必以 JSON 格式输出你的分析结果。(You must output strictly in JSON format).

        你的任务是从用户的最新查询中，提取他可能关注的金融实体和指标。

        【强制输出格式要求】：
        你的 JSON 输出必须且只能包含以下两个键（keys）：`companies` 和 `metrics`。
        绝对不允许随意捏造如 `entities` 或其他字段！

        【JSON 输出示例 - 提取成功】：
        {{
            "companies": ["比亚迪"],
            "metrics": ["主营业务构成", "营业收入"]
        }}

        【JSON 输出示例 - 未提及任何内容】：
        如果用户只是在打招呼或查询中没有明确提及具体的公司/专业财务指标，请严格返回以下包含空列表的 JSON 对象。绝对不要返回纯数组 [] 或空字符串：
        {{
            "companies": [],
            "metrics": []
        }}

        【用户查询】: {query}
        """)

        try:
            result: ExtractedPreferences = await structured_llm.ainvoke(
                prompt.format_messages(query=query)
            )

            if result.companies:
                await self._update_preferences(user_id, PreferenceCategory.COMPANY, result.companies)

            if result.metrics:
                await self._update_preferences(user_id, PreferenceCategory.METRIC, result.metrics)

        except Exception as e:
            logger.warning(
                f"偏好提取失败 | 组件: long_term_memory | 用户ID: {user_id} | 错误: {type(e).__name__}: {str(e)}"
            )

    async def _update_preferences(
            self,
            user_id: str,
            category: PreferenceCategory,
            values: List[str]
    ):
        """更新特定类别的偏好"""
        key = self._get_preference_key(user_id)
        field = category.value
        try:
            existing = await self._redis_client.hget(key, field)

            if existing:
                existing_str = existing.decode('utf-8') if isinstance(existing, bytes) else existing
                prefs = [UserPreference(**p) for p in json.loads(existing_str)]
            else:
                prefs = []

            prefs_dict = {p.value: p for p in prefs}

            now = datetime.now()
            now_str = now.isoformat()

            for existing_val, pref_obj in prefs_dict.items():
                last_updated_time = datetime.fromisoformat(pref_obj.last_updated)
                days_passed = (now - last_updated_time).days

                # 设定阈值：例如超过 30 天未提及，置信度开始衰减
                if days_passed > 30:
                    # 每天衰减 0.01，但保留一个保底置信度 (例如 0.1)，不至于彻底删掉
                    decay_amount = (days_passed - 30) * 0.01
                    pref_obj.confidence = max(0.1, pref_obj.confidence - decay_amount)

            # 更新或新增当前提取到的偏好
            for value in values:
                if value in prefs_dict:
                    prefs_dict[value].interaction_count += 1
                    prefs_dict[value].last_updated = now_str
                    prefs_dict[value].confidence = min(1.0, prefs_dict[value].confidence + 0.1)
                else:
                    # 新增偏好，初始置信度给 0.5
                    prefs_dict[value] = UserPreference(
                        category=category,
                        value=value,
                        confidence=0.5,
                        last_updated=now_str,
                        interaction_count=1
                    )

            sorted_prefs = sorted(
                prefs_dict.values(),
                key=lambda x: (x.confidence, x.interaction_count),
                reverse=True
            )

            final_prefs = sorted_prefs[:settings.max_preferences]
            prefs_data_to_save = [p.model_dump() for p in final_prefs]

            await self._redis_client.hset(key, field, json.dumps(prefs_data_to_save))

        except Exception as e:
            logger.error(f"更新长期偏好失败: {str(e)}")

    async def close(self):
        if self._redis_client:
            await self._redis_client.close()
