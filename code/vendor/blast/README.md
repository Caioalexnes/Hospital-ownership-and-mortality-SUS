# blast (vendored)

Origin: zlib, `contrib/blast/` (https://github.com/madler/zlib/tree/master/contrib/blast), files `blast.c`, `blast.h`
and `blast-test.c`, fetched on 30/11/2026 from `https://raw.githubusercontent.com/madler/zlib/master/contrib/blast/`,
unmodified. `blast.c` is Mark Adler's decompressor of the PKWare Data Compression Library format (version 1.3,
24 Aug 2013); `blast-test.c` is his example `main` that decompresses stdin to stdout, which `code/dbc.py` compiles
(`gcc blast.c blast-test.c`) to unpack the body of DATASUS `.dbc` files.

License: the zlib license (the permission notice is in the header of `blast.c` and `blast.h`; it must not be removed;
altered versions must be marked as such; these files are not altered). Same terms as zlib itself
(https://github.com/madler/zlib/blob/master/LICENSE). `blast-test.c` carries no header of its own; it is part of the
same zlib distribution and the same license.
