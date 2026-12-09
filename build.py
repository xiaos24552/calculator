"""打包脚本：生成单文件 Calculator.exe（无控制台窗口）。

用法：python build.py
"""

from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def main() -> int:
    # 源文件用绝对路径：--specpath 会改变相对路径的解析基准
    icon = os.path.join(ROOT, "assets", "calculator.ico")
    # PyInstaller 的 --add-data 固定使用 "源:目标" 语法（与 os.pathsep 无关）
    add_data = f"{os.path.join(ROOT, 'assets', 'calculator.ico')}:assets"
    arguments = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile", "--windowed",
        "--name", "Calculator",
        "--icon", icon,
        "--add-data", add_data,
        "--distpath", "dist",
        "--workpath", "build",
        "--specpath", "build",
        "main.py",
    ]
    print("执行:", " ".join(arguments))
    result = subprocess.run(arguments, cwd=ROOT)
    if result.returncode != 0:
        print("打包失败，退出码", result.returncode)
        return result.returncode

    exe = os.path.join(ROOT, "dist", "Calculator.exe")
    print("构建完成:", exe)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
