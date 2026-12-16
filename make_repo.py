#!/usr/bin/env python3
"""Собирает APT-репозиторий (Packages, Packages.gz, Release) для Sileo из .deb.

dpkg не нужен: control читается прямо из ar-архива .deb.

Использование:
    python3 make_repo.py <deb-файл> <выходная-папка> [иконка-репозитория.png]
"""
import hashlib
import io
import lzma
import os
import shutil
import sys
import tarfile
import zlib


def file_hash(path: str, algo: str) -> str:
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_deb_members(path: str):
    """Возвращает словарь {имя: содержимое} для членов ar-архива .deb."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"!<arch>\n":
        raise ValueError("не ar-архив")
    members = {}
    pos = 8
    while pos + 60 <= len(data):
        header = data[pos:pos + 60]
        pos += 60
        name = header[0:16].decode("ascii", "replace").strip().rstrip("/")
        try:
            size = int(header[48:58].decode("ascii").strip())
        except ValueError:
            break
        members[name] = data[pos:pos + size]
        pos += size + (size % 2)
    return members


def read_control(deb: str) -> str:
    members = read_deb_members(deb)
    key = next((k for k in members if k.startswith("control.tar")), None)
    if key is None:
        raise ValueError("control.tar не найден в .deb")
    raw = members[key]
    print(f"control member {key}: {len(raw)} bytes, head={raw[:8].hex()}")
    if key.endswith(".gz") and raw[:2] == b"\x1f\x8b":
        raw = zlib.decompress(raw, 16 + zlib.MAX_WBITS)
    elif key.endswith(".xz"):
        raw = lzma.decompress(raw)
    with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
        for member in tf.getmembers():
            if os.path.basename(member.name) == "control":
                return tf.extractfile(member).read().decode("utf-8")
    raise ValueError("control не найден внутри control.tar")


def main() -> None:
    if len(sys.argv) < 3:
        print("usage: make_repo.py <deb> <out-dir> [icon.png]", file=sys.stderr)
        sys.exit(2)

    deb = os.path.abspath(sys.argv[1])
    out = os.path.abspath(sys.argv[2])
    icon = sys.argv[3] if len(sys.argv) > 3 else None
    control_file = sys.argv[4] if len(sys.argv) > 4 else None

    if not os.path.isfile(deb):
        print(f"deb not found: {deb}", file=sys.stderr)
        sys.exit(1)

    os.makedirs(out, exist_ok=True)
    pool = os.path.join(out, "pool")
    os.makedirs(pool, exist_ok=True)

    deb_name = os.path.basename(deb)
    deb_dst = os.path.join(pool, deb_name)
    shutil.copy2(deb, deb_dst)

    if control_file and os.path.isfile(control_file):
        with open(control_file, "r", encoding="utf-8") as f:
            control = f.read().strip()
        # Installed-Size не обязателен в Packages, но пусть будет в стиле control
        if "Installed-Size:" not in control:
            control += ""
    else:
        control = read_control(deb_dst).strip()
    size = os.path.getsize(deb_dst)
    stanza_lines = [control, f"Filename: pool/{deb_name}", f"Size: {size}"]
    for field, algo in (("MD5sum", "md5"), ("SHA1", "sha1"), ("SHA256", "sha256")):
        stanza_lines.append(f"{field}: {file_hash(deb_dst, algo)}")
    packages = "\n".join(line for line in "\n".join(stanza_lines).splitlines() if line.strip()) + "\n\n"

    packages_path = os.path.join(out, "Packages")
    with open(packages_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(packages)

    packages_gz_path = os.path.join(out, "Packages.gz")
    comp = zlib.compressobj(9, zlib.DEFLATED, 16 + zlib.MAX_WBITS)
    with open(packages_gz_path, "wb") as raw:
        raw.write(comp.compress(packages.encode("utf-8")) + comp.flush())

    # APT по умолчанию любит Packages.xz — кладём и его
    packages_xz_path = os.path.join(out, "Packages.xz")
    with open(packages_xz_path, "wb") as raw:
        raw.write(lzma.compress(packages.encode("utf-8"), format=lzma.FORMAT_XZ, preset=9))

    release_lines = [
        "Origin: MrShopa5",
        "Label: CardMagicAR",
        "Suite: stable",
        "Version: 1.0",
        "Codename: ios",
        "Architectures: iphoneos-arm64",
        "Components: main",
        "Description: Card Magic AR — Sileo repository",
    ]
    for header, algo in (("MD5Sum", "md5"), ("SHA1", "sha1"), ("SHA256", "sha256")):
        release_lines.append(f"{header}:")
        for fname in ("Packages", "Packages.gz", "Packages.xz"):
            p = os.path.join(out, fname)
            release_lines.append(f" {file_hash(p, algo)} {os.path.getsize(p)} {fname}")
    with open(os.path.join(out, "Release"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(release_lines) + "\n")

    if icon and os.path.isfile(icon):
        shutil.copy2(icon, os.path.join(out, "CydiaIcon.png"))

    # Sileo / браузер на корневом URL ждут index.html
    index_html = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>CardMagicAR - Sileo repository</title>
<style>
  body{font-family:-apple-system,system-ui,sans-serif;background:#0f1115;color:#e8eaf0;margin:0;padding:32px 20px;line-height:1.5}
  main{max-width:560px;margin:0 auto}
  h1{font-size:1.5rem;margin:0 0 4px}
  p{color:#a7adba;margin:8px 0}
  code{background:#1b1f27;border-radius:6px;padding:2px 6px;color:#e8eaf0;word-break:break-all}
  a{color:#7aa2ff}
  ol{padding-left:20px}
  li{margin:6px 0}
</style>
</head>
<body>
<main>
<h1>CardMagicAR</h1>
<p>Sileo repository for <strong>Card Magic AR</strong> (rootless, iphoneos-arm64).</p>
<p>Add this URL in Sileo: <strong>Sources &rarr; +</strong></p>
<p><code>https://mrshopa5.github.io/CardMagicAR-repo/</code></p>
<ol>
  <li>Open Sileo &rarr; Sources &rarr; +</li>
  <li>Paste the URL above and tap Add</li>
  <li>Refresh and install <strong>Card Magic AR</strong></li>
</ol>
<p>APT index: <a href="Release">Release</a> &middot; <a href="Packages">Packages</a></p>
</main>
</body>
</html>
"""
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(index_html)

    print("repository assembled in", out)
    for name in sorted(os.listdir(out)):
        print("  ", name)


if __name__ == "__main__":
    main()
