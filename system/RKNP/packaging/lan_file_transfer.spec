# -*- mode: python ; coding: utf-8 -*-
import os
import sys

block_cipher = None
project_root = os.path.abspath(os.path.join(SPECPATH, ".."))
entry_script = os.path.join(project_root, "test1.py")

a = Analysis(
    [entry_script],
    pathex=[project_root],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

if sys.platform == "darwin":
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="LAN File Transfer",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        argv_emulation=False,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        name="LAN File Transfer",
    )
    app = BUNDLE(
        coll,
        name="LAN File Transfer.app",
        icon=None,
        bundle_identifier="local.lanfiletransfer.app",
        info_plist={
            "CFBundleDisplayName": "LAN File Transfer",
            "CFBundleShortVersionString": "1.0.0",
            "NSHighResolutionCapable": True,
        },
    )
else:
    exe_name = "LANFileTransfer" if sys.platform.startswith("linux") else "LANFileTransfer"
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name=exe_name,
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        upx_exclude=[],
        runtime_tmpdir=None,
        console=False,
        disable_windowed_traceback=False,
        argv_emulation=False,
    )
