#!/usr/bin/env python3
"""Writes tests/gitref_git_tests.nv from the answers of the installed git.

The ref-name corpus is judged by `git check-ref-format --allow-onelevel`,
the packed-refs and loose ref files are the ones `git pack-refs` and
`git update-ref` wrote, short names are expanded by `git rev-parse
--symbolic-full-name` and shortened by `for-each-ref --format=%(refname:short)`,
and symbolic chains are followed by `git rev-parse --verify`.

Run from the package root:  python3 tools/gen_refs.py
"""
import os, random, subprocess, sys, tempfile

ENV = dict(os.environ, GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_SYSTEM='/dev/null',
           GIT_AUTHOR_NAME='A', GIT_AUTHOR_EMAIL='a@x.y', GIT_COMMITTER_NAME='A',
           GIT_COMMITTER_EMAIL='a@x.y', GIT_AUTHOR_DATE='1700000000 +0000',
           GIT_COMMITTER_DATE='1700000000 +0000')

def run(args, cwd=None, data=None, check=True):
    r = subprocess.run(args, cwd=cwd, input=(data.encode() if isinstance(data, str) else data),
                       capture_output=True, env=ENV)
    if check and r.returncode != 0:
        sys.exit('%s failed: %s' % (args, r.stderr.decode()))
    return r

def git(repo, *args, check=True):
    return run(['git', '-C', repo] + list(args), check=check).stdout.decode()

out = []
w = out.append
w('// gitref_git_tests.nv — the reference grammar against the git installed on the machine')
w('// that wrote this file.')
w('//')
w('// Written by `python3 tools/gen_refs.py`.  Ref names are judged by `git')
w('// check-ref-format`, packed-refs and loose ref files are the ones git wrote,')
w('// and short names are expanded and shortened the way `git rev-parse` and')
w('// `git for-each-ref` do.')
w('')
w('use std.test')
w('use std.bytes')
w('use std.list')
w('use std.str')
w('use gitobj')
w('use gitref')
w('')
w('fn name_of(hex: Str) -> Str')
w('    bytes.to_str(bytes.from_hex(hex) ?? bytes.zeros(0))')
w('')
w('fn mk(name: Str, target: Str, peeled: Str) -> GitRef')
w('    let p = gitobj.oid_of_hex(peeled, GitSha1)')
w('    if str.starts_with(target, "ref:")')
w('        GitRef { name: name, target: GitRefSymbolic(str.slice(target, 4, str.len(target))), peeled: p }')
w('    else')
w('        GitRef { name: name, target: GitRefDirect(gitobj.oid_of_hex(target, GitSha1) ?? gitobj.null_oid(GitSha1)), peeled: p }')
w('')

# --- names
names = ['refs/heads/main', 'HEAD', 'refs/tags/v1.0.0', 'refs/heads/a/b/c', 'refs/heads/feature-x_1',
         'refs/heads/../../etc/passwd', 'refs/heads/.hidden', 'refs/heads/a.lock', 'refs/heads/a.lock/b',
         'refs/heads/a/.b', 'refs/heads/a..b', 'refs/heads/a b', 'refs/heads/a~1', 'refs/heads/a^',
         'refs/heads/a:b', 'refs/heads/a?', 'refs/heads/a*', 'refs/heads/a[0]', 'refs/heads/a\\b',
         'refs/heads/a@{1}', '@', 'refs/heads/@', 'refs/heads/a@b', '/refs/heads/a', 'refs/heads/a/',
         'refs/heads//a', 'refs/heads/a.', 'refs/heads/.', 'refs/heads/..', '', 'a', 'a/b', 'a/b/c.lock',
         'refs/heads/été', 'refs/heads/a\x7fb', 'refs/heads/a\x01b', 'refs/heads/a\tb',
         'refs/heads/lock', 'refs/heads/.lock', 'refs/heads/x.lockx', 'refs/heads/a...b', 'refs/heads/{a}',
         'refs/heads/a@{', 'refs/heads/@{', '-', 'refs/heads/-a', 'refs/heads/a-', 'refs/tags/v1.0.0.']
rnd = random.Random(20261029)
alpha = list('abcAB019./-_@{}~^:?*[]\\ \t.lock') + ['.lock', '..', '//', '@{', '\x00', '\x1f', '\x7f', 'é']
for _ in range(300):
    n = rnd.randint(1, 10)
    names.append('refs/heads/' + ''.join(rnd.choice(alpha) for _ in range(n)) if rnd.random() < .6
                 else ''.join(rnd.choice(alpha) for _ in range(n)))
names = [n for n in dict.fromkeys(names) if '\x00' not in n]  # a NUL cannot be passed on a command line

w('fn verdicts() -> [(Str, Bool)]')
w('    [')
rows = []
for n in names:
    r = run(['git', 'check-ref-format', '--allow-onelevel', n], check=False)
    if r.returncode not in (0, 1):
        continue    # git read the name as an option
    rows.append('        (name_of("%s"), %s)' % (n.encode().hex(), 'true' if r.returncode == 0 else 'false'))
w(',\n'.join(rows))
w('    ]')
w('')
w('@test')
w('fn test_names_are_judged_as_git_check_ref_format_judges_them() [io]')
w('    for v in verdicts()')
w('        let (name, ok) = v')
w('        test.case("${bytes.to_hex(bytes.from_str(name))}")')
w('        test.assert(gitref.is_valid_name(name) == ok)')
w('        test.assert((list.len(gitref.check_ref_format(name)) == 0) == ok)')
w('')

# --- packed refs and loose refs
repo = tempfile.mkdtemp(prefix='gitref')
run(['git', 'init', '-q', repo])
git(repo, 'config', 'user.name', 'A'); git(repo, 'config', 'user.email', 'a@x.y')
open(repo + '/f', 'w').write('x\n')
git(repo, 'add', 'f'); git(repo, 'commit', '-q', '-m', 'one')
git(repo, 'branch', '-M', 'main')
c1 = git(repo, 'rev-parse', 'HEAD').strip()
open(repo + '/f', 'w').write('y\n')
git(repo, 'commit', '-q', '-am', 'two')
c2 = git(repo, 'rev-parse', 'HEAD').strip()
git(repo, 'branch', 'feature/x', c1)
git(repo, 'branch', 'release', c1)
git(repo, 'tag', 'release', c2)             # a tag and a branch with one short name
git(repo, 'tag', 'v1', c1)
git(repo, 'tag', '-a', '-m', 'annotated', 'v2', c2)
git(repo, 'tag', '-a', '-m', 'annotated', 'v3', c1)
git(repo, 'update-ref', 'refs/remotes/origin/main', c2)
git(repo, 'update-ref', 'refs/remotes/origin/HEAD', 'refs/remotes/origin/main') if False else None
git(repo, 'symbolic-ref', 'refs/remotes/origin/HEAD', 'refs/remotes/origin/main')
git(repo, 'update-ref', 'refs/remotes/up/dev', c1)
git(repo, 'update-ref', 'refs/notes/x', c1)
git(repo, 'update-ref', 'refs/main', c1)    # shadows the short name `main` ahead of refs/heads/main
git(repo, 'pack-refs', '--all')
packed = open(repo + '/.git/packed-refs').read()
fer = git(repo, 'for-each-ref', '--format=%(refname) %(objectname) %(*objectname)').strip().split('\n')

fer = [l for l in fer if (' ' + l.split(' ')[0] + '\n') in packed]
def hexq(s): return s.encode().hex()
w('fn packed_text() -> Str')
w('    name_of("%s")' % hexq(packed))
w('')
w('@test')
w('fn test_packed_refs_read_as_for_each_ref_lists_them() [io]')
w('    match gitref.parse_packed_refs(packed_text(), GitSha1)')
w('        Err(_) => test.assert(false)')
w('        Ok(p) =>')
w('            test.case("the header capabilities")')
w('            test.assert(p.fully_peeled == %s)' % ('true' if 'fully-peeled' in packed.split('\n')[0] else 'false'))
w('            test.assert(p.sorted == %s)' % ('true' if 'sorted' in packed.split('\n')[0] else 'false'))
w('            test.assert_eq(list.len(p.refs), %d)' % len(fer))
for i, line in enumerate(fer):
    parts = line.split(' ')
    name, oid = parts[0], parts[1]
    peeled = parts[2] if len(parts) > 2 else ''
    w('            test.case("%s")' % name)
    w('            test.assert_eq_str(p.refs[%d].name, "%s")' % (i, name))
    w('            test.assert_eq_str(gitref.serialise_loose_ref(p.refs[%d]), "%s\\n")' % (i, oid))
    if peeled:
        w('            test.assert_eq_str(gitobj.oid_hex(gitref.peeled_of(p.refs[%d]) ?? gitobj.null_oid(GitSha1)), "%s")' % (i, peeled))
    else:
        w('            test.assert_none(gitref.peeled_of(p.refs[%d]))' % i)
w('')

# --- loose ref files
w('@test')
w('fn test_loose_ref_files_read_and_write_back() [io]')
head = open(repo + '/.git/HEAD').read()
w('    test.case("HEAD on a branch")')
w('    match gitref.parse_loose_ref("HEAD", name_of("%s"), GitSha1)' % hexq(head))
w('        Err(_) => test.assert(false)')
w('        Ok(r) =>')
w('            test.assert_eq_str(gitref.serialise_loose_ref(r), name_of("%s"))' % hexq(head))
w('            test.assert_none(gitref.resolve([r], "HEAD"))')
git(repo, 'update-ref', 'refs/heads/loose', c2)
loose = open(repo + '/.git/refs/heads/loose').read()
w('    test.case("a loose branch, with its newline")')
w('    match gitref.parse_loose_ref("refs/heads/loose", name_of("%s"), GitSha1)' % hexq(loose))
w('        Err(_) => test.assert(false)')
w('        Ok(r) =>')
w('            test.assert_eq_str(gitref.serialise_loose_ref(r), name_of("%s"))' % hexq(loose))
w('    test.case("trailing blanks are tolerated and the newline comes back")')
w('    match gitref.parse_loose_ref("refs/heads/loose", name_of("%s"), GitSha1)' % hexq(loose.strip() + '  \r\n'))
w('        Err(_) => test.assert(false)')
w('        Ok(r) => test.assert_eq_str(gitref.serialise_loose_ref(r), name_of("%s"))' % hexq(loose))
w('    test.case("a short id is no ref")')
w('    match gitref.parse_loose_ref("refs/heads/loose", "abc\\n", GitSha1)')
w('        Err(_) => test.assert(true)')
w('        Ok(_) => test.assert(false)')
w('')

# --- expand / shorten
allrefs = git(repo, 'for-each-ref', '--format=%(refname) %(objectname)').strip().split('\n')
refs = [(l.split(' ')[0], 'd:' + l.split(' ')[1]) for l in allrefs]
refs.append(('HEAD', 'ref:refs/heads/main'))
refs.append(('refs/remotes/origin/HEAD', 'ref:refs/remotes/origin/main'))
refs = [r for r in refs if r[0] != 'refs/remotes/origin/HEAD'] + [('refs/remotes/origin/HEAD', 'ref:refs/remotes/origin/main')]
w('fn world() -> [GitRef]')
w('    [')
rows = []
for n, t in refs:
    tgt = t[2:] if t.startswith('d:') else t
    rows.append('        mk("%s", "%s", "")' % (n, tgt))
w(',\n'.join(rows))
w('    ]')
w('')
shorts = ['main', 'release', 'v1', 'v2', 'feature/x', 'origin/main', 'up/dev', 'x', 'refs/heads/main',
          'heads/main', 'tags/release', 'heads/release', 'remotes/origin/main', 'nothing', 'notes/x', 'refs/notes/x',
          'feature', 'dev', 'up']
w('@test')
w('fn test_short_names_expand_as_rev_parse_expands_them() [io]')
for s in shorts:
    r = run(['git', '-C', repo, '-c', 'core.warnAmbiguousRefs=false', 'rev-parse', '--symbolic-full-name', s], check=False)
    lines = [l for l in r.stdout.decode().strip().split('\n') if l]
    # rev-parse echoes an unknown name; an existing ref is one of the listed full names
    full = lines[0] if lines and (lines[0] in [n for n, _ in refs]) else None
    w('    test.case("%s")' % s)
    if full:
        w('    test.assert_eq_str(gitref.expand(world(), "%s") ?? "-", "%s")' % (s, full))
    else:
        w('    test.assert_none(gitref.expand(world(), "%s"))' % s)
w('')
w('@test')
w('fn test_full_names_shorten_as_for_each_ref_shortens_them() [io]')
sh = git(repo, 'for-each-ref', '--format=%(refname) %(refname:short)').strip().split('\n')
for l in sh:
    full, short = l.split(' ', 1)
    w('    test.case("%s")' % full)
    w('    test.assert_eq_str(gitref.shorten(world(), "%s"), "%s")' % (full, short))
w('')
# --- resolve
r2 = tempfile.mkdtemp(prefix='gitchain')
run(['git', 'init', '-q', r2])
open(r2 + '/f', 'w').write('x'); git(r2, 'add', 'f'); git(r2, 'commit', '-q', '-m', 'one')
cc = git(r2, 'rev-parse', 'HEAD').strip()
git(r2, 'update-ref', 'refs/heads/end', cc)
w('fn chain(n: Int) -> [GitRef]')
w('    var refs: [GitRef] = [mk("refs/heads/end", "%s", "")]' % cc)
w('    var prev = "refs/heads/end"')
w('    for i in 0..n')
w('        let name = "refs/heads/s${i}"')
w('        list.push(refs, mk(name, "ref:" + prev, ""))')
w('        prev = name')
w('    refs')
w('')
w('@test')
w('fn test_symbolic_chains_resolve_as_far_as_git_follows_them() [io]')
prev = 'refs/heads/end'
for i in range(0, 9):
    name = 'refs/heads/s%d' % i
    git(r2, 'symbolic-ref', name, prev)
    prev = name
    ok = run(['git', '-C', r2, 'rev-parse', '--verify', '-q', name], check=False).returncode == 0
    w('    test.case("a chain of %d")' % (i + 1))
    w('    test.assert(gitref.resolve(chain(%d), "%s") == %s)' % (i + 1, name, ('Some(gitobj.oid_of_hex("%s", GitSha1) ?? gitobj.null_oid(GitSha1))' % cc) if ok else 'None'))

# --- merge of loose and packed refs, and pattern selection
m = new_repo = None
mrepo = tempfile.mkdtemp(prefix='gitmerge')
run(['git', 'init', '-q', mrepo])
git(mrepo, 'config', 'user.name', 'A'); git(mrepo, 'config', 'user.email', 'a@x.y')
for i in range(3):
    open(mrepo + '/f', 'w').write('v%d\n' % i)
    git(mrepo, 'add', 'f'); git(mrepo, 'commit', '-q', '-m', 'c%d' % i)
    git(mrepo, 'tag', 'old%d' % i)
git(mrepo, 'branch', '-M', 'main')
git(mrepo, 'branch', 'topic', 'old0')
git(mrepo, 'tag', '-a', '-m', 'ann', 'v1', 'old1')
git(mrepo, 'update-ref', 'refs/remotes/origin/main', 'old2')
git(mrepo, 'pack-refs', '--all')
git(mrepo, 'update-ref', 'refs/heads/topic', 'old2')       # a loose file over a packed ref
git(mrepo, 'update-ref', 'refs/heads/fresh', 'old1')       # loose only
git(mrepo, 'tag', 'old3', 'old0')                          # loose only
git(mrepo, 'update-ref', '-d', 'refs/tags/old1')           # gone from packed-refs
loose_files = []
base = mrepo + '/.git/'
for root, _, files in os.walk(base + 'refs'):
    for f in files:
        full = os.path.join(root, f)
        loose_files.append((full[len(base):], open(full).read()))
loose_files.sort()
packed_text = open(base + 'packed-refs').read()
final = git(mrepo, 'for-each-ref', '--format=%(refname) %(objectname)').strip().split('\n')

w('@test')
w('fn test_loose_refs_win_over_packed_ones_as_for_each_ref_lists_them() [io]')
w('    var loose: [GitRef] = []')
for name, content in loose_files:
    w('    match gitref.parse_loose_ref("%s", name_of("%s"), GitSha1)' % (name, hexq(content)))
    w('        Ok(r) => list.push(loose, r)')
    w('        Err(_) => test.assert(false)')
w('    match gitref.parse_packed_refs(name_of("%s"), GitSha1)' % hexq(packed_text))
w('        Err(_) => test.assert(false)')
w('        Ok(p) =>')
w('            let merged = gitref.merge_sources(loose, p)')
w('            test.assert_eq(list.len(merged), %d)' % len(final))
for i, l in enumerate(final):
    n, o = l.split(' ')
    w('            test.assert_eq_str(merged[%d].name, "%s")' % (i, n))
    w('            test.assert_eq_str(gitref.serialise_loose_ref(merged[%d]), "%s\\n")' % (i, o))
packed_names = [l.split(' ')[1] for l in packed_text.split('\n') if l and l[0] not in '#^']
w('            test.case("a null loose ref deletes the packed one")')
w('            let tomb = GitRef { name: "%s", target: GitRefDirect(gitobj.null_oid(GitSha1)), peeled: None }' % packed_names[0])
w('            let cut = gitref.merge_sources([tomb], p)')
w('            test.assert_eq(list.len(cut), %d)' % (len(packed_names) - 1))
fdst = tempfile.mkdtemp(prefix='gitfetch')
run(['git', 'init', '-q', fdst])
for pat in ('refs/tags/*', 'refs/heads/*', 'refs/remotes/*', 'refs/*', 'refs/heads/main', 'refs/heads/nothing', 'refs/tags/old2', 'refs/remotes/origin/*'):
    spec = pat + ':refs/xx/' + ('*' if pat.endswith('*') else 'one')
    r = run(['git', '-C', fdst, 'fetch', '-n', '--dry-run', '-v', mrepo, spec], check=False)
    names = []
    for line in (r.stderr.decode() + r.stdout.decode()).split('\n'):
        if ' -> refs/xx/' in line:
            rest = line.split(' -> refs/xx/')[1].strip()
            names.append(pat if not pat.endswith('*') else pat[:-1] + rest)
    names.sort()
    w('            test.case("selecting %s")' % pat)
    w('            let chosen = gitref.matching(merged, "%s")' % pat)
    w('            test.assert_eq(list.len(chosen), %d)' % len(names))
    for k, n in enumerate(names):
        w('            test.assert_eq_str(chosen[%d].name, "%s")' % (k, n))
w('')
open('tests/gitref_git_tests.nv', 'w').write('\n'.join(out) + '\n')
