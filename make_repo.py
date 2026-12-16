#!/usr/bin/env python3
"""Собирает APT-репозиторий (Packages, Packages.gz, Release) для Sileo из .deb.

Использование:
    python3 make_repo.py <deb-файл> <выходная-папка> [иконка-репозитория.png]
"""
import gzip
import hashlib
import os
import shutil
import subprocess
import sys


def file_hash(path: str, algo: str) -> str:
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    if len(sys.argv) < 3:
        print("usage: make_repo.py <deb> <out-dir> [icon.png]", file=sys.stderr)
        sys.exit(2)

    deb = os.path.abspath(sys.argv[1])
    out = os.path.abspath(sys.argv[2])
    icon = sys.argv[3] if len(sys.argv) > 3 else None

    if not os.path.isfile(deb):
        print(f"deb not found: {deb}", file=sys.stderr)
        sys.exit(1)

    os.makedirs(out, exist_ok=True)
    pool = os.path.join(out, "pool")
    os.makedirs(pool, exist_ok=True)

    deb_name = os.path.basename(deb)
    deb_dst = os.path.join(pool, deb_name)
    shutil.copy2(deb, deb_dst)

    # Поля control берём прямо из .deb
    control = subprocess.check_output(
        ["dpkg-deb", "-f", deb_dst], text=True
    ).strip()

    size = os.path.getsize(deb_dst)
    stanza_lines = [control, f"Filename: pool/{deb_name}", f"Size: {size}"]
    for field, algo in (("MD5sum", "md5"), ("SHA1", "sha1"), ("SHA256", "sha256")):
        stanza_lines.append(f"{field}: {file_hash(deb_dst, algo)}")
    # Порядок полей в Packages не критичен, но пустых строк внутри быть не должно
    packages = "\n".join(line for line in "\n".join(stanza_lines).splitlines() if line.strip()) + "\n\n"

    packages_path = os.path.join(out, "Packages")
    with open(packages_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(packages)

    packages_gz_path = os.path.join(out, "Packages.gz")
    with open(packages_gz_path, "wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz:
            gz.write(packages.encode("utf-8"))

    # Release с контрольными суммами индексов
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
        for fname in ("Packages", "Packages.gz"):
            p = os.path.join(out, fname)
            release_lines.append(
                f" {file_hash(p, algo)} {os.path.getsize(p)} {fname}"
            )
    with open(os.path.join(out, "Release"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(release_lines) + "\n")

    if icon and os.path.isfile(icon):
        shutil.copy2(icon, os.path.join(out, "CydiaIcon.png"))

    print("repository assembled in", out)
    for name in sorted(os.listdir(out)):
        print("  ", name)


if __name__ == "__main__":
    main()
