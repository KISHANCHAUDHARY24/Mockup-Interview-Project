// Runs the user's code. Our server never does. Python, JavaScript, PHP and SQL run in the user's own browser.
// Browsers can't run Java, C, C++ and C#, so that code goes from here to Compiler Explorer (godbolt.org), a free
// public service that compiles and runs it. See runRemote() and mock/coding_languages.py.
//
// In the browser the code runs in a worker (so an endless loop can't freeze the page) inside a hidden, sandboxed iframe:
// - the sandbox has its own empty origin: no access to this page, its cookies or its storage
// - its security policy blocks the network; only the scripts of Python, PHP or SQL may come from the CDN
// A sandbox can't use the browser's cache, so this page downloads the large files and hands them over.
// That makes a restart after an endless loop fast.
const CodeRunner = (() => {
    const RUN_LIMIT_MS = 5000;
    const LOAD_LIMIT_MS = 60000;
    const REMOTE_LIMIT_MS = 45000;      // the service stops a program itself after 20 seconds
    const REMOTE_URL = 'https://godbolt.org/api/';
    const TEXT_LIMIT = 5000;            // characters of a message or of printed text
    const TOO_LONG = 'Stopped: your code ran for too long. Look for a loop that never ends.';
    const URLS = {      // fixed versions
        pyodide: 'https://cdn.jsdelivr.net/pyodide/v314.0.8/full/',
        php: 'https://cdn.jsdelivr.net/npm/php-wasm@0.2.0/',
        sql: 'https://cdn.jsdelivr.net/npm/sql.js@1.17.0/dist/',
    };
    const CDN = { python: URLS.pyodide, php: URLS.php, sql: URLS.sql, javascript: '' };
    const FILES = {
        python: ['pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json'],
        php: ['1b0372a2c42bfce11af8ba65b5cf84b7ef4c15ee.wasm'],     // the file that php8.3-web.mjs asks for
        sql: ['sql-wasm.wasm'],
        javascript: [],
    };

    let current = null;     // {language, frame, ready: Promise, onMessage}
    let workerSource = null;
    const downloads = {};   // language -> Promise of {file name: ArrayBuffer}

    function page(language) {
        const cdn = CDN[language];
        const policy = `default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' ${cdn}; worker-src data:; `
            + "connect-src 'none'";
        const type = language === 'python' || language === 'php' ? 'module' : 'classic';
        return `<!DOCTYPE html><meta http-equiv="Content-Security-Policy" content="${policy}"><script>
            let worker;
            addEventListener('message', event => {
                if (event.source !== parent) return;
                if (worker) { worker.postMessage(event.data); return; }
                // Not a blob: address, because Chrome starts no module worker from one inside a sandbox.
                worker = new Worker('data:text/javascript;charset=utf-8,' + encodeURIComponent(event.data), { type: '${type}' });
                worker.onmessage = message => parent.postMessage(message.data, '*');
                worker.onerror = error => parent.postMessage({ type: 'crashed', message: error.message || '' }, '*');
                parent.postMessage({ type: 'started' }, '*');
            });
            parent.postMessage({ type: 'open' }, '*');
        <\/script>`;
    }

    async function getWorkerSource() {
        if (!workerSource) {
            const response = await fetch(document.body.dataset.codeWorkerUrl);
            if (!response.ok) throw new Error('worker file');
            workerSource = await response.text();
        }
        return workerSource;
    }

    function download(language) {
        downloads[language] = downloads[language] || Promise.all(FILES[language].map(async name => {
            const response = await fetch(CDN[language] + name);
            if (!response.ok) throw new Error(name);
            return [name, await response.arrayBuffer()];
        })).then(Object.fromEntries).catch(error => {
            delete downloads[language];     // try again next time
            throw error;
        });
        return downloads[language];
    }

    // --- Programs written by coding_languages.py: PHP in the browser, the others on the service ---

    const isRemote = job => Boolean(job.program && job.program.compiler);
    const cut = text => text.length > TEXT_LIMIT ? `${text.slice(0, TEXT_LIMIT)}… (cut off)` : text;

    function same(a, b) {
        if (Array.isArray(a) && Array.isArray(b)) return a.length === b.length && a.every((item, i) => same(item, b[i]));
        return a === b;
    }

    // The whole program for these tests. `mark` starts the lines of the test program in the output.
    function build(language, job, mark) {
        const { before, after, calls } = job.program;
        let code = job.code;
        if (language === 'java') code = code.replace(/\bpublic(\s+(?:final\s+)?class\s)/g, '      $1');    // the file has another name
        if (language === 'php') {
            code = code.replace(/\?>\s*$/, '');
            if (!/^\s*<\?php\b/.test(code)) code = `<?php ${code}`;
        }
        const tail = after.replace('@@CALLS@@', () => calls.slice(0, job.tests.length).join('\n'));
        return `${before}${code}${tail}`.replaceAll('@@MARK@@', mark);
    }

    // Splits the output into {results, message}. `message` is empty if every test finished.
    function read(output, mark, job) {
        const results = [];
        let index = -1, printed = '', message = '';
        const [start, ...parts] = `\n${output}`.split(`\n${mark}`);
        for (const part of parts) {
            const kind = part[0], text = part.slice(1);
            if (kind === 'B') {
                index = parseInt(text, 10);
                printed = text.slice(text.indexOf('\n') + 1);
            } else if (kind === 'T') {
                message = TOO_LONG;
            } else if (job.tests[index] && (kind === 'R' || kind === 'E')) {
                const shared = { index, output: cut(printed), actual: '', error: '', ok: false };
                try {
                    const value = kind === 'R' ? JSON.parse(text) : null;
                    results[index] = kind === 'R'
                        ? { ...shared, ok: same(value, job.tests[index].expected), actual: cut(JSON.stringify(value)) }
                        : { ...shared, error: cut(text.trim()) };
                } catch (error) {       // for example a number that JSON does not know, such as NaN
                    results[index] = { ...shared, actual: cut(text.trim()) };
                }
                printed = '';
            }
        }
        const finished = results.filter(Boolean).length === job.tests.length;
        return { results, message: finished ? '' : message || cut((printed || start).trim()) || 'Your code stopped before all tests were finished.' };
    }

    const newMark = () => `#${crypto.getRandomValues(new Uint32Array(2)).join('-')}#`;

    const lines = items => (items || []).map(item => item.text).join('\n').replace(/\x1b\[[0-9;]*[A-Za-z]/g, '').replaceAll('<source>', 'your code').trim();

    async function ask(path, options) {
        const response = await fetch(REMOTE_URL + path, { ...options, headers: { Accept: 'application/json', 'Content-Type': 'application/json' } });
        if (!response.ok) throw Object.assign(new Error('remote'), { status: response.status });
        return response.json();
    }

    const replacements = {};    // compiler that is gone -> the newest similar one
    let remote = null;          // the request that is running

    async function compile(compiler, source, signal) {
        const send = async id => {
            const reply = await ask(`compiler/${id}/compile`, { method: 'POST', signal, credentials: 'omit', body: JSON.stringify({
                source, allowStoreCodeDebug: false,
                options: { userArguments: compiler.options, compilerOptions: { executorRequest: true }, filters: { execute: true } },
            }) });
            // The service answers like this, with status 200, for a compiler that it does not have.
            if (!reply.buildResult && /not found/i.test(lines(reply.stderr))) throw Object.assign(new Error('remote'), { status: 404 });
            return reply;
        };
        try {
            return await send(replacements[compiler.id] || compiler.id);
        } catch (error) {
            if (error.status !== 404 || replacements[compiler.id]) throw error;
            const all = await ask(`compilers/${encodeURIComponent(compiler.list)}?fields=id,supportsExecute`, { signal, credentials: 'omit' });
            const number = id => Number(id.replace(/\D/g, ''));
            const [newest] = all.filter(item => item.supportsExecute && new RegExp(compiler.like).test(item.id))
                .map(item => item.id).sort((a, b) => number(b) - number(a));
            if (!newest) throw error;
            replacements[compiler.id] = newest;
            return send(newest);
        }
    }

    async function runRemote(language, job) {
        stop();
        const mark = newMark();
        const request = new AbortController();
        remote = request;
        const limit = setTimeout(() => request.abort('late'), REMOTE_LIMIT_MS);
        try {
            const reply = await compile(job.program.compiler, build(language, job, mark), request.signal);
            if (!reply.didExecute) {
                const built = reply.buildResult || {};
                const details = [lines(built.stderr), lines(built.stdout)].filter(Boolean).join('\n') || lines(reply.stderr);
                if (!details || details === 'Build failed') throw new Error('remote');      // not the user's mistake
                const missing = new RegExp(`\\b${job.name}\\s*\\(`).test(job.code) ? '' : `The function ${job.name} was not found. Keep its name from the starter code.\n\n`;
                return { results: [], message: missing + cut(details), stopped: false };
            }
            const outcome = read(lines(reply.stdout), mark, job);
            const problems = lines(reply.stderr);
            if (outcome.message && reply.timedOut) outcome.message = TOO_LONG;
            else if (outcome.message && outcome.message !== TOO_LONG && problems) outcome.message = cut(problems);
            return { ...outcome, stopped: false };
        } catch (error) {
            if (request.signal.aborted && request.signal.reason !== 'late') return { results: [], message: '', stopped: true };
            throw new Error('remote');
        } finally {
            clearTimeout(limit);
            if (remote === request) remote = null;
        }
    }

    // Removing the page also ends its worker, even in the middle of an endless loop.
    function stop() {
        if (remote) remote.abort('stopped');
        if (!current) return;
        current.frame.remove();
        const { cancel } = current;
        current = null;
        cancel();
    }

    window.addEventListener('message', event => {
        if (current && event.source === current.frame.contentWindow && event.data) current.onMessage(event.data);
    });

    // Gets a language ready. Resolves when code can run and rejects if its files can't be loaded.
    function load(language) {
        if (current && current.language === language) return current.ready;
        stop();
        const frame = document.createElement('iframe');
        frame.hidden = true;
        frame.title = 'Code runner';
        frame.setAttribute('sandbox', 'allow-scripts');
        const runner = { language, frame, onMessage: () => {}, cancel: () => {} };
        current = runner;
        runner.ready = new Promise((resolve, reject) => {
            const fail = () => {
                clearTimeout(limit);
                reject(new Error('load'));
                if (current === runner) stop();
            };
            const limit = setTimeout(fail, LOAD_LIMIT_MS);
            const send = data => frame.contentWindow.postMessage(data, '*');
            runner.send = send;
            runner.cancel = () => { clearTimeout(limit); reject(new Error('cancelled')); };
            runner.onMessage = async ({ type }) => {
                if (type === 'open') getWorkerSource().then(source => { if (current === runner) send(source); }, fail);
                else if (type === 'started') download(language).then(files => { if (current === runner) send({ type: 'load', language, urls: URLS, files }); }, fail);
                else if (type === 'ready') { clearTimeout(limit); resolve(runner); }
                else if (type === 'failed' || type === 'crashed') fail();
            };
        });
        runner.ready.catch(() => {});       // also handled by whoever waits for it
        frame.srcdoc = page(language);
        document.body.appendChild(frame);
        return runner.ready;
    }

    // Runs the tests. Resolves with {results: [one per finished test], message, stopped}.
    async function run(language, job) {
        if (isRemote(job)) return runRemote(language, job);
        const mark = newMark();
        if (job.program) job = { ...job, code: build(language, job, mark) };
        const runner = await load(language);
        return new Promise(resolve => {
            const results = [];
            let message = '';
            const finish = stopped => {
                clearTimeout(limit);
                runner.onMessage = () => {};
                runner.cancel = () => {};
                resolve({ results, message, stopped });
            };
            const limit = setTimeout(() => {
                message = `Stopped: your code ran for more than ${RUN_LIMIT_MS / 1000} seconds. Look for a loop that never ends.`;
                finish(true);
                if (current === runner) stop();
                load(language).catch(() => {});     // a fresh one for the next run
            }, RUN_LIMIT_MS);
            runner.cancel = () => finish(true);
            runner.onMessage = data => {
                if (data.type === 'test' && Number.isInteger(data.index) && job.tests[data.index]) results[data.index] = data;
                else if (data.type === 'broken') message = String(data.message);
                else if (data.type === 'output') {
                    const outcome = read(String(data.text), mark, job);
                    results.push(...outcome.results);
                    message = outcome.message;
                }
                else if (data.type === 'done') finish(false);
                else if (data.type === 'crashed') {
                    message = `Your code stopped the program. ${data.message || ''}`;
                    finish(true);
                    if (current === runner) stop();
                }
            };
            runner.send({ type: 'run', ...job, program: undefined });
        });
    }

    return { load, run, stop };
})();
