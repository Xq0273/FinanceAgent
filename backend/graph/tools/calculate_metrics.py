from backend.core.logger import get_logger
from typing import Optional

from langchain_core.tools import tool

logger = get_logger(__name__)


@tool
async def calculate_metrics_tool(
    company: str,
    year: int,
    revenue: Optional[float] = None,
    cost: Optional[float] = None,
    net_profit: Optional[float] = None,
    total_assets: Optional[float] = None,
    total_equity: Optional[float] = None,
    current_assets: Optional[float] = None,
    current_liabilities: Optional[float] = None,
    total_liabilities: Optional[float] = None,
    operating_cash_flow: Optional[float] = None,
) -> dict:
    """计算核心财务指标。传入原始科目值，返回计算后的比率指标。

    Args:
        company: 公司名称，如 贵州茅台
        year: 财务年份，如 2024
        revenue: 营业收入/营收，单位元
        cost: 营业成本，单位元
        net_profit: 净利润，单位元
        total_assets: 总资产，单位元
        total_equity: 净资产/股东权益，单位元
        current_assets: 流动资产，单位元
        current_liabilities: 流动负债，单位元
        total_liabilities: 总负债，单位元
        operating_cash_flow: 经营活动现金流，单位元
    """
    result = {"company": company, "year": year, "metrics": {}}

    if revenue and cost:
        gross_profit = revenue - cost
        result["metrics"]["毛利率"] = {
            "value": round(gross_profit / revenue * 100, 2) if revenue else None,
            "formula": "(营收 - 营业成本) / 营收",
            "unit": "%",
        }

    if net_profit and total_equity and total_equity != 0:
        result["metrics"]["ROE"] = {
            "value": round(net_profit / total_equity * 100, 2),
            "formula": "净利润 / 净资产",
            "unit": "%",
        }

    if net_profit and revenue and revenue != 0:
        result["metrics"]["净利率"] = {
            "value": round(net_profit / revenue * 100, 2),
            "formula": "净利润 / 营收",
            "unit": "%",
        }

    if total_liabilities and total_assets and total_assets != 0:
        result["metrics"]["资产负债率"] = {
            "value": round(total_liabilities / total_assets * 100, 2),
            "formula": "总负债 / 总资产",
            "unit": "%",
        }

    if current_assets and current_liabilities and current_liabilities != 0:
        result["metrics"]["流动比率"] = {
            "value": round(current_assets / current_liabilities, 2),
            "formula": "流动资产 / 流动负债",
            "unit": "",
        }

    if revenue and total_assets and total_assets != 0:
        result["metrics"]["总资产周转率"] = {
            "value": round(revenue / total_assets, 4),
            "formula": "营收 / 总资产",
            "unit": "次",
        }

    if revenue and operating_cash_flow:
        result["metrics"]["营收含金量"] = {
            "value": round(operating_cash_flow / revenue * 100, 2) if revenue else None,
            "formula": "经营活动现金流 / 营收",
            "unit": "%",
        }

    return result


@tool
async def dupont_analysis_tool(
    company: str,
    year: int,
    net_profit: float,
    revenue: float,
    total_assets: float,
    total_equity: float,
) -> dict:
    """杜邦分析：ROE = 净利率 × 总资产周转率 × 权益乘数

    Args:
        company: 公司名称，如 贵州茅台
        year: 财务年份，如 2024
        net_profit: 净利润，单位元
        revenue: 营业收入/营收，单位元
        total_assets: 总资产，单位元
        total_equity: 净资产/股东权益，单位元
    """
    if revenue == 0 or total_assets == 0 or total_equity == 0:
        raise ValueError("分母不能为0")

    net_margin = net_profit / revenue
    asset_turnover = revenue / total_assets
    equity_multiplier = total_assets / total_equity
    roe = net_margin * asset_turnover * equity_multiplier

    result = {
        "company": company,
        "year": year,
        "roe": round(roe * 100, 2),
        "分解": {
            "净利率": {"value": round(net_margin * 100, 2), "formula": "净利润/营收", "unit": "%"},
            "总资产周转率": {"value": round(asset_turnover, 4), "formula": "营收/总资产", "unit": "次"},
            "权益乘数": {"value": round(equity_multiplier, 4), "formula": "总资产/净资产", "unit": ""},
        },
        "驱动因素": [],
    }

    drivers = [
        (net_margin, "净利率"),
        (asset_turnover, "总资产周转率"),
        (equity_multiplier, "权益乘数"),
    ]
    max_driver = max(drivers, key=lambda x: abs(x[0]))
    result["驱动因素"].append(f"最大驱动因素: {max_driver[1]}")

    return result
