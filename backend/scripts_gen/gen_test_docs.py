"""生成测试用 PDF 和 DOCX 知识库文档（一次性运行）。"""

from __future__ import annotations

import sys
from pathlib import Path

OUTPUT_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "knowledge"


def _find_cjk_font() -> str | None:
    """跨平台查找可用的中文字体。"""
    candidates = [
        # Windows（优先单字体文件：.ttc 集合在部分 fpdf2 版本里会渲染异常）
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\simsunb.ttf",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\msyh.ttf",
        r"C:\Windows\Fonts\simsun.ttc",
        # Linux
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        # macOS
        "/System/Library/Fonts/PingFang.ttc",
    ]
    import os

    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def gen_pdf() -> Path:
    """生成《差旅与采购制度》测试 PDF。"""
    from fpdf import FPDF  # fpdf2

    font_path = _find_cjk_font()
    if font_path is None:
        raise RuntimeError("未找到可用的中文字体，无法生成 PDF。请安装 Noto CJK 或 Microsoft YaHei 字体。")

    content = [
        ("差旅与采购制度", "h1"),
        ("演示科技有限公司 · 演示用虚构文档 · 版本 v2.0", "meta"),
        ("一、出差审批流程", "h2"),
        ("所有出差须提前 3 个工作日在 OA 系统提交出差申请，", "body"),
        ("包括出差事由、目的地、时间、预算。审批通过后方可订票。", "body"),
        ("紧急出差可电话请示直属总监，返程后 24 小时内补单。", "body"),
        ("", "spacer"),
        ("二、交通标准", "h2"),
        ("普通员工：经济舱机票、高铁二等座、火车硬卧。", "body"),
        ("总监及以上：商务舱机票、高铁一等座。", "body"),
        ("市内交通实报实销，鼓励使用网约车企业版直接结算。", "body"),
        ("", "spacer"),
        ("三、住宿标准", "h2"),
        ("一线城市（北上广深）：每晚上限 600 元。", "body"),
        ("新一线城市：每晚上限 450 元。", "body"),
        ("其他城市：每晚上限 350 元。", "body"),
        ("超标需提前审批，否则按标准报销。", "body"),
        ("", "pagebreak"),
        ("四、采购制度", "h2"),
        ("5000 元以下：部门经理审批。", "body"),
        ("5000-50000 元：总监审批。", "body"),
        ("50000 元以上：总经理审批。", "body"),
        ("所有采购须走 OA 采购流程，附至少 2 家供应商报价。", "body"),
        ("", "spacer"),
        ("五、发票要求", "h2"),
        ("所有报销须提供增值税发票，抬头：演示科技有限公司。", "body"),
        ("税号：91330100MA2DEMOXXX。", "body"),
        ("电子发票与纸质发票同等有效。", "body"),
        ("", "spacer"),
        ("六、出差补贴与考勤联动", "h2"),
        ("出差期间按自然日享受每日 120 元餐补，不再另行报销餐饮费用。", "body"),
        ("出差占用周末的，可在返程后 30 天内申请调休，每次最多 2 天。", "body"),
        ("出差期间无需打卡，但仍需在 OA 提交出差日报，否则视为缺勤。", "body"),
        ("", "spacer"),
        ("七、常见问题", "h2"),
        ("Q：出差可以坐高铁一等座吗？", "body"),
        ("A：总监及以上可以，其余员工为二等座。", "body"),
        ("Q：住宿费超标怎么办？", "body"),
        ("A：需在出差前提交超标审批，未审批的部分不予报销。", "body"),
        ("Q：发票抬头写错了能重开吗？", "body"),
        ("A：可以，但需在报销截止日前重新开具，否则只能按 70% 报销。", "body"),
    ]

    pdf = FPDF()
    pdf.set_margins(15, 15, 15)
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_font("cjk", "", font_path)
    pdf.add_page()

    for text, kind in content:
        if kind == "h1":
            pdf.set_font("cjk", size=18)
            pdf.cell(0, 12, text, new_x="LMARGIN", new_y="NEXT", align="C")
        elif kind == "meta":
            pdf.set_font("cjk", size=9)
            pdf.cell(0, 8, text, new_x="LMARGIN", new_y="NEXT", align="C")
        elif kind == "h2":
            pdf.set_font("cjk", size=14)
            pdf.cell(0, 10, text, new_x="LMARGIN", new_y="NEXT")
        elif kind == "body":
            pdf.set_font("cjk", size=11)
            # 必须显式回到左边界，否则 multi_cell 默认 new_x=RIGHT 会把光标留在右边缘，
            # 下一段可用宽度为 0，抛 "Not enough horizontal space to render a single character"
            pdf.multi_cell(0, 8, text, new_x="LMARGIN", new_y="NEXT")
        elif kind == "pagebreak":
            pdf.add_page()
        else:
            pdf.ln(4)

    out = OUTPUT_DIR / "差旅与采购制度.pdf"
    pdf.output(str(out))
    return out


def gen_docx() -> Path:
    """生成《报销流程》测试 DOCX。"""
    import docx

    doc = docx.Document()
    doc.add_heading("报销流程", 0)
    p = doc.add_paragraph("演示科技有限公司 · 演示用虚构文档 · 版本 v1.2")

    doc.add_heading("第一步：收集票据", 1)
    doc.add_paragraph(
        "出差或消费结束后，收集所有正规发票。发票抬头必须是公司全称和税号，"
        "个人抬头发票无法报销。电子发票需打印或提供 PDF。"
    )

    doc.add_heading("第二步：填写报销单", 1)
    doc.add_paragraph(
        "登录 OA 系统，进入「财务管理 → 费用报销」，填写报销单。"
        "每笔费用需选择费用类型（差旅/餐饮/办公/其他）、填写金额和事由。"
        "单张报销单金额上限 50000 元，超过需拆分或走专项审批。"
    )

    doc.add_heading("第三步：主管审批", 1)
    doc.add_paragraph(
        "提交后报销单自动流转至直属上级。主管需在 3 个工作日内审批。"
        "驳回的报销单可修改后重新提交（不超过 2 次）。"
    )

    doc.add_heading("第四步：财务审核与打款", 1)
    doc.add_paragraph(
        "财务审核通过后，报销款在 7 个工作日内打入工资卡。"
        "审核不通过会驳回并说明原因。可随时在 OA 查看报销进度。"
    )

    doc.add_heading("常见问题", 1)
    doc.add_paragraph("Q：发票丢了怎么办？")
    doc.add_paragraph("A：可提供消费记录+情况说明，经总监签字后按 70% 报销，一年限 2 次。")
    doc.add_paragraph("Q：多久到账？")
    doc.add_paragraph("A：审批全流程通过后 7 个工作日内。")

    out = OUTPUT_DIR / "报销流程.docx"
    doc.save(str(out))
    return out


if __name__ == "__main__":
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        p1 = gen_pdf()
        print(f"生成 {p1.name} OK ({p1.stat().st_size} bytes)")
    except Exception as e:
        print(f"PDF 生成失败：{e}")
        sys.exit(1)
    try:
        p2 = gen_docx()
        print(f"生成 {p2.name} OK ({p2.stat().st_size} bytes)")
    except Exception as e:
        print(f"DOCX 生成失败：{e}")
        sys.exit(1)
    print("测试文档生成完成")
