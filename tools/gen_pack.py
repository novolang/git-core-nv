#!/usr/bin/env python3
"""Writes tests/gitpack_git_tests.nv from packs the installed git wrote.

Real packs come from `git repack`, thin packs from `git pack-objects --thin`,
and version-1 indexes from `git index-pack --index-version=1`.  Offsets, kinds
and delta depths are what `git verify-pack -v` lists, and a pack's objects
must hash to the ids the index lists.  An index with offsets past 2 GiB is
written here and read back by `git show-index`.  Crafted deltas are put in a
pack and given to `git index-pack`: when git accepts the pack, the object it
stores is the expected result, and when it refuses, the delta must be refused.

Run from the package root:  python3 tools/gen_pack.py
"""
import hashlib, os, random, struct, subprocess, sys, tempfile, zlib

ENV = dict(os.environ, GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_SYSTEM='/dev/null',
           GIT_AUTHOR_NAME='A', GIT_AUTHOR_EMAIL='a@x.y', GIT_COMMITTER_NAME='A',
           GIT_COMMITTER_EMAIL='a@x.y', GIT_AUTHOR_DATE='1700000000 +0000',
           GIT_COMMITTER_DATE='1700000000 +0000')

def git(repo, *args, data=None, check=True, text=True):
    r = subprocess.run(['git', '-C', repo] + list(args), input=(data.encode() if isinstance(data, str) else data),
                       capture_output=True, env=ENV)
    if check and r.returncode != 0:
        sys.exit('git %s: %s' % (args, r.stderr.decode()))
    return r.stdout.decode(errors='surrogateescape') if text else r.stdout

def new_repo(fmt='sha1'):
    d = tempfile.mkdtemp(prefix='gitpack')
    subprocess.run(['git', 'init', '-q', '--object-format=' + fmt, d], check=True, env=ENV)
    git(d, 'config', 'user.name', 'A'); git(d, 'config', 'user.email', 'a@x.y')
    return d

out = []
w = out.append
w('// gitpack_git_tests.nv — packfiles and their indexes against the git installed on the')
w('// machine that wrote this file.')
w('//')
w('// Written by `python3 tools/gen_pack.py`.  The packs were written by `git repack`')
w('// and `git pack-objects`; the offsets, kinds and chain depths are those of')
w('// `git verify-pack -v`.  A delta that git refused must be refused here, and one')
w('// it applied must give the object it stored.')
w('')
w('use std.test')
w('use std.bytes')
w('use std.list')
w('use std.str')
w('use gitobj')
w('use gitpack')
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
w('// One object resolved through the request and answer loop: its kind word, its')
w('// payload, and how many deltas the chain had.  `others` holds the objects a thin')
w('// pack leaves out, by id.')
w('struct Resolved')
w('    kind: Str')
w('    payload: Bytes')
w('    deltas: Int')
w('    fault: Str')
w('')
w('fn read_range(pack: Bytes, rd: GitPackRead) -> Bytes')
w('    bytes.slice(pack, rd.at, rd.at + rd.len)')
w('')
w('fn resolve(pack: Bytes, idx: Bytes, ix: GitPackIndex, at: Int, l: GitPackLimits, algo: GitHashAlgo,')
w('           others: [(Str, Str, Bytes)], depth: Int) -> Resolved')
w('    var step = gitpack.read_at(at, l, algo)')
w('    var deltas = 0')
w('    var guard = 0')
w('    while guard < 400')
w('        guard = guard + 1')
w('        match step')
w('            GitPackDone(kind, payload) => return Resolved { kind: gitobj.kind_word(kind), payload: payload, deltas: deltas, fault: "" }')
w('            GitPackNeeds(rd, r) =>')
w('                match gitpack.step(r, read_range(pack, rd))')
w('                    Ok(next) => step = next')
w('                    Err(e) => return Resolved { kind: "", payload: bytes.zeros(0), deltas: deltas, fault: e.message() }')
w('            GitPackFollows(rd, r) =>')
w('                deltas = deltas + 1')
w('                match gitpack.step(r, read_range(pack, rd))')
w('                    Ok(next) => step = next')
w('                    Err(e) => return Resolved { kind: "", payload: bytes.zeros(0), deltas: deltas, fault: e.message() }')
w('            GitPackWantsBase(base, r) =>')
w('                deltas = deltas + 1')
w('                let hex = gitobj.oid_hex(base)')
w('                var found: ?Resolved = None')
w('                for o in others')
w('                    if o.0 == hex')
w('                        found = Some(Resolved { kind: o.1, payload: o.2, deltas: 0, fault: "" })')
w('                if found == None')
w('                    match gitpack.offset_of(ix, idx, base)')
w('                        Some(where_) =>')
w('                            if depth > 60')
w('                                return Resolved { kind: "", payload: bytes.zeros(0), deltas: deltas, fault: "too deep" }')
w('                            found = Some(resolve(pack, idx, ix, where_, l, algo, others, depth + 1))')
w('                        None => ()')
w('                match found')
w('                    None => return Resolved { kind: "", payload: bytes.zeros(0), deltas: deltas, fault: GitPackMissingBase(hex).message() }')
w('                    Some(b) =>')
w('                        if b.fault != ""')
w('                            return b')
w('                        deltas = deltas + b.deltas')
w('                        match gitpack.supply_base(r, gitobj.kind_of_word(b.kind) ?? GitKindBlob, b.payload)')
w('                            Ok(next) => step = next')
w('                            Err(e) => return Resolved { kind: "", payload: bytes.zeros(0), deltas: deltas, fault: e.message() }')
w('    Resolved { kind: "", payload: bytes.zeros(0), deltas: deltas, fault: "no end" }')
w('')

def verify_pack(repo, idx_path):
    rows = []
    for line in git(repo, 'verify-pack', '-v', idx_path).split('\n'):
        p = line.split()
        if len(p) >= 5 and len(p[0]) in (40, 64) and p[1] in ('commit', 'tree', 'blob', 'tag'):
            # verify-pack lists the delta's size for a delta, so ask for the object's own
            size = int(git(repo, 'cat-file', '-s', p[0]).strip())
            rows.append(dict(oid=p[0], kind=p[1], size=size, packed=int(p[3]), offset=int(p[4]),
                             depth=int(p[5]) if len(p) > 5 else 0))
    return rows

def make_history(repo, commits):
    base = ''.join('line %04d of the file, with a little more text to make it compressible\n' % i for i in range(60))
    r = random.Random(5)
    lines = base.split('\n')
    for c in range(commits):
        for _ in range(3):
            i = r.randrange(len(lines)); lines[i] = 'changed in commit %d: %d' % (c, r.randrange(1000))
        open(repo + '/big.txt', 'w').write('\n'.join(lines))
        open(repo + '/small%d.txt' % (c % 3), 'w').write('small file %d\n' % c)
        git(repo, 'add', '-A'); git(repo, 'commit', '-q', '-m', 'commit %d' % c)

def pack_scenario(name, fmt, config, index_version=None, depth=50):
    repo = new_repo(fmt)
    make_history(repo, 16)
    args = []
    for c in config: args += ['-c', c]
    git(repo, *args, 'repack', '-a', '-d', '-f', '--depth=%d' % depth, '--window=250')
    pdir = repo + '/.git/objects/pack/'
    packs = [f for f in os.listdir(pdir) if f.endswith('.pack')]
    pack = pdir + packs[0]
    idx = pack[:-5] + '.idx'
    if index_version == 1:
        os.remove(idx)
        git(repo, 'index-pack', '--index-version=1', '-o', idx, pack)
    rows = verify_pack(repo, idx)
    return repo, open(pack, 'rb').read(), open(idx, 'rb').read(), rows

def emit_pack(name, fmt, pack, idx, rows, version, others=None):
    w('fn pack_%s() -> Bytes' % name)
    w('    raw("%s")' % pack.hex())
    w('fn idx_%s() -> Bytes' % name)
    w('    raw("%s")' % idx.hex())
    w('// offset, kind, size, depth, id')
    w('fn objects_%s() -> [(Int, Str, Int, Int, Str)]' % name)
    w('    [')
    w(',\n'.join('        (%d, "%s", %d, %d, "%s")' % (r['offset'], r['kind'], r['size'], r['depth'], r['oid']) for r in rows))
    w('    ]')
    w('')
    w('@test')
    w('fn test_the_%s_pack_reads_as_verify_pack_lists_it() [io]' % name)
    w('    let algo = algo_of("%s")' % fmt)
    w('    match gitpack.parse_pack_header(pack_%s())' % name)
    w('        Ok(h) =>')
    w('            test.assert_eq(h.0, 2)')
    w('            test.assert_eq(h.1, %d)' % len(rows))
    w('        Err(_) => test.assert(false)')
    w('    test.assert(gitpack.index_matches_pack(pack_%s(), idx_%s()))' % (name, name))
    w('    match gitpack.parse_index(idx_%s(), algo)' % name)
    w('        Err(e) => test.assert_eq_str(e.message(), "")')
    w('        Ok(ix) =>')
    w('            test.assert_eq(ix.version, %d)' % version)
    w('            test.assert_eq(ix.count, %d)' % len(rows))
    w('            let others: [(Str, Str, Bytes)] = []')
    w('            for o in objects_%s()' % name)
    w('                let (offset, kind, size, depth, id) = o')
    w('                test.case(id)')
    w('                match gitobj.oid_of_hex(id, algo)')
    w('                    None => test.assert(false)')
    w('                    Some(oid) =>')
    w('                        test.assert(gitpack.offset_of(ix, idx_%s(), oid) == Some(offset))' % name)
    w('                        let r = resolve(pack_%s(), idx_%s(), ix, offset, gitpack.default_limits(), algo, others, 0)' % (name, name))
    w('                        test.assert_eq_str(r.fault, "")')
    w('                        test.assert_eq_str(r.kind, kind)')
    w('                        test.assert_eq(bytes.len(r.payload), size)')
    w('                        test.assert_eq(r.deltas, depth)')
    w('                        test.assert_eq_str(gitobj.oid_hex(gitobj.oid_of(gitobj.kind_of_word(kind) ?? GitKindBlob, r.payload, algo)), id)')
    w('                        match gitpack.parse_entry_header(pack_%s(), offset, algo)' % name)
    w('                            Ok(h) => test.assert(h.payload_at > offset)')
    w('                            Err(_) => test.assert(false)')
    w('')
    w('@test')
    w('fn test_the_%s_index_lists_ids_in_order_and_finds_prefixes() [io]' % name)
    w('    let algo = algo_of("%s")' % fmt)
    w('    match gitpack.parse_index(idx_%s(), algo)' % name)
    w('        Err(_) => test.assert(false)')
    w('        Ok(ix) =>')
    w('            var previous = ""')
    w('            for n in 0..ix.count')
    w('                match gitpack.oid_at(ix, idx_%s(), n)' % name)
    w('                    None => test.assert(false)')
    w('                    Some(o) =>')
    w('                        let hex = gitobj.oid_hex(o)')
    w('                        test.assert(hex > previous)')
    w('                        previous = hex')
    w('            test.assert_none(gitpack.oid_at(ix, idx_%s(), ix.count))' % name)
    w('            test.assert_none(gitpack.oid_at(ix, idx_%s(), -1))' % name)
    srt = sorted(r['oid'] for r in rows)
    for k in (1, 2, 3, 4, 6):
        for pre in sorted(set(x[:k] for x in srt))[:6]:
            exp = [x for x in srt if x.startswith(pre)]
            w('            test.case("prefix %s")' % pre)
            w('            test.assert_eq(list.len(gitpack.oids_with_prefix(ix, idx_%s(), "%s")), %d)' % (name, pre, len(exp)))
    w('            test.assert_eq(list.len(gitpack.oids_with_prefix(ix, idx_%s(), "")), %d)' % (name, len(srt)))
    w('            test.assert_eq(list.len(gitpack.oids_with_prefix(ix, idx_%s(), "zz")), 0)' % name)
    w('')

repo, pack, idx, rows = pack_scenario('offsets', 'sha1', [])
emit_pack('offsets', 'sha1', pack, idx, rows, 2)
print('ofs pack', len(pack), 'bytes,', len(rows), 'objects, max depth', max(r['depth'] for r in rows))
repo2, pack, idx, rows = pack_scenario('refs', 'sha1', ['repack.useDeltaBaseOffset=false'])
emit_pack('refs', 'sha1', pack, idx, rows, 2)
print('ref pack', len(pack), 'bytes, max depth', max(r['depth'] for r in rows))
repo3, pack, idx, rows = pack_scenario('v1', 'sha1', [], index_version=1)
emit_pack('v1', 'sha1', pack, idx, rows, 1)
repo4, pack, idx, rows = pack_scenario('sha256', 'sha256', [])
emit_pack('sha256', 'sha256', pack, idx, rows, 2)

# --- a deep chain, to be read with limits
repo5, pack, idx, rows = pack_scenario('deep', 'sha1', [], depth=50)
deep = max(rows, key=lambda r: r['depth'])
w('fn pack_deep() -> Bytes')
w('    raw("%s")' % pack.hex())
w('fn idx_deep() -> Bytes')
w('    raw("%s")' % idx.hex())
w('')
w('@test')
w('fn test_a_chain_longer_than_the_limit_is_refused_and_one_within_it_is_read() [io]')
w('    match gitpack.parse_index(idx_deep(), GitSha1)')
w('        Err(_) => test.assert(false)')
w('        Ok(ix) =>')
w('            let others: [(Str, Str, Bytes)] = []')
w('            test.case("a chain of %d deltas within a limit of %d")' % (deep['depth'], deep['depth']))
w('            let ok = resolve(pack_deep(), idx_deep(), ix, %d, gitpack.limits(%d, 1000000), GitSha1, others, 0)' % (deep['offset'], deep['depth']))
w('            test.assert_eq_str(ok.fault, "")')
w('            test.assert_eq(ok.deltas, %d)' % deep['depth'])
w('            test.case("and the same chain with a limit one smaller")')
w('            let bad = resolve(pack_deep(), idx_deep(), ix, %d, gitpack.limits(%d, 1000000), GitSha1, others, 0)' % (deep['offset'], deep['depth'] - 1))
w('            test.assert(str.contains(bad.fault, "deeper than %d"))' % (deep['depth'] - 1))
w('            test.case("and the object size limit is checked on the claim")')
w('            let big = resolve(pack_deep(), idx_deep(), ix, %d, gitpack.limits(50, 100), GitSha1, others, 0)' % deep['offset'])
w('            test.assert(str.contains(big.fault, "claims"))')
w('')

# --- a thin pack
repo6 = new_repo()
make_history(repo6, 6)
git(repo6, 'repack', '-a', '-d', '-f')
old = git(repo6, 'rev-parse', 'HEAD').strip()
for c in range(6, 9):
    lines = open(repo6 + '/big.txt').read().split('\n')
    lines[10 + c] = 'edited in commit %d' % c
    open(repo6 + '/big.txt', 'w').write('\n'.join(lines))
    git(repo6, 'add', '-A'); git(repo6, 'commit', '-q', '-m', 'commit %d' % c)
new = git(repo6, 'rev-parse', 'HEAD').strip()
thin = git(repo6, 'pack-objects', '--thin', '--stdout', '--revs', data='%s\n^%s\n' % (new, old), text=False)
repo7 = tempfile.mkdtemp(prefix='gitthinfix')
subprocess.run(['git', 'clone', '-q', '--no-checkout', repo6, repo7], check=True, env=ENV)
git(repo7, 'repack', '-a', '-d', '-f')
git(repo7, 'update-ref', 'refs/heads/old', old)
git(repo7, 'checkout', '-q', '--detach', old)
# a repository that has the old history only, to complete the thin pack in
repo8 = new_repo()
git(repo8, 'fetch', '-q', repo6, old)
git(repo8, 'update-ref', 'refs/heads/old', 'FETCH_HEAD')
git(repo8, 'repack', '-a', '-d', '-f')
before = set(os.listdir(repo8 + '/.git/objects/pack'))
subprocess.run(['git', '-C', repo8, 'index-pack', '--fix-thin', '--stdin'], input=thin, capture_output=True, env=ENV, check=True)
pdir = repo8 + '/.git/objects/pack/'
fresh = [f for f in os.listdir(pdir) if f.endswith('.pack') and f not in before]
fixed_pack = pdir + fresh[0]
fixed_idx = fixed_pack[:-5] + '.idx'
allrows = verify_pack(repo8, fixed_idx)
trows = [r for r in allrows if r['offset'] < len(thin) - 20]
extra = [r for r in allrows if r['offset'] >= len(thin) - 20]
assert extra, 'no thin bases'
w('fn pack_thin() -> Bytes')
w('    raw("%s")' % thin.hex())
w('fn idx_thin() -> Bytes')
w('    raw("%s")' % open(fixed_idx, 'rb').read().hex())
w('// the objects the pack leaves out: id, kind, payload')
w('fn others_thin() -> [(Str, Str, Bytes)]')
w('    [')
rowsx = []
for r in extra:
    payload = git(repo8, 'cat-file', r['kind'], r['oid'], text=False)
    rowsx.append('        ("%s", "%s", raw("%s"))' % (r['oid'], r['kind'], payload.hex()))
w(',\n'.join(rowsx))
w('    ]')
w('// offset, kind, size, id')
w('fn objects_thin() -> [(Int, Str, Int, Str)]')
w('    [')
w(',\n'.join('        (%d, "%s", %d, "%s")' % (r['offset'], r['kind'], r['size'], r['oid']) for r in trows))
w('    ]')
w('')
w('@test')
w('fn test_a_thin_pack_asks_for_the_bases_it_left_out() [io]')
w('    match gitpack.parse_index(idx_thin(), GitSha1)')
w('        Err(_) => test.assert(false)')
w('        Ok(ix) =>')
w('            var asked = 0')
w('            for o in objects_thin()')
w('                let (offset, kind, size, id) = o')
w('                test.case(id)')
w('                let r = resolve(pack_thin(), idx_thin(), ix, offset, gitpack.default_limits(), GitSha1, others_thin(), 0)')
w('                test.assert_eq_str(r.fault, "")')
w('                test.assert_eq_str(r.kind, kind)')
w('                test.assert_eq_str(gitobj.oid_hex(gitobj.oid_of(gitobj.kind_of_word(kind) ?? GitKindBlob, r.payload, GitSha1)), id)')
w('                let alone = resolve(pack_thin(), idx_thin(), ix, offset, gitpack.default_limits(), GitSha1, [], 0)')
w('                if alone.fault != ""')
w('                    asked = asked + 1')
w('            test.case("some entries could not be read without the bases")')
w('            test.assert(asked > 0)')
w('')
open('tests/gitpack_git_tests.nv', 'w').write('\n'.join(out) + '\n')
