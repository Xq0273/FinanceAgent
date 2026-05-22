from backend.core.logger import get_logger
from typing import Optional

from langchain_core.tools import tool

logger = get_logger(__name__)

INDUSTRY_BENCHMARKS = {
    "白酒": {
        "毛利率": {"avg": 75.0, "high": 85.0, "low": 55.0},
        "净利率": {"avg": 30.0, "high": 45.0, "low": 15.0},
        "ROE": {"avg": 18.0, "high": 30.0, "low": 8.0},
        "资产负债率": {"avg": 35.0, "high": 55.0, "low": 20.0},
    },
    "银行": {
        "净利率": {"avg": 25.0, "high": 35.0, "low": 15.0},
        "ROE": {"avg": 12.0, "high": 18.0, "low": 6.0},
        "资产负债率": {"avg": 90.0, "high": 95.0, "low": 85.0},
    },
    "新能源": {
        "毛利率": {"avg": 22.0, "high": 35.0, "low": 10.0},
        "净利率": {"avg": 8.0, "high": 15.0, "low": 2.0},
        "ROE": {"avg": 10.0, "high": 20.0, "low": 3.0},
        "资产负债率": {"avg": 50.0, "high": 65.0, "low": 30.0},
    },
    "医药": {
        "毛利率": {"avg": 55.0, "high": 75.0, "low": 30.0},
        "净利率": {"avg": 15.0, "high": 25.0, "low": 5.0},
        "ROE": {"avg": 12.0, "high": 22.0, "low": 5.0},
        "资产负债率": {"avg": 40.0, "high": 55.0, "low": 20.0},
    },
    "房地产": {
        "毛利率": {"avg": 25.0, "high": 40.0, "low": 15.0},
        "净利率": {"avg": 10.0, "high": 18.0, "low": 3.0},
        "ROE": {"avg": 10.0, "high": 18.0, "low": 3.0},
        "资产负债率": {"avg": 75.0, "high": 85.0, "low": 60.0},
    },
    "科技": {
        "毛利率": {"avg": 45.0, "high": 65.0, "low": 25.0},
        "净利率": {"avg": 12.0, "high": 22.0, "low": 5.0},
        "ROE": {"avg": 15.0, "high": 25.0, "low": 6.0},
        "资产负债率": {"avg": 40.0, "high": 55.0, "low": 20.0},
    },
    "汽车": {
        "毛利率": {"avg": 15.0, "high": 25.0, "low": 8.0},
        "净利率": {"avg": 5.0, "high": 10.0, "low": 1.0},
        "ROE": {"avg": 8.0, "high": 15.0, "low": 2.0},
        "资产负债率": {"avg": 60.0, "high": 75.0, "low": 40.0},
    },
}


@tool
async def query_industry_benchmark_tool(
    industry: str,
    metric: Optional[str] = None,
) -> dict:
    """查询某行业的财务指标基准值，用于横向对比。

    Args:
        industry: 行业名称，可选: 白酒/银行/新能源/医药/房地产/科技/汽车
        metric: 指标名称，如 毛利率/净利率/ROE/资产负债率（可选，不传则返回全部）
    """
    industry_key = None
    for k in INDUSTRY_BENCHMARKS:
        if k in industry or industry in k:
            industry_key = k
            break
    if not industry_key:
        raise ValueError(f"暂不支持行业: {industry}")

    data = INDUSTRY_BENCHMARKS[industry_key]
    if metric:
        for k, v in data.items():
            if k in metric or metric in k:
                return {"industry": industry_key, "metric": k, "benchmark": v}
        raise ValueError(f"指标 {metric} 在 {industry_key} 行业中无基准数据")

    return {"industry": industry_key, "benchmarks": data}
