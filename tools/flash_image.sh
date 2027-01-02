#!/bin/bash
# Run at repo root after sourcing ESP-IDF v5.4.2. Use a clean build and SDK defaults.
set -euo pipefail
: "${IDF_PATH:?Source export.sh first}"
mkdir -p .cache validation dist
stage=$(mktemp -d "$PWD/.cache/idf.XXXXXXXX")
log="$stage/idf.log"
sha256sum firmware/{version.txt,sdkconfig.defaults,CMakeLists.txt,main/CMakeLists.txt,main/*.c,main/*.h} > "$stage/source"
rev=$(sha256sum "$stage/source" | cut -c1-12)
cp -R firmware/{version.txt,main,CMakeLists.txt,sdkconfig.defaults} "$stage/"
(
    cd "$stage"
    idf.py -DIDF_TARGET=esp32s3 -DPROJECT_VER="2.3-$rev" build
    cd build
    python -m esptool --chip esp32s3 merge_bin -o cheapBCI-S3.bin @flash_args
    for f in bootloader/bootloader.bin cheapBCI.bin; do
        python -m esptool --chip esp32s3 image_info "$f"
    done
    python - <<'PY'
from pathlib import Path
image=Path('cheapBCI-S3.bin').read_bytes()
args=Path('flash_args').read_text().splitlines()
assert '--flash_size 8MB' in args[0]
entries={int(addr,0): Path(name) for addr,name in (line.split() for line in args[1:])}
assert sorted(entries)==[0,32768,65536]
end=0
for addr,path in sorted(entries.items()):
    buf=path.read_bytes()
    assert end<=addr and image[end:addr]==b'\xff'*(addr-end)
    assert image[addr:addr+len(buf)]==buf
    end=addr+len(buf)
    print(f'verified {addr:#07x} {path} {len(buf)} bytes')
assert len(image)==end<=8388608
PY
) 2>&1 | tee "$log"
test "$(grep -c 'Validation Hash:.*valid)' "$log")" -eq 2
! grep -iq 'invalid)' "$log"
sha256sum --check "$stage/source"
mkdir -p dist
cp "$stage/build/cheapBCI-S3.bin" dist/
(cd dist; sha256sum cheapBCI-S3.bin > SHA256SUMS)
{
    idf.py --version
    cat "$stage/source"
    echo "Project 2.3-$rev"
    grep -E '^(verified|File size|Validation Hash|Checksum|cheapBCI.bin binary size|Bootloader binary size|Project build complete|esptool.py v|Wrote 0x)' "$log"
    cat dist/SHA256SUMS
} >validation/firmware.txt
