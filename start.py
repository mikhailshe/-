"""Запуск учебной афиши из распакованного архива, без активации окружения."""
import os
from pathlib import Path
import subprocess
import sys
import venv


def main():
    if sys.version_info < (3, 10):
        raise SystemExit("Для Django 5.2 нужен Python 3.10 или новее. Проект проверен на Python 3.12.")
    root = Path(__file__).resolve().parent
    environment = root / ".venv"
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.is_file():
        print("Создаю локальное окружение Python…", flush=True)
        venv.create(environment, with_pip=True)
    dependencies = root / "requirements.txt"
    installed = environment / ".installed-requirements"
    if not installed.exists() or installed.read_bytes() != dependencies.read_bytes():
        print("Устанавливаю пакеты из requirements.txt…", flush=True)
        subprocess.run([str(python), "-m", "pip", "install", "--disable-pip-version-check",
                        "-r", str(dependencies)], check=True, cwd=root)
        installed.write_bytes(dependencies.read_bytes())
    args = sys.argv[1:]
    if args not in ([], ["--admin"]):
        raise SystemExit("Запуск: python start.py [--admin]")
    return subprocess.call([str(python), "-u", "demo.py", *args], cwd=root)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
