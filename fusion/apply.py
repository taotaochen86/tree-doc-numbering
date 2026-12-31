# -*- coding: utf-8 -*-
"""对 build.py 输入的基线 index.js 文本应用融合补丁，返回融合后文本。"""
import os, runpy

HERE = os.path.dirname(os.path.abspath(__file__))

def apply_fusion(s, core, methods, version):
    # v1.1.1 融合层（原样保留）
    g = runpy.run_path(os.path.join(HERE, "apply_core.py"),
                       init_globals={"s": s, "core": core, "methods": methods, "version": version})
    s = g["s"]
    # v1.1.2 B 方案：文档树块属性精确剥离（独立补丁步，锚点逐处断言）
    b = runpy.run_path(os.path.join(HERE, "apply_b_core.py"),
                       init_globals={"s": s, "core": core, "methods": methods, "version": version})
    s = b["s"]
    # v1.2.0：插件状态收进唯一 JSON 属性（独立补丁步，锚点逐处断言）
    a = runpy.run_path(os.path.join(HERE, "apply_attr_core.py"),
                       init_globals={"s": s, "core": core, "methods": methods, "version": version})
    s = a["s"]
    # v1.2.1：文档树层级上限 5 -> 7（独立补丁步，锚点逐处断言）
    l = runpy.run_path(os.path.join(HERE, "apply_level_core.py"),
                       init_globals={"s": s, "core": core, "methods": methods, "version": version})
    s = l["s"]
    # v1.2.2：正文编号幂等判定改用剥离前原文，消除「连续 3 轮不同结果」误报
    i = runpy.run_path(os.path.join(HERE, "apply_idem_core.py"),
                       init_globals={"s": s, "core": core, "methods": methods, "version": version})
    s = i["s"]
    # v1.2.7：富文本标题（inline-ast）支持 —— 改标题走 setDocTitle 事务，保留格式
    r = runpy.run_path(os.path.join(HERE, "apply_rich_title_core.py"),
                       init_globals={"s": s, "core": core, "methods": methods, "version": version})
    s = r["s"]
    # v1.2.8：编辑文档标题时暂停这篇的标题编号（focusout 后再补）
    g2 = runpy.run_path(os.path.join(HERE, "apply_title_edit_guard_core.py"),
                       init_globals={"s": s, "core": core, "methods": methods, "version": version})
    s = g2["s"]
    # v1.2.9：文档树编号尾缀 tail —— 模板 {title} 后有后缀时不再每轮叠一个「】」
    t2 = runpy.run_path(os.path.join(HERE, "apply_tail_decor_core.py"),
                       init_globals={"s": s, "core": core, "methods": methods, "version": version})
    return t2["s"]
