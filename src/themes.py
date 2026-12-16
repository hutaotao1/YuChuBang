# -*- coding: utf-8 -*-
"""预处帮 · 主题系统（v7）

按 StyleKit 设计规范落地三套风格，不是“换配色”，而是三种界面语言。
功能模块统一放在左侧竖排导航（rail）。

  corporate 企业简洁风  单主蓝 #1e40af + 白卡 1px 描边 + 12px 圆角（StyleKit corporate-clean，默认）
  apple    Apple 风格   苹果灰 #f5f5f7 画布 + 白卡 24px 圆角 + 系统蓝药丸按钮（StyleKit apple-style）
  linear   Linear 风格  近黑 #0a0a0b + 白 3% 面板 + 1px 白 10% 边 + 靛紫渐变主按钮（StyleKit linear-style）

v7 起漫画风格（comic）下线，老配置里的 comic 统一回落到企业简洁风。

颜色仍然按“一个强调色 + 中性色阶 + 状态色”组织：accent 只给选中与主操作，
accent2 只做次强调，状态色与 accent 拉开色相；所有文字色都按对比度校过。
"""

THEMES = [
    # ------------------------------------------------------------ 企业简洁风
    {
        "key": "corporate",
        "name": "企业简洁风",
        "desc": "克制的商务蓝 · 白卡细描边",
        "style": "corporate", "nav": "rail", "header": "topbar", "table": "zebra",
        "bg0": "#F8FAFC", "bg1": "#F8FAFC",
        "panel": "#FFFFFF", "panel2": "#F1F5F9", "panel3": "#E2E8F0",
        "line": "#E5E7EB", "line2": "#CBD5E1",
        "accent": "#1E40AF", "accent2": "#3B82F6",
        "yellow": "#F59E0B", "blue": "#3B82F6",
        "warn": "#B45309", "ok": "#047857", "danger": "#DC2626", "orange": "#C2410C",
        "text": "#0F172A", "sub": "#475569", "dim": "#64748B",
        "font": "Microsoft YaHei UI", "title_font": "Microsoft YaHei UI",
        "mono": "Consolas",
        "radius": 12, "btn_radius": 8, "bw": 1, "pill": False, "shadow": True,
        "rowheight": 32, "pad": 14, "dark": False, "backdrop": "flat",
        "rail_w": 220, "on_accent": "#FFFFFF",
    },
    # ------------------------------------------------------------ Apple 风格
    {
        "key": "apple",
        "name": "Apple 风格",
        "desc": "大留白 · 一颗系统蓝 · 药丸按钮",
        "style": "apple", "nav": "rail", "header": "vibrancy", "table": "plain",
        "bg0": "#F5F5F7", "bg1": "#F5F5F7",
        "panel": "#FFFFFF", "panel2": "#F5F5F7", "panel3": "#E8E8ED",
        "line": "#E5E5EA", "line2": "#D2D2D7",
        "accent": "#0071E3", "accent2": "#34C759",
        "yellow": "#FF9F0A", "blue": "#0071E3",
        "warn": "#B25000", "ok": "#248A3D", "danger": "#D70015", "orange": "#C2410C",
        "text": "#1D1D1F", "sub": "#515154", "dim": "#86868B",
        "font": "Microsoft YaHei UI", "title_font": "Microsoft YaHei UI",
        "mono": "Consolas",
        "radius": 24, "btn_radius": 999, "bw": 1, "pill": True, "shadow": True,
        "rowheight": 36, "pad": 18, "dark": False, "backdrop": "flat",
        "rail_w": 232, "on_accent": "#FFFFFF",
    },
    # ------------------------------------------------------------ Linear 风格
    {
        "key": "linear",
        "name": "Linear 风格",
        "desc": "近黑界面 · 靛紫渐变 · 紧凑字级",
        "style": "linear", "nav": "rail", "header": "command", "table": "plain",
        "bg0": "#0A0A0B", "bg1": "#0A0A0B",
        "panel": "#131316", "panel2": "#17171B", "panel3": "#1F1F24",
        "line": "#232327", "line2": "#2E2E34",
        "accent": "#5E6AD2", "accent2": "#8B5CF6",
        "yellow": "#F2C94C", "blue": "#5E6AD2",
        "warn": "#F2C94C", "ok": "#27AE60", "danger": "#EB5757", "orange": "#D9822B",
        "text": "#FFFFFF", "sub": "#B4B4BD", "dim": "#8A8A94",
        "font": "Microsoft YaHei UI", "title_font": "Microsoft YaHei UI",
        "mono": "Consolas",
        "radius": 8, "btn_radius": 8, "bw": 1, "pill": False, "shadow": False,
        "rowheight": 28, "pad": 12, "dark": True, "backdrop": "flat-dark",
        "rail_w": 240, "on_accent": "#FFFFFF",
    },
]

BY_KEY = {t["key"]: t for t in THEMES}
KEYS = [t["key"] for t in THEMES]
DEFAULT = "corporate"

# 旧版本的 key（paper / console / soft / swiss / glass 以及更早的 hud / ink / pixel …）
# 统一回落到企业简洁风，不会因为旧配置打不开界面。
_LEGACY = {
    "comic": "corporate",
    "paper": "corporate", "console": "linear", "soft": "apple", "swiss": "corporate",
    "glass": "corporate",
    "hud": "linear", "cyber": "linear", "ink": "corporate", "pixel": "corporate",
    "mist": "apple", "dawn": "apple", "night": "linear",
}


def get(key, default=DEFAULT):
    return BY_KEY.get(key) or BY_KEY.get(_LEGACY.get(key or "")) or BY_KEY[default]

