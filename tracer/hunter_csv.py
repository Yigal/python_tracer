"""Hunter PYTHONHUNTER action: append line events to CSV."""
from __future__ import annotations

import ast
import atexit
import csv
import inspect
import json
import linecache
import os
import re
import types
import threading
import time
from datetime import datetime
from pathlib import Path

_VAR_LIMIT = int(os.environ.get("TRACE_VAR_CHAR_LIMIT", "32768"))
_OUT_LIMIT = int(os.environ.get("TRACE_OUT_CHAR_LIMIT", "8192"))
_REPR_LIMIT = int(os.environ.get("TRACE_REPR_CHAR_LIMIT", "512"))
# Typical object repr: "<SomeClass object at 0x...>" — strip memory identity only.
_RE_AT_ADDR = re.compile(r"\s+at\s+0[xX][0-9a-fA-F]+")


def _strip_object_addresses(s: str) -> str:
    return _RE_AT_ADDR.sub("", s)


def _type_label(obj: object) -> str:
    """How to name a value without memory address: module.Class or builtins name."""
    if isinstance(obj, types.ModuleType):
        return obj.__name__
    if isinstance(obj, types.FunctionType):
        return obj.__qualname__
    if isinstance(obj, (types.MethodType, types.BuiltinMethodType)):
        try:
            return obj.__qualname__
        except Exception:
            pass
    t = type(obj)
    mod = getattr(t, "__module__", None) or ""
    qual = getattr(t, "__qualname__", None) or getattr(t, "__name__", "?")
    if mod and mod not in ("builtins", "__builtin__"):
        return f"{mod}.{qual}"
    return qual


def _load_fieldnames() -> tuple[str, ...]:
    path = Path(os.environ.get("CSV_SCHEMA_PATH", Path(__file__).resolve().parent / "csv_schema.json"))
    with path.open(encoding="utf-8") as f:
        data = json.load(f)
    return tuple(c["name"] for c in data["columns"])


FIELDNAMES = _load_fieldnames()

_repo = os.path.realpath(os.environ.get("REPO_DIR", "/work/repo"))
_csv_path = os.environ.get("TRACE_CSV", "/out/trace.csv")
_trace_stdlib = os.environ.get("TRACE_STDLIB", "").lower() in ("1", "true", "yes")
_trace_all_kinds = os.environ.get("TRACE_ALL_EVENTS", "").lower() in ("1", "true", "yes")

_lock = threading.Lock()
_emit_count = 0
_writer = None
_output = None


def _ensure_writer() -> None:
    global _writer, _output
    if _writer is not None:
        return
    os.makedirs(os.path.dirname(_csv_path) or ".", exist_ok=True)
    need_header = not os.path.exists(_csv_path) or os.path.getsize(_csv_path) == 0
    _output = open(_csv_path, "a", newline="", encoding="utf-8")
    _writer = csv.DictWriter(_output, fieldnames=FIELDNAMES, quoting=csv.QUOTE_MINIMAL)
    if need_header:
        _writer.writeheader()
        _output.flush()


def _under_repo(path: str) -> bool:
    if not path or path.startswith("<"):
        return False
    try:
        rp = os.path.realpath(path)
    except OSError:
        return False
    return rp == _repo or rp.startswith(_repo + os.sep)


def _should_emit(event) -> bool:
    if not _trace_all_kinds and getattr(event, "kind", None) != "line":
        return False
    if _trace_stdlib:
        return True
    return _under_repo(getattr(event, "filename", "") or "")


def _safe_repr(obj: object) -> str:
    """Serialize a value for CSV: no memory addresses; objects use type/source names only."""
    if obj is None or isinstance(obj, (bool, int, float, complex)):
        return repr(obj)
    if isinstance(obj, str):
        r = repr(obj)
        return r if len(r) <= _REPR_LIMIT else r[:_REPR_LIMIT] + "..."
    if isinstance(obj, (bytes, bytearray, memoryview)):
        try:
            r = repr(obj)
        except Exception as exc:
            return f"<unreprable: {exc}>"
        return r if len(r) <= _REPR_LIMIT else r[:_REPR_LIMIT] + "..."
    if isinstance(obj, (list, tuple, dict, set, frozenset)):
        try:
            r = repr(obj)
        except Exception as exc:
            return f"<unreprable: {exc}>"
        r = _strip_object_addresses(r)
        return r if len(r) <= _REPR_LIMIT else r[:_REPR_LIMIT] + "..."
    return _truncate_field(_type_label(obj), _REPR_LIMIT)


def _truncate_field(s: str, limit: int) -> str:
    if len(s) > limit:
        return s[:limit] + "..."
    return s


def _get_source_line(filename: str, lineno: int) -> str:
    if not filename or lineno < 1:
        return ""
    try:
        line = linecache.getline(filename, lineno)
    except OSError:
        return ""
    if not line:
        return ""
    return line.rstrip("\r\n")


def _format_function_arguments(frame) -> str:
    if frame is None:
        return ""
    try:
        arginfo = inspect.getargvalues(frame)
        loc = arginfo.locals
        parts: list[str] = []
        for name in arginfo.args:
            if name in loc:
                parts.append(f"{name}={_safe_repr(loc[name])}")
        if arginfo.varargs:
            v = loc.get(arginfo.varargs)
            parts.append(f"*{arginfo.varargs}={_safe_repr(v)}")
        if arginfo.keywords:
            v = loc.get(arginfo.keywords)
            parts.append(f"**{arginfo.keywords}={_safe_repr(v)}")
        s = "; ".join(parts)
        return _truncate_field(s, _VAR_LIMIT)
    except Exception as exc:
        return _truncate_field(f"<error: {exc}>", _VAR_LIMIT)


def _assign_target_names(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, ast.Attribute):
        parts: list[str] = []
        cur: ast.AST = node
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            cur = cur.value
        if isinstance(cur, ast.Name):
            parts.append(cur.id)
            return [".".join(reversed(parts))]
        return []
    if isinstance(node, (ast.Tuple, ast.List)):
        names: list[str] = []
        for el in node.elts:
            names.extend(_assign_target_names(el))
        return names
    if isinstance(node, ast.Starred):
        return _assign_target_names(node.value)
    return []


def _read_dotted_from_frame(frame, dotted: str) -> object:
    loc = frame.f_locals
    parts = dotted.split(".")
    obj: object = loc[parts[0]]
    for p in parts[1:]:
        obj = getattr(obj, p)
    return obj


def _append_assignment_outputs(frame, parts: list[str], target: ast.AST) -> None:
    for name in _assign_target_names(target):
        try:
            if "." in name:
                val = _read_dotted_from_frame(frame, name)
            elif name in frame.f_locals:
                val = frame.f_locals[name]
            else:
                parts.append(f"{name}=<unbound>")
                continue
            parts.append(f"{name}={_safe_repr(val)}")
        except (AttributeError, KeyError, TypeError):
            parts.append(f"{name}=<unbound>")


def _format_line_outputs_from_ast(frame, filename: str, lineno: int) -> str:
    if frame is None:
        return ""
    line = _get_source_line(filename, lineno)
    stripped = line.lstrip()
    if not stripped or stripped.startswith("#"):
        return ""
    try:
        tree = ast.parse(stripped)
    except SyntaxError:
        return ""

    parts: list[str] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for t in node.targets:
                _append_assignment_outputs(frame, parts, t)
        elif isinstance(node, ast.AnnAssign) and node.target is not None:
            _append_assignment_outputs(frame, parts, node.target)
        elif isinstance(node, ast.AugAssign):
            _append_assignment_outputs(frame, parts, node.target)
        elif isinstance(node, ast.Import):
            loc = frame.f_locals
            for alias in node.names:
                bind = alias.asname or alias.name.split(".")[0]
                if bind in loc:
                    parts.append(f"{bind}={_safe_repr(loc[bind])}")
        elif isinstance(node, ast.ImportFrom):
            loc = frame.f_locals
            for alias in node.names:
                if alias.name == "*":
                    continue
                bind = alias.asname or alias.name
                if bind in loc:
                    parts.append(f"{bind}={_safe_repr(loc[bind])}")

    s = "; ".join(parts)
    return _truncate_field(s, _OUT_LIMIT)


def _format_return_value(event) -> str:
    if getattr(event, "kind", None) != "return":
        return ""
    arg = getattr(event, "arg", None)
    try:
        r = _safe_repr(arg)
        return _truncate_field(r, _OUT_LIMIT)
    except Exception as exc:
        return _truncate_field(f"<repr error: {exc}>", _OUT_LIMIT)


def _format_output_variables(event, frame, filename: str, lineno: int) -> str:
    kind = getattr(event, "kind", None)
    if kind == "return":
        return _format_return_value(event)
    return _format_line_outputs_from_ast(frame, filename, lineno)


def _row_dict(
    det,
    source_line: str,
    function_arguments: str,
    output_variables: str,
) -> dict[str, object]:
    now = datetime.now().astimezone()
    raw: dict[str, object] = {
        "local_host_time": now.isoformat(timespec="microseconds"),
        "epoch_time": str(time.time()),
        "python_file": getattr(det, "filename", "") or "",
        "line_number": getattr(det, "lineno", "") or "",
        "source_line": source_line,
        "function_arguments": function_arguments,
        "output_variables": output_variables,
    }
    missing = set(FIELDNAMES) - set(raw)
    if missing:
        raise RuntimeError(f"csv_schema.json columns missing row values: {missing}")
    return {k: raw[k] for k in FIELDNAMES}


def csv_action(event) -> None:
    if not _should_emit(event):
        return

    frame = getattr(event, "frame", None)
    try:
        det = event.detach()
    except Exception:
        det = event

    filename = getattr(det, "filename", "") or ""
    lineno = int(getattr(det, "lineno", 0) or 0)

    source_line = _get_source_line(filename, lineno)
    function_arguments = _format_function_arguments(frame)
    output_variables = _format_output_variables(event, frame, filename, lineno)

    global _emit_count
    with _lock:
        _ensure_writer()
        _emit_count += 1
        _writer.writerow(
            _row_dict(det, source_line, function_arguments, output_variables),
        )
        if _emit_count % 5000 == 0:
            _output.flush()


def _flush_on_exit() -> None:
    global _output
    if _output is not None:
        try:
            _output.flush()
        except OSError:
            pass


atexit.register(_flush_on_exit)
