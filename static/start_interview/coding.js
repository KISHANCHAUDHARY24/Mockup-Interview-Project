// The coding round's screen: the task, the editor, the results and the draft. interview.js decides when it is
// shown and sends the answer. All text from the task, the code and its output is written with textContent.
const Coding = (() => {
    const $ = id => document.getElementById(id);
    const DRAFT_KEY = 'coding-draft';
    const NAMES = { python: 'Python', javascript: 'JavaScript', sql: 'SQL', java: 'Java', c: 'C', cpp: 'C++', csharp: 'C#', php: 'PHP' };
    const MODES = { python: 'text/x-python', javascript: 'text/javascript', sql: 'text/x-sqlite', java: 'text/x-java', c: 'text/x-csrc',
                    cpp: 'text/x-c++src', csharp: 'text/x-csharp', php: 'text/x-php' };
    const CDN = 'https://cdn.jsdelivr.net/npm/codemirror@5.65.21/';
    const EDITOR_CSS = ['lib/codemirror.css', 'sha384-bsaAhvdduZPAwUb7RRLRvDgtEtOsggrgjkr/EjPO1i/vdoi+DmdLaG79UOt6M5hD'];
    const EDITOR_CORE = ['lib/codemirror.js', 'sha384-YbR2n4zUtdAz2YuqQsJFpjrgTl5SPEm0NG+y8/y3R63tAWTA3O7TOyIWyYYcqUqU'];
    const EDITOR_PARTS = [
        ['mode/python/python.js', 'sha384-HcVkwdWB4VAA451RvHXtgHgKx0HvmXKY5p1sOBHIK1IpkZJ4CnOzGULahXqEzcGX'],
        ['mode/javascript/javascript.js', 'sha384-UEBcG5Bts/NmkO8UcF+Jq5qLb7Z1SVsz66bvds73oF8/I6p33YGu3l9bgAs27nNj'],
        ['mode/clike/clike.js', 'sha384-6meNTZKLR14cC16lK6iD1zsoxAMJ0H5zWwlpcY67QZw1kMCK7ALE1ER8gGhbjx/K'],
        ['mode/php/php.js', 'sha384-w5q5OA1HIpfybIqKn0p1+67Fxbz2cacujxkm2gV7UWZ5TyrdC5nwnV7LuCYt90uR'],
        ['mode/sql/sql.js', 'sha384-oqCIhoeNJj0HTSbyTl4cpopdmRh4LFr6uJqhAPKqxJxtbzq+9N141vRMAuu2JkzS'],
        ['addon/edit/matchbrackets.js', 'sha384-BR0XTjTC3KMLHwZITuYVfySwKtsCtaKjnWj5Rk0rSQRWxnq1kO82+K8EKFmw/sW5'],
        ['addon/edit/closebrackets.js', 'sha384-pF/JiVjqZ1pMXmw6/3YCvu7PgYNcVJTxusZ7AuvTvSFR9iw74b85dWF5WYXeQ5t5'],
    ];

    let problem = null;
    let language = '';
    let codes = {};             // language -> the code written so far
    let deadline = 0;
    let editor = null;          // CodeMirror, or null while the plain text box is used
    let busy = false;           // the answer is being sent
    let running = false;
    let warned = false;         // told that nothing was written
    let loadingClock = null;

    function el(tag, className, text, children = []) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        node.append(...children.filter(Boolean));
        return node;
    }

    // --- Draft: a refresh must not lose the code or give more time ---

    function readDraft() {
        try {
            const draft = JSON.parse(sessionStorage.getItem(DRAFT_KEY));
            return draft && draft.id === problem.draft ? draft : {};
        } catch (error) {
            return {};
        }
    }

    function saveDraft() {
        if (!problem) return;
        codes[language] = getCode();
        try {
            sessionStorage.setItem(DRAFT_KEY, JSON.stringify({ id: problem.draft, language, codes, deadline }));
        } catch (error) { /* storage is full or switched off: only the draft is lost */ }
    }

    // --- Editor ---

    function getCode() {
        return editor ? editor.getValue() : $('code').value;
    }

    function setCode(text) {
        if (editor) {
            editor.setValue(text);
            editor.clearHistory();
        } else {
            $('code').value = text;
        }
    }

    function loadFile([path, integrity]) {
        return new Promise((resolve, reject) => {
            const isCss = path.endsWith('.css');
            const node = document.createElement(isCss ? 'link' : 'script');
            if (isCss) node.rel = 'stylesheet';
            node[isCss ? 'href' : 'src'] = CDN + path;
            node.integrity = integrity;
            node.crossOrigin = 'anonymous';
            node.onload = resolve;
            node.onerror = () => reject(new Error(path));
            document.head.appendChild(node);
        });
    }

    // Tab indents. Esc gives Tab its normal job back until the editor loses focus, so nobody gets stuck.
    const KEYS = {
        Tab: cm => cm.somethingSelected() ? cm.indentSelection('add') : cm.execCommand('insertSoftTab'),
        'Shift-Tab': 'indentLess',
        Esc: cm => { cm.setOption('extraKeys', { ...KEYS, Tab: false, 'Shift-Tab': false }); announceKeys('Tab now leaves the editor.'); },
        'Ctrl-Enter': () => run(),
        'Cmd-Enter': () => run(),
    };

    function announceKeys(text) {
        $('announcer').textContent = text;
    }

    let editorFiles = null;
    async function startEditor() {
        try {
            editorFiles = editorFiles || Promise.all([loadFile(EDITOR_CSS), loadFile(EDITOR_CORE)])
                .then(() => Promise.all(EDITOR_PARTS.map(loadFile)));
            await editorFiles;
        } catch (error) {
            editorFiles = null;
            return;                 // the plain text box still works
        }
        if (!problem || editor) return;
        const hadFocus = document.activeElement === $('code');
        editor = CodeMirror.fromTextArea($('code'), {
            lineNumbers: true, matchBrackets: true, autoCloseBrackets: true, extraKeys: KEYS, readOnly: busy,
        });
        editor.getInputField().setAttribute('aria-label', 'Code editor');
        editor.getInputField().setAttribute('aria-describedby', 'editor-note');
        editor.on('change', saveDraft);
        editor.on('blur', () => editor && editor.setOption('extraKeys', KEYS));
        setEditorLanguage();
        $('editor-note').hidden = false;
        if (hadFocus) editor.focus();
    }

    function setEditorLanguage() {
        if (!editor) return;
        const indent = language === 'javascript' || language === 'sql' ? 2 : 4;
        editor.setOption('mode', MODES[language]);
        editor.setOption('indentUnit', indent);
        editor.setOption('tabSize', indent);
    }

    const languageInfo = () => problem.languages.find(item => item.key === language);
    const isRemote = () => Boolean(languageInfo().program && languageInfo().program.compiler);

    function changeLanguage(next) {
        codes[language] = getCode();
        language = next;
        setCode(codes[language] ?? languageInfo().starter);
        setEditorLanguage();
        saveDraft();
        $('results').replaceChildren();
        warned = false;
        prepare();
    }

    // --- The task ---

    const rowsText = rows => rows.length ? rows.map(row => row.map(value => value ?? 'NULL').join(' | ')).join('\n') : '(no rows)';

    function inputText(test) {
        if (language === 'sql') {
            return Object.entries(test.input).map(([table, rows]) => `${table}:\n${rowsText(rows)}`).join('\n\n');
        }
        return problem.params.map((name, i) => `${name} = ${JSON.stringify(test.input[i])}`).join('\n');
    }

    const expectedText = test => language === 'sql' ? rowsText(test.expected) : JSON.stringify(test.expected);

    function field(label, text) {
        return el('div', 'test-field', undefined, [el('span', 'test-label', label), el('pre', '', text)]);
    }

    function showProblem() {
        const tables = Object.entries(problem.tables);
        $('problem').replaceChildren(...[
            el('h2', 'problem-title', undefined, [
                document.createTextNode(problem.title), el('span', 'problem-level', problem.difficulty)]),
            ...problem.description.map(text => el('p', '', text)),
            tables.length ? el('h3', '', 'Tables') : null,
            ...tables.map(([name, columns]) => el('pre', '', `${name}(${columns.join(', ')})`)),
            ...problem.tests.filter(test => test.visible).flatMap((test, i) => [
                el('h3', '', `Example ${i + 1}`), field('Input', inputText(test)), field('Result', expectedText(test))]),
            el('h3', '', 'Good to know'),
            el('ul', '', undefined, problem.limits.map(text => el('li', '', text))),
        ].filter(Boolean));
    }

    // --- Running ---

    function status(text) {
        clearInterval(loadingClock);
        $('run-status').textContent = text;
    }

    // Loads the language's tools ahead of the first run and shows how long it takes.
    async function prepare() {
        const wanted = language;
        const start = Date.now();
        clearInterval(loadingClock);
        if (isRemote()) {       // nothing to load here
            CodeRunner.stop();
            status(`${NAMES[wanted]} does not run in browsers. When you run or submit, your code is sent to Compiler Explorer (godbolt.org), a free outside service.`);
            return;
        }
        if (wanted !== 'javascript') {
            const tick = () => { $('run-status').textContent = `Loading ${NAMES[wanted]}… ${Math.round((Date.now() - start) / 1000)} s. You can already write code.`; };
            tick();
            loadingClock = setInterval(tick, 1000);
        } else {
            status('');
        }
        try {
            await CodeRunner.load(wanted);
            if (problem && language === wanted && !running && !busy) status(wanted === 'javascript' ? '' : `${NAMES[wanted]} is ready.`);
        } catch (error) {
            if (problem && language === wanted && error.message !== 'cancelled' && !running && !busy) status(cannotLoad());
        }
    }

    const cannotLoad = () => isRemote()
        ? `The outside service did not answer, so your ${NAMES[language]} tests can't run. Press Run to try again, or submit: your code will still be reviewed.`
        : `${NAMES[language]} could not be loaded, so tests can't run. Press Run to try again, or submit: your code will still be reviewed.`;

    const job = tests => ({ code: getCode(), name: languageInfo().function, tables: problem.tables, tests, program: languageInfo().program });

    function showResults(tests, outcome) {
        const items = tests.map((test, i) => {
            const result = outcome.results[i];
            const passed = Boolean(result && result.ok);
            const actual = result && (language === 'sql' ? rowsText(result.rows || []) : result.actual);
            return el('li', `test ${passed ? 'test-passed' : 'test-failed'}`, undefined, [
                el('h3', '', `${passed ? '✓' : '✗'} Test ${i + 1}: ${passed ? 'passed' : result ? 'failed' : 'did not finish'}`),
                field('Input', inputText(test)), field('Expected', expectedText(test)),
                result ? field(result.error ? 'Error' : 'Your result', result.error || actual) : null,
                result && result.output ? field('Printed', result.output) : null,
            ]);
        });
        $('results').replaceChildren(...[
            outcome.message ? el('pre', 'run-message', outcome.message) : null,
            outcome.message && !outcome.results.length ? null : el('ol', 'test-list', undefined, items),
        ].filter(Boolean));
    }

    async function run() {
        if (running || busy || !problem) return;
        const asked = problem;
        running = true;
        $('run-code').disabled = $('language').disabled = true;
        const tests = problem.tests.filter(test => test.visible);
        try {
            clearInterval(loadingClock);
            $('run-status').textContent = isRemote() ? 'Building and running your code. This takes a few seconds…' : 'Running your code…';
            const outcome = await CodeRunner.run(language, job(tests));
            if (asked === problem && !busy) {
                showResults(tests, outcome);
                const passed = tests.filter((_, i) => outcome.results[i] && outcome.results[i].ok).length;
                status(outcome.message ? 'Your code could not finish. See the message below.' : `${passed} of ${tests.length} example tests passed.`);
            }
        } catch (error) {
            if (asked === problem && !busy) status(cannotLoad());
        }
        running = false;
        $('run-code').disabled = $('language').disabled = busy;
    }

    // --- Used by interview.js ---

    function open(coding) {
        problem = coding;
        const draft = readDraft();
        const known = problem.languages.map(item => item.key);
        language = known.includes(draft.language) ? draft.language : known[0];
        codes = draft.codes || {};
        deadline = draft.deadline || 0;
        warned = busy = running = false;
        $('language').replaceChildren(...problem.languages.map(item => new Option(item.label, item.key)));
        $('language').value = language;
        $('language').disabled = $('run-code').disabled = false;
        $('results').replaceChildren();
        setCode(codes[language] ?? languageInfo().starter);
        setEditorLanguage();
        showProblem();
    }

    // The question is on screen: load the tools.
    function start() {
        startEditor().then(() => editor && editor.refresh());
        prepare();
    }

    function close() {
        problem = null;
        clearInterval(loadingClock);
        CodeRunner.stop();
        if (editor) {
            editor.toTextArea();
            editor = null;
        }
    }

    function secondsLeft(limit) {
        return deadline ? Math.min(limit, Math.max(1, Math.ceil((deadline - Date.now()) / 1000))) : limit;
    }

    function setDeadline(time) {
        deadline = time;
        saveDraft();
    }

    const isChanged = () => Boolean(problem) && getCode().trim() !== languageInfo().starter.trim();

    // A reason not to submit yet, or ''. Unfinished code is fine; unchanged code needs a second press.
    function blocker() {
        const code = getCode();
        if (code.length > problem.max_length) return `Your code is too long (max ${problem.max_length.toLocaleString('en')} characters).`;
        if (!code.trim()) return 'Please write some code first.';
        if (!isChanged() && !warned) {
            warned = true;
            return 'You have not written any code yet. Press Submit again to continue without an answer (0 points).';
        }
        return '';
    }

    function setBusy(value) {
        busy = value;
        $('run-code').disabled = $('language').disabled = value || running;
        if (editor) editor.setOption('readOnly', value);
        $('code').readOnly = value;
    }

    // Runs all tests, also the hidden ones, and returns what to send.
    async function finish() {
        const code = getCode().slice(0, problem.max_length);
        saveDraft();
        if (running) CodeRunner.stop();
        let results = '';
        if (isChanged()) {
            status('Running all tests…');
            try {
                const outcome = await CodeRunner.run(language, job(problem.tests));
                results = problem.tests.map((_, i) => outcome.results[i] && outcome.results[i].ok ? '1' : '0').join('');
                status(`${results.replaceAll('0', '').length} of ${results.length} tests passed. Your interviewer is reading your code…`);
            } catch (error) {
                status('The tests could not run. Your interviewer is reading your code…');
            }
        }
        return { code, language, results };
    }

    function clearDraft() {
        try { sessionStorage.removeItem(DRAFT_KEY); } catch (error) { /* nothing stored */ }
    }

    document.addEventListener('DOMContentLoaded', () => {
        $('run-code').addEventListener('click', run);
        $('language').addEventListener('change', event => changeLanguage(event.target.value));
        $('code').addEventListener('input', saveDraft);
    });

    return { open, start, close, secondsLeft, setDeadline, isChanged, blocker, setBusy, finish, clearDraft,
             focus: () => (editor || $('code')).focus() };
})();
