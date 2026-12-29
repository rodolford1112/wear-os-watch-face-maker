# Builds the portable program: pyinstaller wristsmith.spec
a = Analysis(
    ["wristsmith/__main__.py"],
    pathex=["."],
    datas=[
        ("wristsmith/web", "wristsmith/web"),
        ("wristsmith/fonts", "wristsmith/fonts"),
        ("wristsmith/locales", "wristsmith/locales"),
        ("examples", "examples"),
        ("LICENSE", "."),
    ],
    excludes=["tkinter"],
)
exe = EXE(PYZ(a.pure), a.scripts, a.binaries, a.datas, name="Wristsmith", icon="icon.ico", upx=False)
