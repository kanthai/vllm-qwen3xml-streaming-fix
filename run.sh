#!/bin/bash
set -euo pipefail

MOD_DIR="$(dirname "$0")"
TARGET_FILE="/usr/local/lib/python3.12/dist-packages/vllm/tool_parsers/qwen3xml_tool_parser.py"

echo "[fix-qwen3xml-streaming] Patching qwen3_xml streaming parser..."

if [ ! -f "$TARGET_FILE" ]; then
    echo "[fix-qwen3xml-streaming] Missing source file: $TARGET_FILE"
    exit 1
fi

python3 "$MOD_DIR/patch_qwen3xml_tool_parser.py"

if ! grep -q "_has_empty_pending_tool_call" "$TARGET_FILE"; then
    echo "[fix-qwen3xml-streaming] Patch verification failed"
    exit 1
fi

echo "[fix-qwen3xml-streaming] Done."
