// Python completions for the editor, entirely in the browser: Pyodide (Python
// in WebAssembly) + Jedi from the jsDelivr CDN, running static/completion.py.
// The first visit downloads ~8 MB in the background; the browser caches it.
const PYODIDE = 'https://cdn.jsdelivr.net/pyodide/v0.27.7/full/';
importScripts(PYODIDE + 'pyodide.js');

const ready = (async () => {
    const py = await loadPyodide({ indexURL: PYODIDE });
    await py.loadPackage('jedi');
    const src = await (await fetch(new URL('completion.py', self.location))).text();
    py.runPython(src);
    const handle = py.globals.get('handle');
    handle(JSON.stringify({ kind: 'complete', code: 'math.', line: 1, column: 5 }));  // warm up stubs
    return handle;
})();

// One Python thread: if requests arrive faster than Jedi answers, only the
// newest of each kind is worth running; older ones get null at once.
const pending = new Map();  // kind -> latest request
let busy = false;

self.onmessage = (e) => {
    const old = pending.get(e.data.kind);
    if (old) self.postMessage({ id: old.id, result: null });
    pending.set(e.data.kind, e.data);
    pump();
};

async function pump() {
    if (busy) return;
    busy = true;
    try {
        const handle = await ready;
        while (pending.size) {
            const [kind, req] = pending.entries().next().value;
            pending.delete(kind);
            let result = null;
            try {
                result = JSON.parse(handle(JSON.stringify(req)));
            } catch (err) { /* keep going */ }
            self.postMessage({ id: req.id, result });
        }
    } catch (err) {
        // Pyodide failed to load (offline, CDN blocked): answer everything with null.
        for (const req of pending.values()) self.postMessage({ id: req.id, result: null });
        pending.clear();
    } finally {
        busy = false;
    }
}
