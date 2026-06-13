#!/usr/bin/env python3
from pathlib import Path
import sys


DEFAULT_TARGET = Path(
    "/usr/local/lib/python3.12/dist-packages/vllm/tool_parsers/qwen3xml_tool_parser.py"
)


HELPER_OLD = """        return found_any\n\n    def _should_skip_element(self, element: str) -> bool:\n"""
HELPER_NEW = """        return found_any\n\n    def _has_empty_pending_tool_call(self) -> bool:\n        \"\"\"Return whether the current tool_call is only a placeholder.\n\n        This happens when the stream emits a bare ``<tool_call>`` boundary\n        before the matching ``<function=...>`` tag arrives.\n        \"\"\"\n        return (\n            self.current_call_id is not None\n            and not self.current_function_name\n            and not self.current_function_open\n            and not self.parameters\n            and self.current_param_name is None\n            and self.current_param_value == \"\"\n        )\n\n    def _should_skip_element(self, element: str) -> bool:\n"""

START_ID_OLD = """        # Record delta count before processing\n        initial_delta_count = len(self.deltas)\n\n        self.streaming_buffer += xml_chunk\n"""
START_ID_NEW = """        # Record delta count before processing\n        initial_delta_count = len(self.deltas)\n        current_call_id_at_start = self.current_call_id\n\n        self.streaming_buffer += xml_chunk\n"""

FALLBACK_FOUND_FUNCTION_OLD = """                if (\n                    self.current_call_id is not None\n                    and self.function_end_token in xml_chunk\n                ):\n"""
FALLBACK_FOUND_FUNCTION_NEW = """                if (\n                    self.current_call_id is not None\n                    and self.current_call_id == current_call_id_at_start\n                    and self.function_end_token in xml_chunk\n                ):\n"""

FALLBACK_FOUND_TOOL_OLD = """                if (\n                    self.current_call_id is not None\n                    and self.tool_call_end_token in xml_chunk\n                ):\n"""
FALLBACK_FOUND_TOOL_NEW = """                if (\n                    self.current_call_id is not None\n                    and self.current_call_id == current_call_id_at_start\n                    and self.tool_call_end_token in xml_chunk\n                ):\n"""

FALLBACK_EMPTY_OLD = """            if self.current_call_id is not None and (\n                self.function_end_token in xml_chunk\n                or self.tool_call_end_token in xml_chunk\n            ):\n"""
FALLBACK_EMPTY_NEW = """            if self.current_call_id is not None and self.current_call_id == current_call_id_at_start and (\n                self.function_end_token in xml_chunk\n                or self.tool_call_end_token in xml_chunk\n            ):\n"""

BOUNDARY_OLD = """                if (\n                    preprocessed_element.strip().startswith(\"<tool_call>\")\n                    and self.tool_call_index > 0\n                    and self.current_call_id\n                ):\n                    # Reset parser state but preserve generated deltas\n                    if self.current_param_name:\n                        self._end_element(\"parameter\")\n                    if self.current_function_open or self.current_function_name:\n                        self._end_element(\"function\")\n                    # Output final tool_call tail delta\n                    final_delta = DeltaMessage(\n                        role=None,\n                        content=None,\n                        reasoning=None,\n                        tool_calls=[\n                            DeltaToolCall(\n                                index=self.tool_call_index - 1,\n                                id=self.current_call_id,\n                                type=\"function\",\n                                function=DeltaFunctionCall(name=None, arguments=\"\"),\n                            )\n                        ],\n                    )\n                    self._emit_delta(final_delta)\n                    # Reset XML parser and current call state\n                    self._reset_xml_parser_after_tool_call()\n"""
BOUNDARY_NEW = """                if (\n                    preprocessed_element.strip().startswith(\"<tool_call>\")\n                    and self.tool_call_index > 0\n                    and self.current_call_id\n                ):\n                    if self._has_empty_pending_tool_call():\n                        # Drop empty placeholders created by duplicated\n                        # <tool_call> boundaries so the next real call reuses\n                        # the intended index.\n                        self.tool_call_index -= 1\n                        self._reset_xml_parser_after_tool_call()\n                    else:\n                        # Reset parser state but preserve generated deltas\n                        if self.current_param_name:\n                            self._end_element(\"parameter\")\n                        if self.current_function_open or self.current_function_name:\n                            self._end_element(\"function\")\n                        # Output final tool_call tail delta\n                        final_delta = DeltaMessage(\n                            role=None,\n                            content=None,\n                            reasoning=None,\n                            tool_calls=[\n                                DeltaToolCall(\n                                    index=self.tool_call_index - 1,\n                                    id=self.current_call_id,\n                                    type=\"function\",\n                                    function=DeltaFunctionCall(\n                                        name=None, arguments=\"\"\n                                    ),\n                                )\n                            ],\n                        )\n                        self._emit_delta(final_delta)\n                        # Reset XML parser and current call state\n                        self._reset_xml_parser_after_tool_call()\n"""

FINALIZE_OLD = """        elif name == \"tool_call\":\n            # Before ending tool_call,\n            # ensure function is closed to complete missing right brace\n            if self.current_function_open:\n                # If there are still unclosed parameters, close them first\n                if self.current_param_name:\n                    self._end_element(\"parameter\")\n                # Close function, ensure output '}' or '{}'\n                self._end_element(\"function\")\n            # Final Delta\n"""
FINALIZE_NEW = """        elif name == \"tool_call\":\n            # Before ending tool_call,\n            # ensure function is closed to complete missing right brace\n            if self.current_function_open:\n                # If there are still unclosed parameters, close them first\n                if self.current_param_name:\n                    self._end_element(\"parameter\")\n                # Close function, ensure output '}' or '{}'\n                self._end_element(\"function\")\n            if self._has_empty_pending_tool_call():\n                # Suppress malformed empty tool calls introduced by duplicate\n                # XML boundaries and keep subsequent indices contiguous.\n                self.tool_call_index -= 1\n                self._reset_xml_parser_after_tool_call()\n                return\n            # Final Delta\n"""

FUNCTION_END_OLD = """            self.current_function_open = False\n"""
FUNCTION_END_NEW = """            self.current_function_open = False\n            self.current_function_name = None\n"""

RESET_STATE_OLD = """        self.current_function_name = None\n        self.current_function_open = False\n        self.parameters = {}\n"""
RESET_STATE_NEW = """        self.current_function_name = None\n        self.current_function_open = False\n        self.current_function_closed = False\n        self.parameters = {}\n"""

RESET_AFTER_TOOL_OLD = """        self.current_call_id = None\n        self.current_function_name = None\n        self.current_function_open = False\n        self.parameters = {}\n"""
RESET_AFTER_TOOL_NEW = """        self.current_call_id = None\n        self.current_function_name = None\n        self.current_function_open = False\n        self.current_function_closed = False\n        self.parameters = {}\n"""

START_FUNCTION_OLD = """            function_name = self._extract_function_name(name, attrs)\n            self.current_function_name = function_name\n            self.current_function_open = True\n"""
START_FUNCTION_NEW = """            function_name = self._extract_function_name(name, attrs)\n            self.current_function_name = function_name\n            self.current_function_open = True\n            self.current_function_closed = False\n"""

FUNCTION_BRANCH_OLD = """        elif name.startswith(\"function\") or name == \"function\":\n            # if there are parameters, close JSON object\n            if self.parameters:\n"""
FUNCTION_BRANCH_NEW = """        elif name.startswith(\"function\") or name == \"function\":\n            if self.current_function_closed:\n                return\n            # if there are parameters, close JSON object\n            if self.parameters:\n"""

FUNCTION_CLOSE_FLAG_OLD = """            self.current_function_open = False\n            self.current_function_name = None\n"""
FUNCTION_CLOSE_FLAG_ALT_OLD = """            self.current_function_open = False\n"""
FUNCTION_CLOSE_FLAG_NEW = """            self.current_function_open = False\n            self.current_function_name = None\n            self.current_function_closed = True\n"""


def replace_once(text: str, old: str, new: str, label: str) -> str:
    if new in text:
        return text
    if old not in text:
        raise RuntimeError(f"expected block not found for {label}")
    return text.replace(old, new, 1)


def replace_once_any(text: str, options: list[str], new: str, label: str) -> str:
    if new in text:
        return text
    for old in options:
        if old in text:
            return text.replace(old, new, 1)
    raise RuntimeError(f"expected block not found for {label}")


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_TARGET
    if not target.exists():
        print(f"missing source file: {target}", file=sys.stderr)
        return 1

    text = target.read_text()
    original = text
    text = replace_once(text, HELPER_OLD, HELPER_NEW, "helper")
    text = replace_once(text, START_ID_OLD, START_ID_NEW, "start_id")
    text = replace_once(text, RESET_STATE_OLD, RESET_STATE_NEW, "reset_state")
    text = replace_once(
        text, RESET_AFTER_TOOL_OLD, RESET_AFTER_TOOL_NEW, "reset_after_tool"
    )
    text = replace_once(text, START_FUNCTION_OLD, START_FUNCTION_NEW, "start_function")
    text = replace_once(text, BOUNDARY_OLD, BOUNDARY_NEW, "boundary")
    text = replace_once(text, FUNCTION_BRANCH_OLD, FUNCTION_BRANCH_NEW, "function_branch")
    text = replace_once_any(
        text,
        [FUNCTION_CLOSE_FLAG_OLD, FUNCTION_CLOSE_FLAG_ALT_OLD],
        FUNCTION_CLOSE_FLAG_NEW,
        "function_close_flag",
    )
    text = replace_once(text, FINALIZE_OLD, FINALIZE_NEW, "finalize")
    text = replace_once(
        text, FALLBACK_FOUND_FUNCTION_OLD, FALLBACK_FOUND_FUNCTION_NEW, "fallback_found_function"
    )
    text = replace_once(
        text, FALLBACK_FOUND_TOOL_OLD, FALLBACK_FOUND_TOOL_NEW, "fallback_found_tool"
    )
    text = replace_once(text, FALLBACK_EMPTY_OLD, FALLBACK_EMPTY_NEW, "fallback_empty")

    if text != original:
        target.write_text(text)

    if "_has_empty_pending_tool_call" not in target.read_text():
        print("patch verification failed", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
