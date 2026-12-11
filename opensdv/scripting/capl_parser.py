"""Parser for the bounded CAPL subset (see opensdv/scripting/capl.py for what is supported and why).

parse(source) returns a lark Tree. Syntax errors are raised as CaplError with the line number.
"""
from lark import Lark, Token, Tree
from lark.exceptions import UnexpectedInput, UnexpectedCharacters, UnexpectedToken


class CaplError(Exception):
    """A compile-time (parse, check or translate) error in a CAPL script, or a runtime error in a script."""

    def __init__(self, message, line=None):
        self.line = line
        super().__init__(f"line {line}: {message}" if line else message)


GRAMMAR = r"""
start: item*

?item: var_decl
     | struct_decl
     | struct_var_decl
     | message_decl
     | timer_decl
     | function_def
     | testcase_def
     | testfunction_def
     | handler
     | variables_block

// ---- declarations -------------------------------------------------------------
var_decl: TYPE declarator ("," declarator)* ";"
declarator: NAME ["[" INT "]"] ["=" initializer]
?initializer: expr
            | "{" expr ("," expr)* "}"  -> init_list

// struct_var_decl uses NAME (struct type) instead of the TYPE terminal
struct_decl: "struct" NAME "{" struct_field+ "}" ";"
struct_field: TYPE NAME ";"
struct_var_decl: NAME declarator ("," declarator)* ";"

message_decl: "message" msg_spec NAME ";"
msg_spec: INT | HEX | NAME

// msTimer / timer declarations — these declare a timer variable by name; treated as timer name registrations
TIMERDECL.2: "msTimer" | "timer"
timer_decl: TIMERDECL NAME ";"

// variables { } block — CAPL top-level construct grouping global declarations
variables_block: "variables" "{" (var_decl | struct_decl | struct_var_decl | message_decl | timer_decl)* "}"

function_def: (TYPE | VOID) NAME "(" [param ("," param)*] ")" block
testcase_def: "testcase" NAME "(" [param ("," param)*] ")" block
testfunction_def: "testfunction" NAME "(" [param ("," param)*] ")" block
param: TYPE NAME

// ---- event handlers -----------------------------------------------------------
handler: "on" "start" block                        -> on_start
       | "on" "message" msg_spec block             -> on_message
       | "on" "message" "*" block                  -> on_message_star
       | "on" "timer" NAME block                   -> on_timer
       | "on" "key" key_spec block                 -> on_key
       | "on" "sysvar" sysvar_path block           -> on_sysvar
       | "on" "preStart" block                     -> on_prestart
       | "on" "preStop" block                      -> on_prestop
       | "on" "stopMeasurement" block              -> on_stop_measurement
       | "on" "envVar" NAME block                  -> on_envvar

sysvar_path: NAME ("::" NAME)*

key_spec: CHAR                              -> key_char
        | NAME                              -> key_name

// ---- statements ---------------------------------------------------------------
block: "{" stmt* "}"
?stmt: var_decl
     | struct_var_decl
     | if_stmt
     | while_stmt
     | for_stmt
     | switch_stmt
     | return_stmt
     | "break" ";"                          -> break_stmt
     | "continue" ";"                       -> continue_stmt
     | block
     | expr_stmt
     | ";"                                  -> empty_stmt

if_stmt: "if" "(" expr ")" stmt ("else" stmt)?
while_stmt: "while" "(" expr ")" stmt
for_stmt: "for" "(" [for_init] ";" [expr] ";" [simple] ")" stmt
// switch/case: flat list of case labels interleaved with statements (LALR-friendly)
switch_stmt: "switch" "(" expr ")" "{" switch_item* "}"
switch_item: "case" expr ":"  -> case_label
           | "default" ":"    -> default_label
           | stmt             -> switch_body_stmt
?for_init: TYPE declarator       -> for_decl
         | simple
return_stmt: "return" [expr] ";"
expr_stmt: simple ";"

?simple: assign | incdec | call

assign: lvalue ASSIGN_OP expr
incdec: lvalue INCDEC
      | INCDEC lvalue
ASSIGN_OP: "=" | "+=" | "-=" | "*=" | "/=" | "%=" | "&=" | "|=" | "^=" | "<<=" | ">>="
INCDEC: "++" | "--"

?lvalue: NAME                              -> var
       | NAME "[" expr "]"                 -> index
       | NAME "[" expr "]" "." NAME        -> index_member
       | NAME "." NAME                     -> member
       | "this" "." NAME                   -> this_member
       | SIGREF                            -> signal_ref
       | SYSVARREF                         -> sysvar_ref

// ---- expressions (lowest precedence first) ----------------------------------
?expr: ternary
?ternary: logic_or "?" ternary ":" ternary  -> ternary
        | logic_or
?logic_or: logic_or OROP logic_and        -> binop
         | logic_and
?logic_and: logic_and ANDOP bit_or         -> binop
          | bit_or
?bit_or: bit_or BOR bit_xor               -> binop
       | bit_xor
?bit_xor: bit_xor BXOR bit_and             -> binop
        | bit_and
?bit_and: bit_and BAND equality            -> binop
        | equality
?equality: equality EQOP relational       -> binop
         | relational
?relational: relational RELOP shift       -> binop
           | shift
?shift: shift SHOP additive               -> binop
      | additive
?additive: additive ADDOP multiplicative  -> binop
         | multiplicative
?multiplicative: multiplicative MULOP unary -> binop
               | unary
?unary: UNOP unary                        -> unop
      | primary

VOID: "void"
OROP: "||"
ANDOP: "&&"
BOR: "|"
BXOR: "^"
BAND: "&"
EQOP: "==" | "!="
RELOP: "<=" | ">=" | "<" | ">"
SHOP: "<<" | ">>"
ADDOP: "+" | "-"
MULOP: "*" | "/" | "%"
UNOP: "!" | "-" | "~" | "+"

?primary: INT                             -> int_lit
        | HEX                             -> int_lit
        | FLOAT                           -> float_lit
        | CHAR                            -> char_lit
        | STRING                          -> str_lit
        | call
        | NAME "[" expr "]"               -> index
        | NAME "[" expr "]" "." NAME      -> index_member
        | NAME "." NAME                   -> member
        | "this" "." NAME                 -> this_member
        | NAME                            -> var
        | "this"                          -> this_ref
        | "(" expr ")"
        | SIGREF                          -> signal_ref
        | SYSVARREF                       -> sysvar_ref

call: NAME "(" [expr ("," expr)*] ")"

// ---- terminals ----------------------------------------------------------------
TYPE.2: "int" | "long" | "float" | "char" | "byte" | "word" | "dword"
HEX.3: /0[xX][0-9a-fA-F]+/
FLOAT.2: /[0-9]+\.[0-9]+([eE][-+]?[0-9]+)?|[0-9]+[eE][-+]?[0-9]+/
INT: /[0-9]+/
CHAR: /'(\\.|[^'\\])'/
STRING: /"(\\.|[^"\\])*"/
NAME: /[A-Za-z_][A-Za-z0-9_]*/
SIGREF.4: /\$[A-Za-z_][A-Za-z0-9_]*/
SYSVARREF.4: /@[A-Za-z_][A-Za-z0-9_:]*/

%import common.WS
%import common.CPP_COMMENT
%import common.C_COMMENT
%ignore WS
%ignore CPP_COMMENT
%ignore C_COMMENT
"""

_parser = Lark(GRAMMAR, parser="lalr", propagate_positions=True, maybe_placeholders=True)


def parse(source: str) -> Tree:
    try:
        return _parser.parse(source)
    except UnexpectedCharacters as e:
        raise CaplError(f"unexpected character {e.char!r}", e.line) from None
    except UnexpectedToken as e:
        tok = e.token
        what = "end of script" if tok.type == "$END" else f"'{tok}'"
        raise CaplError(f"syntax error near {what}", e.line) from None
    except UnexpectedInput as e:
        raise CaplError("syntax error", getattr(e, "line", None)) from None
