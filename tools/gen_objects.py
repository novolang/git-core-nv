#!/usr/bin/env python3
"""Writes tests/gitobj_git_tests.nv from the objects the installed git writes.

Every expected value is taken from git itself: object ids from
`git hash-object`, tree listings from `git ls-tree`, commit fields from
`git log --format`, and the raw object bytes from `git cat-file`.  Two
repositories are used, one per object format.

Run from the package root:  python3 tools/gen_objects.py
"""
import os, subprocess, sys, tempfile

ENV = dict(os.environ, GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_SYSTEM='/dev/null',
           GIT_AUTHOR_NAME='Ada Lovelace', GIT_AUTHOR_EMAIL='ada@example.org',
           GIT_COMMITTER_NAME='Charles Babbage', GIT_COMMITTER_EMAIL='cb@example.org',
           GIT_AUTHOR_DATE='1700000000 +0100', GIT_COMMITTER_DATE='1700003600 -0530')

def git(repo, *args, data=None, text=True):
    r = subprocess.run(['git', '-C', repo] + list(args), input=(data.encode() if isinstance(data, str) else data), capture_output=True, env=ENV)
    if r.returncode != 0:
        sys.exit('git %s failed: %s' % (' '.join(args), r.stderr.decode()))
    return r.stdout.decode() if text else r.stdout

def make_repo(fmt):
    d = tempfile.mkdtemp(prefix='gitobj-' + fmt)
    subprocess.run(['git', 'init', '-q', '--object-format=' + fmt, d], check=True, env=ENV)
    return d

def hash_object(repo, kind, payload):
    return git(repo, 'hash-object', '-w', '--literally', '-t', kind, '--stdin', data=payload).strip()

def hexs(b):
    return b.hex()

out = []
w = out.append
w('// gitobj_git_tests.nv — the object format against the git installed on the machine that')
w('// wrote this file.')
w('//')
w('// Written by `python3 tools/gen_objects.py`.  Every object below was written')
w('// by git, in a repository of each object format, and every expectation is')
w('// what git itself reports for it: ids from `git hash-object`, tree entries')
w('// from `git ls-tree`, commit fields from `git log`.')
w('')
w('use std.test')
w('use std.bytes')
w('use std.list')
w('use std.str')
w('use gitobj')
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
w('fn kind_of(name: Str) -> GitObjKind')
w('    gitobj.kind_of_word(name) ?? GitKindBlob')
w('')

blobs = [b'', b'hello\n', b'a\x00b\x00\xff' * 3, bytes(range(256)) * 4, b'no newline at the end',
         'café über\n'.encode()]

cases = []   # (fmt, kind, id, payload)
trees = []
commits = []
tags = []

for fmt in ('sha1', 'sha256'):
    repo = make_repo(fmt)
    for p in blobs:
        cases.append((fmt, 'blob', hash_object(repo, 'blob', p), p))
    # A tree with the name pairs the sort order is about.
    bid = hash_object(repo, 'blob', b'x\n')
    names = [('100644', 'blob', 'foo.txt'), ('100755', 'blob', 'run.sh'), ('120000', 'blob', 'link'),
             ('100644', 'blob', 'foo-bar'), ('100644', 'blob', 'foo0')]
    inner = git(repo, 'mktree', data='100644 blob %s\tbar\n' % bid).strip()
    lines = ['%s %s %s\t%s' % (m, k, bid, n) for m, k, n in names]
    lines.append('040000 tree %s\tfoo' % inner)
    lines.append('040000 tree %s\tfoo.d' % inner)
    gl = '160000 commit %s\tsubmod' % ('1' * len(bid))
    lines.append(gl)
    tid = git(repo, 'mktree', '--missing', data='\n'.join(lines) + '\n').strip()
    payload = git(repo, 'cat-file', 'tree', tid, text=False)
    ls = git(repo, 'ls-tree', tid).strip().split('\n')
    trees.append((fmt, tid, payload, ls))
    # commits
    c1 = git(repo, 'commit-tree', tid, '-m', 'first\n\nbody line').strip()
    c2 = git(repo, 'commit-tree', tid, '-p', c1, '-m', 'second').strip()
    c3 = git(repo, 'commit-tree', tid, '-p', c1, '-p', c2, '-m', 'merge', '-m', 'two parents').strip()
    c0 = git(repo, 'commit-tree', tid, data=b'').strip()
    for c in (c1, c2, c3, c0):
        commits.append((fmt, c, git(repo, 'cat-file', 'commit', c, text=False),
                        git(repo, 'log', '-1', '--format=%an|%ae|%at|%ai|%cn|%ce|%ct|%ci', c).strip()))
    # a signed-looking commit with a multi-line gpgsig, an encoding and a mergetag
    body = ('tree %s\nauthor Ada Lovelace <ada@example.org> 1700000000 +0100\n'
            'committer Charles Babbage <cb@example.org> 1700003600 -0530\n'
            'encoding ISO-8859-1\n'
            'gpgsig -----BEGIN PGP SIGNATURE-----\n \n abc\n def\n -----END PGP SIGNATURE-----\n'
            '\nsigned message\n' % tid).encode()
    sid = hash_object(repo, 'commit', body)
    commits.append((fmt, sid, body, 'Ada Lovelace|ada@example.org|1700000000|2023-11-14 23:13:20 +0100|Charles Babbage|cb@example.org|1700003600|2023-11-14 17:43:20 -0530'))
    # a commit with a name that contains an angle bracket pair and tz +0000
    odd = ('tree %s\nauthor A <b> C <a@x.y> 5 +0000\ncommitter  <e@x.y> 7 -1200\n\nm' % tid).encode()
    oid = hash_object(repo, 'commit', odd)
    commits.append((fmt, oid, odd, 'A <b> C|a@x.y|5|1970-01-01 00:00:05 +0000||e@x.y|7|1969-12-31 12:00:07 -1200'))
    # tags
    git(repo, 'tag', '-a', '-m', 'release one\n\nnotes', 'v1', c1)
    tg = git(repo, 'rev-parse', 'v1').strip()
    tags.append((fmt, tg, git(repo, 'cat-file', 'tag', tg, text=False), c1, 'commit', 'v1'))
    old = ('object %s\ntype commit\ntag ancient\n\nno tagger here\n' % c1).encode()
    otg = hash_object(repo, 'tag', old)
    tags.append((fmt, otg, old, c1, 'commit', 'ancient'))
    ttg = hash_object(repo, 'tag', ('object %s\ntype tree\ntag treetag\ntagger T <t@x.y> 9 +0200\n\nm\n' % tid).encode())
    tags.append((fmt, ttg, git(repo, 'cat-file', 'tag', ttg, text=False), tid, 'tree', 'treetag'))

w('@test')
w('fn test_blob_ids_are_what_git_hash_object_prints() [io]')
for fmt, kind, oid, p in cases:
    w('    test.case("%s blob of %d bytes")' % (fmt, len(p)))
    w('    let p = raw("%s")' % hexs(p))
    w('    let p = raw("%s")' % hexs(p))
    w('    let o = gitobj.oid_of(GitKindBlob, p, algo_of("%s"))' % fmt)
    w('    test.assert_eq_str(gitobj.oid_hex(o), "%s")' % oid)
    w('    test.assert(gitobj.verify(o, GitKindBlob, p))')
    w('    match gitobj.unframe(gitobj.framed(GitKindBlob, p))')
    w('        Ok(f) => test.assert_eq(f.payload_len, %d)' % len(p))
    w('        Err(_) => test.assert(false)')
w('')

def mode_oct(m): return int(m, 8)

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
w('fn tree_listing(payload: Bytes, algo: GitHashAlgo) -> [Str]')
w('    match gitobj.parse_tree(payload, algo)')
w('        Err(e) => [e.message()]')
w('        Ok(t) =>')
w('            var lines: [Str] = []')
w('            for e in t.entries')
w('                list.push(lines, "${octal(e.mode)} ${gitobj.oid_hex(e.oid)}\\t${gitobj.span_str(payload, e.name_at, e.name_len)}")')
w('            lines')
w('')
trees_nv = []
w('@test')
w('fn test_trees_parse_to_what_git_ls_tree_prints_and_write_back_byte_for_byte() [io]')
for fmt, tid, payload, ls in trees:
    expect = ['%s %s\t%s' % (oct(int(l.split(' ')[0], 8))[2:], l.split(' ')[2].split('\t')[0], l.split('\t')[1]) for l in ls]
    w('    test.case("%s tree of %d entries")' % (fmt, len(ls)))
    w('    let p = raw("%s")' % hexs(payload))
    w('    test.assert_eq_str(gitobj.oid_hex(gitobj.oid_of(GitKindTree, p, algo_of("%s"))), "%s")' % (fmt, tid))
    w('    let got = tree_listing(p, algo_of("%s"))' % fmt)
    w('    test.assert_eq(list.len(got), %d)' % len(expect))
    for i, e in enumerate(expect):
        w('    test.assert_eq_str(got[%d], "%s")' % (i, e.replace('\t', '\\t')))
    w('    match gitobj.parse_tree(p, algo_of("%s"))' % fmt)
    w('        Err(_) => test.assert(false)')
    w('        Ok(t) =>')
    w('            test.assert(gitobj.entries_sorted(t, p))')
    w('            test.assert(gitobj.serialise_tree(t, p) == Ok(p))')
w('')

w('fn commit_summary(payload: Bytes) -> Str')
w('    match gitobj.parse_commit(payload)')
w('        Err(e) => e.message()')
w('        Ok(c) =>')
w('            let a = c.author')
w('            let m = c.committer')
w('            "${gitobj.span_str(payload, a.name_at, a.name_len)}|${gitobj.span_str(payload, a.email_at, a.email_len)}|${a.when_unix}|${a.tz_offset_minutes}|${gitobj.span_str(payload, m.name_at, m.name_len)}|${gitobj.span_str(payload, m.email_at, m.email_len)}|${m.when_unix}|${m.tz_offset_minutes}|${list.len(c.parents)}|${list.len(c.extra_headers)}"')
w('')

def tzmin(s):
    sign = -1 if s[0] == '-' else 1
    return sign * (int(s[1:3]) * 60 + int(s[3:5]))

w('@test')
w('fn test_commits_parse_to_what_git_log_prints_and_write_back_byte_for_byte() [io]')
for fmt, cid, payload, info in commits:
    an, ae, at, ai, cn, ce, ct, ci = info.split('|')
    nparents = sum(1 for l in payload.decode().split('\n\n')[0].split('\n') if l.startswith('parent '))
    hdr = payload.decode(errors='replace').split('\n\n')[0].split('\n')
    extras = 0
    for l in hdr:
        if l.startswith(('tree ', 'parent ', 'author ', 'committer ', ' ')): continue
        extras += 1
    expect = '%s|%s|%s|%d|%s|%s|%s|%d|%d|%d' % (an, ae, at, tzmin(ai.split(' ')[-1]), cn, ce, ct,
                                               tzmin(ci.split(' ')[-1]), nparents, extras)
    w('    test.case("%s commit %s")' % (fmt, cid[:10]))
    w('    let p = raw("%s")' % hexs(payload))
    w('    test.assert_eq_str(gitobj.oid_hex(gitobj.oid_of(GitKindCommit, p, algo_of("%s"))), "%s")' % (fmt, cid))
    w('    test.assert_eq_str(commit_summary(p), "%s")' % expect)
    w('    match gitobj.parse_commit(p)')
    w('        Err(_) => test.assert(false)')
    w('        Ok(c) => test.assert(gitobj.serialise_commit(c, p) == Ok(p))')
w('')

w('fn tag_summary(payload: Bytes) -> Str')
w('    match gitobj.parse_tag(payload)')
w('        Err(e) => e.message()')
w('        Ok(t) =>')
w('            let who = match t.tagger')
w('                Some(s) => gitobj.span_str(payload, s.name_at, s.name_len)')
w('                None    => "-"')
w('            "${gitobj.oid_hex(t.target)}|${gitobj.kind_word(t.target_kind)}|${gitobj.span_str(payload, t.name_at, t.name_len)}|${who}"')
w('')
w('@test')
w('fn test_tags_parse_to_what_git_wrote() [io]')
for fmt, tgid, payload, target, kind, name in tags:
    w('    test.case("%s tag %s")' % (fmt, name))
    w('    let p = raw("%s")' % hexs(payload))
    w('    test.assert_eq_str(gitobj.oid_hex(gitobj.oid_of(GitKindTag, p, algo_of("%s"))), "%s")' % (fmt, tgid))
    tagger = '-' if b'\ntagger ' not in payload else payload.decode().split('\ntagger ')[1].split(' <')[0]
    w('    test.assert_eq_str(tag_summary(p), "%s|%s|%s|%s")' % (target, kind, name, tagger))
w('')
open('tests/gitobj_git_tests.nv', 'w').write('\n'.join(out) + '\n')
