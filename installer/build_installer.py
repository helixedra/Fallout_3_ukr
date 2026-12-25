#!/usr/bin/env python3
"""
Package Fallout 3 Ukrainian localization into:
1. output/Fallout3_UKR_Setup.exe  (self-extracting Windows GUI installer via iexpress.exe)
2. output/Fallout3_UKR_Portable.zip (portable archive with the same installer + README)
"""

from __future__ import annotations

import shutil
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INST_DIR = ROOT / "installer"
STAGE_DIR = INST_DIR / "stage"
OUT_EXE = ROOT / "output" / "Fallout3_UKR_Setup.exe"
OUT_ZIP = ROOT / "output" / "Fallout3_UKR_Portable.zip"


def ensure_utf8_bom(src: Path, dst: Path) -> None:
    text = src.read_text(encoding="utf-8")
    dst.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))


def main() -> int:
    if STAGE_DIR.exists():
        shutil.rmtree(STAGE_DIR)
    STAGE_DIR.mkdir(parents=True)

    # 1. Stage ESP
    esp_src = ROOT / "output" / "Fallout3_UKR_Menu.esp"
    assert esp_src.exists(), f"Missing {esp_src}"
    shutil.copy2(esp_src, STAGE_DIR / esp_src.name)

    # 2. Stage all 16 font files
    font_files = sorted((ROOT / "output" / "fonts").glob("UKR_*"))
    assert len(font_files) == 16, f"Expected 16 font files, got {len(font_files)}"
    for f in font_files:
        shutil.copy2(f, STAGE_DIR / f.name)

    # 3. Stage PowerShell GUI script (with UTF-8 BOM for PS 5.1) + cmd launcher
    ensure_utf8_bom(INST_DIR / "Install_Fallout3_UKR.ps1", STAGE_DIR / "Install_Fallout3_UKR.ps1")
    shutil.copy2(INST_DIR / "run.cmd", STAGE_DIR / "run.cmd")

    staged_files = sorted(p.name for p in STAGE_DIR.iterdir() if p.is_file())
    print(f"Staged {len(staged_files)} files in {STAGE_DIR}")

    # 4. Build Portable ZIP
    with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for name in staged_files:
            zf.write(STAGE_DIR / name, arcname=name)
    print(f"Built {OUT_ZIP} ({OUT_ZIP.stat().st_size:,} bytes)")

    # 5. Build SED for iexpress.exe
    sed_path = INST_DIR / "fallout3_ukr.sed"
    file_entries = "\n".join(f"FILE{i}=\"{name}\"" for i, name in enumerate(staged_files))
    source_entries = "\n".join(f"%FILE{i}%=" for i in range(len(staged_files)))

    sed_content = f"""[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=1
HideExtractAnimation=0
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=
DisplayLicense=
FinishMessage=
TargetName={OUT_EXE}
FriendlyName=Fallout 3 Ukrainian Localization
AppLaunched=cmd.exe /c run.cmd
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=
SourceFiles=SourceFiles
[Strings]
{file_entries}
[SourceFiles]
SourceFiles0={STAGE_DIR}\\
[SourceFiles0]
{source_entries}
"""
    # IExpress requires ASCII/ANSI .sed file with CRLF
    sed_path.write_bytes(sed_content.replace("\n", "\r\n").encode("cp1251"))

    if OUT_EXE.exists():
        OUT_EXE.unlink()

    res = subprocess.run(["iexpress.exe", "/N", str(sed_path)], capture_output=True, text=True)
    if res.returncode != 0 or not OUT_EXE.exists():
        print("IExpress stdout:", res.stdout)
        print("IExpress stderr:", res.stderr)
        raise SystemExit(f"IExpress failed with code {res.returncode}")

    print(f"Built {OUT_EXE} ({OUT_EXE.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
