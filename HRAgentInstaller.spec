# -*- mode: python ; coding: utf-8 -*-
import os

ROOT = os.path.abspath(SPECPATH)
SRC = os.path.join(ROOT, "repo_src") if os.path.isdir(
    os.path.join(ROOT, "repo_src")) else ROOT
WORKSPACE = os.path.dirname(ROOT)
PAYLOAD = os.path.join(ROOT, "dist_prod", "HRAgent工作台")
if not os.path.isdir(PAYLOAD):
    raise SystemExit("[installer-spec] 先构建 dist_prod/HRAgent工作台")

payload_datas = []
for _name in os.listdir(PAYLOAD):
    _path = os.path.join(PAYLOAD, _name)
    if os.path.isdir(_path):
        payload_datas.append((_path, os.path.join("payload", _name)))
    else:
        payload_datas.append((_path, "payload"))

a = Analysis(
    [os.path.join(SRC, "installer.py")],
    pathex=[SRC],
    binaries=[],
    datas=payload_datas,
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=["tests", "tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="HRAgent安装程序",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=os.path.join(WORKSPACE, "app.ico"),
)
