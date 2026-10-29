#!/usr/bin/env python3
"""Writes tests/gitignore_git_tests.nv from the answers of the installed git.

Ignore files are written to a work tree together with the paths they are
asked about, and `git check-ignore -v -n --no-index` says, for every path,
whether it is ignored and which line of which file decided.  Similarity
percentages are what `git diff-tree -M1% --raw` prints for a rename, and
line counts are what `git diff --numstat --minimal` prints.

Run from the package root:  python3 tools/gen_ignore.py
"""
import os, random, subprocess, sys, tempfile, shutil

ENV = dict(os.environ, GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_SYSTEM='/dev/null',
           GIT_AUTHOR_NAME='A', GIT_AUTHOR_EMAIL='a@x.y', GIT_COMMITTER_NAME='A',
           GIT_COMMITTER_EMAIL='a@x.y', GIT_AUTHOR_DATE='1700000000 +0000',
           GIT_COMMITTER_DATE='1700000000 +0000')

def git(repo, *args, data=None, check=True):
    r = subprocess.run(['git', '-C', repo] + list(args), input=(data.encode() if isinstance(data, str) else data),
                       capture_output=True, env=ENV)
    if check and r.returncode != 0:
        sys.exit('git %s: %s' % (args, r.stderr.decode()))
    return r.stdout.decode(errors='surrogateescape')

def hexq(s): return s.encode().hex()

out = []
w = out.append
w('// gitignore_git_tests.nv — the ignore grammar and the blob comparison against the git')
w('// installed on the machine that wrote this file.')
w('//')
w('// Written by `python3 tools/gen_ignore.py`.  For each path, `git check-ignore -v`')
w('// said whether it is ignored and which line of which file decided; the')
w('// similarity percentages are the ones `git diff-tree -M` prints for a rename,')
w('// and the line counts are `git diff --numstat --minimal`\'s.')
w('')
w('use std.test')
w('use std.bytes')
w('use std.list')
w('use std.str')
w('use gitignore')
w('use gitdiff')
w('use diffscript')
w('')
w('fn text_of(hex: Str) -> Str')
w('    bytes.to_str(bytes.from_hex(hex) ?? bytes.zeros(0))')
w('')
w('fn blob_of(hex: Str) -> Bytes')
w('    bytes.from_hex(hex) ?? bytes.zeros(0)')
w('')

root_rules = r'''# comment
*.o
!keep.o
build/
/top
sub/**/gen
*.[ch]
doc/*.txt
!doc/important.txt
**/tmp
a/**/z
foo/**
\#hash
\!bang
trail\ 
space 
[a-c]x
?.log
out*/
!out_keep/
*.[[:digit:]]
**/deep/**/leaf
x/y
/*.bak
!/keep.bak
 lead
'''
sub_rules = '''local
/anch
!*.o
x/y
*.tmp
!important.tmp
'''
deep_rules = '''*
!*/
!*.txt
'''
star_rules = 'a/*\n!a/b\nc*\n'
crlf_rules = '*.log\r\n!keep.log\r\n# note\r\n\r\nd/\r\n'

repo = tempfile.mkdtemp(prefix='gitignore')
subprocess.run(['git', 'init', '-q', repo], check=True, env=ENV)
open(repo + '/.gitignore', 'w').write(root_rules)
os.makedirs(repo + '/sub', exist_ok=True)
open(repo + '/sub/.gitignore', 'w').write(sub_rules)
os.makedirs(repo + '/only', exist_ok=True)
open(repo + '/only/.gitignore', 'w').write(deep_rules)
os.makedirs(repo + '/star', exist_ok=True)
open(repo + '/star/.gitignore', 'w').write(star_rules)
os.makedirs(repo + '/crlf', exist_ok=True)
open(repo + '/crlf/.gitignore', 'w', newline='').write(crlf_rules)

pool = ['a', 'build', 'top', 'sub', 'foo', 'x', 'y', 'gen', 'tmp', 'z', 'doc', 'keep.o', 'a.o', 'b.c', 'c.h',
        'local', 'anch', '#hash', '!bang', 'trail ', 'space', 'space ', 'ax', 'dx', 'bx', '1.log', '10.log',
        'out1', 'out_keep', 'important.txt', 't.txt', 'n.1', 'n.a', 'deep', 'leaf', 'x.bak', 'keep.bak',
        ' lead', 'only', 'q.tmp', 'important.tmp', 'k.md', 'main.c']
rnd = random.Random(7)
cands = []
for _ in range(900):
    depth = rnd.choice([1, 1, 2, 2, 3, 4])
    parts = [rnd.choice(pool) for _ in range(depth)]
    cands.append(parts)
# a few fixed ones
for p in (['build', 'keep.txt'], ['build', 'x', 'y'], ['sub', 'a', 'gen'], ['sub', 'gen'], ['a', 'q', 'z'], ['a', 'z'],
          ['foo'], ['foo', 'a'], ['foo', 'a', 'b'], ['deep', 'leaf'], ['deep', 'm', 'leaf'], ['sub', 'x', 'y'],
          ['sub', 'local'], ['top'], ['a', 'top'], ['only', 'a.txt'], ['only', 'a.o'], ['only', 'd', 'a.txt'],
          ['star', 'a', 'b', 'c'], ['star', 'a', 'b', 'd'], ['star', 'a', 'b'], ['star', 'a', 'q'], ['star', 'a', 'q', 'r'], ['star', 'c1'], ['star', 'a', 'c1'],
          ['crlf', 'x.log'], ['crlf', 'keep.log'], ['crlf', 'd', 'keep.log'], ['crlf', 'd', 'y.log'], ['crlf', 'e', 'y.log']):
    cands.append(p)

made = []
seen = set()
for parts in cands:
    path = '/'.join(parts)
    for is_dir in (False, True):
        key = (path, is_dir)
        if key in seen:
            continue
        full = repo + '/' + path
        try:
            os.makedirs(os.path.dirname(full), exist_ok=True)
            if is_dir:
                os.makedirs(full, exist_ok=True)
                if not os.path.isdir(full): continue
            else:
                if os.path.isdir(full): continue
                open(full, 'a').close()
        except (FileExistsError, NotADirectoryError, IsADirectoryError):
            continue
        seen.add(key)
        made.append((path, is_dir))
# a path may have been created as a file first and then needed as a directory
final = [(p, d) for p, d in made if os.path.isdir(repo + '/' + p) == d]

rows = []
for path, is_dir in final:
    r = subprocess.run(['git', '-C', repo, 'check-ignore', '-v', '-n', '--no-index', '--', path],
                       capture_output=True, env=ENV)
    line = r.stdout.decode().rstrip('\n')
    src, _, rest = line.partition('\t')
    f, ln, pat = src.split(':', 2) if src.count(':') >= 2 else ('', '', '')
    if not f:
        rows.append((path, is_dir, False, '', 0))
        continue
    # `git check-ignore -v` names a negated pattern too: ignored only when it is not one.
    ignored = not pat.startswith('!')
    d = os.path.dirname(f)
    rows.append((path, is_dir, ignored, d, int(ln)))

w('fn root_text() -> Str')
w('    text_of("%s")' % hexq(root_rules))
w('fn sub_text() -> Str')
w('    text_of("%s")' % hexq(sub_rules))
w('fn only_text() -> Str')
w('    text_of("%s")' % hexq(deep_rules))
w('fn star_text() -> Str')
w('    text_of("%s")' % hexq(star_rules))
w('fn crlf_text() -> Str')
w('    text_of("%s")' % hexq(crlf_rules))
w('')
w('fn stack(path: Str) -> [GitIgnoreFile]')
w('    var files = [gitignore.parse_gitignore("", root_text())]')
w('    if str.starts_with(path, "sub/")')
w('        list.push(files, gitignore.parse_gitignore("sub", sub_text()))')
w('    if str.starts_with(path, "only/")')
w('        list.push(files, gitignore.parse_gitignore("only", only_text()))')
w('    if str.starts_with(path, "star/")')
w('        list.push(files, gitignore.parse_gitignore("star", star_text()))')
w('    if str.starts_with(path, "crlf/")')
w('        list.push(files, gitignore.parse_gitignore("crlf", crlf_text()))')
w('    files')
w('')
w('// path, is a directory, ignored, the directory of the deciding file, its line')
w('fn cases() -> [(Str, Bool, Bool, Str, Int)]')
w('    [')
w(',\n'.join('        (text_of("%s"), %s, %s, "%s", %d)' % (hexq(p), str(d).lower(), str(i).lower(), fd, ln)
              for p, d, i, fd, ln in rows))
w('    ]')
w('')
w('@test')
w('fn test_paths_are_ignored_as_git_check_ignore_says() [io]')
w('    for c in cases()')
w('        let (path, is_dir, ignored, dir, line) = c')
w('        test.case("${path} dir=${is_dir}")')
w('        test.assert(gitignore.gitignore_matches(stack(path), path, is_dir) == ignored)')
w('        match gitignore.gitignore_reason(stack(path), path, is_dir)')
w('            None => test.assert(line == 0)')
w('            Some(m) =>')
w('                test.assert_eq_str(m.directory, dir)')
w('                test.assert_eq(m.line, line)')
w('')

# ---- wildmatch: one pattern at a time against a list of tracked paths
wm_repo = tempfile.mkdtemp(prefix='gitwild')
subprocess.run(['git', 'init', '-q', wm_repo], check=True, env=ENV)
wm_paths = ['A', 'Z', '1', '-', ']', '!', '^', 'ab', 'abc', 'a.c', 'a.h', 'a-c', 'ab.o', '.hidden', 'a1', 'a_', 'aB',
            'a b', 'a*b', 'a?b', 'a[b', 'a]b', 'ab]', '[ab]', 'a\\b', 'tmp', 'foobar', 'xz',
            'a/b', 'a/c', 'a/b2/c', 'a/q/c/d', 'a/q/r/z', 'a/z', 'a/tmp', 'a/b3/tmp', 'b/a', 'b/b', 'b/tmp/a',
            'dir/file.txt', 'dir/sub/file.txt', 'dir/sub/deep/file.txt', 'dir/other.md', 'foo/bar/baz', 'foo/baz',
            'foo/bar.c', 'z/a', 'z/y/a', 'x/.hidden', 'x/y', 'x/yy/z', 'xy/z', 'tmp2/a', 'm/z', 'm/n/z']
blob = git(wm_repo, 'hash-object', '-w', '--stdin', data='x\n').strip()
git(wm_repo, 'update-index', '--index-info', data=''.join('100644 %s 0\t%s\n' % (blob, p) for p in wm_paths))
wm_patterns = ['*', '**', '**/', '**/a', 'a/**', 'a/**/z', 'a/**/b', '**/z', '**/tmp', 'tmp/**', '*/a', '*/*', '*/*/*', 'a*', '*a', '*a*',
               'a*c', 'a**c', 'a/**c', '**a', '?', '??', '???', 'a?c', 'a?', '?a', '[ab]', '[a-c]', '[c-a]', '[!a]', '[^a]', '[!a-c]', '[]a]', '[]]',
               '[a-]', '[-a]', '[a-\\', '[a-\\]', '[\\', '[a\\', '[a-a]', '[ac-]', '[\\]]', '[\\-a]', '[a\\-c]', '[[:alpha:]]', '[[:digit:]]', '[[:upper:]]', '[[:lower:]]',
               '[[:alnum:]]', '[[:punct:]]', '[[:space:]]', '[[:blank:]]', '[[:cntrl:]]', '[[:graph:]]', '[[:print:]]', '[[:xdigit:]]',
               '[[:foo:]]', '[[:alpha:', '[[:alpha]', '[[:', '[[', '[a', '[', '[!', '[^', 'a[', 'a[b', '\\*', 'a\\*b', 'a\\?b', 'a\\[b', 'a\\',
               '\\', '\\a', 'a\\b', '/a', '/a/b', '/dir/*', '/dir/**', 'dir/*/file.txt', 'dir/**/file.txt', 'dir/*/*/file.txt',
               'dir/sub/', 'dir/', 'sub/', 'foo/', 'a/b/', 'a/b', 'a/b/c', 'foo*', 'foo/*', 'foo/*/baz', 'foo/**/baz', 'foo/ba?', 'foo/ba[rz]',
               '*.c', '*.[ch]', '*.o', '.*', '.*/*', '*/.hidden', '**/.hidden', 'x/**', 'x/**/z', 'x/*/z', 'x/y**', 'x**', '**/y', '**/y/**',
               'a/*/c', 'a/**/c', 'a/*/*/d', 'a/**/d', '**/c', '*c', '*/c', '[a-c]/[a-c]', '[a-c]/*', '*/[a-c]', '?/?', '?/?/?', '?/*',
               '[[:alpha:]]/[[:alpha:]]', '\\!', '\\^', 'a b', 'a\\ b', '*b', 'a*b', 'a?b', 'a[?]b', 'a[*]b', 'a[[]b', 'a[]]b', 'a[b]c',
               '***', '***/a', 'a/***', 'a/***/z', '*/**', '**/*', '**/**', 'a/**/**/z', '/**/z', '/**', 'z/**/a', 'z/*/a']
wm_alpha = list('ab/*?[]-!^\\.:cz') + ['[[:', ':]]', '**/', '/**']
rwm = random.Random(17)
while len(wm_patterns) < 520:
    pat = ''.join(rwm.choice(wm_alpha) for _ in range(rwm.randint(1, 7)))
    if pat.startswith(('!', '#')) or pat.endswith(' ') or pat in wm_patterns: continue
    wm_patterns.append(pat)
wm_rows = []
for pat in wm_patterns:
    r = subprocess.run(['git', '-C', wm_repo, 'ls-files', '-z', '-c', '-i', '--exclude=' + pat], capture_output=True, env=ENV)
    if r.returncode != 0:
        continue
    hit = set(r.stdout.decode().split('\0'))
    wm_rows.append((pat, ''.join('1' if p in hit else '0' for p in wm_paths)))

w('fn wild_paths() -> [Str]')
w('    [' + ', '.join('text_of("%s")' % hexq(p) for p in wm_paths) + ']')
w('')
w('// a pattern and, for each path above, 1 when `git ls-files -c -i --exclude=<pattern>` lists it')
w('fn wild_cases() -> [(Str, Str)]')
w('    [')
w(',\n'.join('        (text_of("%s"), "%s")' % (hexq(p), bits) for p, bits in wm_rows))
w('    ]')
w('')
w('@test')
w('fn test_a_pattern_matches_the_paths_git_ls_files_says_it_matches() [io]')
w('    let paths = wild_paths()')
w('    for c in wild_cases()')
w('        let (pattern, bits) = c')
w('        test.case(pattern)')
w('        let file = gitignore.parse_gitignore("", pattern)')
w('        for i in 0..list.len(paths)')
w('            let want = str.slice(bits, i, i + 1) == "1"')
w('            if gitignore.gitignore_matches([file], paths[i], false) != want')
w('                test.case("${pattern} on ${paths[i]}")')
w('                test.assert(false)')
w('')

# ---- similarity
def blobtext(rnd, n, alpha):
    return ''.join(rnd.choice(alpha) for _ in range(n))
rnd = random.Random(11)
pairs = []
base_lines = ['line %d: %s\n' % (i, 'x' * rnd.randint(0, 60)) for i in range(40)]
base = ''.join(base_lines)
variants = [base]
for k in range(25):
    ls = list(base_lines)
    for _ in range(rnd.randint(1, 20)):
        op = rnd.choice(['del', 'ins', 'chg'])
        i = rnd.randrange(len(ls))
        if op == 'del' and len(ls) > 5: ls.pop(i)
        elif op == 'ins': ls.insert(i, 'new %d %s\n' % (rnd.randint(0, 99), 'y' * rnd.randint(0, 70)))
        else: ls[i] = 'chg %d\n' % rnd.randint(0, 9)
    variants.append(''.join(ls))
variants.append(base.replace('\n', '\r\n'))
variants.append(base + 'tail without newline')
variants.append(''.join(rnd.choice('ab\n') for _ in range(500)))
variants.append(''.join(rnd.choice('abcdefgh') for _ in range(700)))     # one long line: 64-byte spans
variants.append('\n' * 30)
variants.append('short\n')
variants.append(base[:200])
bin_a = bytes(rnd.randrange(256) for _ in range(300)) + b'\x00' + bytes(rnd.randrange(256) for _ in range(300))
bin_b = bin_a[:400] + bytes(rnd.randrange(256) for _ in range(100)) + bin_a[500:]

def similarity(a: bytes, b: bytes):
    repo2 = tempfile.mkdtemp(prefix='gitsim')
    subprocess.run(['git', 'init', '-q', repo2], check=True, env=ENV)
    open(repo2 + '/a', 'wb').write(a)
    git(repo2, 'add', 'a'); git(repo2, 'commit', '-q', '-m', 'a')
    git(repo2, 'mv', 'a', 'b')
    open(repo2 + '/b', 'wb').write(b)
    git(repo2, 'add', '-A'); git(repo2, 'commit', '-q', '-m', 'b')
    o = git(repo2, 'diff-tree', '-r', '-M1%', '--raw', 'HEAD~1', 'HEAD').strip()
    shutil.rmtree(repo2)
    if not o: return None
    status = o.split('\t')[0].split(' ')[-1]
    return int(status[1:]) if status.startswith('R') else None

sim_rows = []
for v in variants[1:]:
    s = similarity(base.encode(), v.encode())
    if s is not None: sim_rows.append((base.encode(), v.encode(), s))
for i in range(0, len(variants) - 1, 3):
    s = similarity(variants[i].encode(), variants[i + 1].encode())
    if s is not None: sim_rows.append((variants[i].encode(), variants[i + 1].encode(), s))
for k in range(14):
    rr = random.Random(100 + k)
    n = rr.choice([200, 400, 640, 900])
    alphabet = [x for x in range(256) if (x != 0 or k % 3 == 0)]
    x = bytes(rr.choice(alphabet) for _ in range(n))
    cut = rr.randrange(10, n - 60)
    y = x[:cut] + bytes(rr.choice(alphabet) for _ in range(rr.randint(1, 50))) + x[cut + rr.randint(1, 50):]
    sim_pairs = similarity(x, y)
    if sim_pairs is not None: sim_rows.append((x, y, sim_pairs))
s = similarity(bin_a, bin_b)
if s is not None: sim_rows.append((bin_a, bin_b, s))

w('// a, b, the similarity percentage of the rename git reports')
w('fn similarities() -> [(Str, Str, Int)]')
w('    [')
w(',\n'.join('        ("%s", "%s", %d)' % (a.hex(), b.hex(), s) for a, b, s in sim_rows))
w('    ]')
w('')
w('@test')
w('fn test_similarity_is_the_percentage_git_diff_tree_reports() [io]')
w('    for c in similarities()')
w('        let (a, b, pct) = c')
w('        test.case("${str.len(a) / 2} bytes against ${str.len(b) / 2} bytes")')
w('        test.assert_eq(gitdiff.similarity(blob_of(a), blob_of(b)), pct)')
w('')

# ---- diff line counts
rnd = random.Random(13)
diff_rows = []
for _ in range(40):
    n = rnd.randint(0, 30)
    a = [rnd.choice('abcde') + '\n' for _ in range(n)]
    b = list(a)
    for _ in range(rnd.randint(0, 8)):
        op = rnd.choice(['del', 'ins', 'chg'])
        if op == 'ins' or not b: b.insert(rnd.randint(0, len(b)), rnd.choice('abcdef') + '\n')
        elif op == 'del': b.pop(rnd.randrange(len(b)))
        else: b[rnd.randrange(len(b))] = rnd.choice('abcdef') + '\n'
    sa, sb = ''.join(a), ''.join(b)
    if rnd.random() < .2: sb = sb.rstrip('\n')
    d = tempfile.mkdtemp(prefix='gitdiffc')
    open(d + '/a', 'w').write(sa); open(d + '/b', 'w').write(sb)
    r = subprocess.run(['git', 'diff', '--no-index', '--numstat', '--minimal', 'a', 'b'], cwd=d, capture_output=True, env=ENV)
    o = r.stdout.decode().strip()
    shutil.rmtree(d)
    if not o: ins, dele = 0, 0
    else:
        parts = o.split('\t')
        ins, dele = int(parts[0]), int(parts[1])
    diff_rows.append((sa.encode(), sb.encode(), ins, dele))

w('// a, b, lines added, lines removed')
w('fn diffs() -> [(Str, Str, Int, Int)]')
w('    [')
w(',\n'.join('        ("%s", "%s", %d, %d)' % (a.hex(), b.hex(), i, d) for a, b, i, d in diff_rows))
w('    ]')
w('')
w('@test')
w('fn test_the_line_diff_is_as_small_as_git_diff_minimal() [io]')
w('    for c in diffs()')
w('        let (a, b, ins, dele) = c')
w('        test.case("${str.len(a) / 2} bytes against ${str.len(b) / 2} bytes")')
w('        let s = gitdiff.diff_blobs(blob_of(a), blob_of(b), diffscript.minimal_options())')
w('        let (removed, added) = diffscript.counts(s)')
w('        test.assert_eq(added, ins)')
w('        test.assert_eq(removed, dele)')
open('tests/gitignore_git_tests.nv', 'w').write('\n'.join(out) + '\n')
print(len(rows), 'paths,', len(sim_rows), 'similarities,', len(diff_rows), 'diffs')
