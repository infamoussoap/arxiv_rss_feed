// Run with: node --test tests/test_reading.cjs
"use strict";

const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const path = require("node:path");
const {test} = require("node:test");
const vm = require("node:vm");
const source = readFileSync(path.join(__dirname, "../src/reading.js"), "utf8");
const key = "arxiv-reading:saved";
const records = ["2601.01001", "2601.01002", "2601.01003"].map(id => ({
    id, title: `Fixture ${id}`, authors: "Test", categories: "math.NA"
}));
const [a, b, c] = records;

function element() {
    return {
        dataset: {}, children: [],
        append(...nodes) { this.children.push(...nodes); },
        replaceChildren() { this.children = []; },
        setAttribute() {}
    };
}

function fixture(initial = [], {locks = false} = {}) {
    const values = new Map([[key, JSON.stringify(initial)]]);
    let failRead = false, failWrite = false, queue = Promise.resolve(), requests = 0;
    const storage = {
        getItem(k) {
            if (failRead) throw new Error("storage denied");
            return values.get(k) ?? null;
        },
        setItem(k, value) {
            if (failWrite) throw new Error("storage full");
            values.set(k, value);
        }
    };
    const navigator = locks ? {locks: {
        request(name, callback) {
            assert.equal(name, key);
            requests++;
            const result = queue.then(callback);
            queue = result.catch(() => {});
            return result;
        }
    }} : {};

    function tab() {
        const count = element(), empty = element(), list = element();
        const section = element();
        section.querySelector = selector => ({
            "[data-saved]": list, "[data-saved-count]": count,
            "[data-saved-empty]": empty
        }[selector]);
        const context = vm.createContext({
            document: {
                documentElement: element(),
                querySelector: () => section,
                createElement: element,
                addEventListener() {}
            },
            localStorage: storage, navigator
        });
        const model = vm.runInContext(source + "\nsavedPapers()", context);
        return {
            ...model, count, empty,
            ids: () => [...model.saved.keys()],
            visible: () => list.children.map(li => li.children[2].dataset.remove),
            save: paper => model.setSaved(paper, true),
            remove: paper => model.setSaved(paper, false)
        };
    }
    return {
        tab, values,
        ids: () => JSON.parse(values.get(key) || "[]").map(paper => paper.id),
        get requests() { return requests; },
        denyReads() { failRead = true; },
        denyWrites() { failWrite = true; }
    };
}

test("two stale tabs saving different papers retain both on reload", async () => {
    const f = fixture(), first = f.tab(), second = f.tab();
    await first.save(a);
    await second.save(b);
    assert.deepEqual(f.ids(), [a.id, b.id]);
    assert.deepEqual(f.tab().visible(), [b.id, a.id]);
});

test("stale saves do not resurrect removed papers", async () => {
    const f = fixture([a, b]), first = f.tab(), second = f.tab();
    await first.remove(b);
    await second.save(c);
    assert.deepEqual(f.ids(), [a.id, c.id]);
});

test("same-ID actions are idempotent rather than toggles", async () => {
    const f = fixture(), first = f.tab(), second = f.tab();
    await first.save(a);
    await second.save(a);
    assert.deepEqual(f.ids(), [a.id]);
    const third = f.tab(), fourth = f.tab();
    await third.remove(a);
    await fourth.remove(a);
    assert.deepEqual(f.ids(), []);
});

test("storage events refresh count, display, and map without changing persistence", async () => {
    const f = fixture(), first = f.tab(), second = f.tab();
    await first.save(a);
    assert.equal(second.sync({key: "arxiv-reading:theme"}), false);
    assert.deepEqual(second.visible(), []);
    assert.equal(second.sync({key}), true);
    assert.equal(second.count.textContent, "(1)");
    assert.deepEqual(second.visible(), [a.id]);
    assert.deepEqual(second.ids(), [a.id]);
    f.values.delete(key);
    assert.equal(second.sync({key}), true);
    assert.equal(second.empty.hidden, false);
    assert.deepEqual(second.ids(), []);
    await first.save(b);
    second.sync({key});
    f.values.clear();
    second.sync({key: null});
    assert.deepEqual(second.visible(), []);
    assert.equal(f.values.has(key), false);
});

test("concurrent operations use the same Web Lock", async () => {
    const f = fixture([], {locks: true}), first = f.tab(), second = f.tab();
    await Promise.all([first.save(a), second.save(b)]);
    assert.deepEqual(f.ids(), [a.id, b.id]);
    await Promise.all([first.remove(a), second.save(c)]);
    assert.deepEqual(f.ids(), [b.id, c.id]);
    assert.equal(f.requests, 4);
});

test("storage read denied at startup still supports in-tab edits", async () => {
    const f = fixture([a]);
    f.denyReads();
    const first = f.tab();
    await first.save(b);
    await first.save(c);
    await first.remove(b);
    assert.deepEqual(first.visible(), [c.id]);
    assert.deepEqual(f.ids(), [a.id]);
});

test("write failure retains subsequent edits in memory", async () => {
    const f = fixture([a]), first = f.tab();
    f.denyWrites();
    await first.save(b);
    await first.save(c);
    await first.remove(a);
    assert.deepEqual(first.ids(), [b.id, c.id]);
    assert.deepEqual(f.ids(), [a.id]);
    assert.equal(first.sync({key}), false);
});

test("malformed data is not overwritten; valid legacy records retain order", async () => {
    const f = fixture([a, null, {id: "<bad>"}, b]), first = f.tab();
    assert.deepEqual(first.visible(), [b.id, a.id]);
    await first.save(c);
    assert.deepEqual(f.ids(), [a.id, b.id, c.id]);
    f.values.set(key, "{broken");
    const second = f.tab();
    await second.save(a);
    assert.deepEqual(second.ids(), [a.id]);
    assert.equal(f.values.get(key), "{broken");
});
