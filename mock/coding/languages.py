"""Java, C, C++, C# and PHP for the coding round.

PHP runs in the user's browser, like Python. Browsers can't run the others, so the user's browser sends that code to
Compiler Explorer (godbolt.org), a free public service that compiles and runs it. Our own server never runs the code
and never passes it on.

This module writes the program around the user's function: `before` + the user's code + `after`, where CALLS in
`after` is replaced with one call per test. The program prints lines that start with MARK:
    B<n>  test n begins       R<json>  its result       E<text>  it failed       T  the time is up
What the user's code prints itself is between B and R. code-runner.js puts the program together and reads it.
"""
import json
import re

MARK = '@@MARK@@'       # the browser replaces it with random text for every run
CALLS = '@@CALLS@@'
RUN_SECONDS = 5

LANGUAGES = {'java': 'Java', 'c': 'C', 'cpp': 'C++', 'csharp': 'C#', 'php': 'PHP'}

# Compiler Explorer's compilers. If one is removed there, the browser takes the newest similar one (see `like`;
# g494 is the old GCC 4.9.4).
COMPILERS = {
    'java': {'id': 'java2502', 'list': 'java', 'like': r'^java\d{4}$', 'options': ''},
    'c': {'id': 'cg132', 'list': 'c', 'like': r'^cg[12]\d{2}$', 'options': '-lm'},
    'cpp': {'id': 'g132', 'list': 'c++', 'like': r'^g[12]\d{2}$', 'options': '-std=c++20'},
    'csharp': {'id': 'dotnet90csharpcoreclr', 'list': 'csharp', 'like': r'^dotnet\d+csharpcoreclr$', 'options': ''},
}


class Columns:
    """A list of mixed rows, such as [name, number]. Typed languages get one list per column instead."""
    def __init__(self, note, **types):
        self.note, self.types = note, types


# Problem id -> (types of the parameters, type of the result)
SIGNATURES = {
    'double-booking': (['string[]'], 'string'),
    'practice-streak': (['int[]'], 'int'),
    'missing-ticket': (['int[]'], 'int'),
    'mirror-text': (['string'], 'bool'),
    'gift-card': (['int[]', 'int'], 'int[]'),
    'short-log': (['string'], 'string'),
    'bracket-checker': (['string'], 'int'),
    'busy-times': (['int[][]'], 'int[][]'),
    'fresh-playlist': (['int[]'], 'int'),
    'letter-tiles': (['string[]'], 'string[][]'),
    'best-sellers': ([Columns('Sale number i is products[i] and quantities[i].',
                              products='string[]', quantities='int[]'), 'int'], 'string[]'),
    'storage-zones': (['string[]'], 'int'),
    'build-order': (['string[]', 'string[][]'], 'string[]'),
    'fewest-stamps': (['int[]', 'int'], 'int'),
    'typing-fixes': (['string', 'string'], 'int'),
    'cheapest-delivery': ([Columns('Road number i is ends1[i], ends2[i] and costs[i].',
                                   ends1='string[]', ends2='string[]', costs='int[]'), 'string', 'string'], 'int'),
    'shortest-quote': (['string', 'string'], 'string'),
    'small-cache': (['int', Columns('Action number i is names[i], keys[i] and values[i]. For "get" the value is 0.',
                                    names='string[]', keys='string[]', values='int[]')], 'int[]'),
}

TYPE_NAMES = {
    'java': {'int': 'int', 'string': 'String', 'int[]': 'int[]', 'string[]': 'String[]', 'int[][]': 'int[][]',
             'string[][]': 'String[][]'},
    'csharp': {'int': 'int', 'string': 'string', 'int[]': 'int[]', 'string[]': 'string[]', 'int[][]': 'int[][]',
               'string[][]': 'string[][]'},
    'cpp': {'int': 'int', 'string': 'string', 'int[]': 'vector<int>', 'string[]': 'vector<string>',
            'int[][]': 'vector<vector<int>>', 'string[][]': 'vector<vector<string>>'},
    'c': {'int': 'int', 'string': 'char *', 'int[]': 'IntList', 'string[]': 'StringList', 'int[][]': 'IntTable',
          'string[][]': 'StringTable'},
}
# Result type and the line that makes the starter code a complete program.
RESULTS = {
    'java': {'int': ('int', 'return 0;'), 'bool': ('boolean', 'return false;'), 'string': ('String', 'return "";'),
             'int[]': ('List<Integer>', 'return new ArrayList<>();'),
             'string[]': ('List<String>', 'return new ArrayList<>();'),
             'int[][]': ('List<List<Integer>>', 'return new ArrayList<>();'),
             'string[][]': ('List<List<String>>', 'return new ArrayList<>();')},
    'csharp': {'int': ('int', 'return 0;'), 'bool': ('bool', 'return false;'), 'string': ('string', 'return "";'),
               'int[]': ('List<int>', 'return new List<int>();'),
               'string[]': ('List<string>', 'return new List<string>();'),
               'int[][]': ('List<List<int>>', 'return new List<List<int>>();'),
               'string[][]': ('List<List<string>>', 'return new List<List<string>>();')},
    'cpp': {'int': ('int', 'return 0;'), 'bool': ('bool', 'return false;'), 'string': ('string', 'return "";'),
            **{t: (TYPE_NAMES['cpp'][t], 'return {};') for t in ('int[]', 'string[]', 'int[][]', 'string[][]')}},
    'c': {'int': ('int', 'return 0;'), 'bool': ('bool', 'return false;'), 'string': ('char *', 'return "";'),
          **{t: (TYPE_NAMES['c'][t], f"return ({TYPE_NAMES['c'][t]}){{NULL, 0}};")
             for t in ('int[]', 'string[]', 'int[][]', 'string[][]')}},
}
C_STRUCTS = {
    'IntList': 'typedef struct { int *items; int size; } IntList;',
    'StringList': 'typedef struct { char **items; int size; } StringList;',
    'IntTable': 'typedef struct { IntList *items; int size; } IntTable;',
    'StringTable': 'typedef struct { StringList *items; int size; } StringTable;',
}


def function_name(problem, language):
    if language == 'c':
        return problem.function
    name = re.sub(r'_(\w)', lambda m: m[1].upper(), problem.function)
    return name[0].upper() + name[1:] if language == 'csharp' else name


def _parameters(problem):
    """(name, type) of each parameter in the typed languages, and the notes about split lists."""
    parameters, notes = [], []
    for name, kind in zip(problem.params, SIGNATURES[problem.id][0], strict=True):
        if isinstance(kind, Columns):
            parameters += kind.types.items()
            notes.append(kind.note)
        else:
            parameters.append((name, kind))
    return parameters, notes


def _typed_arguments(problem, args):
    values = []
    for value, kind in zip(args, SIGNATURES[problem.id][0], strict=True):
        if isinstance(kind, Columns):
            for i, column in enumerate(kind.types.values()):
                values.append(([row[i] if i < len(row) else 0 for row in value], column))
        else:
            values.append((value, kind))
    return values


def _literal(value, kind, language):
    """A value written in the language. json.dumps writes text with only plain characters and escapes that
    all these languages know."""
    if kind == 'int':
        return str(value)
    if kind == 'string':
        text = json.dumps(value)
        return {'c': f'(char[]){{{text}}}', 'cpp': f'string({text})'}.get(language, text)
    inner = kind[:-2]
    items = ', '.join(_literal(v, inner, language) for v in value)
    name = TYPE_NAMES[language][kind]
    if language == 'c':
        if not value:
            return f'({name}){{NULL, 0}}'
        element = 'char *' if inner == 'string' else TYPE_NAMES['c'][inner]
        return f'({name}){{({element}[]){{{items}}}, {len(value)}}}'
    return f'{name}{{{items}}}' if language == 'cpp' else f'new {name} {{{items}}}'


def starter_code(problem, language):
    name = function_name(problem, language)
    if language == 'php':
        return (f"<?php\n\nfunction {name}({', '.join('$' + p for p in problem.params)}) {{\n"
                "    // Write your solution here\n}\n")
    parameters, notes = _parameters(problem)
    result, placeholder = RESULTS[language][SIGNATURES[problem.id][1]]
    typed = ', '.join(f'{TYPE_NAMES[language][kind]} {p}'.replace('* ', '*') for p, kind in parameters)
    head = f'{result} {name}({typed})'.replace('* ', '*')
    comments = list(notes)
    if language == 'c':
        used = head + ' '.join(TYPE_NAMES['c'][kind] for _, kind in parameters)
        shown = [n for n in C_STRUCTS if n in used or n.replace('Table', 'List') != n and n in used]
        shown = [n for n in C_STRUCTS if n in shown or n.replace('List', 'Table') in shown]
        comments += [f'Ready to use: {C_STRUCTS[n]}' for n in shown]
    lines = [f'// {c}' for c in comments]
    if language in ('java', 'csharp'):
        access = 'public static' if language == 'csharp' else 'static'
        lines += ['class Solution {', f'    {access} {head} {{', '        // Write your solution here',
                  f'        {placeholder}', '    }', '}']
    else:
        lines += [f'{head} {{', '    // Write your solution here', f'    {placeholder}', '}']
    return '\n'.join(lines) + '\n'


_JAVA = '''
class Main {
    static void put(String text) { System.out.print("\\n@@MARK@@" + text + "\\n"); System.out.flush(); }
    static String json(Object v) {
        if (v == null) return "null";
        if (v instanceof Character) v = v.toString();
        if (v instanceof String s) {
            StringBuilder b = new StringBuilder("\\"");
            for (char c : s.toCharArray()) {
                if (c == '"' || c == '\\\\') b.append('\\\\').append(c);
                else if (c < 32 || c > 126) b.append(String.format("\\\\u%04x", (int) c));
                else b.append(c);
            }
            return b.append('"').toString();
        }
        List<String> parts = new ArrayList<>();
        if (v instanceof Iterable<?> items) for (Object item : items) parts.add(json(item));
        else if (v.getClass().isArray()) for (int i = 0; i < java.lang.reflect.Array.getLength(v); i++) parts.add(json(java.lang.reflect.Array.get(v, i)));
        else return v.toString();
        return "[" + String.join(", ", parts) + "]";
    }
    interface Call { Object run() throws Exception; }
    static void test(int index, Call call) {
        put("B" + index);
        try {
            String result = json(call.run());
            put("R" + result);
        } catch (Throwable error) {
            String text = error.toString();
            for (StackTraceElement e : error.getStackTrace()) if (e.getClassName().startsWith("Solution")) { text += "\\n  at line " + e.getLineNumber(); break; }
            put("E" + text);
        }
    }
    public static void main(String[] args) {
@@CALLS@@
    }
}
'''

_CSHARP = '''
class Tester {
    static void Put(string text) { Console.Out.Write("\\n@@MARK@@" + text + "\\n"); Console.Out.Flush(); }
    static string Json(object v) {
        if (v == null) return "null";
        if (v is bool b) return b ? "true" : "false";
        if (v is char ch) v = ch.ToString();
        if (v is string s) {
            var t = new System.Text.StringBuilder("\\"");
            foreach (char c in s) {
                if (c == '"' || c == '\\\\') t.Append('\\\\').Append(c);
                else if (c < 32 || c > 126) t.Append("\\\\u").Append(((int) c).ToString("x4"));
                else t.Append(c);
            }
            return t.Append('"').ToString();
        }
        if (v is System.Collections.IEnumerable items) return "[" + string.Join(", ", items.Cast<object>().Select(Json)) + "]";
        return Convert.ToString(v, System.Globalization.CultureInfo.InvariantCulture);
    }
    static void Test(int index, Func<object> call) {
        Put("B" + index);
        try {
            string result = Json(call());
            Put("R" + result);
        } catch (Exception error) {
            Put("E" + error.GetType().Name + ": " + error.Message);
        }
    }
    static void Main() {
        var clock = new System.Threading.Thread(() => {
            System.Threading.Thread.Sleep(@@SECONDS@@ * 1000);
            Put("T");
            Environment.Exit(0);
        });
        clock.IsBackground = true;
        clock.Start();
@@CALLS@@
    }
}
'''

_CPP = '''
#line 1 "tests"
#include <csignal>
#include <unistd.h>
namespace tester {
    void put(const string& text) { cout << "\\n@@MARK@@" << text << "\\n"; cout.flush(); fflush(stdout); }
    string json(bool v) { return v ? "true" : "false"; }
    string json(const string& v) {
        string t = "\\"";
        for (unsigned char c : v) {
            if (c == '"' || c == '\\\\') { t += '\\\\'; t += (char) c; }
            else if (c < 32 || c > 126) { char b[8]; snprintf(b, sizeof b, "\\\\u%04x", c); t += b; }
            else t += (char) c;
        }
        return t + '"';
    }
    string json(const char* v) { return json(string(v)); }
    string json(char v) { return json(string(1, v)); }
    template <class T> enable_if_t<is_arithmetic_v<T>, string> json(T v) { ostringstream s; s << v; return s.str(); }
    template <class T> string json(const vector<T>& v) {
        string t = "[";
        for (size_t i = 0; i < v.size(); i++) { if (i) t += ", "; T item = v[i]; t += json(item); }
        return t + "]";
    }
    template <class F> void test(int index, F call) {
        put("B" + to_string(index));
        try { string result = json(call()); put("R" + result); }
        catch (const exception& error) { put(string("E") + error.what()); }
        catch (...) { put("Ean unknown exception"); }
    }
    void late(int) { const char t[] = "\\n@@MARK@@T\\n"; if (write(1, t, sizeof t - 1)) {} _exit(0); }
}
int main() {
    signal(SIGALRM, tester::late);
    alarm(@@SECONDS@@);
@@CALLS@@
}
'''

_C_BEFORE = '''#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
#include <ctype.h>
#include <limits.h>
#include <math.h>
''' + '\n'.join(C_STRUCTS.values()) + '\n#line 1 "your code"\n'

_C = '''
#line 1 "tests"
#include <signal.h>
#include <unistd.h>
static void tester_begin(int index) { printf("\\n@@MARK@@B%d\\n", index); fflush(stdout); }
static void tester_int(int v) { printf("%d", v); }
static void tester_bool(bool v) { printf(v ? "true" : "false"); }
static void tester_string(char *v) {
    if (!v) { printf("null"); return; }
    putchar('"');
    for (; *v; v++) {
        unsigned char c = *v;
        if (c == '"' || c == '\\\\') printf("\\\\%c", c);
        else if (c < 32 || c > 126) printf("\\\\u%04x", c);
        else putchar(c);
    }
    putchar('"');
}
#define TESTER_LIST(name, type, item) static void name(type v) { \\
    putchar('['); \\
    for (int i = 0; i < v.size; i++) { if (i) printf(", "); item(v.items[i]); } \\
    putchar(']'); }
TESTER_LIST(tester_IntList, IntList, tester_int)
TESTER_LIST(tester_StringList, StringList, tester_string)
TESTER_LIST(tester_IntTable, IntTable, tester_IntList)
TESTER_LIST(tester_StringTable, StringTable, tester_StringList)
#define TESTER(index, type, show, call) { tester_begin(index); type r = call; printf("\\n@@MARK@@R"); show(r); printf("\\n"); fflush(stdout); }
static void tester_late(int s) { (void) s; const char t[] = "\\n@@MARK@@T\\n"; if (write(1, t, sizeof t - 1)) {} _exit(0); }
int main(void) {
    signal(SIGALRM, tester_late);
    alarm(@@SECONDS@@);
@@CALLS@@
    return 0;
}
'''

_PHP = '''
function tester_put($text) { echo "\\n@@MARK@@", $text, "\\n"; }
function tester_run($index, $name, $arguments) {
    tester_put("B$index");
    try {
        if (!function_exists($name)) throw new Error("The function $name was not found. Keep its name from the starter code.");
        $result = json_encode($name(...json_decode($arguments, true)));
        tester_put('R' . ($result === false ? 'null' : $result));
    } catch (Throwable $error) {
        tester_put('E' . get_class($error) . ': ' . $error->getMessage() . "\\n  at line " . $error->getLine());
    }
}
set_time_limit(@@SECONDS@@);
@@CALLS@@
'''

_BEFORE = {
    # On the same line as the user's first line, so that the line numbers in error messages are right.
    'java': 'import java.util.*; import java.util.function.*; import java.util.stream.*; ',
    'csharp': 'using System; using System.Collections.Generic; using System.Linq; using System.Text; ',
    'cpp': '#include <bits/stdc++.h>\nusing namespace std;\n#line 1 "your code"\n',
    'c': _C_BEFORE,
    'php': '',
}
_AFTER = {'java': _JAVA, 'csharp': _CSHARP, 'cpp': _CPP, 'c': _C, 'php': _PHP}


def _call(problem, language, index, args):
    name = function_name(problem, language)
    if language == 'php':
        text = json.dumps(args).replace('\\', '\\\\').replace("'", "\\'")
        return f"tester_run({index}, '{name}', '{text}');"
    call = f"{name}({', '.join(_literal(v, kind, language) for v, kind in _typed_arguments(problem, args))})"
    if language == 'java':
        return f'        test({index}, () -> Solution.{call});'
    if language == 'csharp':
        return f'        Test({index}, () => Solution.{call});'
    if language == 'cpp':
        return f'    tester::test({index}, [] {{ return {call}; }});'
    result = SIGNATURES[problem.id][1]
    show = 'tester_' + (result if result in ('int', 'bool', 'string') else TYPE_NAMES['c'][result])
    # The call comes last, because a macro reads the commas in it as more arguments.
    return f'    TESTER({index}, {RESULTS["c"][result][0]}, {show}, ({call}))'


def program(problem, language):
    """Everything the browser needs to build and run the test program in this language."""
    return {
        'compiler': COMPILERS.get(language),        # PHP needs none
        'before': _BEFORE[language],
        'after': _AFTER[language].replace('@@SECONDS@@', str(RUN_SECONDS)),
        'calls': [_call(problem, language, i, args) for i, (args, _) in enumerate(problem.tests)],
    }
