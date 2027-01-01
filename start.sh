#!/bin/sh
cd "$(dirname "$0")" || exit 1
for py in python3.12 python3.13 python3.14 python3.11 python3.15 "$HOME/.local/bin/python3.12" /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
  if command -v "$py" >/dev/null 2>&1; then
    exec "$py" -B -s launch.py
  fi
done
echo '请让本机助手安装 Python 3.12 / Ask your assistant to install Python 3.12.'
exit 1
