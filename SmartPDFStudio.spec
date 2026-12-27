# -*- mode: python ; coding: utf-8 -*-


from PyInstaller.utils.hooks import collect_data_files,copy_metadata
extra=collect_data_files("certifi")+collect_data_files("tzdata")+collect_data_files("docx")+collect_data_files("pyhanko")+copy_metadata("pyHanko")+copy_metadata("pyhanko-certvalidator")
a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('studio.qss', '.'), ('studio.ico','.'),('LICENSE','.'),('NOTICE.txt','.')]+extra,
    hiddenimports=["oscrypto._win.trust_list","cryptography.hazmat.primitives.serialization.pkcs12","cryptography.hazmat.bindings._rust","cffi","_cffi_backend","lxml._elementpath","pyhanko.sign.validation"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True,
          name='SmartPDFStudio', icon='studio.ico', upx=False, console=False)
app = COLLECT(exe, a.binaries, a.datas, name='SmartPDFStudio', upx=False)
