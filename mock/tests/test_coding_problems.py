import json
import shutil
import sqlite3
import subprocess
import unittest

from django.conf import settings
from django.test import TestCase

from mock.coding import catalog, languages, problems
from mock.interviews import plans

from .support import setUpModule  # noqa: F401  (blocks the real Gemini in this file)


class CodingProblemTests(TestCase):
    def solve(self, problem, arguments):
        """Run a Python or SQL reference solution on one test."""
        if problem.kind == 'code':
            space = {}
            exec(problem.solutions['python'], space)
            return space[problem.function](*json.loads(json.dumps(arguments)))
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        for table, columns in problem.tables.items():
            db.execute(f"CREATE TABLE {table} ({', '.join(columns)})")
            db.executemany(f"INSERT INTO {table} VALUES ({', '.join('?' * len(columns))})", arguments[table])
        return [list(row) for row in db.execute(problem.solutions['sql'])]

    def test_the_set_is_complete(self):
        problems = catalog.PROBLEMS.values()
        self.assertEqual(len(problems), 24)
        for kind, count in (('code', 6), ('sql', 2)):
            for difficulty in ('easy', 'medium', 'hard'):
                found = [p for p in problems if p.kind == kind and p.difficulty == difficulty]
                self.assertEqual(len(found), count, (kind, difficulty))
        for p in problems:
            self.assertTrue(p.title and p.description and p.limits and p.hint and p.visible, p.id)
            self.assertGreaterEqual(len(p.hidden), 3, p.id)
            self.assertEqual(set(p.solutions), set(p.languages) - set(languages.LANGUAGES), p.id)

    def test_python_and_sql_solutions_pass_all_their_tests(self):
        for p in catalog.PROBLEMS.values():
            for arguments, expected in p.tests:
                # Compared as JSON text, as in the browser: True is not 1.
                self.assertEqual(json.dumps(self.solve(p, arguments)), json.dumps(expected), (p.id, arguments))

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_javascript_solutions_pass_all_their_tests(self):
        data = [[p.id, p.solutions['javascript'], problems.function_name(p, 'javascript'), p.tests]
                for p in catalog.CODE_PROBLEMS]
        script = """for (const [id, code, name, tests] of JSON.parse(require('fs').readFileSync(0, 'utf8'))) {
            const solve = new Function(`${code};return ${name}`)();
            for (const [input, expected] of tests) {
                const wanted = JSON.stringify(expected), found = JSON.stringify(solve(...input));
                if (found !== wanted) console.log(id, found, wanted);
            }
        }"""
        done = subprocess.run(['node', '-e', script], input=json.dumps(data), capture_output=True, text=True, timeout=60)
        self.assertEqual((done.stdout, done.stderr, done.returncode), ('', '', 0))

    def test_starter_code_passes_no_problem(self):
        for p in catalog.CODE_PROBLEMS:
            space = {}
            exec(problems.starter_code(p, 'python'), space)
            for arguments, expected in p.tests:
                self.assertNotEqual(space[p.function](*arguments), expected)

    def test_the_browser_never_gets_a_solution_or_the_hint(self):
        for p in catalog.PROBLEMS.values():
            public = problems.public_problem(p)
            text = json.dumps(public)
            self.assertNotIn('solutions', public)
            self.assertNotIn(json.dumps(p.hint)[1:-1], text)
            for language, solution in p.solutions.items():
                starter = problems.starter_code(p, language)
                for line in solution.splitlines():
                    if len(line.strip()) > 12 and line not in starter:
                        self.assertNotIn(json.dumps(line.strip())[1:-1], text, p.id)

    def test_choice_by_track_and_difficulty(self):
        for track in plans.ROLE_TRACKS:
            chosen = [problems.choose(track, 'hard') for _ in range(80)]
            self.assertEqual({p.difficulty for p in chosen}, {'hard'})
            self.assertEqual(any(p.kind == 'sql' for p in chosen), track in ('data_ml', 'backend'), track)

    def test_used_problems_are_avoided_until_all_were_used(self):
        easy = [p.id for p in catalog.CODE_PROBLEMS if p.difficulty == 'easy']
        for _ in range(20):
            self.assertEqual(problems.choose('qa', 'easy', easy[1:]).id, easy[0])
        self.assertIn(problems.choose('qa', 'easy', easy).id, easy)

    def test_first_language_fits_the_track(self):
        problem = catalog.PROBLEMS['busy-times']
        def first(track):
            return problems.public_problem(problem, track)['languages'][0]

        self.assertEqual((first('frontend')['key'], first('frontend')['function']), ('javascript', 'busyTimes'))
        self.assertEqual((first('qa')['key'], first('qa')['function']), ('python', 'busy_times'))


class CodingLanguageTests(TestCase):
    """Java, C, C++, C# and PHP. The generated programs themselves were tried on Compiler Explorer."""

    def test_every_problem_works_in_every_language(self):
        self.assertEqual(set(languages.SIGNATURES), {p.id for p in catalog.CODE_PROBLEMS})
        for p in catalog.CODE_PROBLEMS:
            offered = {item['key']: item for item in problems.public_problem(p)['languages']}
            self.assertEqual(set(offered), {'python', 'javascript', *languages.LANGUAGES})
            for key in languages.LANGUAGES:
                item = offered[key]
                self.assertIn(item['function'] + '(', item['starter'])
                self.assertEqual(len(item['program']['calls']), len(p.tests))
                self.assertEqual(item['program']['after'].count(languages.CALLS), 1)
                self.assertNotIn('@@SECONDS@@', item['program']['after'])
                self.assertTrue(all(item['function'] in call for call in item['program']['calls']))
                self.assertTrue(problems.is_unchanged(p, key, item['starter']))
            self.assertIsNone(offered['python']['program'])
        for p in catalog.SQL_PROBLEMS:
            self.assertEqual(p.languages, ('sql',))

    def test_values_are_written_in_each_language(self):
        write = languages._literal
        self.assertEqual(write([1, 2], 'int[]', 'java'), 'new int[] {1, 2}')
        self.assertEqual(write([['a'], []], 'string[][]', 'csharp'), 'new string[][] {new string[] {"a"}, new string[] {}}')
        self.assertEqual(write([[1, 2]], 'int[][]', 'cpp'), 'vector<vector<int>>{vector<int>{1, 2}}')
        self.assertEqual(write([], 'int[]', 'c'), '(IntList){NULL, 0}')
        self.assertEqual(write('say "hi"\n', 'string', 'java'), '"say \\"hi\\"\\n"')

    def test_mixed_rows_become_one_list_per_column(self):
        cache = catalog.PROBLEMS['small-cache']
        values = languages._typed_arguments(cache, [2, [['put', 'a', 1], ['get', 'a']]])
        self.assertEqual(values, [(2, 'int'), (['put', 'get'], 'string[]'), (['a', 'a'], 'string[]'), ([1, 0], 'int[]')])
        self.assertIn('int[] values', languages.starter_code(cache, 'java'))

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_the_browser_reads_the_answers_of_the_service(self):
        item = next(i for i in problems.public_problem(catalog.PROBLEMS['practice-streak'])['languages']
                    if i['key'] == 'java')
        script = """const [source, item] = JSON.parse(require('fs').readFileSync(0, 'utf8'));
        globalThis.window = { addEventListener() {} };
        const text = value => value.split('\\n').map(text => ({ text }));
        let answer, urls = [];
        globalThis.fetch = async (url, options) => {
            urls.push(url.split('/api/')[1]);
            const body = options.body && JSON.parse(options.body).source;
            const mark = body && body.match(/#\\d+-\\d+#/)[0];
            const reply = answer(url, mark, body);
            return reply ? { ok: true, json: async () => reply } : { ok: false, status: 503 };
        };
        const runner = new Function(source + ';return CodeRunner')();
        const job = { code: 'public class Solution { int longestStreak(){} }', name: 'longestStreak', program: item.program,
                      tests: [{ expected: 3 }, { expected: 4 }] };
        const ran = (stdout, more) => ({ code: 0, didExecute: true, buildResult: {}, stdout: text(stdout), stderr: [], ...more });
        const go = async reply => { answer = reply; urls = []; return runner.run('java', job).catch(error => error.message); };
        (async () => {
            const out = {};
            out.good = await go((u, m, body) => { out.source = body; return ran(`\\n${m}B0\\nhello\\n\\n${m}R3\\n\\n${m}B1\\n\\n${m}Eoops`); });
            out.fake = await go((u, m) => ran(`\\n${m}B0\\nR3\\n#1-1#R3`, { stderr: text('crashed') }));
            out.late = await go((u, m) => ran(`\\n${m}B0\\n\\n${m}T`));
            out.typo = await go(() => ({ code: -1, didExecute: false, buildResult: { stderr: text('<source>:4: error') }, stderr: text('Build failed') }));
            out.down = await go(() => null);
            out.gone = await go((u, m) => u.includes('/compilers/') ? [['java2602', true], ['java904', true], ['java2700', false]].map(([id, supportsExecute]) => ({ id, supportsExecute }))
                : u.includes('java2602') ? ran(`\\n${m}B0\\n\\n${m}R3\\n\\n${m}B1\\n\\n${m}R4`) : { code: -1, stderr: text('Compiler with ID x not found'), stdout: [] });
            out.urls = urls;
            console.log(JSON.stringify(out));
        })();"""
        source = (settings.BASE_DIR / 'static/start_interview/code-runner.js').read_text(encoding='utf-8')
        done = subprocess.run(['node', '-e', script], input=json.dumps([source, item]), capture_output=True, text=True, timeout=60)
        self.assertEqual((done.stderr, done.returncode), ('', 0))
        out = json.loads(done.stdout)
        self.assertNotIn('public class Solution', out['source'])
        self.assertNotIn('@@', out['source'])
        first, second = out['good']['results']
        self.assertEqual((first['ok'], first['actual'], first['output']), (True, '3', 'hello\n'))
        self.assertEqual((second['ok'], second['error']), (False, 'oops'))
        self.assertEqual((out['fake']['results'], out['fake']['message']), ([], 'crashed'))    # no random marker, no result
        self.assertIn('too long', out['late']['message'])
        self.assertEqual(out['typo']['message'], 'your code:4: error')
        self.assertEqual(out['down'], 'remote')
        self.assertEqual([r['ok'] for r in out['gone']['results']], [True, True])
        self.assertEqual(len(out['urls']), 3)       # asked, looked for another compiler, asked that one
