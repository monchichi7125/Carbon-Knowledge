#!/usr/bin/env python
"""数据库初始化脚本（幂等）：建表 + FTS5 索引 + 预置专业领域 / 设置 / 核心术语。

运行：python backend/init_db.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.database import SessionLocal, engine, init_fts  # noqa: E402
from app.models import Base, Domain, Setting, Term  # noqa: E402
from app.services.search import reindex_all  # noqa: E402

# 一级领域 + 二级分类（全部入库，可通过界面增删改）
DEFAULT_DOMAINS = [
    ("双碳基础知识", "🌱", ["碳达峰碳中和政策", "温室气体核算基础", "术语与概念"]),
    ("LCA 生命周期评价", "🔄", ["ISO 14040/14044", "生命周期清单", "影响评价方法"]),
    ("产品碳足迹", "👣", ["ISO 14067", "PAS 2050", "PCR 与数据库"]),
    ("企业碳管理", "🏢", ["碳盘查", "减排目标与路径", "供应链碳管理"]),
    ("碳市场与碳信用", "📈", ["全国碳市场 CEA", "CCER", "国际自愿市场 VCS/GS"]),
    ("林业碳汇与自然碳汇", "🌲", ["CCER 造林碳汇", "红树林/湿地碳汇", "监测与MRV"]),
    ("ESG 与可持续发展", "🌍", ["披露标准", "评级与指数", "绿色金融"]),
    ("国际政策与绿色贸易", "🌐", ["欧盟 CBAM", "碳边境与关税", "国际气候协议"]),
    ("行业技术与专题研究", "🔬", ["能源与电力", "工业过程", "交通与建筑"]),
    ("自定义领域", "✏️", []),
]

DEFAULT_TERMS = [
    ("温室气体", "Greenhouse Gas", "GHG", "基础概念", "大气中能吸收地面反射的长波辐射并重新发射辐射的气体，主要包括 CO2、CH4、N2O、HFCS、PFCS、SF6。", "", "tCO2e"),
    ("二氧化碳当量", "Carbon Dioxide Equivalent", "CO2e", "基础概念", "将不同温室气体的辐射强迫折算为等量二氧化碳的计量单位。", "CO2e = 气体质量 × GWP", "tCO2e"),
    ("全球增温潜势", "Global Warming Potential", "GWP", "基础概念", "衡量单位质量温室气体在一定时间尺度内辐射强迫相对 CO2 的指标。", "GWP100 为常用口径", "无量纲"),
    ("生命周期评价", "Life Cycle Assessment", "LCA", "LCA", "对产品生命周期各阶段环境影响进行系统评价的方法（ISO 14040/14044）。", "", ""),
    ("产品碳足迹", "Product Carbon Footprint", "PCF", "产品碳足迹", "产品生命周期内温室气体排放量的总和，以 CO2e 表示（ISO 14067）。", "", "tCO2e"),
    ("国家核证自愿减排量", "Chinese Certified Emission Reduction", "CCER", "碳市场", "经国家主管部门备案并签发的自愿减排量，可用于配额抵消。", "", "tCO2e"),
    ("碳排放配额", "Allowance", "CEA", "碳市场", "全国碳排放权交易市场中分配给重点排放单位的排放许可量。", "", "tCO2"),
    ("碳边境调节机制", "Carbon Border Adjustment Mechanism", "CBAM", "国际政策", "欧盟对进口商品隐含碳排放征收调节费用的机制。", "", ""),
    ("核证自愿减排量", "Verified Carbon Standard", "VCS", "碳市场", "Verra 发行的自愿减排量标准。", "", "tCO2e"),
    ("范围三排放", "Scope 3 Emissions", "Scope 3", "企业碳管理", "企业价值链上下游产生的间接温室气体排放。", "", "tCO2e"),
    ("碳中和", "Carbon Neutrality", "Net Zero", "基础概念", "通过减排与碳汇抵消，使一定时期内净温室气体排放为零。", "净排放 = 排放 - 移除", "tCO2e"),
]

DEFAULT_SETTINGS = [
    ("app_name", "Carbon Knowledge Hub"),
    ("version", "1.0.0"),
    ("theme", "light"),
    ("storage_backend", "local"),
]


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    init_fts()
    db = SessionLocal()
    try:
        for idx, (name, icon, children) in enumerate(DEFAULT_DOMAINS):
            parent = db.query(Domain).filter(Domain.name == name, Domain.parent_id.is_(None)).first()
            if parent is None:
                parent = Domain(name=name, icon=icon, description="", sort_order=idx)
                db.add(parent)
                db.flush()
            for cidx, child_name in enumerate(children):
                exists = db.query(Domain).filter(
                    Domain.name == child_name, Domain.parent_id == parent.id
                ).first()
                if exists is None:
                    db.add(Domain(name=child_name, icon="·", parent_id=parent.id, sort_order=cidx))
        for zh, en, abbr, category, definition, formula, unit in DEFAULT_TERMS:
            if db.query(Term).filter(Term.term_zh == zh).first() is None:
                db.add(Term(term_zh=zh, term_en=en, abbreviation=abbr, category=category,
                            definition=definition, formula=formula, unit=unit))
        for key, value in DEFAULT_SETTINGS:
            if db.query(Setting).filter(Setting.key == key).first() is None:
                db.add(Setting(key=key, value=value))
        db.commit()
        reindex_all(db)
        counts = {
            "domains": db.query(Domain).count(),
            "terms": db.query(Term).count(),
            "settings": db.query(Setting).count(),
        }
        print("数据库初始化完成:", counts)
    finally:
        db.close()


if __name__ == "__main__":
    init_db()
