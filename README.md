# vLLM Qwen3 XML Streaming Tool Parser Fix

Patch for vLLM's `qwen3_xml` streaming tool parser.

It fixes malformed OpenAI-compatible streamed tool-call deltas when Qwen models emit parallel XML tool calls, especially with larger tool sets. The observed failure was an empty phantom `tool_calls[index]` entry between two real calls and, in some cases, a duplicate trailing `}` in later tool-call arguments.

## What It Changes

The patch updates `vllm/tool_parsers/qwen3xml_tool_parser.py` to:

- suppress empty placeholder tool calls created by bare `<tool_call>` boundaries
- bind fallback close handling to the call that was active at chunk start
- make function close idempotent for each streamed tool call
- prevent duplicate function close output such as `{"ticker":"MSFT"}}`

## Files

- `patch_qwen3xml_tool_parser.py` - idempotent source patcher
- `run.sh` - `spark-vllm-docker` mod entrypoint for images using `/usr/local/lib/python3.12/dist-packages`

## Use With spark-vllm-docker

Copy this directory into your `spark-vllm-docker/mods/` directory:

```bash
cp -r vllm-qwen3xml-streaming-fix ~/spark-vllm-docker/mods/fix-qwen3xml-streaming
```

Add the mod to a Qwen recipe that launches with `qwen3_xml`:

```yaml
mods:
  - mods/fix-qwen3xml-streaming
```

Launch vLLM with the Qwen XML parser enabled:

```bash
vllm serve <model> \
  --enable-auto-tool-choice \
  --tool-call-parser qwen3_xml \
  --reasoning-parser qwen3
```

## Patch a Docker Image Directly

Find the active installed parser path:

```bash
python3 -c 'from pathlib import Path; import vllm; print(Path(vllm.__file__).parent / "tool_parsers/qwen3xml_tool_parser.py")'
```

Apply the patch:

```bash
python3 patch_qwen3xml_tool_parser.py /path/to/vllm/tool_parsers/qwen3xml_tool_parser.py
```

For Docker builds:

```dockerfile
COPY patch_qwen3xml_tool_parser.py /tmp/patch_qwen3xml_tool_parser.py
RUN python3 /tmp/patch_qwen3xml_tool_parser.py \
    /opt/env/lib/python3.12/site-packages/vllm/tool_parsers/qwen3xml_tool_parser.py
```

Adjust the target path for your image. Some vLLM images install under `/usr/local/lib/python3.12/dist-packages`; others install under `/opt/env/lib/python3.12/site-packages`.

## Verify

Check that the patched parser contains the guard helper:

```bash
grep -n "_has_empty_pending_tool_call" /path/to/vllm/tool_parsers/qwen3xml_tool_parser.py
```

A live streaming tool-call test should produce two real tool calls with contiguous indexes:

```json
{
  "0": {
    "name": "get_weather",
    "arguments": "{\"location\":\"London\"}"
  },
  "1": {
    "name": "get_stock_price",
    "arguments": "{\"ticker\":\"MSFT\"}"
  }
}
```

There should be no empty intermediate tool-call entry and no duplicate trailing brace in the second call's JSON arguments.

## Scope

This patch is only for vLLM launches using:

```bash
--tool-call-parser qwen3_xml
```

It is not used by other parser paths such as `deepseek_v4`, `hermes`, or model-specific JSON parsers.
