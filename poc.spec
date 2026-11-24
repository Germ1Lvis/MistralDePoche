# -*- mode: python ; coding: utf-8 -*-
# Build du POC en exe autonome (onefile, sans console) :
#   pyinstaller poc.spec --distpath dist --workpath build --clean
# Produit : dist/MistralDePoche-POC.exe (Windows)

a = Analysis(
    ["poc.py"],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="MistralDePoche-POC",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=None,
)
