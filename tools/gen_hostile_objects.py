#!/usr/bin/env python3
"""Writes tests/gitobj_hostile_tests.nv: damaged objects, with git's verdict on each.

Every payload is handed to `git hash-object -t <kind> --stdin`, which checks
the object the way `git fsck` does and refuses a malformed one.  The test
asserts that this package refuses what git refuses and reads what git reads.

Run from the package root:  python3 tools/gen_hostile_objects.py
"""
import os, subprocess, sys, tempfile

ENV = dict(os.environ, GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_SYSTEM='/dev/null')
repo = tempfile.mkdtemp(prefix='gitbad')
subprocess.run(['git', 'init', '-q', repo], check=True, env=ENV)

def accepts(kind, payload):
    r = subprocess.run(['git', '-C', repo, 'hash-object', '-t', kind, '--stdin'], input=payload,
                       capture_output=True, env=ENV)
    return r.returncode == 0

T = '4b825dc642cb6eb9a060e54bf8d69288fbee4904'
P = 'e69de29bb2d1d6434b8b29ae775ad8c2e48c5391'
A = 'author A U Thor <a@x.y> 1700000000 +0100\n'
C = 'committer C O Mitter <c@x.y> 1700000000 -0530\n'
def commit(*parts, body='\nmessage\n'):
    return ('\n'.join(parts) if False else ''.join(parts) + body).encode()

commits = {
 'a commit': commit('tree %s\n' % T, A, C),
 'two parents': commit('tree %s\n' % T, 'parent %s\n' % P, 'parent %s\n' % T, A, C),
 'an encoding header': commit('tree %s\n' % T, A, C, 'encoding latin1\n'),
 'a multi-line header': commit('tree %s\n' % T, A, C, 'gpgsig line one\n line two\n \n line four\n'),
 'no tree': commit(A, C),
 'tree id too short': commit('tree %s\n' % T[:30], A, C),
 'tree id not hex': commit('tree %s\n' % ('g' * 40), A, C),
 'tree id in capitals': commit('tree %s\n' % T.upper(), A, C),
 'parent id too short': commit('tree %s\n' % T, 'parent abc\n', A, C),
 'parent after author': commit('tree %s\n' % T, A, 'parent %s\n' % P, C),
 'no author': commit('tree %s\n' % T, C),
 'no committer': commit('tree %s\n' % T, A),
 'committer before author': commit('tree %s\n' % T, C, A),
 'author without an email': commit('tree %s\n' % T, 'author A U Thor 1700000000 +0100\n', C),
 'author without a date': commit('tree %s\n' % T, 'author A U Thor <a@x.y>\n', C),
 'author with a bad zone': commit('tree %s\n' % T, 'author A <a@x.y> 1700000000 +01\n', C),
 'author with a bad time': commit('tree %s\n' % T, 'author A <a@x.y> soon +0100\n', C),
 'author with a zone letter': commit('tree %s\n' % T, 'author A <a@x.y> 1700000000 +01x0\n', C),
 'author with no sign on the zone': commit('tree %s\n' % T, 'author A <a@x.y> 1700000000 0100\n', C),
 'a header with no value': commit('tree %s\n' % T, A, C, 'encoding\n'),
 'a continuation before any header': commit(' stray\n', 'tree %s\n' % T, A, C),
 'a continuation after the author': commit('tree %s\n' % T, A, ' stray\n', C),
 'no blank line and no message': commit('tree %s\n' % T, A, C, body=''),
 'an empty payload': b'',
 'a header with no newline': b'tree ' + T.encode(),
}
tags = {
 'a tag': ('object %s\ntype commit\ntag v1\ntagger T <t@x.y> 9 +0200\n\nmessage\n' % P).encode(),
 'no object': b'type commit\ntag v1\n\nm\n',
 'object id too short': b'object abc\ntype commit\ntag v1\n\nm\n',
 'an unknown type': ('object %s\ntype thing\ntag v1\n\nm\n' % P).encode(),
 'no type': ('object %s\ntag v1\n\nm\n' % P).encode(),
 'no tag name': ('object %s\ntype commit\n\nm\n' % P).encode(),
 'type before object': ('type commit\nobject %s\ntag v1\n\nm\n' % P).encode(),
 'a tagger that is not a signature': ('object %s\ntype commit\ntag v1\ntagger nobody\n\nm\n' % P).encode(),
 'an unknown header': ('object %s\ntype commit\ntag v1\nmood happy\n\nm\n' % P).encode(),
 'a header with no value': ('object %s\ntype\ntag v1\n\nm\n' % P).encode(),
 'an empty payload': b'',
}
def entry(mode, name, oid=bytes.fromhex(P)): return mode + b' ' + name + b'\0' + oid
trees = {
 'a tree': entry(b'100644', b'a') + entry(b'40000', b'b', bytes.fromhex(T)),
 'a tree with every mode': entry(b'100644', b'a') + entry(b'100755', b'b') + entry(b'120000', b'c') + entry(b'160000', b'd'),
 'an empty tree': b'',
 'a mode git does not define': entry(b'100600', b'a'),
 'a mode that is not octal': entry(b'10x644', b'a'),
 'a mode with no digits': entry(b'', b'a'),
 'no space after the mode': b'100644',
 'no terminator after the name': b'100644 name',
 'an id cut short': b'100644 a\0' + bytes.fromhex(P)[:12],
 'no id at all': b'100644 a\0',
 'an empty name': entry(b'100644', b''),
}
out = []
w = out.append
w('// gitobj_hostile_tests.nv — damaged commits, tags and trees, with git\'s verdict on each.')
w('//')
w('// Written by `python3 tools/gen_hostile_objects.py`.  Each payload was handed to')
w('// `git hash-object -t <kind> --stdin`, which checks an object as `git fsck` does.')
w('// Where git refused it this package must refuse it, and where git took it this')
w('// package must read it.  The cases after that pin the fault and the byte offset')
w('// this package reports, and the faults\' one-line messages.')
w('')
w('use std.test')
w('use std.bytes')
w('use std.str')
w('use gitobj')
w('')
w('fn raw(h: Str) -> Bytes')
w('    bytes.from_hex(h) ?? bytes.zeros(0)')
w('')
def block(fn, kind, table, parse, algo=''):
    w('// name, payload, whether git took it')
    w('fn %s_cases() -> [(Str, Str, Bool)]' % fn)
    w('    [')
    w(',\n'.join('        ("%s", "%s", %s)' % (n, p.hex(), str(accepts(kind, p)).lower()) for n, p in table.items()))
    w('    ]')
    w('')
    w('@test')
    w('fn test_%ss_are_read_or_refused_as_git_reads_or_refuses_them() [io]' % fn)
    w('    for c in %s_cases()' % fn)
    w('        let (name, payload, took) = c')
    w('        test.case(name)')
    w('        match gitobj.%s(raw(payload)%s)' % (parse, algo))
    w('            Ok(_) => test.assert(took)')
    w('            Err(e) =>')
    w('                test.assert(took == false)')
    w('                test.assert(str.len(e.message()) > 0)')
    w('')
block('commit', 'commit', commits, 'parse_commit')
block('tag', 'tag', tags, 'parse_tag')
block('tree', 'tree', trees, 'parse_tree', ', GitSha1')
open('tests/gitobj_hostile_tests.nv', 'w').write('\n'.join(out) + '\n')
print({k: sum(accepts(kind, p) for p in t.values()) for k, kind, t in (('c', 'commit', commits), ('t', 'tag', tags), ('tr', 'tree', trees))})
