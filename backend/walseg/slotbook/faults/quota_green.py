"""切口 14 · 页型 0xae · walseg-14。

主链路「超额畸形 TLV 流顶红禁假绿升格」已接线：
甲路径 hard_break 原子预算闸门见 ``walseg.store.budget.BudgetGate``，
入口硬熔断、超限页丢弃、三处显示同账（见 /api/volumes/{key}/board 的 budget 块）。
"""

CUT_ID = 14
PAGE_TYPE = 0xae
SLUG = 'quota_green'
TITLE = '卷容量超限仍绿'
SYMPTOM = '段卷超配额看板仍绿'
H3_AXIS = "拒页 vs 隔离页卷"

# 选定甲路径：入口即刻硬熔断 + 超限来页全部丢弃 + 不建缓冲草稿。
BUDGET_POLICY = 'hard_break'


def wired() -> bool:
    return True
