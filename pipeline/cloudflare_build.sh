#!/usr/bin/env bash
# What Cloudflare runs before every publish and every preview (see wrangler.jsonc).
# It stops at the first failure, and then nothing is published: the last good site stays up.
#
# Cloudflare has no Python ready. Left to itself it compiles one from source, which takes over
# three minutes. It does that when it sees .python-version or requirements.txt in the main
# folder, so both live in pipeline/. This script fetches the same Python ready-made, in seconds.
set -euo pipefail
cd "$(dirname "$0")/.."

# uv installs Python and packages. The checksum refuses any file but this exact release.
UV_VERSION=0.11.32
UV_SHA256=aab924fd522efd06f1c5f3b93a243864fc453132c94b2dc49f1371b528a4b967

tools=$(mktemp -d)
curl -fsSL --retry 5 --retry-all-errors --connect-timeout 20 -o "$tools/uv.tar.gz" \
  "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-x86_64-unknown-linux-gnu.tar.gz"
echo "$UV_SHA256  $tools/uv.tar.gz" | sha256sum -c -
tar -xzf "$tools/uv.tar.gz" -C "$tools" --strip-components=1

export UV_PYTHON_PREFERENCE=only-managed VIRTUAL_ENV="$tools/python"
"$tools/uv" venv -q --python "$(cat pipeline/.python-version)" "$VIRTUAL_ENV"
"$tools/uv" pip install -q -r pipeline/requirements-dev.txt
python="$VIRTUAL_ENV/bin/python"
"$python" --version

"$python" -m pytest -q tests
"$python" pipeline/build.py --fetch --cache cache --out site/public
"$python" tests/check_share_photo.py site/public
node tests/check_site.js site/public --files-only
