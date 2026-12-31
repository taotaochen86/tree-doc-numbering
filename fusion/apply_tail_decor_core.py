# -*- coding: utf-8 -*-
"""v1.2.9 文档树编号尾缀（tail）修复补丁步。

背景：思源 3.9 富文本标题、v1.2.0「单属性」上线时把 tail 当冗余字段删掉了
（attrs.js compact 里 `k === "owned" || k === "tail"` 一律不写；toNode 的 own.tail 恒为 ""）。
但目标模板里 {title} 后面可以带后缀，例如「个人材料汇总」的 `{n:02}【 {title}】`
和「计算机」的 `{n:02}【{title}】`、`【教材与专著】`的 `【{title}】`。
这类目标下只要文档带过 head（own 非空），peel 走精确剥离只切掉 head、不切 tail →
剩下来的「】」被当成正文，下一轮再套模板又长一个「】」：

    12【 新闻报道】 → 12【 新闻报道】】 → 12【 新闻报道】】】 → …

修法：把 tail 加回来 ——
1. fusion/attrs.js（纯函数层，本步不动它，直接改）：DOC_KEYS 含 tail；compact 不丢 tail；toNode 读 tail。
2. 本补丁步：writeDocNumAttr 写回 tail（own.tail 非空才写，否则从旧 o 里删掉）。

由 apply.py 在 apply_title_edit_guard_core 之后执行。每处替换都断言锚点命中次数。
请勿缩进本文件。
"""
def bp(old, new, n=1, label=""):
    global s
    c = s.count(old)
    assert c == n, "TAILDECOR-%s 锚点命中 %d 次（期望 %d）: %r" % (label, c, n, old[:80])
    s = s.replace(old, new, n)


# ---------------------------------------------------------------- TD0
# writeDocNumAttr 写回 tail
bp(r'''        if (own && own.head) o.head = String(own.head); else delete o.head;
        const attrs = {};''',
   r'''        if (own && own.head) o.head = String(own.head); else delete o.head;
        /* v1.2.9：模板 {title} 后有后缀（如 】）时，尾缀必须一并记下来，下一轮 peel 才切得掉 */
        if (own && own.tail) o.tail = String(own.tail); else delete o.tail;
        const attrs = {};''', 1, "writeDocNumAttr tail")