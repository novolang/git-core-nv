#!/usr/bin/env python3
"""Writes tests/gitindex_git_tests.nv from index files the installed git wrote.

Each scenario is a repository whose `.git/index` is embedded as hex.  What the
parser must report is read from `git ls-files -v --stage --debug`, the root
tree the entries must build is `git write-tree`, the version-2 bytes a
version-4 index must be written as are what `git update-index --index-version 2`
leaves, and the stat comparison is checked against whether `git diff-files`
notices a change to a file that has been given a cached stat block.

Run from the package root:  python3 tools/gen_index.py
"""
import os, subprocess, sys, tempfile, time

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

def new_repo(fmt='sha1'):
    d = tempfile.mkdtemp(prefix='gitindex')
    subprocess.run(['git', 'init', '-q', '--object-format=' + fmt, d], check=True, env=ENV)
    git(d, 'config', 'user.name', 'A'); git(d, 'config', 'user.email', 'a@x.y')
    return d

def put(repo, path, content, mode=None):
    full = repo + '/' + path
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, 'w').write(content)
    old = time.time() - 7200
    os.utime(full, (old, old))
    if mode: os.chmod(full, mode)

def listing(repo):
    out = git(repo, 'ls-files', '-v', '--stage', '--debug').split('\n')
    entries = []
    i = 0
    while i < len(out) and out[i]:
        head, path = out[i].split('\t', 1)
        tag, mode, oid, stage = head.split(' ')
        c = out[i + 1].split(); m = out[i + 2].split(); dv = out[i + 3].split(); ug = out[i + 4].split(); sz = out[i + 5].split()
        ct = c[1].split(':'); mt = m[1].split(':')
        flags = int(sz[3], 16)
        entries.append(dict(path=path, mode=int(mode, 8), oid=oid, stage=int(stage), tag=tag,
                            ctime=(int(ct[0]), int(ct[1])), mtime=(int(mt[0]), int(mt[1])),
                            dev=int(dv[1]), ino=int(dv[3]), uid=int(ug[1]), gid=int(ug[3]),
                            size=int(sz[1]), assume=bool(flags & 0x8000), skip=bool(flags & 0x40000000)))
        i += 6
    return entries

def index_bytes(repo):
    return open(repo + '/.git/index', 'rb').read()

scen = []   # name, fmt, index bytes, entries, root tree (or None), v2 bytes (or None)

# --- S1: an ordinary committed repository
r = new_repo()
put(r, 'a.txt', 'alpha\n'); put(r, 'b.txt', 'beta\n'); put(r, 'b-1', 'dash\n')
put(r, 'b/c.txt', 'c\n'); put(r, 'b/d/e.txt', 'e\n'); put(r, 'run.sh', '#!/bin/sh\n', 0o755)
put(r, 'empty', ''); os.symlink('a.txt', r + '/link')
git(r, 'add', '-A')
git(r, 'update-index', '--add', '--cacheinfo', '160000,%s,sub' % ('1' * 40))
git(r, 'commit', '-q', '-m', 'one')
scen.append(('plain', 'sha1', r, True))

# --- S2: a merge with a conflict, and one conflict resolved
r = new_repo()
put(r, 'f', 'base\n'); put(r, 'g', 'base\n'); put(r, 'h', 'base\n')
git(r, 'add', '-A'); git(r, 'commit', '-q', '-m', 'base'); git(r, 'branch', '-M', 'main')
git(r, 'checkout', '-q', '-b', 'other')
put(r, 'f', 'other\n'); put(r, 'g', 'other\n'); git(r, 'commit', '-q', '-am', 'other')
git(r, 'checkout', '-q', 'main')
put(r, 'f', 'mine\n'); put(r, 'g', 'mine\n'); git(r, 'commit', '-q', '-am', 'mine')
git(r, 'merge', 'other', check=False)
put(r, 'g', 'fixed\n'); git(r, 'add', 'g')
scen.append(('conflict', 'sha1', r, False))

# --- S3: skip-worktree and assume-unchanged, which need version 3 for one of them
r = new_repo()
put(r, 'x', 'x\n'); put(r, 'y/z', 'z\n'); put(r, 'w', 'w\n')
git(r, 'add', '-A'); git(r, 'commit', '-q', '-m', 'one')
git(r, 'update-index', '--skip-worktree', 'y/z'); git(r, 'update-index', '--assume-unchanged', 'w')
scen.append(('flags', 'sha1', r, True))

# --- S4: version 4, written with prefix compression
r = new_repo()
for p in ('src/a.nv', 'src/b.nv', 'src/lib/x.nv', 'src/lib/xy.nv', 'src/lib/y/z.nv', 'top.txt', 'tops.txt'):
    put(r, p, p + '\n')
git(r, 'add', '-A'); git(r, 'commit', '-q', '-m', 'one')
git(r, 'update-index', '--index-version', '4')
scen.append(('version4', 'sha1', r, True))

# --- S5: SHA-256
r = new_repo('sha256')
put(r, 'a.txt', 'alpha\n'); put(r, 'd/b.txt', 'beta\n'); put(r, 'd/e/c.txt', 'c\n')
git(r, 'add', '-A'); git(r, 'commit', '-q', '-m', 'one')
scen.append(('sha256', 'sha256', r, True))

# --- S6: a path longer than the 12-bit length field, and an untracked cache
r = new_repo()
put(r, 'a', 'a\n')
git(r, 'add', 'a')
blob = git(r, 'hash-object', '-w', '--stdin', data='long\n').strip()
long_path = '/'.join(['d' * 90] * 50) + '/' + 'f' * 40
git(r, 'update-index', '--add', '--cacheinfo', '100644,%s,%s' % (blob, long_path))
git(r, 'config', 'core.untrackedCache', 'true'); git(r, 'update-index', '--untracked-cache')
git(r, 'status', '-s', '--untracked-files=all', check=False)
scen.append(('long', 'sha1', r, False))

out = []
w = out.append
w('// gitindex_git_tests.nv — the index file against indexes the git installed on the')
w('// machine that wrote this file wrote.')
w('//')
w('// Written by `python3 tools/gen_index.py`.  Each index below is a `.git/index`')
w('// git produced; the entries are what `git ls-files -v --stage --debug` lists,')
w('// the root tree they build is `git write-tree`, a version-4 index is written')
w('// back as the version-2 file `git update-index --index-version 2` leaves, and')
w('// the stat comparison is judged by whether `git diff-files` notices a change.')
w('')
w('use std.test')
w('use std.bytes')
w('use std.list')
w('use std.str')
w('use gitobj')
w('use gitindex')
w('')
w('fn raw(h: Str) -> Bytes')
w('    bytes.from_hex(h) ?? bytes.zeros(0)')
w('')
w('fn algo_of(name: Str) -> GitHashAlgo')
w('    if name == "sha256"')
w('        GitSha256')
w('    else')
w('        GitSha1')
w('')
w('fn octal(n: Int) -> Str')
w('    if n == 0')
w('        return "0"')
w('    var out = ""')
w('    var v = n')
w('    while v > 0')
w("        out = str.from_byte('0' + v % 8) + out")
w('        v = v / 8')
w('    out')
w('')
w('// path, mode, oid, stage, ctime s:ns, mtime s:ns, dev, ino, uid, gid, size, assume-valid, skip-worktree')
w('fn line_of(ix: GitIndex, e: GitIndexEntry) -> Str')
w('    let s = e.stat')
w('    "${gitindex.path_of(e, ix.paths)} ${octal(s.mode)} ${gitobj.oid_hex(e.oid)} ${e.stage} ${s.ctime_seconds}:${s.ctime_nanos} ${s.mtime_seconds}:${s.mtime_nanos} ${s.dev} ${s.ino} ${s.uid} ${s.gid} ${s.size} ${e.assume_valid} ${e.skip_worktree}"')
w('')
w('fn check_listing(ix: GitIndex, expected: [Str])')
w('    test.assert_eq(list.len(ix.entries), list.len(expected))')
w('    for i in 0..list.len(expected)')
w('        test.assert_eq_str(line_of(ix, ix.entries[i]), expected[i])')
w('')
w('fn shorten(s: Str) -> Str')
w('    if str.len(s) > 60')
w('        str.slice(s, 0, 60)')
w('    else')
w('        s')
w('')
w('fn sort_key(name: Str, mode: Int) -> Str')
w('    if mode == 0o40000')
w('        name + "/"')
w('    else')
w('        name')
w('')
w('// The id of the tree the index builds, one directory at a time.')
w('fn tree_id(ix: GitIndex, prefix: Str) -> Str')
w('    match gitindex.tree_level(ix, ix.paths, prefix)')
w('        Err(e) => e.message()')
w('        Ok(level) =>')
w('            var items: [(Str, Int, [u8])] = []')
w('            for e in level.entries')
w('                list.push(items, (gitobj.span_str(ix.paths, e.name_at, e.name_len), e.mode, e.oid.bytes))')
w('            for d in level.subdirectories')
w('                let id = gitobj.oid_of_hex(tree_id(ix, d), ix.algo) ?? gitobj.null_oid(ix.algo)')
w('                let trimmed = str.slice(d, 0, str.len(d) - 1)')
w('                var name = trimmed')
w('                var at = 0')
w('                while at < str.len(trimmed)')
w('                    if str.byte_at_or(trimmed, at, 0) == \'/\'')
w('                        name = str.slice(trimmed, at + 1, str.len(trimmed))')
w('                    at = at + 1')
w('                list.push(items, (name, 0o40000, id.bytes))')
w('            list.sort_by(items, x => sort_key(x.0, x.1))')
w('            var parts: [Bytes] = []')
w('            for it in items')
w('                list.push(parts, bytes.from_str(octal(it.1) + " " + it.0))')
w('                list.push(parts, bytes.zeros(1))')
w('                list.push(parts, bytes.from_byte_list(it.2))')
w('            gitobj.oid_hex(gitobj.oid_of(GitKindTree, bytes.concat(parts), ix.algo))')
w('')

for name, fmt, repo, has_tree in scen:
    ib = index_bytes(repo)
    ents = listing(repo)
    v2 = None
    if name == 'version4':
        git(repo, 'update-index', '--index-version', '2')
        v2 = index_bytes(repo)
    tree = git(repo, 'write-tree', check=False).strip() if all(e['stage'] == 0 for e in ents) else None
    w('fn index_%s() -> Bytes' % name)
    w('    raw("%s")' % ib.hex())
    w('')
    lines = ['%s %o %s %d %d:%d %d:%d %d %d %d %d %d %s %s' % (e['path'], e['mode'], e['oid'], e['stage'],
             e['ctime'][0], e['ctime'][1], e['mtime'][0], e['mtime'][1], e['dev'], e['ino'], e['uid'], e['gid'],
             e['size'], str(e['assume']).lower(), str(e['skip']).lower()) for e in ents]
    w('fn listing_%s() -> [Str]' % name)
    w('    [')
    w(',\n'.join('        "%s"' % l for l in lines))
    w('    ]')
    w('')
    t = ['@test', 'fn test_the_%s_index_reads_as_git_lists_it() [io]' % name]
    t.append('    match gitindex.parse(index_%s(), algo_of("%s"))' % (name, fmt))
    t.append('        Err(e) => test.assert_eq_str(e.message(), "")')
    t.append('        Ok(ix) =>')
    t.append('            test.assert_eq(ix.version, %d)' % (4 if name == 'version4' else 3 if name == 'flags' else 2))
    t.append('            check_listing(ix, listing_%s())' % name)
    if name != 'version4':
        t.append('            test.case("written back it is the same file")')
        t.append('            test.assert(gitindex.serialise(ix, ix.paths) == Ok(index_%s()))' % name)
    else:
        w('fn version2_of_version4() -> Bytes')
        w('    raw("%s")' % v2.hex())
        w('')
        t.append('            test.case("a version 4 index is written as version 2")')
        t.append('            test.assert(gitindex.serialise(ix, ix.paths) == Ok(version2_of_version4()))')
    if tree:
        t.append('            test.case("the tree the entries build")')
        t.append('            test.assert_eq_str(tree_id(ix, ""), "%s")' % tree)
    for sig in ('TREE', 'REUC', 'UNTR'):
        has = ib.find(sig.encode(), 12) >= 0
        t.append('            test.case("the %s extension is %s")' % (sig, 'kept' if has else 'absent'))
        t.append('            test.assert(%sgitindex.extension_of(ix, "%s") == None)' % ('not ' if has else '', sig) if False else
                 '            test.assert(%s)' % ('gitindex.extension_of(ix, "%s") != None' % sig if has else 'gitindex.extension_of(ix, "%s") == None' % sig))
    w('\n'.join(t)); w('')

# ---------------------------------------------------------------- stat comparison
import random, shutil
R_ = random.Random(31)
T0 = int(time.time()) - 7200
def mk_file(repo, name, content, ns):
    full = repo + '/' + name
    open(full, 'w').write(content)
    os.utime(full, ns=(T0 * 10**9 + ns, T0 * 10**9 + ns))

rows = []
mutations = ['unchanged', 'same size, mtime restored', 'same size, mtime nanoseconds differ', 'same size, mtime second differs',
             'size differs', 'new inode, same size and mtime', 'executable bit set']
for m in mutations:
    repo = new_repo()
    mk_file(repo, 'f', 'aaaa\n', 123456789)
    git(repo, 'add', 'f'); git(repo, 'commit', '-q', '-m', 'one')
    e = listing(repo)[0]
    if m == 'same size, mtime restored':
        mk_file(repo, 'f', 'bbbb\n', 123456789)
    elif m == 'same size, mtime nanoseconds differ':
        mk_file(repo, 'f', 'bbbb\n', 123456790)
    elif m == 'same size, mtime second differs':
        open(repo + '/f', 'w').write('bbbb\n'); os.utime(repo + '/f', ns=((T0 + 1) * 10**9 + 123456789,) * 2)
    elif m == 'size differs':
        mk_file(repo, 'f', 'bbbbb\n', 123456789)
    elif m == 'new inode, same size and mtime':
        mk_file(repo, 'f.new', 'bbbb\n', 123456789); os.replace(repo + '/f.new', repo + '/f')
    elif m == 'executable bit set':
        os.chmod(repo + '/f', 0o755)
    st = os.lstat(repo + '/f')
    cur = (st.st_ctime_ns // 10**9, st.st_ctime_ns % 10**9, st.st_mtime_ns // 10**9, st.st_mtime_ns % 10**9,
           st.st_dev, st.st_ino, st.st_mode, st.st_uid, st.st_gid, st.st_size)
    was = (e['ctime'][0], e['ctime'][1], e['mtime'][0], e['mtime'][1], e['dev'], e['ino'], e['mode'], e['uid'], e['gid'], e['size'])
    verdicts = []
    for trust in ('true', 'false'):
        for check in ('default', 'minimal'):
            r = subprocess.run(['git', '-C', repo, '-c', 'core.trustCtime=' + trust, '-c', 'core.checkStat=' + check,
                                'diff-files', '--name-only'], capture_output=True, env=ENV)
            verdicts.append((trust, check, 'f' in r.stdout.decode().split()))
    rows.append((m, was, cur, verdicts))
    shutil.rmtree(repo)

w('fn stat_of(n: [Int]) -> GitStat')
w('    gitindex.stat_of(n[0], n[1], n[2], n[3], n[4], n[5], n[6], n[7], n[8], n[9])')
w('')
w('fn entry_with(s: GitStat) -> GitIndexEntry')
w('    GitIndexEntry { stat: s, oid: gitobj.oid_of(GitKindBlob, bytes.from_str("aaaa\\n"), GitSha1), stage: 0, assume_valid: false, skip_worktree: false, path_at: 0, path_len: 1 }')
w('')
w('// what was cached, what the file reports now, and for each of the four settings')
w('// of core.trustCtime and core.checkStat whether git noticed the change')
w('fn stat_cases() -> [(Str, [Int], [Int], [Bool])]')
w('    [')
w(',\n'.join(('        ("%s", %s, %s, %s)' % (m, list(wa), list(cu), [str(v[2]).lower() for v in vs])).replace("'", '')
              for m, wa, cu, vs in rows))
w('    ]')
w('')
w('@test')
w('fn test_a_changed_file_is_noticed_when_git_notices_it() [io]')
w('    for c in stat_cases()')
w('        let (name, was, now, noticed) = c')
w('        let e = entry_with(stat_of(was))')
w('        test.case(name)')
w('        test.assert(gitindex.needs_rehash(e, stat_of(now), true, true) == noticed[0])')
w('        test.assert(gitindex.needs_rehash(e, stat_of(now), true, false) == noticed[1])')
w('        test.assert(gitindex.needs_rehash(e, stat_of(now), false, true) == noticed[2])')
w('        test.assert(gitindex.needs_rehash(e, stat_of(now), false, false) == noticed[3])')
w('')

# ---------------------------------------------------------------- keeping the index in order
vocab = ['a', 'b', 'ab', 'a.b', 'a-b', 'a/b', 'a/b/c', 'a.b/c', 'a0', 'A', 'B/x', 'z', 'zz', 'a/z', 'a b', '_x', 'a_b/c', 'ab/c', 'b/', 'a.txt', 'a/b.txt']
vocab = [v for v in vocab if not v.endswith('/')]
names = sorted(set(vocab + ['%s%d' % (R_.choice(['m/', 'n/o/', '', 'q.']), R_.randint(0, 20)) for _ in range(30)]))
names = [n for n in names if not any(m.startswith(n + '/') for m in names)]
R_.shuffle(names)
repo = new_repo()
blob = git(repo, 'hash-object', '-w', '--stdin', data='x\n').strip()
lines = []
stages = {}
for n in names:
    k = R_.choice([0, 0, 0, 1, 2, 3])
    if k == 0: st = [0]
    else: st = sorted(R_.sample([1, 2, 3], R_.randint(1, 3)))
    stages[n] = st
    for g in st:
        lines.append('100644 %s %d\t%s' % (blob, g, n))
git(repo, 'update-index', '--index-info', data='\n'.join(lines) + '\n')
order = [(l.split('\t')[1], int(l.split('\t')[0].split(' ')[2])) for l in git(repo, 'ls-files', '--stage').strip().split('\n')]
unmerged = sorted(set(l.split('\t')[1] for l in git(repo, 'ls-files', '--unmerged').strip().split('\n') if l))
removed = names[:4]
for n in removed:
    git(repo, 'update-index', '--force-remove', '--', n) if all(g == 0 for g in stages[n]) else git(repo, 'update-index', '--index-info', data=''.join('0 %s\t%s\n' % ('0' * 40, n) for _ in [0]))
order_after = [(l.split('\t')[1], int(l.split('\t')[0].split(' ')[2])) for l in git(repo, 'ls-files', '--stage').strip().split('\n') if l]

w('fn names() -> [Str]')
w('    [' + ', '.join('"%s"' % n for n in names) + ']')
w('')
w('// the (name index, stage) pairs in the order they are added')
w('fn adds() -> [(Int, Int)]')
w('    [' + ', '.join('(%d, %d)' % (names.index(n), g) for n in names for g in stages[n]) + ']')
w('')
w('fn buffer() -> Bytes')
w('    bytes.from_str(str.join(names(), ""))')
w('')
w('fn entry_for(i: Int, stage: Int) -> GitIndexEntry')
w('    var at = 0')
w('    for k in 0..i')
w('        at = at + str.len(names()[k])')
w('    GitIndexEntry { stat: stat_of([0, 0, 0, 0, 0, 0, 33188, 0, 0, 2]), oid: gitobj.oid_of(GitKindBlob, bytes.from_str("x\\n"), GitSha1), stage: stage, assume_valid: false, skip_worktree: false, path_at: at, path_len: str.len(names()[i]) }')
w('')
w('fn pairs(ix: GitIndex) -> [Str]')
w('    var out: [Str] = []')
w('    for e in ix.entries')
w('        list.push(out, "${gitindex.path_of(e, buffer())}:${e.stage}")')
w('    out')
w('')
w('fn built() -> GitIndex')
w('    var ix = gitindex.empty(2, GitSha1)')
w('    for a in adds()')
w('        ix = gitindex.with_entry(ix, entry_for(a.0, a.1), buffer())')
w('    ix')
w('')
w('@test')
w('fn test_entries_are_kept_in_the_order_git_keeps_them() [io]')
w('    let ix = built()')
w('    test.assert_eq(list.len(ix.entries), %d)' % len(order))
w('    let got = pairs(ix)')
for i, (n, g) in enumerate(order):
    w('    test.assert_eq_str(got[%d], "%s:%d")' % (i, n, g))
w('    test.case("adding an entry that is there replaces it")')
w('    let again = gitindex.with_entry(ix, entry_for(adds()[0].0, adds()[0].1), buffer())')
w('    test.assert_eq(list.len(again.entries), %d)' % len(order))
w('    test.case("a path is found by its name and stage, wherever it sits")')
w('    for a in adds()')
w('        match gitindex.entry_of(ix, buffer(), names()[a.0], a.1)')
w('            Some(e) => test.assert_eq(e.stage, a.1)')
w('            None => test.assert(false)')
w('    test.assert_none(gitindex.entry_of(ix, buffer(), "no such path", 0))')
w('')
w('@test')
w('fn test_conflicts_are_the_paths_git_lists_as_unmerged() [io]')
w('    let got = gitindex.conflicts(built(), buffer())')
w('    test.assert_eq(list.len(got), %d)' % len(unmerged))
for i, n in enumerate(unmerged):
    w('    test.assert_eq_str(got[%d], "%s")' % (i, n))
w('')
w('@test')
w('fn test_removing_a_path_takes_every_stage_of_it() [io]')
w('    var ix = built()')
for n in removed:
    w('    ix = gitindex.without_path(ix, buffer(), "%s")' % n)
w('    let got = pairs(ix)')
w('    test.assert_eq(list.len(got), %d)' % len(order_after))
for i, (n, g) in enumerate(order_after):
    w('    test.assert_eq_str(got[%d], "%s:%d")' % (i, n, g))
w('')

open('tests/gitindex_git_tests.nv', 'w').write('\n'.join(out) + '\n')
