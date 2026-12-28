#!/usr/bin/env bash
# Downloads the embeddable Python that ships in the Windows zip into ./python.
set -euo pipefail
version=3.14.11
sha256=52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964
cd "$(dirname "${BASH_SOURCE[0]}")/.."
curl -fsSL --retry 3 -o python.zip "https://www.python.org/ftp/python/$version/python-$version-embed-amd64.zip"
echo "$sha256  python.zip" | sha256sum -c -
rm -rf python
7z x -bd -opython python.zip >/dev/null
rm python.zip
