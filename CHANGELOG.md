# Changelog

## 0.1.3 — 2026-12-02

### Changed

- Internal: `gitindex.entry_of` calls `list.binary_search_by` in place of a hand-written loop. The entries are sorted by path and stage and hold each pair once, so the answer is that of the loop. No public signature and no answer changed.

This release requires novo 0.26.10 or later.

## 0.1.2 — 2026-11-29

`gitpack` calls `int.pow` in place of its private `pow2`, and `gitdiff` calls `math.min` in place of its private `smaller`; both private functions are removed.  The two hex-digit readers, `gitobj.hex_val` and `gitpack.hex_digit`, keep their bodies: they accept lower-case digits only, as an object id is written, and `ascii.hex_value` accepts both cases.  No signature and no answer changed.

This release requires novo 0.26.3 or later.

## 0.1.1 — 2026-11-02

`gitpack` no longer imports `flate`, which nothing in the file named.  No signature and no behaviour changed.

This release requires novo 0.23.0 or later.

## 0.1.0 — 2026-10-29

Every body is implemented, and each answer is checked against the git
installed on the machine that wrote the tests.

- `gitobj`: ids under SHA-1 and SHA-256, framed objects, trees, commits
  and tags to and from bytes, with every extra commit header kept so a
  signed commit writes back to its own id.
- `gitpack`: version 1 and 2 indexes, entry headers, deltas, and a
  reader that asks its caller for byte ranges and follows offset deltas,
  reference deltas and thin packs.
- `gitref`: the rules of `git check-ref-format`, `packed-refs`, loose
  refs, the merge of the two, short names and symbolic chains.
- `gitindex`: versions 2, 3 and 4, SHA-1 and SHA-256, merge stages, the
  extensions, the `stat` comparison and the racy test.
- `gitignore`: git's wildmatch and the order in which rules decide.
- `gitdiff`: the lines git diffs by, the similarity percentage that
  `git diff -M` prints, and the binary test.

Changes to the signatures:

- `gitobj.parse_tree` takes the hash algorithm as a second argument. An
  entry's id is stored without a length, so the width comes from the
  repository.
- `GitTag.tagger` is `?GitSignature`. Old tags carry no tagger line.
- `GitObjFault` gains `GitTreeOrder` and `GitBadTreeName`.
- `GitHeaderSpan.value_len` is -1 for a header line that is a bare key.
- `GitIndex` gains `paths`, the buffer every path range and every
  extension range points into. For version 4 it is the file followed by
  each path written out in full. `GitIndexFault` gains `GitIndexUnmerged`.
- `GitIgnoreRule` gains `line`, counting from 1.
- `GitPackReader` gains the fields it needs to carry a delta chain.
  `GitPackStep` gains `GitPackWantsBase`, which `step` answers for a
  reference delta, and `GitPackFault` gains `GitPackBadIndex`.
- `GitRefNameFault` gains `GitRefBadLine`.

Behaviour the interface left open, now fixed:

- A mode is the number `st_mode` holds: `mode_is_tree(0o40000)`, and
  `mode_is_known(0o100644)`.
- A loose ref holding the null id is the tombstone that
  `merge_sources` reads as a deletion.
- A chain of symbolic refs is followed through four links, which is how
  far git follows one.
- Times in the index are compared in whole seconds, as in a git built
  without nanosecond timestamps, and `is_racy` ignores its nanosecond
  argument.
- `similarity` follows git's span hash and does not count the bytes
  after the last newline that fill no span of 64 bytes.
- A pattern with a slash is matched with its literal prefix taken off
  first, as git does, so `a**/b` matches `ab`.
- Capital letters in a commit or tag header id are read, and written
  back as lowercase.

Known differences from git:

- The SHA-1 is the plain one, not the collision-detecting variant.
- A tree entry whose mode is spelled with a leading zero is read, and
  written back without it.
- A signature zone of `-0000` is read as `+0000`.

## 0.0.4 — 2026-10-25

A file that names a sibling module's type, function or constant now has the `use` line for that module (E2033, E2003).  No signature and no behaviour changed.

## 0.0.3 — 2026-09-28

The dependency ranges move to the dependencies' current releases.  A
pre-1.0 caret range admits only the release it names, so the old
ranges held this package on interface releases, and a program could
not take this package beside those packages' current releases.  No
signature in this package changed.

- diff-nv: `^0.0.1` to `^0.1.0`.

## 0.0.2 — 2026-09-15

README rewritten to the package README style guide (docs/writing-a-readme.md); no change to the interface.

## 0.0.1 — interface

The interface, published before anything is implemented: every `pub fn`
body is a `todo()`, and the signatures, the effect rows and the tests are
the design.

- Six modules, `[]` throughout: `gitobj` (the object model and ids under
  either hash), `gitpack` (the pack index and delta resolution as a
  reader over a caller's byte ranges), `gitref` (ref names, loose refs
  and `packed-refs`), `gitindex` (the index file and its `stat` cache),
  `gitignore` (the ignore grammar) and `gitdiff` (the blob diff over
  diff-nv).
- 78 public functions and four `Error` implementations, every body a
  `todo("git-core-nv.<module>.<fn>")`.
- Five test suites, 44 tests, red on purpose against git's own constants
  and its own `t/` cases.
- The split git-nv 0.0.1's README named: the `[]` half of that package,
  with every type and function name unchanged.  Three module paths move
  — `parse_gitignore`, `gitignore_matches` and `gitignore_reason` into
  `gitignore`, `diff_blobs` and `similarity` into `gitdiff`, and
  `paths_to_rehash` into `gitindex` beside `needs_rehash`.

### Design notes

- `default_rename_options`, `change_code` and `porcelain_line` are `[]`
  today and stayed in git-nv. All three take or return
  `GitRenameOptions`, `GitChange` or `GitStatusEntry`, types that only
  a `[fs]` function can construct. A `core` package declaring a type
  nothing in it can build would publish a shape whose only purpose is
  to serve the half that stayed behind. The ignore rules and the `stat`
  blocks are different: `parse_gitignore` and `stat_of` build theirs
  from a caller's own bytes and numbers.
- `gitwire`'s pkt-line codec — `pkt_line`, `flush_pkt`, `delim_pkt`,
  `read_pkt`, `sideband_of` and the three URL builders — is `[]` as
  well and also stayed in git-nv, because a framing layer with one
  caller is not a package boundary. If a second consumer appears (a git
  server, a proxy, a bundle reader) those eight functions move without
  a signature change.
- git-nv's manifest change when it adopts this package is one line in
  `[dependencies]`, `git-core-nv = "^0.0.1"`, and four `src/*.nv` files
  deleted. Its `layer` stays `host`, because what is left of it reads
  the disk and talks to a server.
