#!/usr/bin/env python3
"""Builds the add-on package: target/migaku-editor_<version>.ankiaddon"""
import json
import os
import shutil
from datetime import datetime
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

SRC = "src"
TARGET = "target"
# files that only exist in a development copy of the add-on
EXCLUDED = {"meta.json"}

version_vars: dict = {}
with open(os.path.join(SRC, "version.py"), encoding="utf-8") as f:
    exec(f.read(), version_vars)
version = version_vars["VERSION"]

with open(os.path.join(SRC, "manifest.json"), encoding="utf-8") as f:
    manifest = json.load(f)
manifest["human_version"] = version

if os.path.exists(TARGET):
    shutil.rmtree(TARGET)
os.makedirs(TARGET)

now = datetime.now().timetuple()[:6]
path = os.path.join(TARGET, f"migaku-editor_{version}.ankiaddon")
with ZipFile(path, "w", ZIP_DEFLATED) as zf:
    for root, dirs, files in os.walk(SRC):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        for name in sorted(files):
            rel = os.path.relpath(os.path.join(root, name), SRC)
            if rel in EXCLUDED or rel == "manifest.json" or name.endswith(".pyc"):
                continue
            with open(os.path.join(root, name), "rb") as f:
                data = f.read()
            info = ZipInfo(rel.replace(os.sep, "/"), date_time=now)
            info.compress_type = ZIP_DEFLATED
            zf.writestr(info, data)
    info = ZipInfo("manifest.json", date_time=now)
    info.compress_type = ZIP_DEFLATED
    zf.writestr(info, json.dumps(manifest, indent=2))
print(path)
