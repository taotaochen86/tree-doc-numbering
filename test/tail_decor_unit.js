/* v1.2.9 离线单测：模板 {title} 后带后缀（如 {n:02}【 {title}】）时，编号不得叠「】」。
 * 运行：node test/tail_decor_unit.js
 * 直接加载 build.py 生成的 index.js 纯函数层（MSTdnAttrs / MSTreePrefix / DocNumbering）。
 */
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const test = require("node:test");
const assert = require("node:assert/strict");
const ROOT = path.join(__dirname, "..");
const built = fs.readFileSync(path.join(ROOT, "index.js"), "utf8");

const marker = '    if (typeof globalThis !== "undefined") globalThis.DocNumbering = api;';
const i = built.indexOf(marker);
assert.ok(i > 0, "找不到 DocNumbering 导出锚点");
const end = built.indexOf("})(typeof globalThis", i);
assert.ok(end > i, "找不到纯函数层结束锚点");
const code = built.slice(0, built.indexOf("\n", end) + 1);
const ctx = {console, globalThis: null};
vm.createContext(ctx);
ctx.globalThis = ctx;
vm.runInContext(code, ctx);
/* MSTdnAttrs / MSTreePrefix 两个纯函数模块拼在正文编号模块之后、class 之前，单独切出来加载。 */
const aStart = built.indexOf("/* v1.2.0：插件状态单属性层");
const tpIdx = built.indexOf("if (g) g.MSTreePrefix = api;");
assert.ok(aStart > 0 && tpIdx > aStart, "找不到 MSTdnAttrs / MSTreePrefix 模块锚点");
const tpEnd = built.indexOf("})(typeof globalThis", tpIdx);
const code2 = built.slice(aStart, built.indexOf("\n", tpEnd) + 1);
vm.runInContext(code2, ctx);
const DN = ctx.DocNumbering;
const AT = ctx.MSTdnAttrs;
const P = ctx.MSTreePrefix;
assert.ok(DN && DN.buildPlan, "纯函数层 DocNumbering 未加载成功");
assert.ok(AT && AT.toNode && AT.compact, "纯函数层 MSTdnAttrs 未加载成功");
assert.ok(P && P.ownDecor && P.peel, "纯函数层 MSTreePrefix 未加载成功");

const FMT_12 = {1: "{n:02}【 {title}】"};

test("TD1 compact 保留 tail（非空才写），owned 仍然不写", () => {
    const o = AT.compact({rootID: "R", rootNum: "12", targetId: "T", num: "12", pad: 2,
                          head: "12【 ", tail: "】", owned: "1"});
    assert.equal(o.tail, "】");
    assert.equal(o.head, "12【 ");
    assert.equal("owned" in o, false);
    const noTail = AT.compact({rootID: "R", rootNum: "12", targetId: "T", num: "12", head: "【12】"});
    assert.equal("tail" in noTail, false, "空 tail 不应写进属性");
});

test("TD2 toNode 从唯一属性读回 head + tail，own 不再把 tail 清空", () => {
    const meta = JSON.parse('{"rootID":"R","rootNum":"12","targetId":"T","num":"12","pad":2,"head":"12【 ","tail":"】"}');
    const node = AT.toNode(meta);
    assert.equal(node.own.head, "12【 ");
    assert.equal(node.own.tail, "】");
    // 老数据（无 tail 字段）向后兼容：tail 为空串
    const old = AT.toNode({rootID: "R", rootNum: "12", targetId: "T", num: "12", head: "12【 "});
    assert.equal(old.own.tail, "");
    // 只有 tail 的文档也算文档编号元数据（DOC_KEYS 含 tail）
    assert.ok(AT.toNode({tail: "】"}));
});

test("TD3 ownDecor 算出尾缀，peel 能把头 + 尾一起剥掉", () => {
    const own = P.ownDecor("12【 新闻报道】", "新闻报道");
    assert.equal(own.owned, "1");
    assert.equal(own.head, "12【 ");
    assert.equal(own.tail, "】");
    const r = P.peel("12【 新闻报道】", own, null);
    assert.equal(r.text, "新闻报道");
    assert.equal(r.exact, true);
});

/* 「个人材料汇总」的根下 12 篇：前 11 篇是已排好的占位（不产生 plan），第 12 篇是待测目标。 */
function tree12(targetTitle, own) {
    const kids = [];
    for (let k = 1; k <= 11; k++) {
        const nn = (k < 10 ? "0" : "") + k;
        kids.push({id: "d" + k, title: nn + "【 x】", num: nn, pad: 2, own: null, children: []});
    }
    kids.push({id: "d12", title: targetTitle, num: "12", pad: 2, own, children: []});
    return {id: "root", title: "个人材料汇总", children: kids};
}

test("TD4 带后缀模板 + 带 tail 的 own：已编号标题再跑 buildPlan 幂等（不再叠】）", () => {
    const own = {owned: "1", head: "12【 ", tail: "】"};
    const p = DN.buildPlan(tree12("12【 新闻报道】", own), {formats: FMT_12});
    assert.equal(p.length, 0, JSON.stringify(p));
});

test("TD4b 连续 3 轮 buildPlan，标题尾部「】」个数不增加", () => {
    const own = {owned: "1", head: "12【 ", tail: "】"};
    let title = "12【 新闻报道】";
    for (let n = 0; n < 3; n++) {
        const p = DN.buildPlan(tree12(title, own), {formats: FMT_12});
        if (p.length) title = p[0].to;
    }
    assert.equal(title, "12【 新闻报道】");
    assert.equal((title.match(/】/g) || []).length, 1);
});

test("TD5 旧 bug 数据（只有 head 没有 tail）：再编号会多一个】—— 用来证明 tail 必存；且新 plan 的 own 带回 tail", () => {
    const ownOld = {owned: "1", head: "12【 ", tail: ""};
    const p = DN.buildPlan(tree12("12【 新闻报道】", ownOld), {formats: FMT_12});
    assert.equal(p.length, 1, "12 篇应产生 1 条改动（其余 11 篇已正确）");
    assert.equal(p[0].to, "12【 新闻报道】】", "无 tail 时旧行为确实叠号（说明 tail 必存）");
    assert.equal(p[0].own.tail, "】", "重新算出来的 own 应带 tail，写回属性后下一轮就止血");
});

test("TD6 模板不带后缀时 tail 为空，照常幂等", () => {
    const own = {owned: "1", head: "第1章 ", tail: ""};
    const p = DN.buildPlan({id: "root", title: "书稿", children: [
        {id: "c", title: "第1章 绪论", num: "1", pad: 0, own, children: []},
    ]}, {formats: {1: "第{n}章 {title}"}});
    assert.equal(p.length, 0, JSON.stringify(p));
});
