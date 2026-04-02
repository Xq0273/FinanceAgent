import time
import logging
from typing import Dict, Any
from langchain_core.runnables import RunnableConfig
from langchain_core.messages import SystemMessage, AIMessage
from backend.core.factory import get_chat_model
from backend.core.settings import settings

logger = logging.getLogger(__name__)


class DirectResponseNode:
    def __init__(self):
        self.llm = get_chat_model(settings.fast_chat_model_name, temperature=0.6)

    async def execute(self, state: Dict[str, Any], config: RunnableConfig) -> Dict[str, Any]:
        start_time = time.time()
        logger.info("[DirectResponseNode] 闲聊解答部介入，准备流式接管...")
        messages = state.get("messages", [])
        collected_data = state.get("collected_data", "")
        current_task = state.get("current_task", "热情、专业地解答用户的问题。")

        system_prompt = f"""你是一个专业且极具亲和力的金融AI助手（专属解答部）。
                你的当前核心任务与沟通策略是：【{current_task}】

                === 当前事实库状态 ===
                {collected_data if collected_data else "暂无外部事实库数据支撑。"}
                ====================

                【行为红线】：
                1. 严格遵循上述沟通策略（无论是致歉、打招呼，还是简答）。
                2. 如果策略要求解答问题，请基于【事实库】提取关键信息，**必须简明扼要（控制在150字以内），严禁生成长篇大论或正式研报结构**。
                3. 如果事实库为空，且问题涉及具体的财务数据，请直接坦诚告知无法查证，切勿编造（幻觉）。
                4. 请使用自然、流畅的口语化表达与用户对话。
                """

        chat_history = [SystemMessage(content=system_prompt)] + list(messages)

        try:
            final_content = ""
            if "tags" not in config:
                config["tags"] = []
            config["tags"].append("final_responder")
            async for chunk in self.llm.astream(
                    chat_history,
                    config=config  # 专属烙印依然保留
            ):
                if chunk.content:
                    final_content += chunk.content

            response_msg = AIMessage(content=final_content)

            duration_ms = round((time.time() - start_time) * 1000, 2)
            logger.info(f"[DirectResponseNode] 回复生成完毕 | 耗时: {duration_ms}ms")

            return {
                "messages": [response_msg],
                "next_node": "FINISH",
                "research_count": 0,
                "current_task": ""
            }

        except Exception as e:
            logger.error(f"[DirectResponseNode] 生成回复时发生极其严重的异常: {str(e)}", exc_info=True)
            return {
                "messages": [AIMessage(content="抱歉，系统在整理最终回复时遇到了一点小网络波动，请您稍后重新提问。")],
                "next_node": "FINISH",
                "research_count": 0,
                "current_task": ""
            }
