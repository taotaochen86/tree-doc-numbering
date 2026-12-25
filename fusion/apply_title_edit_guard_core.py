# -*- coding: utf-8 -*-
"""v1.2.8 编辑文档标题时暂停这篇的标题编号补丁步。

现象：鼠标/光标在文档标题编辑框里打字，停 1.5 秒（自动编号防抖）就会触发文档树编号，
插件把这篇文章的标题改写（加/换编号），编辑被打断、光标跳走。

修法：
1. 在 document 上挂 focusin / focusout（捕获阶段）监听，判断事件目标是否落在
   `.protyle-title` 里（它有 data-node-id，就是文档 ID），记下 _titleEditingDocId。
2. runNumbering 组装完 plan 后，把正在编辑的那篇从 plan 里滤掉（其它照常；记下跳过的范围）。
3. 失焦离开标题编辑后，把编辑期间跳过的范围补编一遍。

由 apply.py 在 apply_rich_title_core 之后执行。每处替换都断言锚点命中次数。
请勿缩进本文件。
"""
def bp(old, new, n=1, label=""):
    global s
    c = s.count(old)
    assert c == n, "TITLEEDIT-%s 锚点命中 %d 次（期望 %d）: %r" % (label, c, n, old[:80])
    s = s.replace(old, new, n)


# ---------------------------------------------------------------- T0
# onload：初始化状态
bp(r'''        this._autoTimer = null;
        this._notebookCache = null;''',
   r'''        this._autoTimer = null;
        this._titleEditingDocId = null;      // v1.2.8：正在编辑标题的文档 ID（编辑期间这篇先不编号）
        this._titleEditSkipped = new Map();  // v1.2.8：targetKey -> target（编辑期间跳过过的范围，失焦后补编号）
        this._titleEditResumeTimer = null;
        this._notebookCache = null;''', 1, "onload fields")


# ---------------------------------------------------------------- T1
# onload：挂 focusin / focusout 监听
bp(r'''        this.eventBus.on("open-menu-doctree", this.onDocTreeMenu.bind(this));
        this.eventBus.on("ws-main", this.onWsMain.bind(this));''',
   r'''        this.eventBus.on("open-menu-doctree", this.onDocTreeMenu.bind(this));
        this.eventBus.on("ws-main", this.onWsMain.bind(this));

        /* v1.2.8：鼠标/光标在文档标题编辑区里时，先不编这篇的标题；离开标题编辑后再补。
         * 捕获阶段监听 focusin/focusout：标题编辑区在 .protyle-title 里，data-node-id 就是文档 ID。 */
        this._onTitleFocusIn = (ev) => this.onTitleEditFocus(ev, true);
        this._onTitleFocusOut = (ev) => this.onTitleEditFocus(ev, false);
        if (typeof document !== "undefined") {
            document.addEventListener("focusin", this._onTitleFocusIn, true);
            document.addEventListener("focusout", this._onTitleFocusOut, true);
        }''', 1, "focus listeners")


# ---------------------------------------------------------------- T2
# onunload：摘监听 + 清定时器
bp(r'''    onunload() {
        if (this._autoTimer) clearTimeout(this._autoTimer);
        if (this._bodyTimer) clearTimeout(this._bodyTimer);
        if (this._bodyRetryTimer) clearTimeout(this._bodyRetryTimer);''',
   r'''    onunload() {
        if (this._autoTimer) clearTimeout(this._autoTimer);
        if (this._bodyTimer) clearTimeout(this._bodyTimer);
        if (this._bodyRetryTimer) clearTimeout(this._bodyRetryTimer);
        if (this._titleEditResumeTimer) clearTimeout(this._titleEditResumeTimer);
        if (this._onTitleFocusIn && typeof document !== "undefined") {
            document.removeEventListener("focusin", this._onTitleFocusIn, true);
            document.removeEventListener("focusout", this._onTitleFocusOut, true);
        }''', 1, "onunload cleanup")


# ---------------------------------------------------------------- T3
# 新增方法：插在 autoCheck 前
bp(r'''    async autoCheck(opt) {''',
   r'''    /* ---------------- v1.2.8：编辑文档标题时，暂停这篇的标题编号 ---------------- */

    /** 事件 target 是否在某个文档标题编辑区里；在的话返回该文档 ID，否则返回空串。 */
    titleEditDocIdOf(target) {
        if (!target || !target.closest) return "";
        const host = target.closest(".protyle-title");
        if (!host) return "";
        return String(host.getAttribute("data-node-id") || "");
    }

    /** focusin / focusout 处理器：记下/清空「正在编辑标题的文档」，离开时补编号。 */
    onTitleEditFocus(ev, isIn) {
        if (!ev) return;
        const id = this.titleEditDocIdOf(ev.target);
        if (isIn) {
            if (id) this._titleEditingDocId = id;
            return;
        }
        if (!this._titleEditingDocId) return;
        /* 同一个标题区里换元素（标题正文 ↔ 标题输入框）不算离开 */
        const to = this.titleEditDocIdOf(ev.relatedTarget);
        if (to && to === this._titleEditingDocId) return;
        this._titleEditingDocId = null;
        this.resumeAfterTitleEdit();
    }

    /** 离开标题编辑后，把编辑期间跳过的范围补编一遍（只动跳过的范围）。 */
    resumeAfterTitleEdit() {
        const skipped = this._titleEditSkipped;
        if (!skipped || !skipped.size) return;
        const targets = Array.from(skipped.values());
        skipped.clear();
        if (this._titleEditResumeTimer) clearTimeout(this._titleEditResumeTimer);
        this._titleEditResumeTimer = setTimeout(() => {
            this._titleEditResumeTimer = null;
            targets.forEach((t) => {
                this.runNumbering(t, {silent: true, source: "title-blur"}).catch(() => {});
            });
        }, 200);
    }

    async autoCheck(opt) {''', 1, "methods")


# ---------------------------------------------------------------- T4
# runNumbering：过滤掉正在编辑的那篇
bp(r'''            const plan = DN.buildPlan(tree, {
                skipPlaceholder: cfg.skipUntitled,
                skipIds: excluded.filter((e) => e.mode === "self").map((e) => e.id),
                skipSubtreeIds: excluded.filter((e) => e.mode === "subtree").map((e) => e.id),
                formats: spec.formats,
                counters: spec.counters,
                maxLevel: spec.maxLevel,
                stripFormats: stripListFor(cfg, t),
                writeAttrs: true,          // v0.8.0：顺手把编号写进文档属性
                emitMeta: true,            // v0.8.9：plan 带出完整链 / 本级序号 / path
            });
            const result = {
                rootId: t.id, rootTitle: info.content, box: info.box,
                counted: (tree.children || []).length,
                plan, changed: 0, failed: [], orders,
                verified: false, undoWritten: false,
            };''',
   r'''            let plan = DN.buildPlan(tree, {
                skipPlaceholder: cfg.skipUntitled,
                skipIds: excluded.filter((e) => e.mode === "self").map((e) => e.id),
                skipSubtreeIds: excluded.filter((e) => e.mode === "subtree").map((e) => e.id),
                formats: spec.formats,
                counters: spec.counters,
                maxLevel: spec.maxLevel,
                stripFormats: stripListFor(cfg, t),
                writeAttrs: true,          // v0.8.0：顺手把编号写进文档属性
                emitMeta: true,            // v0.8.9：plan 带出完整链 / 本级序号 / path
            });
            /* v1.2.8：鼠标在文档标题编辑框里（正在编辑标题）时，这一篇先跳过不编号；
             * 记下跳过的范围，focusout 离开标题编辑后再补。其它文档照常。 */
            let editingSkipped = 0;
            if (this._titleEditingDocId) {
                const keep = [];
                for (let i = 0; i < plan.length; i++) {
                    if (plan[i].id === this._titleEditingDocId) {
                        editingSkipped++;
                        if (!this._titleEditSkipped) this._titleEditSkipped = new Map();
                        this._titleEditSkipped.set(targetKey(t), t);
                        continue;
                    }
                    keep.push(plan[i]);
                }
                if (editingSkipped) plan = keep;
            }
            const result = {
                rootId: t.id, rootTitle: info.content, box: info.box,
                counted: (tree.children || []).length,
                plan, changed: 0, failed: [], orders,
                verified: false, undoWritten: false, skippedEditing: editingSkipped,
            };''', 1, "plan filter")