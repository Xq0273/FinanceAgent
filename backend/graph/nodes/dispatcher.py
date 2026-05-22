from backend.core.logger import get_logger
from typing import Dict, Any

logger = get_logger(__name__)


async def dispatcher_node(state: Dict[str, Any]) -> Dict[str, Any]:
    plan = state.get("plan", [])

    if not plan:
        logger.info("[Dispatcher] 无计划")
        return {"next_action": "monitor"}

    _dep_status = {t["task_id"]: t.get("status") for t in plan}

    ready_tasks = []
    for task in plan:
        if task.get("status") != "pending":
            continue
        deps = task.get("depends_on", [])
        if all(_dep_status.get(d) == "done" for d in deps):
            ready_tasks.append(task)

    if not ready_tasks:
        logger.info("[Dispatcher] 无可执行任务")
        return {"next_action": "monitor"}

    groups: dict[str, list[dict]] = {}
    for t in ready_tasks:
        at = t.get("agent_type", "")
        if at not in ("retriever", "analyst", "writer"):
            logger.warning(f"[Dispatcher] 未知 agent_type: {at}")
            continue
        groups.setdefault(at, []).append(t)

    if not groups:
        logger.info("[Dispatcher] 无可派发的已知任务")
        return {"next_action": "monitor"}

    # 取任务数最多的 agent_type 作为本轮执行
    target_type = max(groups, key=lambda k: len(groups[k]))
    batch = groups[target_type]

    plan_copy = list(plan)
    batch_ids = {t["task_id"] for t in batch}
    for t in plan_copy:
        if t["task_id"] in batch_ids:
            t["status"] = "running"

    logger.info(
        f"[Dispatcher] 派发 [{', '.join(t['task_id'] for t in batch)}] -> {target_type} ({len(batch)} 个任务)")

    return {
        "plan": plan_copy,
        "current_task": batch[0],
        "current_tasks": batch,
        "next_action": target_type,
    }
