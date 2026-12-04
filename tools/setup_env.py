#!/usr/bin/env python3
"""Idempotent toolchain setup for the ZODIAC ENVIRONMENT KIT production pipeline.

Everything is installed outside the repository:
  /opt/zek/blender   Blender LTS (headless geometry, UV, AO bake, render, GLB export)
  /opt/zek/venv      Python venv (texture compositor, validators)
  /opt/zek/node      Khronos glTF-Validator

Usage: python3 tools/setup_env.py
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request

ZEK_HOME = os.environ.get("ZEK_HOME", "/opt/zek")
BLENDER_VERSION = "4.5.17"
BLENDER_SERIES = "4.5"
TARBALL = f"blender-{BLENDER_VERSION}-linux-x64.tar.xz"
BASE_URL = f"https://download.blender.org/release/Blender{BLENDER_SERIES}"
APT_PACKAGES = [
    # Blender links against these X11/GL client libraries even in background mode.
    "libxi6", "libgl1", "libegl1", "libxkbcommon0", "libsm6", "libxxf86vm1",
    "libxfixes3", "libxrender1",
    # Label and stencil glyphs are rasterized from DejaVu (see docs/LICENSE-REGISTRY.md).
    "fonts-dejavu-core",
]
PY_PACKAGES = ["numpy==2.2.*", "scipy==1.15.*", "pillow==11.*", "trimesh==4.*", "jsonschema==4.*"]
GLTF_VALIDATOR = "gltf-validator@2.0.0-dev.3.10"


def run(cmd, **kwargs):
    print("[setup] $", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, **kwargs)


def install_blender():
    target = os.path.join(ZEK_HOME, "blender")
    if os.access(os.path.join(target, "blender"), os.X_OK):
        return
    tar_path = os.path.join("/tmp", TARBALL)
    print(f"[setup] downloading Blender {BLENDER_VERSION}", flush=True)
    urllib.request.urlretrieve(f"{BASE_URL}/{TARBALL}", tar_path)
    sums = urllib.request.urlopen(f"{BASE_URL}/blender-{BLENDER_VERSION}.sha256").read().decode()
    expected = next(line.split()[0] for line in sums.splitlines() if TARBALL in line)
    digest = hashlib.sha256()
    with open(tar_path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        sys.exit("[setup] Blender tarball checksum mismatch")
    shutil.rmtree(target, ignore_errors=True)
    staging = target + ".staging"
    shutil.rmtree(staging, ignore_errors=True)
    with tarfile.open(tar_path) as archive:
        archive.extractall(staging)
    os.rename(os.path.join(staging, os.listdir(staging)[0]), target)
    shutil.rmtree(staging, ignore_errors=True)
    os.remove(tar_path)


def install_apt():
    missing = [p for p in APT_PACKAGES
               if subprocess.run(["dpkg", "-s", p], capture_output=True).returncode != 0]
    if not missing:
        return
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
    run(["apt-get", "update", "-qq"], env=env)
    run(["apt-get", "install", "-y", "-qq", *missing], env=env)


def install_venv():
    python = os.path.join(ZEK_HOME, "venv", "bin", "python")
    if not os.access(python, os.X_OK):
        run(["uv", "venv", "--quiet", os.path.join(ZEK_HOME, "venv")])
    run(["uv", "pip", "install", "--quiet", "--python", python, *PY_PACKAGES])


def install_gltf_validator():
    node_dir = os.path.join(ZEK_HOME, "node")
    if os.path.isdir(os.path.join(node_dir, "node_modules", "gltf-validator")):
        return
    os.makedirs(node_dir, exist_ok=True)
    run(["npm", "init", "-y"], cwd=node_dir, stdout=subprocess.DEVNULL)
    run(["npm", "install", "--silent", GLTF_VALIDATOR], cwd=node_dir)


def main():
    os.makedirs(ZEK_HOME, exist_ok=True)
    install_apt()
    install_blender()
    install_venv()
    install_gltf_validator()
    run([os.path.join(ZEK_HOME, "blender", "blender"), "--version"])
    run([os.path.join(ZEK_HOME, "venv", "bin", "python"), "--version"])
    print("[setup] done")


if __name__ == "__main__":
    main()
