import argparse
import hashlib
import io
import re
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PROJECTS = ("grok-x-sentinel", "grok-mcp-bridge")


def build_release(version: str, output: Path) -> None:
    contents = subprocess.check_output(["git", "archive", "--format=zip", "HEAD"], cwd=ROOT)
    output.mkdir(parents=True, exist_ok=True)
    checksums = []
    with ZipFile(io.BytesIO(contents)) as source:
        for project in PROJECTS:
            prefix = f"{project}-{version}"
            target = output / f"{prefix}.zip"
            with ZipFile(target, "w") as bundle:
                for name in sorted(source.namelist()):
                    if name.endswith("/"):
                        continue
                    if name == "scripts/install.py":
                        relative_name = "install.py"
                    elif name == "LICENSE":
                        relative_name = name
                    elif name.startswith(f"{project}/"):
                        relative_name = name.removeprefix(f"{project}/")
                    else:
                        continue
                    entry = ZipInfo(f"{prefix}/{relative_name}")
                    bundle.writestr(entry, source.read(name), compress_type=ZIP_DEFLATED)
            checksums.append(f"{hashlib.sha256(target.read_bytes()).hexdigest()}  {target.name}")
    (output / "SHA256SUMS.txt").write_text("\n".join(checksums) + "\n", encoding="ascii", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="从当前 Git 提交打包两个独立交付版本")
    parser.add_argument("version", help="版本号，例如 v1.1.0")
    parser.add_argument("--output", type=Path, default=ROOT / "dist", help="产物目录")
    args = parser.parse_args()
    if not re.fullmatch(r"v\d+\.\d+\.\d+", args.version):
        parser.error("版本号须符合 v数字.数字.数字")
    build_release(args.version, args.output)


if __name__ == "__main__":
    main()
