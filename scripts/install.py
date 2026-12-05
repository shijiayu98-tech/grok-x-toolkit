"""为解压后的单个项目创建独立运行环境。"""

import argparse
import json
import os
import subprocess
import sys
import venv
import shlex
from pathlib import Path


def install(project: Path) -> None:
    project = project.resolve()
    requirements = project / "requirements.txt"
    bridge = (project / "server.py").is_file()
    if not requirements.is_file() or not (bridge or (project / "src/main.py").is_file()):
        raise ValueError("请指定包含 requirements.txt 和启动入口的项目目录")
    if sys.version_info < (3, 11):
        raise ValueError("需要 Python 3.11 或更新版本")
    environment = project / ".venv"
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.is_file():
        venv.EnvBuilder(with_pip=True).create(environment)
    subprocess.run([str(python), "-c", "import sys; assert sys.version_info >= (3, 11)"], check=True)
    subprocess.run([str(python), "-m", "pip", "install", "-r", str(requirements)], check=True)
    subprocess.run([str(python), "-m", "pip", "check"], check=True)
    configuration = project / ".env"
    if not configuration.exists():
        with configuration.open("x", encoding="utf-8") as target:
            target.write((project / ".env.example").read_text(encoding="utf-8"))
        if os.name != "nt":
            configuration.chmod(0o600)
    if bridge:
        config = {"mcpServers": {"grok-bridge": {
            "command": str(python), "args": [str(project / "server.py")],
        }}}
        (project / "mcp-client.json").write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("安装完成。填写 .env 后，将 mcp-client.json 的服务器配置加入客户端。")
    else:
        print("安装完成。填写 .env 后，在项目目录执行以下命令。")
    entry = [str(project / "server.py")] if bridge else ["-m", "src.main"]
    arguments = [str(python), *entry, "--check-config"]
    if os.name == "nt":
        print("& " + " ".join("'" + value.replace("'", "''") + "'" for value in arguments))
    else:
        print(shlex.join(arguments))


def main() -> int:
    parser = argparse.ArgumentParser(description="安装项目的独立 Python 环境并生成配置")
    parser.add_argument("project", nargs="?", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    try:
        install(args.project)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"安装失败（{type(error).__name__}），请检查 Python 版本、网络与目录权限后重试。", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
