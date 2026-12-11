"""CAPL subset -> Python event script.

A `.can` file is parsed (opensdv/scripting/capl_parser.py) and translated into a Python module that uses the
existing event API (opensdv/scripting/api.py). The existing runner (opensdv/scripting/runner.py) and process
manager run that module unchanged. Translation happens before anything runs, and every check that can be made
statically (undeclared names, wrong argument counts, `this` outside a message handler, break outside a loop,
bad built-in arguments) is reported with its line number at translation time.

SUPPORTED SUBSET (this is not full CAPL):
  Event handlers:   on start { }, on message <CAN ID | DBC name | *> { }, on timer <name> { },
                    on key 'c' { } (single character), on key any { } (any key),
                    on sysvar <name | ns::name> { }, on preStart { }, on preStop { },
                    on stopMeasurement { }, on envVar <name> { }
  Variables:        global and local int, long, char, byte, word, dword, float; one-dimensional arrays
                    with an optional {..} initialiser; `message <CAN ID | DBC name> <var>;` message variables;
                    `struct Foo { int x; float y; }; Foo v; Foo arr[N];` — zero-initialised, member access via v.x;
                    `variables { ... }` block is fully supported as a grouping construct
  Statements:       if/else, while, for, break, continue, return, assignment (= += -= *= /= %= &= |= ^= <<= >>=),
                    ++ and -- (statement form only), blocks, switch/case/default, user functions in the same script
  Expressions:      arithmetic, bitwise, comparison and logical operators; ternary `? :`; parentheses;
                    integer, hex, float, char and string literals; `this.SIGNAL` in `on message`;
                    `msg.SIGNAL` on message variables; `$SignalName` to read a DBC signal;
                    `@sysvar` or `@ns::sysvar` to read/write a system variable
  Built-ins:        write(fmt, ...)                 printf-style (%d %u %x %X %o %c %s %f %e %g)
                    output(msg)                     transmit a message variable
                    setTimer(timer, ms)             arm an on-timer handler (one-shot)
                    cancelTimer(timer)
                    getValue("name")                read a system variable (alias for @sysvar)
                    putValue("name", value)         write a system variable
                    timeNow()                       current simulation time in 100-ns ticks
                    timeNowNS()                     current simulation time in nanoseconds
                    snprintf(buf, n, fmt, ...)      format string into char array
                    strlen(s)                       string length
                    strcmp(a, b)                    string comparison (-1 / 0 / 1)
                    strcpy(dst, src)                copy string into char array
                    strstr(hay, needle)             substring search (1-based offset or 0)
                    strcat(dst, src)                append string to char array
                    elCount(arr)                    declared size of array
                    fileOpen(path, mode)            open a file (returns int handle)
                    fileClose(h)                    close a file handle
                    fileWrite(h, fmt, ...)          write printf-formatted text to a file
                    fileRead(h, buf, n)             read up to n chars into char buffer
                    filePrintf(h, fmt, ...)         alias for fileWrite
                    fileGetString(buf, n, h)        read one line from a file

NOT SUPPORTED (rejected or not implemented):
  `on error` and other rarely-used events; `this.byte(n)`/`this.dlc` raw byte access on messages;
  expression-valued assignment (`x = y = 1`); `#define` (use a preprocessing step);
  `testcase`/`testfunction`; diagnostics/XCP built-ins; DLLs;
  integer division and overflow semantics are emulated for stored values only (intermediate results are
  unbounded Python integers).
"""
from lark import Token, Tree

from opensdv.scripting.capl_parser import CaplError, parse

INT_TYPES = {"int": (16, True), "long": (32, True), "char": (8, True), "byte": (8, False),
             "word": (16, False), "dword": (32, False)}
BUILTINS = {"write", "output", "setTimer", "cancelTimer", "getValue", "putValue",
            "startMeasurement", "stopMeasurement",
            "timeNow", "timeNowNS",
            "snprintf", "strlen", "strcmp", "strcpy", "strcat", "strstr",
            "sprintf",
            "atol", "atof", "ltoa", "ftoa", "strtol", "strtod",
            "strncpy", "strncmp", "strlwr", "strupr", "substr_cpy",
            "elCount",
            "fileOpen", "fileClose", "fileWrite", "fileRead", "filePrintf", "fileGetString",
            "abs", "min", "max", "pow", "sqrt", "log", "log10",
            "ceil", "floor", "round", "sin", "cos", "tan",
            "asin", "acos", "atan", "atan2", "exp", "fabs",
            "isTimerActive",
            "getBit", "setBit", "clearBit",
            "random", "stop", "runError",
            "testStepPass", "testStepFail", "testStepWarning", "testStepComment",
            "testWaitForMessage", "testWaitForSignalInRange", "testWaitForTimeout",
            "testWaitForSignalMatch", "testGetVerdictLastTestcase",
            "testSetVerdictLastTestcase",
            "diagSendRequest", "diagGetLastResponse", "diagGetResponse",
            "diagReadDID", "diagWriteDID", "diagSessionControl", "diagSecurityAccess",
            "xcpConnect", "xcpDisconnect", "xcpGetValue", "xcpWriteValue",
            "writeEx", "writeDbgLevel",
            "envVarGet", "envVarSet",
            "testStartDelay", "testReportAddStep", "testGetCurrentChapter",
            "testWaitForSignalChange",
            "linSendFrame", "linSetSlave"}
BIN_INFIX = {"+", "-", "*", "&", "|", "^", "<<", ">>"}
COMPARE = {"==", "!=", "<", ">", "<=", ">="}
LOGICAL = {"&&": "and", "||": "or"}
ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "\\": "\\", "'": "'", '"': '"'}


class Sym:
    def __init__(self, name, py, typ, size=None, kind="var"):
        self.name, self.py, self.typ, self.size, self.kind = name, py, typ, size, kind


def _line(node):
    return node.meta.line if isinstance(node, Tree) and hasattr(node, "meta") and node.meta.line else None


def _unescape(body, line):
    out, i = [], 0
    while i < len(body):
        c = body[i]
        if c == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            if nxt not in ESCAPES:
                raise CaplError(f"unknown escape \\{nxt}", line)
            out.append(ESCAPES[nxt])
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


class Translator:
    def __init__(self, tree):
        self.tree = tree
        self.globals = {}      # name -> Sym
        self.functions = {}    # name -> (py name, [param types], return type, line)
        self.timers = set()    # names from `on timer`
        self.structs = {}      # name -> {field: type_str}  from struct_decl
        self.scopes = []       # local scopes, innermost last
        self.out = []          # python lines
        self.indent = 0
        self.counter = 0
        self.func = None       # (name, return type) while translating a function body
        self.this_ok = False   # inside `on message`
        self.loops = 0
        self.in_global = False
        self.global_py = []    # names needing a `global` statement in functions

    # ---- output helpers --------------------------------------------------------------
    def emit(self, text):
        self.out.append("    " * self.indent + text)

    def fresh(self, prefix):
        self.counter += 1
        return f"{prefix}{self.counter}"

    # ---- symbol lookup ---------------------------------------------------------------
    def lookup(self, name, line):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        if name in self.globals:
            return self.globals[name]
        raise CaplError(f"undeclared identifier '{name}'", line)

    def declare_local(self, name, typ, size, line):
        if name in self.scopes[-1]:
            raise CaplError(f"'{name}' is already declared in this scope", line)
        sym = Sym(name, f"l_{name}_{self.fresh('')}", typ, size)
        self.scopes[-1][name] = sym
        return sym

    # ---- top level -------------------------------------------------------------------
    _HANDLER_KINDS = frozenset({
        "on_start", "on_message", "on_message_star", "on_timer", "on_key",
        "on_sysvar", "on_prestart", "on_prestop", "on_stop_measurement", "on_envvar",
    })

    def translate(self):
        items = list(self.tree.children)
        self._prescan(items)
        self.out = []

        # Flatten variables_block so the per-item passes work uniformly
        flat = []
        for it in items:
            if it.data == "variables_block":
                flat.extend(it.children)
            else:
                flat.append(it)

        # Detect if this is a test module (has testcase_def or testfunction_def)
        has_tfs = any(it.data in ("testcase_def", "testfunction_def") for it in flat)

        header = ["# Generated from a CAPL (.can) script by opensdv.scripting.capl. Do not edit by hand.",
                  "from opensdv.scripting import api as _api",
                  "from opensdv.scripting import capl_runtime as _rt"]
        if has_tfs:
            header.append("from opensdv.testing import capl_tfs as _tfs")
        header.append("")

        # struct types first so struct_var_decl can reference them
        for it in flat:
            if it.data == "struct_decl":
                self.struct_type(it)
        # globals first, so handlers and functions can refer to them
        for it in flat:
            if it.data == "var_decl":
                self.global_var(it)
            elif it.data == "struct_var_decl":
                self.global_struct_var(it)
            elif it.data == "message_decl":
                self.global_message(it)
            elif it.data == "timer_decl":
                self.timers.add(str(it.children[1]))
        self.global_py = [s.py for s in self.globals.values()]
        for it in flat:
            if it.data == "function_def":
                self.function(it)
            elif it.data in ("testcase_def", "testfunction_def"):
                self.testcase_function(it)
            elif it.data in self._HANDLER_KINDS:
                self.handler(it)
        return "\n".join(header + self.out) + "\n"

    def _prescan(self, items):
        # Flatten variables_block children into the item stream
        flat = []
        for it in items:
            if it.data == "variables_block":
                flat.extend(it.children)
            else:
                flat.append(it)

        for it in flat:
            if it.data == "function_def":
                name = str(it.children[1])
                if name in BUILTINS:
                    raise CaplError(f"'{name}' is a built-in and cannot be redefined", _line(it))
                if name in self.functions:
                    raise CaplError(f"function '{name}' is defined twice", _line(it))
                params = [str(p.children[0]) for p in it.children[2:-1] if isinstance(p, Tree)]
                self.functions[name] = (f"f_{name}", params, str(it.children[0]), _line(it))
            elif it.data in ("testcase_def", "testfunction_def"):
                name = str(it.children[0])
                if name in self.functions:
                    raise CaplError(f"testcase/testfunction '{name}' is defined twice", _line(it))
                params = [str(p.children[0]) for p in it.children[1:-1] if isinstance(p, Tree)]
                self.functions[name] = (f"_tc_{name}", params, "void", _line(it))
            elif it.data == "on_timer":
                self.timers.add(str(it.children[0]))
            elif it.data == "struct_decl":
                sname = str(it.children[0])
                fields = {str(f.children[1]): str(f.children[0]) for f in it.children[1:]}
                self.structs[sname] = fields
        for it in flat:
            if it.data == "var_decl":
                for d in it.children[1:]:
                    name = str(d.children[0])
                    if name in self.globals or name in self.functions:
                        raise CaplError(f"'{name}' is already declared", _line(d))
                    self.globals[name] = None  # placeholder so names are known before initialisers run
            elif it.data == "struct_var_decl":
                for d in it.children[1:]:
                    name = str(d.children[0])
                    if name in self.globals or name in self.functions:
                        raise CaplError(f"'{name}' is already declared", _line(d))
                    self.globals[name] = None
            elif it.data == "message_decl":
                name = str(it.children[-1])
                if name in self.globals:
                    raise CaplError(f"'{name}' is already declared", _line(it))
                self.globals[name] = None
        self.globals = {k: v for k, v in self.globals.items() if v is not None}

    def global_var(self, node):
        typ = str(node.children[0])
        for d in node.children[1:]:
            name, size, init = self._declarator(d)
            if name in self.globals and self.globals[name] is not None:
                raise CaplError(f"'{name}' is already declared", _line(d))
            sym = Sym(name, f"g_{name}", typ, size)
            self.in_global = True
            self.scopes = []
            value = self.initial_value(typ, size, init, _line(d))
            self.in_global = False
            self.globals[name] = sym
            self.emit(f"{sym.py} = {value}")

    def global_message(self, node):
        name = str(node.children[-1])
        ident = self.msg_spec(node.children[0])
        sym = Sym(name, f"g_{name}", "message", kind="msg")
        self.globals[name] = sym
        self.emit(f"{sym.py} = _rt.Msg({ident!r}, {name!r})")

    def struct_type(self, node):
        """Register a struct type definition (no Python emitted — all in _prescan)."""

    def _struct_init(self, sname, line):
        """Return a Python dict literal for a zero-initialised struct of type sname."""
        fields = self.structs.get(sname)
        if fields is None:
            raise CaplError(f"unknown struct type '{sname}'", line)
        items = ", ".join(f'"{f}": 0' for f in fields)
        return "{" + items + "}"

    def global_struct_var(self, node):
        sname = str(node.children[0])
        line = _line(node)
        for d in node.children[1:]:
            name, size, init = self._declarator(d)
            if init is not None:
                raise CaplError(f"struct initialisers are not supported", line)
            sym = Sym(name, f"g_{name}", sname, size=size, kind="struct")
            self.globals[name] = sym
            if size is not None:
                self.emit(f"{sym.py} = [{self._struct_init(sname, line)} for _ in range({size})]")
            else:
                self.emit(f"{sym.py} = {self._struct_init(sname, line)}")

    def local_struct_var(self, node):
        sname = str(node.children[0])
        line = _line(node)
        for d in node.children[1:]:
            name, size, init = self._declarator(d)
            if init is not None:
                raise CaplError(f"struct initialisers are not supported", line)
            sym = self.declare_local(name, sname, size, line)
            sym.kind = "struct"
            if size is not None:
                self.emit(f"{sym.py} = [{self._struct_init(sname, line)} for _ in range({size})]")
            else:
                self.emit(f"{sym.py} = {self._struct_init(sname, line)}")

    def msg_spec(self, node):
        tok = node.children[0]
        if tok.type == "NAME":
            return str(tok)
        return int(str(tok), 16) if tok.type == "HEX" else int(str(tok))

    def _key_spec(self, node):
        """Return the key character (str) for on key 'c', or None for on key any/all."""
        if node.data == "key_char":
            raw = str(node.children[0])[1:-1]  # strip surrounding quotes
            return _unescape(raw, _line(node))
        name = str(node.children[0]).lower()
        if name in ("any", "all"):
            return None
        raise CaplError(f"unknown key specifier '{name}'; use a character literal or 'any'", _line(node))

    def _declarator(self, d):
        name = str(d.children[0])
        size = int(str(d.children[1])) if d.children[1] is not None else None
        init = d.children[2] if len(d.children) > 2 else None
        return name, size, init

    def initial_value(self, typ, size, init, line):
        default = "0.0" if typ == "float" else "0"
        if size is not None:
            if init is None:
                return f"[{default}] * {size}"
            if init.data == "init_list":
                items = [self.ex(e) for e in init.children]
            else:
                raise CaplError("array initialiser must be a {..} list", line)
            if len(items) > size:
                raise CaplError(f"too many initialisers for array of size {size}", line)
            items = [self.store(typ, e) for e in items]
            return "[" + ", ".join(items) + "]" + (f" + [{default}] * {size - len(items)}" if size > len(items) else "")
        if init is None:
            return default
        if init.data == "init_list":
            raise CaplError("a {..} initialiser needs an array", line)
        return self.store(typ, self.ex(init))

    def store(self, typ, text):
        if typ in INT_TYPES:
            bits, signed = INT_TYPES[typ]
            return f"_rt.wrap({text}, {bits}, {signed})"
        if typ == "float":
            return f"float({text})"
        return text

    def function(self, node):
        name = str(node.children[1])
        py, params, rtype, line = self.functions[name]
        self.func = (name, rtype)
        self.scopes = [{}]
        pnames = []
        for p in node.children[2:-1]:
            if not isinstance(p, Tree):
                continue
            sym = self.declare_local(str(p.children[1]), str(p.children[0]), None, _line(p))
            pnames.append(sym.py)
        self.emit(f"def {py}({', '.join(pnames)}):")
        self.indent += 1
        if self.global_py:
            self.emit("global " + ", ".join(self.global_py))
        body_start = len(self.out)
        self.block_body(node.children[-1])
        if rtype != "void":
            self.emit(f"return {self.store(rtype, '0')}")
        if len(self.out) == body_start:
            self.emit("pass")
        self.indent -= 1
        self.out.append("")
        self.func = None
        self.scopes = []

    def testcase_function(self, node):
        """Translate a testcase or testfunction definition."""
        is_tc = node.data == "testcase_def"
        name = str(node.children[0])
        py, params, rtype, line = self.functions[name]
        self.func = (name, "void")
        self.scopes = [{}]
        pnames = []
        for p in node.children[1:-1]:
            if not isinstance(p, Tree):
                continue
            sym = self.declare_local(str(p.children[1]), str(p.children[0]), None, _line(p))
            pnames.append(sym.py)
        if is_tc:
            self.emit(f"@_tfs.testcase({name!r})")
        else:
            self.emit(f"@_tfs.testfunction({name!r})")
        self.emit(f"def {py}({', '.join(pnames)}):")
        self.indent += 1
        if self.global_py:
            self.emit("global " + ", ".join(self.global_py))
        body_start = len(self.out)
        self.block_body(node.children[-1])
        if len(self.out) == body_start:
            self.emit("pass")
        self.indent -= 1
        self.out.append("")
        self.func = None
        self.scopes = []

    def handler(self, node):
        self.scopes = [{}]
        self.func = None
        self.this_ok = False
        fn_kind = "other"
        name = None   # used for timer

        if node.data == "on_start":
            self.emit("@_api.on_start")
            self.emit(f"def _h_start_{self.fresh('')}():")
            fn_kind = "start"
        elif node.data == "on_prestart":
            self.emit("@_api.on_prestart")
            self.emit(f"def _h_prestart_{self.fresh('')}():")
        elif node.data == "on_prestop":
            self.emit("@_api.on_prestop")
            self.emit(f"def _h_prestop_{self.fresh('')}():")
        elif node.data == "on_stop_measurement":
            self.emit("@_api.on_stop_measurement")
            self.emit(f"def _h_stopmeas_{self.fresh('')}():")
        elif node.data == "on_message":
            self.this_ok = True
            ident = self.msg_spec(node.children[0])
            self.emit(f"@_api.on_message({ident!r})")
            self.emit(f"def _h_msg_{self.fresh('')}(this):")
            fn_kind = "msg"
        elif node.data == "on_message_star":
            self.this_ok = True
            self.emit("@_api.on_message_star")
            self.emit(f"def _h_msg_star_{self.fresh('')}(this):")
            fn_kind = "msg"
        elif node.data == "on_key":
            key_spec = self._key_spec(node.children[0])
            self.emit(f"@_api.on_key({key_spec!r})")
            self.emit(f"def _h_key_{self.fresh('')}(_key):")
        elif node.data == "on_sysvar":
            path_node = node.children[0]
            sv_name = "::".join(str(c) for c in path_node.children if isinstance(c, Token))
            self.emit(f"@_api.on_signal({sv_name!r})")
            self.emit(f"def _h_sysvar_{self.fresh('')}(_value):")
        elif node.data == "on_envvar":
            ev_name = str(node.children[0])
            self.emit(f"@_api.on_signal({ev_name!r})")
            self.emit(f"def _h_envvar_{self.fresh('')}(_value):")
        elif node.data == "on_timer":
            name = str(node.children[0])
            fname = f"_h_timer_{name}_{self.fresh('')}"
            self.emit(f"def {fname}():")
            fn_kind = "timer"

        self.indent += 1
        if self.global_py:
            self.emit("global " + ", ".join(self.global_py))
        start = len(self.out)
        self.block_body(node.children[-1])
        if len(self.out) == start:
            self.emit("pass")
        self.indent -= 1
        if fn_kind == "timer":
            self.emit(f'_rt.register_timer("{name}", {fname})')
        self.out.append("")
        self.this_ok = False
        self.scopes = []

    # ---- statements --------------------------------------------------------------------
    def block_body(self, block):
        self.scopes.append({})
        for st in block.children:
            self.stmt(st)
        self.scopes.pop()

    def sub_body(self, node):
        """Translate a nested statement (if/while/for body) at one more indentation level."""
        self.indent += 1
        start = len(self.out)
        self.stmt(node)
        if len(self.out) == start:
            self.emit("pass")
        self.indent -= 1

    def stmt(self, node):
        if node is None:
            return
        kind = node.data
        if kind == "var_decl":
            self.local_var(node)
        elif kind == "struct_var_decl":
            self.local_struct_var(node)
        elif kind == "expr_stmt":
            self.simple(node.children[0])
        elif kind == "block":
            self.block_body(node)
        elif kind == "if_stmt":
            cond = self.ex(node.children[0])
            self.emit(f"if {cond}:")
            self.sub_body(node.children[1])
            if len(node.children) > 2:
                self.emit("else:")
                self.sub_body(node.children[2])
        elif kind == "while_stmt":
            cond = self.ex(node.children[0])
            self.emit(f"while {cond}:")
            self.loop_body(node.children[1])
        elif kind == "for_stmt":
            self.for_loop(node)
        elif kind == "return_stmt":
            self.return_(node)
        elif kind == "break_stmt":
            self.need_loop(node, "break")
            self.emit("break")
        elif kind == "continue_stmt":
            self.need_loop(node, "continue")
            self.emit("continue")
        elif kind == "empty_stmt":
            pass
        elif kind == "switch_stmt":
            self.switch_stmt(node)
        else:
            raise CaplError(f"unsupported statement '{kind}'", _line(node))

    def need_loop(self, node, word):
        if self.loops == 0:
            raise CaplError(f"'{word}' outside a loop", _line(node))

    def loop_body(self, body):
        self.loops += 1
        self.sub_body(body)
        self.loops -= 1

    def local_var(self, node):
        typ = str(node.children[0])
        for d in node.children[1:]:
            name, size, init = self._declarator(d)
            value = self.initial_value(typ, size, init, _line(d))
            sym = self.declare_local(name, typ, size, _line(d))
            self.emit(f"{sym.py} = {value}")

    def for_loop(self, node):
        init, cond, step, body = node.children
        self.scopes.append({})
        if init is not None:
            if init.data == "for_decl":
                self.local_var_one(init)
            else:
                self.simple(init)
        flag = self.fresh("_first") if step is not None else None
        if flag:
            self.emit(f"{flag} = True")
        self.emit("while True:")
        self.indent += 1
        if step is not None:
            self.emit(f"if not {flag}:")
            self.indent += 1
            self.simple(step)
            self.indent -= 1
            self.emit(f"{flag} = False")
        if cond is not None:
            self.emit(f"if not ({self.ex(cond)}):")
            self.emit("    break")
        self.indent -= 1
        self.loop_body_in_while(body)
        self.scopes.pop()

    def switch_stmt(self, node):
        # node: switch_stmt -> expr, switch_item*
        # switch_items are case_label, default_label, or switch_body_stmt
        # Translate to if/elif/else chain: group statements under their label.
        expr_val = self.fresh("_sw")
        self.emit(f"{expr_val} = {self.ex(node.children[0])}")
        items = list(node.children[1:])
        # Collect groups: list of (label_expr_or_None_for_default, [stmt_nodes])
        groups = []  # (is_default, label_expr_str_or_None, stmts)
        cur_labels = []  # (is_default, expr_str)
        cur_stmts = []
        for it in items:
            if it.data in ("case_label", "default_label"):
                if cur_stmts and cur_labels:
                    groups.append((cur_labels, cur_stmts))
                    cur_labels = []
                    cur_stmts = []
                if it.data == "case_label":
                    cur_labels.append((False, self.ex(it.children[0])))
                else:
                    cur_labels.append((True, None))
            else:  # switch_body_stmt
                cur_stmts.append(it.children[0])
        if cur_labels:
            groups.append((cur_labels, cur_stmts))
        if not groups:
            return
        first = True
        for labels, stmts in groups:
            conds = []
            has_default = any(is_def for is_def, _ in labels)
            for is_def, lval in labels:
                if not is_def:
                    conds.append(f"{expr_val} == {lval}")
            if has_default and not conds:
                # pure default: emit else: (or if True: when it is the first/only clause)
                self.emit("else:" if not first else "if True:")
            elif has_default:
                # default mixed with case labels: use the case conditions; default falls through
                cond_str = " or ".join(conds)
                keyword = "if" if first else "elif"
                self.emit(f"{keyword} {cond_str}:")
            else:
                cond_str = " or ".join(conds)
                keyword = "if" if first else "elif"
                self.emit(f"{keyword} {cond_str}:")
            self.indent += 1
            if stmts:
                for st in stmts:
                    if st.data == "break_stmt":
                        pass  # break from switch means nothing in if/elif
                    else:
                        self.stmt(st)
            else:
                self.emit("pass")
            self.indent -= 1
            first = False

    def local_var_one(self, decl):
        typ = str(decl.children[0])
        name, size, init = self._declarator(decl.children[1])
        value = self.initial_value(typ, size, init, _line(decl))
        sym = self.declare_local(name, typ, size, _line(decl))
        self.emit(f"{sym.py} = {value}")

    def loop_body_in_while(self, body):
        # the body goes inside the `while True:` opened by for_loop, at the same indentation as its checks
        self.indent += 1
        self.loops += 1
        start = len(self.out)
        self.stmt(body)
        if len(self.out) == start:
            self.emit("pass")
        self.loops -= 1
        self.indent -= 1

    def return_(self, node):
        if self.func is None:
            if not self.this_ok:
                raise CaplError("'return' is only valid inside a function or handler", _line(node))
            if node.children and node.children[0] is not None:
                raise CaplError("a handler cannot return a value", _line(node))
            self.emit("return")
            return
        name, rtype = self.func
        expr = node.children[0] if node.children else None
        if rtype == "void":
            if expr is not None:
                raise CaplError(f"void function '{name}' cannot return a value", _line(node))
            self.emit("return")
        else:
            if expr is None:
                raise CaplError(f"function '{name}' must return a value", _line(node))
            self.emit(f"return {self.store(rtype, self.ex(expr))}")

    # ---- assignments and calls -----------------------------------------------------------
    def simple(self, node):
        if node.data == "call":
            self.emit(self.ex(node))
        elif node.data == "incdec":
            tgt = next(c for c in node.children if isinstance(c, Tree))
            op = next(str(c) for c in node.children if isinstance(c, Token))
            self.assign_to(tgt, "+" if op == "++" else "-", "1", _line(node))
        elif node.data == "assign":
            target, aop, expr = node.children
            base = "" if str(aop) == "=" else str(aop)[:-1]
            if base == "":
                self.assign_to(target, None, self.ex(expr), _line(node))
            else:
                self.assign_to(target, base, self.ex(expr), _line(node))
        else:
            raise CaplError(f"unsupported statement '{node.data}'", _line(node))

    def assign_to(self, target, op, rhs, line):
        """Emit `target = target op rhs` (op None for plain assignment), storing with the target's CAPL type."""
        if target.data == "this_member":
            raise CaplError("'this' cannot be assigned to", line)
        if target.data == "sysvar_ref":
            sv_name = str(target.children[0])[1:]  # strip @
            read = f'_rt.get_value({sv_name!r})'
            value = rhs if op is None else self.combine(op, read, rhs)
            self.emit(f'_rt.put_value({sv_name!r}, {value})')
            return
        if target.data == "signal_ref":
            sig_name = str(target.children[0])[1:]  # strip $
            read = f'_rt.get_signal({sig_name!r})'
            value = rhs if op is None else self.combine(op, read, rhs)
            self.emit(f'_rt.set_signal({sig_name!r}, {value})')
            return
        if target.data == "var":
            sym = self.lookup(str(target.children[0]), line)
            if sym.kind == "msg" or sym.size is not None:
                raise CaplError(f"'{sym.name}' cannot be assigned as a whole", line)
            value = rhs if op is None else self.combine(op, sym.py, rhs)
            self.emit(f"{sym.py} = {self.store(sym.typ, value)}")
        elif target.data == "index":
            sym = self.lookup(str(target.children[0]), line)
            if sym.size is None:
                raise CaplError(f"'{sym.name}' is not an array", line)
            idx = self.fresh("_ix")
            self.emit(f"{idx} = {self.ex(target.children[1])}")
            read = f"_rt.aget({sym.py}, {idx})"
            value = rhs if op is None else self.combine(op, read, rhs)
            self.emit(f"_rt.aset({sym.py}, {idx}, {self.store(sym.typ, value)})")
        elif target.data == "index_member":
            sym = self.lookup(str(target.children[0]), line)
            if sym.size is None:
                raise CaplError(f"'{sym.name}' is not an array", line)
            field = str(target.children[2])
            idx = self.fresh("_ix")
            self.emit(f"{idx} = {self.ex(target.children[1])}")
            elem = f"_rt.aget({sym.py}, {idx})"
            read = f'{elem}["{field}"]'
            value = rhs if op is None else self.combine(op, read, rhs)
            self.emit(f'_rt.aget({sym.py}, {idx})["{field}"] = {value}')
        elif target.data == "member":
            sym = self.lookup(str(target.children[0]), line)
            field = str(target.children[1])
            if sym.kind == "struct":
                fields = self.structs.get(sym.typ, {})
                if field not in fields:
                    raise CaplError(f"struct '{sym.typ}' has no field '{field}'", line)
                ftyp = fields[field]
                read = f'{sym.py}["{field}"]'
                value = rhs if op is None else self.combine(op, read, rhs)
                self.emit(f'{sym.py}["{field}"] = {self.store(ftyp, value)}')
            elif sym.kind == "msg":
                value = rhs if op is None else self.combine(op, f'{sym.py}.get("{field}")', rhs)
                self.emit(f'{sym.py}.set("{field}", {value})')
            else:
                raise CaplError(f"'{sym.name}' is not a struct or message variable", line)
        else:
            raise CaplError("invalid assignment target", line)

    def combine(self, op, a, b):
        if op == "/":
            return f"_rt.div({a}, {b})"
        if op == "%":
            return f"_rt.mod({a}, {b})"
        if op in BIN_INFIX:
            return f"(({a}) {op} ({b}))"
        raise CaplError(f"unsupported compound operator '{op}='")

    # ---- expressions ---------------------------------------------------------------------
    def ex(self, node):
        if node is None:
            raise CaplError("missing expression")
        kind = node.data
        if kind == "int_lit":
            tok = node.children[0]
            return str(int(str(tok), 16)) if tok.type == "HEX" else str(int(str(tok)))
        if kind == "float_lit":
            return repr(float(str(node.children[0])))
        if kind == "char_lit":
            body = str(node.children[0])[1:-1]
            return str(ord(_unescape(body, _line(node))))
        if kind == "str_lit":
            # String literals are valid as call arguments (snprintf, fileWrite, etc.)
            body = str(node.children[0])[1:-1]
            return repr(_unescape(body, _line(node)))
        if kind == "var":
            sym = self.lookup(str(node.children[0]), _line(node))
            if sym.size is not None and sym.typ != "char":
                raise CaplError(f"array '{sym.name}' used without an index", _line(node))
            if sym.kind == "msg":
                raise CaplError(f"message '{sym.name}' used as a value (use msg.SIGNAL, or output(msg))", _line(node))
            if sym.kind == "struct":
                raise CaplError(f"struct '{sym.name}' used without a field access (use {sym.name}.field)", _line(node))
            return sym.py
        if kind == "index":
            sym = self.lookup(str(node.children[0]), _line(node))
            if sym.size is None:
                raise CaplError(f"'{sym.name}' is not an array", _line(node))
            return f"_rt.aget({sym.py}, {self.ex(node.children[1])})"
        if kind == "index_member":
            sym = self.lookup(str(node.children[0]), _line(node))
            if sym.size is None:
                raise CaplError(f"'{sym.name}' is not an array", _line(node))
            field = str(node.children[2])
            return f'_rt.aget({sym.py}, {self.ex(node.children[1])})["{field}"]'
        if kind == "member":
            sym = self.lookup(str(node.children[0]), _line(node))
            field = str(node.children[1])
            if sym.kind == "struct":
                fields = self.structs.get(sym.typ, {})
                if field not in fields:
                    raise CaplError(f"struct '{sym.typ}' has no field '{field}'", _line(node))
                return f'{sym.py}["{field}"]'
            if sym.kind != "msg":
                raise CaplError(f"'{sym.name}' is not a struct or message variable", _line(node))
            return f'{sym.py}.get("{field}")'
        if kind == "this_member":
            if not self.this_ok:
                raise CaplError("'this' is only valid inside an on message handler", _line(node))
            return f'_rt.this_get(this, "{node.children[0]}")'
        if kind == "this_ref":
            raise CaplError("'this' must be followed by .SIGNAL", _line(node))
        if kind == "binop":
            return self.binop(node)
        if kind == "unop":
            op, operand = str(node.children[0]), self.ex(node.children[1])
            if op == "!":
                return f"(1 if not ({operand}) else 0)"
            if op == "+":
                return f"(+({operand}))"
            return f"(({op}({operand})))" if op == "~" else f"(-({operand}))"
        if kind == "call":
            return self.call(node)
        if kind == "ternary":
            cond, true_val, false_val = node.children
            return f"({self.ex(true_val)} if ({self.ex(cond)}) else {self.ex(false_val)})"
        if kind == "signal_ref":
            sig_name = str(node.children[0])[1:]  # strip leading $
            return f'_rt.get_signal({sig_name!r})'
        if kind == "sysvar_ref":
            sv_name = str(node.children[0])[1:]   # strip leading @
            return f'_rt.get_value({sv_name!r})'
        raise CaplError(f"unsupported expression '{kind}'", _line(node))

    def binop(self, node):
        left, op, right = node.children
        op = str(op)
        if op in LOGICAL:
            return f"(1 if ({self.ex(left)}) {LOGICAL[op]} ({self.ex(right)}) else 0)"
        a, b = self.ex(left), self.ex(right)
        if op in COMPARE:
            return f"(1 if ({a}) {op} ({b}) else 0)"
        if op == "/":
            return f"_rt.div({a}, {b})"
        if op == "%":
            return f"_rt.mod({a}, {b})"
        if op in BIN_INFIX:
            return f"(({a}) {op} ({b}))"
        raise CaplError(f"unsupported operator '{op}'", _line(node))

    def call(self, node):
        name = str(node.children[0])
        args = [a for a in node.children[1:] if a is not None]
        line = _line(node)
        if name in BUILTINS:
            return self.builtin(name, args, line)
        if name not in self.functions:
            raise CaplError(f"unknown function '{name}'", line)
        py, params, _rtype, _ = self.functions[name]
        if len(args) != len(params):
            raise CaplError(f"'{name}' takes {len(params)} argument(s), got {len(args)}", line)
        return f"{py}({', '.join(self.ex(a) for a in args)})"

    def builtin(self, name, args, line):
        def need(n):
            if len(args) != n:
                raise CaplError(f"{name}() takes {n} argument(s), got {len(args)}", line)

        def string_arg(node):
            if node.data != "str_lit":
                raise CaplError(f"{name}(): expected a string literal", line)
            return repr(_unescape(str(node.children[0])[1:-1], line))

        if name == "write":
            if not args:
                raise CaplError("write() needs a format string", line)
            return f"_rt.write({string_arg(args[0])}{''.join(', ' + self.ex(a) for a in args[1:])})"
        if name == "output":
            need(1)
            if args[0].data != "var":
                raise CaplError("output() takes a message variable", line)
            sym = self.lookup(str(args[0].children[0]), line)
            if sym.kind != "msg":
                raise CaplError(f"output(): '{sym.name}' is not a message variable", line)
            return f"_rt.output({sym.py})"
        if name in ("setTimer", "cancelTimer"):
            need(2 if name == "setTimer" else 1)
            if args[0].data != "var":
                raise CaplError(f"{name}() takes a timer name", line)
            tname = str(args[0].children[0])
            if tname not in self.timers:
                raise CaplError(f"{name}({tname}): no 'on timer {tname}' handler in this script", line)
            if name == "cancelTimer":
                return f'_rt.cancel_timer("{tname}")'
            return f'_rt.set_timer("{tname}", {self.ex(args[1])})'
        if name == "getValue":
            need(1)
            return f"_rt.get_value({string_arg(args[0])})"
        if name == "putValue":
            need(2)
            return f"_rt.put_value({string_arg(args[0])}, {self.ex(args[1])})"

        # Time
        if name == "timeNow":
            need(0)
            return "_rt.time_now()"
        if name == "timeNowNS":
            need(0)
            return "_rt.time_now_ns()"

        # String functions — operate on Python str / char arrays
        if name == "strlen":
            need(1)
            return f"_rt.str_len({self._str_or_arr(args[0], name, line)})"
        if name == "strcmp":
            need(2)
            return f"_rt.str_cmp({self._str_or_arr(args[0], name, line)}, {self._str_or_arr(args[1], name, line)})"
        if name == "strstr":
            need(2)
            return f"_rt.str_str({self._str_or_arr(args[0], name, line)}, {self._str_or_arr(args[1], name, line)})"
        if name in ("strcpy", "strcat"):
            need(2)
            sym = self._sym_arg(args[0], name, line)
            src = self._str_or_arr(args[1], name, line)
            fn = "str_cpy" if name == "strcpy" else "str_cat"
            self.emit(f"{sym.py} = _rt.{fn}({sym.py}, {src})")
            return "0"
        if name == "snprintf":
            if len(args) < 3:
                raise CaplError(f"snprintf() needs at least 3 arguments", line)
            sym = self._sym_arg(args[0], name, line)
            n = self.ex(args[1])
            fmt_s = string_arg(args[2])
            rest = "".join(", " + self.ex(a) for a in args[3:])
            self.emit(f"{sym.py} = _rt.snprintf({n}, {fmt_s}{rest})")
            return "0"

        # Array size
        if name == "elCount":
            need(1)
            if args[0].data != "var":
                raise CaplError("elCount() takes an array variable name", line)
            sym = self.lookup(str(args[0].children[0]), line)
            if sym.size is None:
                raise CaplError(f"elCount({sym.name}): '{sym.name}' is not an array", line)
            return str(sym.size)

        # Math (mirror C math.h)
        _MATH_1 = {"sqrt", "log", "log10", "sin", "cos", "tan", "asin", "acos", "atan",
                   "exp", "fabs", "ceil", "floor", "round"}
        if name in _MATH_1:
            need(1)
            return f"_rt.capl_{name}({self.ex(args[0])})"
        if name == "abs":
            need(1)
            return f"_rt.capl_abs({self.ex(args[0])})"
        if name in ("min", "max"):
            need(2)
            return f"_rt.capl_{name}({self.ex(args[0])}, {self.ex(args[1])})"
        if name == "pow":
            need(2)
            return f"_rt.capl_pow({self.ex(args[0])}, {self.ex(args[1])})"
        if name == "atan2":
            need(2)
            return f"_rt.capl_atan2({self.ex(args[0])}, {self.ex(args[1])})"

        # String conversion
        if name in ("atol", "atof"):
            need(1)
            return f"_rt.{name}({self._str_or_arr(args[0], name, line)})"
        if name in ("strlwr", "strupr"):
            need(1)
            return f"_rt.{name}({self._str_or_arr(args[0], name, line)})"
        if name in ("strtol",):
            need(2)
            return f"_rt.strtol({self._str_or_arr(args[0], name, line)}, None, {self.ex(args[1])})"
        if name in ("strtod",):
            need(2)
            return f"_rt.strtod({self._str_or_arr(args[0], name, line)}, None)"
        if name in ("strncmp",):
            need(3)
            return f"_rt.strncmp({self._str_or_arr(args[0], name, line)}, {self._str_or_arr(args[1], name, line)}, {self.ex(args[2])})"
        if name in ("strncpy",):
            need(3)
            sym = self._sym_arg(args[0], name, line)
            src = self._str_or_arr(args[1], name, line)
            self.emit(f"{sym.py} = _rt.strncpy({sym.py}, {src}, {self.ex(args[2])})")
            return "0"
        if name in ("ltoa", "ftoa"):
            need(2 if name == "ftoa" else 3)
            sym = self._sym_arg(args[1], name, line)
            if name == "ltoa":
                call = f"_rt.ltoa({self.ex(args[0])}, {sym.py}, {self.ex(args[2])})"
            else:
                call = f"_rt.ftoa({self.ex(args[0])}, {sym.py})"
            self.emit(f"{sym.py} = {call}")
            return "0"
        if name == "substr_cpy":
            need(4)
            sym = self._sym_arg(args[0], name, line)
            src = self._str_or_arr(args[1], name, line)
            self.emit(f"{sym.py} = _rt.substr_cpy({sym.py}, {src}, {self.ex(args[2])}, {self.ex(args[3])})")
            return "0"
        if name == "sprintf":
            if len(args) < 2:
                raise CaplError("sprintf() needs at least 2 arguments", line)
            sym = self._sym_arg(args[0], name, line)
            fmt_s = string_arg(args[1])
            rest = "".join(", " + self.ex(a) for a in args[2:])
            self.emit(f"{sym.py} = _rt.sprintf({sym.py}, {fmt_s}{rest})")
            return "0"

        # Timer query
        if name == "isTimerActive":
            need(1)
            if args[0].data != "var":
                raise CaplError("isTimerActive() takes a timer name", line)
            tname = str(args[0].children[0])
            return f'_rt.is_timer_active("{tname}")'

        # Bit operations
        if name in ("getBit", "setBit", "clearBit"):
            need(2)
            fn_map = {"getBit": "get_bit", "setBit": "set_bit", "clearBit": "clear_bit"}
            return f"_rt.{fn_map[name]}({self.ex(args[0])}, {self.ex(args[1])})"

        # Measurement control
        if name in ("startMeasurement", "stopMeasurement"):
            need(0)
            fn = "start_measurement" if name == "startMeasurement" else "stop_measurement"
            return f"_rt.{fn}()"

        # Misc
        if name == "random":
            need(1)
            return f"_rt.capl_random({self.ex(args[0])})"
        if name == "stop":
            need(0)
            self.emit("_rt.capl_stop()")
            return "0"
        if name == "runError":
            need(2)
            self.emit(f"_rt.run_error({string_arg(args[0])}, {self.ex(args[1])})")
            return "0"

        # Diagnostics — diagSendRequest / diagGetLastResponse
        if name == "diagSendRequest":
            if len(args) < 2:
                raise CaplError("diagSendRequest() needs at least 2 arguments (addr, service [, data...])", line)
            all_args = ", ".join(self.ex(a) for a in args)
            return f"_rt.diag_send_request({all_args})"
        if name in ("diagGetLastResponse", "diagGetResponse"):
            need(0)
            return "_rt.diag_get_response()"
        if name == "diagReadDID":
            need(2)
            return f"_rt.diag_read_did({self.ex(args[0])}, {self.ex(args[1])})"
        if name == "diagWriteDID":
            if len(args) < 3:
                raise CaplError("diagWriteDID() needs at least 3 arguments (addr, did, data...)", line)
            return f"_rt.diag_write_did({', '.join(self.ex(a) for a in args)})"
        if name == "diagSessionControl":
            need(1)
            return f"_rt.diag_session_control({self.ex(args[0])})"
        if name == "diagSecurityAccess":
            need(0)
            return "_rt.diag_security_access()"

        # XCP calibration — xcpConnect / xcpGetValue / xcpWriteValue
        if name == "xcpConnect":
            if len(args) < 1:
                raise CaplError("xcpConnect() needs at least 1 argument (host)", line)
            all_args = ", ".join(self.ex(a) for a in args)
            return f"_rt.xcp_connect({all_args})"
        if name == "xcpDisconnect":
            need(0)
            self.emit("_rt.xcp_disconnect()")
            return "0"
        if name == "xcpGetValue":
            need(1)
            return f"_rt.xcp_get_value({string_arg(args[0])})"
        if name == "xcpWriteValue":
            need(2)
            return f"_rt.xcp_set_value({string_arg(args[0])}, {self.ex(args[1])})"

        # File I/O
        if name == "fileOpen":
            need(2)
            return f"_rt.file_open({self._str_or_arr(args[0], name, line)}, {self._str_or_arr(args[1], name, line)})"
        if name == "fileClose":
            need(1)
            return f"_rt.file_close({self.ex(args[0])})"
        if name in ("fileWrite", "filePrintf"):
            if len(args) < 2:
                raise CaplError(f"{name}() needs at least 2 arguments", line)
            fmt_s = string_arg(args[1])
            rest = "".join(", " + self.ex(a) for a in args[2:])
            return f"_rt.file_write({self.ex(args[0])}, {fmt_s}{rest})"
        if name == "fileRead":
            need(3)
            sym = self._sym_arg(args[1], name, line)
            return f"_rt.file_read({self.ex(args[0])}, {sym.py}, {self.ex(args[2])})"
        if name == "fileGetString":
            need(3)
            sym = self._sym_arg(args[0], name, line)
            return f"_rt.file_get_string({sym.py}, {self.ex(args[1])}, {self.ex(args[2])})"

        # Test Feature Set built-ins
        if name in ("testStepPass", "testStepFail", "testStepWarning", "testStepComment"):
            need(2)
            fn_map = {"testStepPass": "step_pass", "testStepFail": "step_fail",
                      "testStepWarning": "step_warning", "testStepComment": "step_comment"}
            step_id = self._str_or_arr(args[0], name, line)
            msg = self._str_or_arr(args[1], name, line)
            return f"_tfs.{fn_map[name]}({step_id}, {msg})"
        if name == "testWaitForMessage":
            need(2)
            return f"_tfs.wait_for_message({self.ex(args[0])}, {self.ex(args[1])})"
        if name == "testWaitForSignalInRange":
            need(4)
            return f"_tfs.wait_for_signal_in_range({self._str_or_arr(args[0], name, line)}, {self.ex(args[1])}, {self.ex(args[2])}, {self.ex(args[3])})"
        if name == "testWaitForSignalMatch":
            need(3)
            return f"_tfs.wait_for_signal_in_range({self._str_or_arr(args[0], name, line)}, {self.ex(args[1])}, {self.ex(args[1])}, {self.ex(args[2])})"
        if name == "testWaitForTimeout":
            need(1)
            return f"_tfs.wait_for_timeout({self.ex(args[0])})"
        if name == "testGetVerdictLastTestcase":
            return "_tfs.get_verdict_last()"
        if name == "testSetVerdictLastTestcase":
            need(1)
            return f"_tfs.set_verdict_last({self._str_or_arr(args[0], name, line)})"

        # writeEx(channel, text, ...) — extended write with channel prefix
        if name == "writeEx":
            if len(args) < 2:
                raise CaplError("writeEx() needs at least 2 arguments", line)
            return f"_rt.write_ex({self.ex(args[0])}, {string_arg(args[1])}{''.join(', ' + self.ex(a) for a in args[2:])})"
        if name == "writeDbgLevel":
            if len(args) < 2:
                raise CaplError("writeDbgLevel() needs at least 2 arguments", line)
            return f"_rt.write_dbg_level({self.ex(args[0])}, {string_arg(args[1])}{''.join(', ' + self.ex(a) for a in args[2:])})"

        # Environment variable built-ins
        if name == "envVarGet":
            need(1)
            return f"_rt.env_var_get({string_arg(args[0])})"
        if name == "envVarSet":
            need(2)
            return f"_rt.env_var_set({string_arg(args[0])}, {self.ex(args[1])})"

        # Extended test built-ins
        if name == "testStartDelay":
            need(1)
            return f"_rt.test_start_delay({self.ex(args[0])})"
        if name == "testReportAddStep":
            need(2)
            return f"_rt.test_report_add_step({self._str_or_arr(args[0], name, line)}, {self._str_or_arr(args[1], name, line)})"
        if name == "testGetCurrentChapter":
            need(0)
            return "_rt.test_get_current_chapter()"
        if name == "testWaitForSignalChange":
            need(2)
            return f"_rt.test_wait_for_signal_change({self._str_or_arr(args[0], name, line)}, {self.ex(args[1])})"

        # LIN bus built-ins
        if name == "linSendFrame":
            need(2)
            return f"_rt.lin_send_frame({self.ex(args[0])}, {self.ex(args[1])})"
        if name == "linSetSlave":
            need(2)
            return f"_rt.lin_set_slave({self.ex(args[0])}, {self.ex(args[1])})"

        raise CaplError(f"unknown built-in '{name}'", line)

    def _str_or_arr(self, node, builtin_name, line):
        """Return Python expression for a string literal or a char array variable."""
        if node.data == "str_lit":
            body = str(node.children[0])[1:-1]
            return repr(_unescape(body, line))
        if node.data == "var":
            sym = self.lookup(str(node.children[0]), line)
            return sym.py
        return self.ex(node)

    def _sym_arg(self, node, builtin_name, line):
        """Return the Sym for the first argument, expected to be a variable (char array or struct array)."""
        if node.data != "var":
            raise CaplError(f"{builtin_name}(): first argument must be a variable", line)
        return self.lookup(str(node.children[0]), line)


_INCLUDE_RE = __import__("re").compile(r'^\s*#include\s+"([^"]+)"', __import__("re").MULTILINE)
_DEFINE_RE = __import__("re").compile(r'^\s*#define\s+([A-Za-z_][A-Za-z0-9_]*)\s+(.*?)\s*$',
                                       __import__("re").MULTILINE)
_MAX_INCLUDE_DEPTH = 8


def _apply_defines(source: str):
    """Extract #define NAME value directives and substitute them as text, return (clean_source, defines_dict)."""
    defines = {}
    def _collect(m):
        defines[m.group(1)] = m.group(2)
        return ""  # remove the #define line
    source = _DEFINE_RE.sub(_collect, source)
    # Sort by longest name first to avoid partial substitution
    for name, value in sorted(defines.items(), key=lambda kv: -len(kv[0])):
        # Only replace as whole words (not inside identifiers)
        source = __import__("re").sub(r'\b' + name + r'\b', value, source)
    return source, defines


def _resolve_includes(source: str, base_dir, seen: set, depth: int) -> str:
    """Replace #include "path" directives with the content of the referenced file."""
    if depth > _MAX_INCLUDE_DEPTH:
        raise CaplError(f"#include depth exceeds {_MAX_INCLUDE_DEPTH}")

    def _expand(m):
        path = m.group(1)
        if base_dir is None:
            raise CaplError(f'#include "{path}": no base directory; pass base_dir to translate()')
        import os
        full = os.path.normpath(os.path.join(base_dir, path))
        if full in seen:
            raise CaplError(f'#include "{path}": circular include')
        try:
            text = open(full, encoding="utf-8").read()
        except OSError as e:
            raise CaplError(f'#include "{path}": {e.strerror}') from None
        child_base = os.path.dirname(full)
        return _resolve_includes(text, child_base, seen | {full}, depth + 1)

    return _INCLUDE_RE.sub(_expand, source)


def translate(source: str, base_dir=None) -> str:
    """Translate CAPL source text to a Python event script. Raises CaplError with a line number on any error.

    base_dir: directory used to resolve #include paths. Required when the source contains #include directives.
    """
    expanded = _resolve_includes(source, base_dir, set(), 0)
    expanded, _defines = _apply_defines(expanded)
    tree = parse(expanded)
    text = Translator(tree).translate()
    try:
        compile(text, "<capl>", "exec")
    except SyntaxError as e:  # should not happen for supported constructs; report rather than run broken code
        raise CaplError(f"internal translation error: {e.msg} (python line {e.lineno})") from None
    return text
