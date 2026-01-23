#!/bin/bash

DIR="./frontend/src/app"
OUT="./all-files-content.txt"

> "$OUT"

find "$DIR" -type d \( \
    -name "__pycache__" -o \
    -name ".git" -o \
    -name ".venv" -o \
    -name "venv" -o \
    -name "node_modules" -o \
    -name ".mypy_cache" -o \
    -name ".pytest_cache" -o \
    -name ".ruff_cache" -o \
    -name ".cache" \
  \) -prune -o \
  -type f \( \
    -name "*.pyc" -o \
    -name "*.pyo" -o \
    -name "*.pyd" -o \
    -name "*.scss" -o \
    -name ".DS_Store" \
  \) -prune -o \
  -type f -print0 \
| while IFS= read -r -d '' FILE; do
    echo "===== FILE: $FILE =====" >> "$OUT"
    cat "$FILE" >> "$OUT"
    echo -e "\n" >> "$OUT"
  done

echo "Done. Content written to $OUT"
