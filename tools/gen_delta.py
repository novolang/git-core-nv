#!/usr/bin/env python3
"""Writes tests/gitpack_delta_tests.nv: deltas and packs built by hand and given to git.

Each case is a base blob and a delta, put in a pack by this script and handed
to `git index-pack`.  When git accepts the pack, the object it stores for the
delta is the expected result; when it refuses, the delta must be refused too.
An index with offsets past 2 GiB is written here and listed by `git show-index`.

Run from the package root:  python3 tools/gen_delta.py
"""
import hashlib, os, random, struct, subprocess, sys, tempfile, zlib

ENV = dict(os.environ, GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_SYSTEM='/dev/null')

def run(args, cwd=None, data=None):
    return subprocess.run(args, cwd=cwd, input=data, capture_output=True, env=ENV)

def varint(n):
    out = bytearray()
    while True:
        b = n & 0x7f; n >>= 7
        if n: out.append(b | 0x80)
        else:
            out.append(b); return bytes(out)

def entry_header(typ, size):
    b = (typ << 4) | (size & 15); size >>= 4
    out = bytearray()
    while size:
        out.append(b | 0x80); b = size & 0x7f; size >>= 7
    out.append(b)
    return bytes(out)

def ofs_encode(n):
    out = [n & 0x7f]; n >>= 7
    while n:
        n -= 1
        out.append(0x80 | (n & 0x7f)); n >>= 7
    return bytes(reversed(out))

def pack_of(entries):
    body = b'PACK' + struct.pack('>II', 2, len(entries)) + b''.join(entries)
    return body + hashlib.sha1(body).digest()

def whole(typ, payload):
    return entry_header(typ, len(payload)) + zlib.compress(payload)

def delta_entry(back, delta):
    return entry_header(6, len(delta)) + ofs_encode(back) + zlib.compress(delta)

def copy(offset, size, widths=None):
    # widths: how many offset bytes and size bytes to write, even if zero
    ob, sb = widths if widths else (None, None)
    cmd = 0x80; ops = bytearray()
    n_o = ob if ob is not None else max(1, (offset.bit_length() + 7) // 8) if offset else 0
    n_s = sb if sb is not None else (max(1, (size.bit_length() + 7) // 8) if size != 0x10000 else 0)
    for i in range(n_o):
        cmd |= 1 << i; ops.append((offset >> (8 * i)) & 0xff)
    sz = size if size != 0x10000 else 0
    for i in range(n_s):
        cmd |= 0x10 << i; ops.append((sz >> (8 * i)) & 0xff)
    return bytes([cmd]) + bytes(ops)

def insert(data):
    assert 0 < len(data) < 128
    return bytes([len(data)]) + data

def delta(base_len, result_len, ops):
    return varint(base_len) + varint(result_len) + b''.join(ops)

rnd = random.Random(3)
base_small = bytes(rnd.randrange(256) for _ in range(300))
base_big = bytes(rnd.randrange(256) for _ in range(70000))

cases = []   # name, base, delta bytes
def case(name, base, d): cases.append((name, base, d))

case('copy the whole base', base_small, delta(300, 300, [copy(0, 300)]))
case('insert only', base_small, delta(300, 5, [insert(b'hello')]))
case('copy then insert', base_small, delta(300, 110, [copy(10, 100), insert(b'0123456789')]))
case('insert then copy', base_small, delta(300, 25, [insert(b'abcde'), copy(100, 20)]))
case('empty result', base_small, delta(300, 0, []))
case('a copy of one byte at offset zero', base_small, delta(300, 1, [copy(0, 1)]))
case('an insert of 127 bytes', base_small, delta(300, 127, [insert(bytes(range(127)))]))
case('a copy with a two-byte offset', base_big, delta(70000, 50, [copy(0x0102, 50)]))
case('a copy with a three-byte offset', base_big, delta(70000, 50, [copy(0x010203, 50)]))
case('a copy with a four-byte offset whose top byte is zero', base_big, delta(70000, 50, [copy(0x00010203, 50, (4, 1))]))
case('a copy of 65536 bytes written as size zero', base_big, delta(70000, 65536, [copy(100, 0x10000)]))
case('a copy with a two-byte size', base_big, delta(70000, 0x0102, [copy(7, 0x0102)]))
case('a copy with a three-byte size', base_big, delta(70000, 0xffff, [copy(0, 0xffff, (0, 3))]))
case('a copy with an explicit zero size byte', base_big, delta(70000, 0x10000, [copy(0, 0, (0, 1))]))
case('several copies and inserts', base_big, delta(70000, 3 * 1000 + 6, [copy(5, 1000), insert(b'one...'), copy(2000, 1000), copy(60000, 1000)]))
# refused
case('a copy past the end of the base', base_small, delta(300, 100, [copy(250, 100)]))
case('a copy that starts past the end', base_small, delta(300, 10, [copy(400, 10)]))
case('the reserved instruction zero', base_small, delta(300, 10, [bytes([0]), insert(b'0123456789')]))
case('a copy cut short in its operands', base_small, delta(300, 10, [bytes([0x91, 0x05])]))
case('an insert cut short', base_small, delta(300, 10, [bytes([10]) + b'abc']))
case('a result shorter than declared', base_small, delta(300, 20, [copy(0, 10)]))
case('a result longer than declared', base_small, delta(300, 5, [copy(0, 10)]))
case('a base size that is not the base', base_small, delta(299, 10, [copy(0, 10)]))
case('an insert that overshoots the declared result', base_small, delta(300, 3, [insert(b'hello')]))
case('no instructions but a result declared', base_small, delta(300, 5, []))

out = []
w = out.append
w('// gitpack_delta_tests.nv — deltas built by hand and checked against what git does with them.')
w('//')
w('// Written by `python3 tools/gen_delta.py`.  Each delta was put in a pack with')
w('// its base and given to `git index-pack`.  When git took the pack, the object')
w('// it stored is the result expected here; when it refused, the delta is')
w('// refused here too.  The last test is an index with offsets past 2 GiB, which')
w('// `git show-index` lists.')
w('')
w('use std.test')
w('use std.bytes')
w('use std.str')
w('use gitobj')
w('use gitpack')
w('')
w('fn raw(h: Str) -> Bytes')
w('    bytes.from_hex(h) ?? bytes.zeros(0)')
w('')
w('// name, base, delta, whether git took it, the result git stored')
w('fn delta_cases() -> [(Str, Str, Str, Bool, Str, Int)]')
w('    [')
rows = []
for name, base, d in cases:
    repo = tempfile.mkdtemp(prefix='gitdelta')
    run(['git', 'init', '-q', repo])
    pack = pack_of([whole(3, base), delta_entry(0, d)])  # placeholder, offset fixed below
    first = whole(3, base)
    dent_head = None
    # the delta entry's back offset is the length of the first entry
    back = len(first)
    pack = pack_of([first, delta_entry(back, d)])
    r = run(['git', '-C', repo, 'index-pack', '--stdin'], data=pack)
    accepted = r.returncode == 0
    result = b''
    if accepted:
        base_oid = hashlib.sha1(b'blob %d\0' % len(base) + base).hexdigest()
        listing = run(['git', '-C', repo, 'show-index'], data=open(repo + '/.git/objects/pack/' + [f for f in os.listdir(repo + '/.git/objects/pack') if f.endswith('.idx')][0], 'rb').read()).stdout.decode().split('\n')
        oids = [l.split()[1] for l in listing if l.strip()]
        other = [o for o in oids if o != base_oid]
        if other:
            result = run(['git', '-C', repo, 'cat-file', 'blob', other[0]]).stdout
        else:
            result = base      # the delta reproduces the base
    declared = 0
    shift = 0
    for byte in d:
        declared |= (byte & 0x7f) << shift
        shift += 7
        if not byte & 0x80: break
    rows.append('        ("%s", "%s", "%s", %s, "%s", %d)' % (name, base.hex(), d.hex(), str(accepted).lower(), result.hex(), declared))
w(',\n'.join(rows))
w('    ]')
w('')
w('@test')
w('fn test_deltas_are_applied_as_git_applies_them() [io]')
w('    for c in delta_cases()')
w('        let (name, base, delta, accepted, result, declared) = c')
w('        test.case(name)')
w('        match gitpack.apply_delta(raw(base), raw(delta), gitpack.default_limits())')
w('            Ok(got) =>')
w('                test.assert(accepted)')
w('                test.assert(got == raw(result))')
w('            Err(e) =>')
w('                test.assert(accepted == false)')
w('                test.assert(str.len(e.message()) > 0)')
w('')

# sizes
w('@test')
w('fn test_the_sizes_a_delta_declares_are_read_before_anything_is_applied() [io]')
w('    for c in delta_cases()')
w('        let (name, base, delta, accepted, result, declared) = c')
w('        test.case(name)')
w('        match gitpack.delta_sizes(raw(delta))')
w('            Some(s) =>')
w('                test.assert_eq(s.0, declared)')
w('            None => test.assert(false)')
w('    test.case("a delta cut inside its first size")')
w('    test.assert_none(gitpack.delta_sizes(bytes.from_byte_list([128])))')
w('    test.case("and inside its second")')
w('    test.assert_none(gitpack.delta_sizes(bytes.from_byte_list([5, 128])))')
w('    test.case("nothing at all")')
w('    test.assert_none(gitpack.delta_sizes(bytes.zeros(0)))')
w('')

# whole-pack cases: chains, cycles, reserved type
chain_len = 52
base = bytes(rnd.randrange(256) for _ in range(200))
entries = [whole(3, base)]
offsets = [12]
for i in range(chain_len):
    prev_len = len(entries[-1])
    d = delta(200, 200, [copy(0, 200)])
    entries.append(delta_entry(prev_len, d))
    offsets.append(offsets[-1] + prev_len)
chain_pack = pack_of(entries)
repo = tempfile.mkdtemp(prefix='gitchain')
run(['git', 'init', '-q', repo])
r = run(['git', '-C', repo, 'index-pack', '--stdin'], data=chain_pack)
assert r.returncode == 0, r.stderr
w('fn chain_pack() -> Bytes')
w('    raw("%s")' % chain_pack.hex())
w('')
w('fn resolve_at(pack: Bytes, at: Int, l: GitPackLimits) -> Str')
w('    var step = gitpack.read_at(at, l, GitSha1)')
w('    var guard = 0')
w('    while guard < 200')
w('        guard = guard + 1')
w('        match step')
w('            GitPackDone(kind, payload) => return "${gitobj.kind_word(kind)} ${bytes.len(payload)}"')
w('            GitPackNeeds(rd, r) =>')
w('                match gitpack.step(r, bytes.slice(pack, rd.at, rd.at + rd.len))')
w('                    Ok(next) => step = next')
w('                    Err(e) => return e.message()')
w('            GitPackFollows(rd, r) =>')
w('                match gitpack.step(r, bytes.slice(pack, rd.at, rd.at + rd.len))')
w('                    Ok(next) => step = next')
w('                    Err(e) => return e.message()')
w('            GitPackWantsBase(_, _) => return "wants a base"')
w('    "no end"')
w('')
w('@test')
w('fn test_a_chain_of_fifty_two_deltas_is_read_within_a_limit_of_sixty_and_refused_at_fifty() [io]')
w('    test.case("git took the pack, and so does a limit of sixty")')
w('    test.assert_eq_str(resolve_at(chain_pack(), %d, gitpack.limits(60, 1000000)), "blob 200")' % offsets[-1])
w('    test.case("the entry at fifty deltas is within the default limit")')
w('    test.assert_eq_str(resolve_at(chain_pack(), %d, gitpack.default_limits()), "blob 200")' % offsets[50])
w('    test.case("the entry at fifty one is past it")')
w('    test.assert(str.contains(resolve_at(chain_pack(), %d, gitpack.default_limits()), "deeper than 50"))' % offsets[51])
w('    test.case("a limit of zero reads only whole objects")')
w('    test.assert_eq_str(resolve_at(chain_pack(), 12, gitpack.limits(0, 1000000)), "blob 200")')
w('    test.assert(str.contains(resolve_at(chain_pack(), %d, gitpack.limits(0, 1000000)), "deeper than 0"))' % offsets[1])
w('')


# --- an object whose compressed bytes do not fit the first window, and damaged streams
bigdata = bytes(rnd.randrange(256) for _ in range(30000))
big_pack = pack_of([whole(3, bigdata)])
repo = tempfile.mkdtemp(prefix='gitbig')
run(['git', 'init', '-q', repo])
assert run(['git', '-C', repo, 'index-pack', '--stdin'], data=big_pack).returncode == 0
w('fn pack_big() -> Bytes')
w('    raw("%s")' % big_pack.hex())
w('fn pack_big_cut() -> Bytes')
w('    raw("%s")' % big_pack[:6000].hex())
w('')
# a stream whose inflated size is not what the header says
lying = pack_of([entry_header(3, 5) + zlib.compress(b'abcdefgh')])
short = pack_of([entry_header(3, 9) + zlib.compress(b'abcde')])
garbage = pack_of([entry_header(3, 5) + b'\x00\x01\x02\x03\x04\x05\x06'])
for name, p in (('lying', lying), ('short', short), ('garbage', garbage)):
    repo = tempfile.mkdtemp(prefix='gitlie')
    run(['git', 'init', '-q', repo])
    assert run(['git', '-C', repo, 'index-pack', '--stdin'], data=p).returncode != 0, name
w('fn pack_lying() -> Bytes')
w('    raw("%s")' % lying.hex())
w('fn pack_short() -> Bytes')
w('    raw("%s")' % short.hex())
w('fn pack_garbage() -> Bytes')
w('    raw("%s")' % garbage.hex())
w('')
w('@test')
w('fn test_an_object_longer_than_the_first_window_is_read_with_a_second_request() [io]')
w('    test.case("the pack is read in two requests")')
w('    var asked = 0')
w('    match gitpack.read_at(12, gitpack.default_limits(), GitSha1)')
w('        GitPackNeeds(rd, r) =>')
w('            test.assert_eq(rd.is_final, false)')
w('            match gitpack.step(r, bytes.slice(pack_big(), rd.at, rd.at + rd.len))')
w('                Ok(next) =>')
w('                    match next')
w('                        GitPackNeeds(again, r2) =>')
w('                            test.assert(again.is_final)')
w('                            test.assert(again.len > rd.len)')
w('                            match gitpack.step(r2, bytes.slice(pack_big(), again.at, again.at + again.len))')
w('                                Ok(done) =>')
w('                                    match done')
w('                                        GitPackDone(kind, payload) => test.assert_eq(bytes.len(payload), 30000)')
w('                                        _ => test.assert(false)')
w('                                Err(_) => test.assert(false)')
w('                        _ => test.assert(false)')
w('                Err(_) => test.assert(false)')
w('        _ => test.assert(false)')
w('    test.assert_eq_str(resolve_at(pack_big(), 12, gitpack.default_limits()), "blob 30000")')
w('    test.case("a pack that ends before the object does")')
w('    test.assert(str.contains(resolve_at(pack_big_cut(), 12, gitpack.default_limits()), "zlib"))')
w('    test.case("an object larger than the limit is refused on its claim")')
w('    test.assert(str.contains(resolve_at(pack_big(), 12, gitpack.limits(50, 1000)), "claims 30000 bytes"))')
w('    test.case("a stream that inflates to more than the header says")')
w('    test.assert(str.contains(resolve_at(pack_lying(), 12, gitpack.default_limits()), "zlib"))')
w('    test.case("a stream that inflates to less")')
w('    test.assert(str.contains(resolve_at(pack_short(), 12, gitpack.default_limits()), "zlib"))')
w('    test.case("a stream that is not zlib")')
w('    test.assert(str.contains(resolve_at(pack_garbage(), 12, gitpack.default_limits()), "zlib"))')
w('    test.case("an offset past the end of the pack")')
w('    test.assert(str.contains(resolve_at(pack_big(), 99999, gitpack.default_limits()), "zlib"))')
w('')
# a delta pointing at itself or forward, a reserved type, a bad signature
def raw_entry(first_byte_type, size, extra=b'', payload=b''):
    return entry_header(first_byte_type, size) + extra + zlib.compress(payload)
d0 = delta(200, 200, [copy(0, 200)])
selfp = pack_of([whole(3, base), entry_header(6, len(d0)) + b'\x00' + zlib.compress(d0)])
resv = pack_of([whole(3, base), raw_entry(5, 3, payload=b'abc')])
before = pack_of([entry_header(6, len(d0)) + ofs_encode(500) + zlib.compress(d0)])
emptyd = pack_of([whole(3, base), entry_header(6, 0) + ofs_encode(len(whole(3, base))) + zlib.compress(b'')])
for name, p in (('self', selfp), ('reserved', resv), ('before', before), ('emptyd', emptyd)):
    repo = tempfile.mkdtemp(prefix='gitbad')
    run(['git', 'init', '-q', repo])
    r = run(['git', '-C', repo, 'index-pack', '--stdin'], data=p)
    assert r.returncode != 0, name
w('fn pack_self() -> Bytes')
w('    raw("%s")' % selfp.hex())
w('fn pack_reserved() -> Bytes')
w('    raw("%s")' % resv.hex())
w('fn pack_emptyd() -> Bytes')
w('    raw("%s")' % emptyd.hex())
w('fn pack_before() -> Bytes')
w('    raw("%s")' % before.hex())
w('')
w('@test')
w('fn test_packs_git_refuses_are_refused_with_the_fault_that_names_the_cause() [io]')
w('    test.case("an offset delta that points at itself")')
w('    test.assert(str.contains(resolve_at(pack_self(), %d, gitpack.default_limits()), "points at or after itself"))' % (12 + len(whole(3, base))))
w('    test.case("a type the format reserves")')
w('    test.assert(str.contains(resolve_at(pack_reserved(), %d, gitpack.default_limits()), "reserves"))' % (12 + len(whole(3, base))))
w('    test.case("an offset delta that points before the pack")')
w('    test.assert(str.contains(resolve_at(pack_before(), 12, gitpack.default_limits()), "reaches outside"))')
w('    test.case("a delta whose payload is empty")')
w('    test.assert(str.contains(resolve_at(pack_emptyd(), %d, gitpack.default_limits()), "zlib"))' % (12 + len(whole(3, base))))
w('    test.case("a zlib stream that is cut off")')
w('    test.assert(str.contains(resolve_at(bytes.slice(chain_pack(), 0, 30), 12, gitpack.default_limits()), "zlib"))')
w('    test.case("a header that is not a pack")')
w('    match gitpack.parse_pack_header(bytes.from_str("NOPE0000000000000"))')
w('        Ok(_) => test.assert(false)')
w('        Err(e) => test.assert_eq_str(e.message(), "git pack: the file does not begin with PACK")')
w('    test.case("a pack of version 4")')
w('    match gitpack.parse_pack_header(bytes.concat([bytes.from_str("PACK"), bytes.u32_be(4), bytes.u32_be(0)]))')
w('        Ok(_) => test.assert(false)')
w('        Err(e) => test.assert_eq_str(e.message(), "git pack: version 4 is not 2 or 3")')
w('')

# --- offsets past 2 GiB in a version 2 index
oids = sorted(hashlib.sha1(b'o%d' % i).digest() for i in range(7))
offs = [12, 0x7fffffff, 0x80000000, 0x180000000, 300, 0xfffffffff, 5000]
order = list(range(7))
fan = [0] * 256
for o in oids: fan[o[0]] += 1
cum = []; t = 0
for c in fan: t += c; cum.append(t)
small = []; large = []
for o in offs:
    if o >= 0x80000000:
        small.append(0x80000000 | len(large)); large.append(o)
    else: small.append(o)
body = b'\xfftOc' + struct.pack('>I', 2) + b''.join(struct.pack('>I', c) for c in cum)
body += b''.join(oids) + b''.join(struct.pack('>I', 0xabcdef00 + i) for i in range(7))
body += b''.join(struct.pack('>I', s) for s in small) + b''.join(struct.pack('>Q', l) for l in large)
body += b'\x11' * 20
idx = body + hashlib.sha1(body).digest()
r = run(['git', 'show-index'], data=idx)
assert r.returncode == 0, r.stderr
listing = [l.split() for l in r.stdout.decode().strip().split('\n')]
w('fn big_index() -> Bytes')
w('    raw("%s")' % idx.hex())
w('')
w('// offset, id, as git show-index lists them')
w('fn big_listing() -> [(Int, Str)]')
w('    [' + ', '.join('(%s, "%s")' % (l[0], l[1]) for l in listing) + ']')
w('')
w('@test')
w('fn test_offsets_past_two_gibibytes_are_read_from_the_large_table() [io]')
w('    match gitpack.parse_index(big_index(), GitSha1)')
w('        Err(e) => test.assert_eq_str(e.message(), "")')
w('        Ok(ix) =>')
w('            test.assert_eq(ix.count, 7)')
w('            for l in big_listing()')
w('                test.case(l.1)')
w('                match gitobj.oid_of_hex(l.1, GitSha1)')
w('                    None => test.assert(false)')
w('                    Some(o) => test.assert(gitpack.offset_of(ix, big_index(), o) == Some(l.0))')
open('tests/gitpack_delta_tests.nv', 'w').write('\n'.join(out) + '\n')
print(len(cases), 'cases;', sum(1 for r in rows if '"true"' in r or ', true,' in r), 'accepted by git')
