#!/usr/bin/env bash
# Only for publishing, never run it on your own copy: adds ?v=<commit> to every script address in the site.
set -euo pipefail
V=${1:?Give it a version}; V=${V:0:12}
cd "$(dirname "$0")"
find . \( -name '*.js' -o -name '*.html' \) -print0 | xargs -0 sed -i -E "s#(from \"\.{1,2}/[^\"?]+\.js)\"#\1?v=$V\"#g; s#(<script src=\"[A-Za-z0-9_./-]+\.js)\"#\1?v=$V\"#g"
