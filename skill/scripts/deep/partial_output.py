"""Recover authored report fields from an incomplete Solar JSON response.

This parser is deliberately limited to the report schema. It never reads model
reasoning and never exposes patch operations or incomplete JSON syntax.
"""
from __future__ import annotations

import re
from typing import NamedTuple


class _Node(NamedTuple):
    value: object
    complete: bool


class _ParseError(ValueError):
    pass


class _Parser:
    def __init__(self, text: str, start: int):
        self.text = text
        self.index = start

    def _space(self) -> None:
        while self.index < len(self.text) and self.text[self.index].isspace():
            self.index += 1

    def value(self) -> _Node:
        self._space()
        if self.index >= len(self.text):
            raise _ParseError("missing value")
        token = self.text[self.index]
        if token == '"':
            return self.string()
        if token == '{':
            return self.object()
        if token == '[':
            return self.array()
        for literal, value in (("true", True), ("false", False), ("null", None)):
            if self.text.startswith(literal, self.index):
                self.index += len(literal)
                return _Node(value, True)
        match = re.match(r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?", self.text[self.index:])
        if not match:
            raise _ParseError("invalid value")
        raw = match.group(0)
        self.index += len(raw)
        return _Node(float(raw) if any(mark in raw for mark in ".eE") else int(raw), True)

    def string(self) -> _Node:
        self.index += 1
        out = []
        escapes = {'"': '"', '\\': '\\', '/': '/', 'b': '\b', 'f': '\f',
                   'n': '\n', 'r': '\r', 't': '\t'}
        while self.index < len(self.text):
            char = self.text[self.index]
            self.index += 1
            if char == '"':
                return _Node("".join(out), True)
            if char != '\\':
                if ord(char) < 32:
                    raise _ParseError("control character in string")
                out.append(char)
                continue
            if self.index >= len(self.text):
                return _Node("".join(out), False)
            escaped = self.text[self.index]
            self.index += 1
            if escaped == 'u':
                digits = self.text[self.index:self.index + 4]
                if len(digits) < 4:
                    return _Node("".join(out), False)
                if not re.fullmatch(r"[0-9a-fA-F]{4}", digits):
                    raise _ParseError("invalid unicode escape")
                out.append(chr(int(digits, 16)))
                self.index += 4
            elif escaped in escapes:
                out.append(escapes[escaped])
            else:
                raise _ParseError("invalid escape")
        return _Node("".join(out), False)

    def array(self) -> _Node:
        self.index += 1
        items = []
        self._space()
        if self.index < len(self.text) and self.text[self.index] == ']':
            self.index += 1
            return _Node(items, True)
        while self.index < len(self.text):
            try:
                item = self.value()
            except _ParseError:
                return _Node(items, False)
            items.append(item)
            self._space()
            if self.index >= len(self.text):
                return _Node(items, False)
            token = self.text[self.index]
            self.index += 1
            if token == ']':
                return _Node(items, True)
            if token != ',':
                raise _ParseError("invalid array separator")
            self._space()
        return _Node(items, False)

    def object(self) -> _Node:
        self.index += 1
        result = {}
        self._space()
        if self.index < len(self.text) and self.text[self.index] == '}':
            self.index += 1
            return _Node(result, True)
        while self.index < len(self.text):
            if self.text[self.index] != '"':
                return _Node(result, False)
            key = self.string()
            if not key.complete:
                return _Node(result, False)
            self._space()
            if self.index >= len(self.text) or self.text[self.index] != ':':
                return _Node(result, False)
            self.index += 1
            try:
                result[key.value] = self.value()
            except _ParseError:
                return _Node(result, False)
            self._space()
            if self.index >= len(self.text):
                return _Node(result, False)
            token = self.text[self.index]
            self.index += 1
            if token == '}':
                return _Node(result, True)
            if token != ',':
                raise _ParseError("invalid object separator")
            self._space()
        return _Node(result, False)


def _complete_string(node: _Node | None) -> str | None:
    if node is None or not node.complete or not isinstance(node.value, str):
        return None
    value = node.value.strip()
    return value or None


def _plain_string(node: _Node) -> str | None:
    if not isinstance(node.value, str):
        return None
    value = node.value.strip()
    return value or None


def _sequence(node: _Node | None) -> list[_Node]:
    return node.value if node is not None and isinstance(node.value, list) else []


def _complete_item(node: _Node, kind: str) -> dict | None:
    if not node.complete or not isinstance(node.value, dict):
        return None
    source = node.value
    caption = _complete_string(source.get("caption"))
    after = source.get("after_paragraph")
    if (not caption or after is None or not after.complete
            or not isinstance(after.value, int) or isinstance(after.value, bool)):
        return None
    if kind == "tables":
        if "table_id" in source and "columns" not in source and "rows" not in source:
            key = _complete_string(source["table_id"])
            if not key:
                return None
            return {"caption": caption, "table_id": key, "after_paragraph": after.value}
        columns = [_complete_string(item) for item in _sequence(source.get("columns"))]
        rows = []
        for row in _sequence(source.get("rows")):
            if not row.complete or not isinstance(row.value, list):
                return None
            values = []
            for cell in row.value:
                if (not cell.complete or not isinstance(cell.value, (str, int, float))
                        or isinstance(cell.value, bool)):
                    return None
                values.append(cell.value)
            rows.append(values)
        if not columns or any(column is None for column in columns):
            return None
        return {"caption": caption, "columns": columns, "rows": rows,
                "after_paragraph": after.value}
    path = _complete_string(source.get("path"))
    interpretation = _complete_string(source.get("interpretation"))
    if not path or not interpretation:
        return None
    return {"path": path, "caption": caption, "interpretation": interpretation,
            "after_paragraph": after.value}


def _section(node: _Node) -> dict | None:
    if not isinstance(node.value, dict):
        return None
    heading = _complete_string(node.value.get("heading"))
    if not heading:
        return None
    paragraphs = [text for item in _sequence(node.value.get("paragraphs"))
                  if (text := _plain_string(item))]
    section = {"heading": heading, "paragraphs": paragraphs,
               "tables": [], "figures": []}
    for kind in ("tables", "figures"):
        section[kind] = [clean for item in _sequence(node.value.get(kind))
                         if (clean := _complete_item(item, kind)) is not None]
    return section


def extract(content: str) -> dict | None:
    """Return only recoverable report prose and complete visual elements.

    The caller must pass the provider's ``message.content`` field. Empty output,
    patch JSON, model reasoning, and documents without a complete title or any prose are
    rejected.
    """
    if not isinstance(content, str) or not content.strip():
        return None
    start = content.find('{')
    if start < 0:
        return None
    prefix = content[:start].strip()
    if prefix and not re.fullmatch(r"```(?:json)?", prefix, re.I):
        return None
    try:
        root = _Parser(content, start).value()
    except _ParseError:
        return None
    if not isinstance(root.value, dict) or "edits" in root.value:
        return None
    title = _complete_string(root.value.get("title"))
    overview = _plain_string(root.value["overview"]) if "overview" in root.value else None
    sections = [clean for item in _sequence(root.value.get("sections"))
                if (clean := _section(item)) is not None]
    if not title or not (overview or any(s["paragraphs"] for s in sections)):
        return None
    return {"title": title, "overview": overview or "", "sections": sections}
