// Runs the user's code against the tests, in a worker inside the locked page made by code-runner.js.
// It only gets the code, the tests, the CDN addresses and the files downloaded from there. It works as a classic worker (JavaScript, SQL)
// and as a module worker, which Pyodide and PHP need.
//
// In:  {type: 'load', language, urls, files} then {type: 'run', code, name, tables, tests}
// Out: 'ready' | 'failed', then for a run: 'broken' (the code can't start), one 'test' per test, or for PHP
//      the whole 'output', then 'done'
(() => {
    const OUTPUT_LIMIT = 5000;      // characters of printed text per test
    const VALUE_LIMIT = 1000;       // characters of a shown result
    const ROW_LIMIT = 10000;        // rows of an SQL result
    const post = self.postMessage.bind(self);
    let runTests = null;

    const cut = (text, limit) => text.length > limit ? `${text.slice(0, limit)}… (cut off)` : text;

    function show(value) {
        let text;
        try { text = JSON.stringify(value); } catch (error) { /* for example a circle of references */ }
        return cut(text === undefined ? String(value) : text, VALUE_LIMIT);
    }

    function same(a, b) {
        if (Array.isArray(a) && Array.isArray(b)) return a.length === b.length && a.every((item, i) => same(item, b[i]));
        return a === b;
    }

    // The security policy of the page already blocks the network. This gives a clear message.
    function blockNetwork() {
        const blocked = () => { throw new Error('The network is switched off in this exercise.'); };
        ['fetch', 'XMLHttpRequest', 'WebSocket', 'EventSource', 'WebTransport', 'importScripts', 'Worker', 'indexedDB',
         'caches', 'BroadcastChannel'].forEach(name => {
            try { Object.defineProperty(self, name, { value: blocked, writable: false, configurable: false }); } catch (error) { /* not in this browser */ }
        });
    }

    // --- JavaScript ---

    function javascriptRunner() {
        return async ({ code, name, tests }) => {
            let printed = '';
            const print = (...items) => {
                if (printed.length <= OUTPUT_LIMIT) printed += items.map(item => typeof item === 'string' ? item : show(item)).join(' ') + '\n';
            };
            ['log', 'info', 'warn', 'error', 'debug'].forEach(level => { console[level] = print; });
            let solve;
            try {
                solve = new Function(`${code}\n;return typeof ${name} === 'function' ? ${name} : null;`)();
            } catch (error) {
                return post({ type: 'broken', message: String(error) });
            }
            if (!solve) return post({ type: 'broken', message: `The function ${name} was not found. Keep its name from the starter code.` });
            for (const [index, test] of tests.entries()) {
                printed = '';
                let result = null, error = '';
                try { result = await solve(...structuredClone(test.input)); } catch (problem) { error = String(problem); }
                post({ type: 'test', index, ok: !error && same(result, test.expected), actual: error ? '' : show(result),
                       error: cut(error, VALUE_LIMIT), output: cut(printed, OUTPUT_LIMIT) });
            }
        };
    }

    // --- Python ---

    const PYTHON_HELPERS = `
import contextlib, json, traceback

class Printed:
    def __init__(self):
        self.text = ''
    def write(self, text):
        if len(self.text) <= ${OUTPUT_LIMIT}:
            self.text += text
        return len(text)
    def flush(self):
        pass

def explain(error):
    report = traceback.TracebackException.from_exception(error)
    report.stack = traceback.StackSummary.from_list([f for f in report.stack if f.filename == 'your code'][-3:])
    report.__context__ = report.__cause__ = None
    return ''.join(report.format()).strip()

def start(code):
    space = {'__name__': 'solution'}
    try:
        with contextlib.redirect_stdout(Printed()), contextlib.redirect_stderr(Printed()):
            exec(compile(code, 'your code', 'exec'), space)
    except BaseException as error:
        return None, explain(error)
    return space, ''

def run(space, name, args):
    out = Printed()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            result = space[name](*json.loads(args))
    except BaseException as error:
        return json.dumps({'error': explain(error), 'output': out.text})
    try:
        value = json.dumps(result, allow_nan=False)
    except (TypeError, ValueError, RecursionError):
        return json.dumps({'text': repr(result)[:${VALUE_LIMIT}], 'output': out.text})
    return json.dumps({'value': value, 'text': repr(result)[:${VALUE_LIMIT}], 'output': out.text})
`;

    async function pythonRunner(urls, files) {
        // Pyodide asks for its files with fetch. They are already here, and the network is closed.
        self.fetch = async request => {
            const name = String(request.url || request).split('/').pop();
            if (!files[name]) throw new Error(`No such file: ${name}`);
            return new Response(files[name], { headers: { 'Content-Type': name.endsWith('.wasm') ? 'application/wasm' : 'application/octet-stream' } });
        };
        const { loadPyodide } = await import(`${urls.pyodide}pyodide.mjs`);
        const pyodide = await loadPyodide({ indexURL: urls.pyodide });
        const helpers = pyodide.toPy({});
        pyodide.runPython(PYTHON_HELPERS, { globals: helpers });
        const start = helpers.get('start'), run = helpers.get('run');
        return async ({ code, name, tests }) => {
            const [space, message] = start(code);
            if (!space) return post({ type: 'broken', message: cut(message, OUTPUT_LIMIT) });
            const solve = space.get(name);
            if (typeof solve !== 'function') return post({ type: 'broken', message: `The function ${name} was not found. Keep its name from the starter code.` });
            for (const [index, test] of tests.entries()) {
                const reply = JSON.parse(run(space, name, JSON.stringify(test.input)));
                post({ type: 'test', index, ok: reply.value !== undefined && same(JSON.parse(reply.value), test.expected),
                       actual: reply.text || '', error: cut(reply.error || '', VALUE_LIMIT), output: cut(reply.output, OUTPUT_LIMIT) });
            }
        };
    }

    // --- PHP ---

    // The code already has the calls of the tests in it (see build() in code-runner.js). Only its output matters.
    async function phpRunner(urls, files) {
        self.fetch = async request => {
            const name = String(request.url || request).split('/').pop();
            if (!files[name]) throw new Error(`No such file: ${name}`);
            return new Response(files[name], { headers: { 'Content-Type': 'application/wasm' } });
        };
        self.window = self;             // the package is made for a page, but works in a worker
        self.document = { currentScript: null };
        const { default: start } = await import(`${urls.php}php8.3-web.mjs`);
        let bytes = [];
        const keep = byte => { if (byte !== null && bytes.length < 1000000) bytes.push(byte); };
        const php = await start({
            stdin: () => null, stdout: keep, stderr: keep, onRefresh: new Set(), shared: {},
            locateFile: path => path === 'libxml2.so' ? 'data:,' : urls.php + path,
        });
        const call = (name, types = [], values = []) => php.ccall(name, 'number', types, values, { async: true });
        await call('pib_storage_init');
        php.FS.writeFile('/php.ini', '\n');
        await call('pib_init', ['string'], ['embed']);
        return async ({ code }) => {
            await call('pib_refresh');      // forgets the functions of the last run
            bytes = [];
            await call('pib_run', ['string'], [`?>${code}`]);
            await call('pib_flush');
            const text = new TextDecoder().decode(new Uint8Array(bytes));
            post({ type: 'output', text: text.replaceAll('php-wasm run script', 'your code') });
        };
    }

    // --- SQL ---

    async function sqlRunner(urls, files) {
        importScripts(`${urls.sql}sql-wasm.js`);
        const SQL = await self.initSqlJs({ wasmBinary: files['sql-wasm.wasm'] });
        const query = (db, code) => {
            let rows = null;
            for (const statement of db.iterateStatements(code)) {
                if (!statement.getColumnNames().length) { statement.step(); continue; }
                rows = [];
                while (statement.step()) {
                    if (rows.length >= ROW_LIMIT) throw new Error(`Your query returns more than ${ROW_LIMIT} rows.`);
                    rows.push(statement.get());
                }
            }
            if (!rows) throw new Error('There is no query that returns rows. Write a SELECT.');
            return rows;
        };
        return async ({ code, tables, tests }) => {
            for (const [index, test] of tests.entries()) {
                const db = new SQL.Database();
                let rows = [], error = '';
                try {
                    Object.entries(tables).forEach(([table, columns]) => {
                        db.run(`CREATE TABLE ${table} (${columns.join(', ')})`);
                        test.input[table].forEach(row => db.run(`INSERT INTO ${table} VALUES (${row.map(() => '?').join(', ')})`, row));
                    });
                    rows = query(db, code);
                } catch (problem) {
                    error = String(problem.message || problem);
                }
                db.close();
                post({ type: 'test', index, ok: !error && same(rows, test.expected), rows: rows.slice(0, 50),
                       actual: '', error: cut(error, VALUE_LIMIT), output: '' });
            }
        };
    }

    self.onmessage = async ({ data }) => {
        if (data.type === 'load') {
            try {
                runTests = data.language === 'python' ? await pythonRunner(data.urls, data.files)
                    : data.language === 'php' ? await phpRunner(data.urls, data.files)
                    : data.language === 'sql' ? await sqlRunner(data.urls, data.files) : javascriptRunner();
                blockNetwork();
                post({ type: 'ready' });
            } catch (error) {
                post({ type: 'failed', message: String(error) });
            }
        } else if (data.type === 'run') {
            try {
                await runTests(data);
            } catch (error) {
                post({ type: 'broken', message: cut(String(error), VALUE_LIMIT) });
            }
            post({ type: 'done' });
        }
    };
})();
