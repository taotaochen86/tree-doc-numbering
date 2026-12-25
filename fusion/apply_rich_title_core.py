# -*- coding: utf-8 -*-
"""v1.2.7 富文本标题（inline-ast）支持补丁步。

思源 3.9 起文档标题可以是「富文本标题」（getDocTitle 的 format 非 plain）：
/api/filetree/renameDocByID 改它会被内核拒绝（请通过标题编辑器修改此富文本标题），
旧插件遇到第一个富文本标题就 break，整轮编号中断。

本步做三件事：
1. 新增纯函数层：标题 DOM 文本抽取 / 原子级文本替换 / blockDOM 重写 / 纯文本兜底
2. 新增 DocNumberPlugin.renameDocTitleSmart：普通标题仍走 renameDocByID；
   富文本标题改走 /api/transactions 的 setDocTitle（只换变化的那一段，格式保留）
3. 编号改名与撤销改名两处调用改走新入口

由 apply.py 在 apply_idem_core 之后执行。每处替换都断言锚点命中次数。
请勿缩进本文件。
"""
def bp(old, new, n=1, label=""):
    global s
    c = s.count(old)
    assert c == n, "RICHTITLE-%s 锚点命中 %d 次（期望 %d）: %r" % (label, c, n, old[:80])
    s = s.replace(old, new, n)


# ---------------------------------------------------------------- R0
# 纯函数层：接在 escHtml 之后（api() 定义之前）。
bp(r'''function escHtml(s) {
    return String(s == null ? "" : s)
        .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}''',
   r'''function escHtml(s) {
    return String(s == null ? "" : s)
        .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

/* ============================ v1.3.0：富文本标题（inline-ast）支持 ============================
 * 思源 3.9 起文档标题可以是「富文本标题」（getDocTitle 的 format 非 plain）：
 * /api/filetree/renameDocByID 改它会被内核拒绝（请通过标题编辑器修改此富文本标题）。
 * 这里改为走 /api/transactions 的 setDocTitle：只改标题文本里变化的那一段，
 * 原有加粗 / 斜体 / 行内公式等格式原样保留；万一改不了（变更切进行内公式内部等），
 * 退回「纯文本写」，至少不让整轮编号中断。 */

/* 内核 getDocTitle.text 不算零宽符；标题 DOM 里 code 等标记两侧会带这些字符。 */
const TITLE_ZERO_WIDTH_RE = /[\u200b\u200c\u200d\u2060\ufeff]/g;

/** 标题 DOM 某一节点贡献的可见文本（与内核 getDocTitle.text 口径一致：行内公式取 data-content）。 */
function titleNodeText(node) {
    if (node.nodeType === 3) {
        return String(node.nodeValue || "").replace(TITLE_ZERO_WIDTH_RE, "");
    }
    if (node.nodeType !== 1) return "";
    const dt = node.getAttribute ? (node.getAttribute("data-type") || "") : "";
    if (dt === "inline-math") return String(node.getAttribute("data-content") || "");
    let out = "";
    for (let i = 0; i < node.childNodes.length; i++) out += titleNodeText(node.childNodes[i]);
    return out;
}

/** 把标题内容区拆成「文本原子」列表：普通文本节点 / 行内公式等原子节点。 */
function titleTextAtoms(editable) {
    const atoms = [];
    (function walk(node) {
        const kids = node.childNodes || [];
        for (let i = 0; i < kids.length; i++) {
            const ch = kids[i];
            if (ch.nodeType === 3) {
                atoms.push({kind: "text", node: ch, text: titleNodeText(ch)});
            } else if (ch.nodeType === 1) {
                const dt = (ch.getAttribute && ch.getAttribute("data-type")) || "";
                if (dt === "inline-math") {
                    atoms.push({kind: "atom", node: ch, text: titleNodeText(ch)});
                } else {
                    walk(ch);
                }
            }
        }
    })(editable);
    return atoms;
}

function titleAtomsText(atoms) {
    let s = "";
    for (let i = 0; i < atoms.length; i++) s += atoms[i].text;
    return s;
}

/**
 * 把 editable 里的标题文本改成 newText（只动公共前后缀之间那一段）。
 * 返回 true=改好了；false=改不了（例如变更落在行内公式节点内部）→ 调用方走纯文本兜底。
 */
function spliceTitleDomTo(editable, newText) {
    const atoms = titleTextAtoms(editable);
    const oldText = titleAtomsText(atoms);
    if (oldText === newText) return true;
    const oe = oldText.length, ne = newText.length;
    // 公共前缀 / 公共后缀
    let p = 0;
    while (p < oe && p < ne && oldText.charAt(p) === newText.charAt(p)) p++;
    let s = 0;
    while (s < oe - p && s < ne - p &&
           oldText.charAt(oe - 1 - s) === newText.charAt(ne - 1 - s)) s++;
    const delStart = p, delEnd = oe - s;
    const ins = newText.slice(p, ne - s);

    /* 1) 删 [delStart, delEnd) */
    if (delEnd > delStart) {
        const doomed = [];
        let pos = 0;
        for (let i = 0; i < atoms.length; i++) {
            const a = atoms[i];
            const aS = pos, aE = pos + a.text.length;
            pos = aE;
            if (aE <= delStart || aS >= delEnd) continue;
            const ls = Math.max(delStart, aS) - aS;
            const le = Math.min(delEnd, aE) - aS;
            if (a.kind === "atom") {
                if (ls === 0 && le === a.text.length) doomed.push(a.node);
                else return false;                       /* 切到行内公式里面了 */
            } else {
                a.node.nodeValue = a.text.slice(0, ls) + a.text.slice(le);
            }
        }
        for (let i = 0; i < doomed.length; i++) {
            if (doomed[i].parentNode) doomed[i].parentNode.removeChild(doomed[i]);
        }
    }

    /* 2) 在 delStart 处插入 ins */
    if (ins) {
        const atoms2 = titleTextAtoms(editable);
        let pos = 0, done = false;
        for (let i = 0; i < atoms2.length; i++) {
            const a = atoms2[i];
            const aS = pos, aE = pos + a.text.length;
            pos = aE;
            if (delStart > aE) continue;
            if (a.kind === "text") {
                const off = delStart - aS;
                if (off < 0) continue;
                a.node.nodeValue = a.text.slice(0, off) + ins + a.text.slice(off);
                done = true;
                break;
            }
            if (delStart <= aS) {
                const t = document.createTextNode(ins);
                a.node.parentNode.insertBefore(t, a.node);
                done = true;
                break;
            }
        }
        if (!done) editable.appendChild(document.createTextNode(ins));
    }
    return true;
}

/* 富文本标题改写：返回新的 blockDOM；失败返回 null（不动原 blockDOM）。 */
function titleRichBlockDOM(blockDOM, newText) {
    try {
        const holder = document.createElement("div");
        holder.innerHTML = String(blockDOM || "");
        const el = holder.querySelector("[data-document-title]") || holder.firstElementChild;
        if (!el) return null;
        const ed = el.querySelector('[contenteditable="true"]');
        if (!ed) return null;
        if (!spliceTitleDomTo(ed, newText)) return null;
        return el.outerHTML;
    } catch (e) { return null; }
}

/** 兜底：把 blockDOM 里标题的 contenteditable 区域整个换成纯文本（格式会丢）。 */
function titlePlainBlockDOM(blockDOM, newText) {
    try {
        const holder = document.createElement("div");
        holder.innerHTML = String(blockDOM || "");
        const el = holder.querySelector("[data-document-title]") || holder.firstElementChild;
        if (!el) return null;
        const ed = el.querySelector('[contenteditable="true"]');
        if (!ed) return null;
        ed.textContent = newText;
        return el.outerHTML;
    } catch (e) { return null; }
}''', 1, "helpers")


# ---------------------------------------------------------------- R1
# 插件方法：插在 runNumbering 前（与「编号 / 撤销」分区同处）。
bp(r'''    async runNumbering(target, opt) {''',
   r'''    /**
     * v1.3.0：改文档标题的兼容入口。
     * - 普通标题（或旧内核没有 getDocTitle）：照旧 /api/filetree/renameDocByID
     * - 富文本标题（思源 3.9 的 inline-ast）：走 /api/transactions 的 setDocTitle，
     *   只换文本变化的那一段，加粗 / 斜体 / 行内公式等格式原样保留；
     *   改不了时退回纯文本写，保证编号不中断。
     */
    async renameDocTitleSmart(id, newTitle) {
        let info = null;
        try { info = await api("/api/block/getDocTitle", {id}); } catch (e) { info = null; }
        if (!info || !info.format || info.format === "plain") {
            await api("/api/filetree/renameDocByID", {id, title: newTitle});
            return;
        }
        let dom = titleRichBlockDOM(info.blockDOM, newTitle);
        if (!dom) dom = titlePlainBlockDOM(info.blockDOM, newTitle);
        if (!dom) throw new Error("富文本标题读不到可编辑区，改不了");
        const appId = (typeof window !== "undefined" && window.siyuan && window.siyuan.ws &&
                       window.siyuan.ws.app && window.siyuan.ws.app.appId) || "tree-doc-numbering";
        await api("/api/transactions", {
            app: appId,
            session: "tree-doc-numbering-" + Date.now(),
            reqId: Date.now(),
            transactions: [{doOperations: [{
                action: "setDocTitle", id,
                data: {blockDOM: dom, expectedRevision: info.revision},
            }]}],
        });
    }

    async runNumbering(target, opt) {''', 1, "method")


# ---------------------------------------------------------------- R2
# 编号改名：renameDocByID → renameDocTitleSmart
bp(r'''await api("/api/filetree/renameDocByID", {id: p.id, title: p.to});''',
   r'''await this.renameDocTitleSmart(p.id, p.to);''', 1, "run call")


# ---------------------------------------------------------------- R3
# 撤销改名：同样走 renameDocTitleSmart
bp(r'''await api("/api/filetree/renameDocByID", {id: c.id, title: c.from});''',
   r'''await this.renameDocTitleSmart(c.id, c.from);''', 1, "undo call")
