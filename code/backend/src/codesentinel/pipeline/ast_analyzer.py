"""
Python AST & lexical static analysis service.

Extracts structural program information from a validated `ast.Module` and
counts comment lines using Python's built-in `tokenize` module.

Security invariant:
    Submitted source code is NEVER executed, imported, or evaluated.
    Defaults, decorators, annotations, and expressions are represented
    via `ast.unparse()` as static text only.
"""

from __future__ import annotations

import ast
import io
import platform
import tokenize
from dataclasses import dataclass, field

ANALYZER_VERSION = "1.0.0"


@dataclass(frozen=True)
class SourceLoc:
    """AST source-position metadata (columns are UTF-8 byte offsets)."""

    lineno: int
    col_offset: int
    end_lineno: int | None = None
    end_col_offset: int | None = None


@dataclass(frozen=True)
class ParameterDetail:
    """Static representation of a function parameter."""

    name: str
    # positional_only | positional_or_keyword | keyword_only | var_positional | var_keyword
    kind: str
    has_default: bool = False
    default_repr: str | None = None
    annotation: str | None = None


@dataclass(frozen=True)
class FunctionDetail:
    """Extracted function or async function definition."""

    name: str
    is_async: bool
    parameters: list[ParameterDetail]
    return_annotation: str | None
    decorators: list[str]
    docstring: str | None
    location: SourceLoc
    nesting_depth: int
    parent_function: str | None = None
    parent_class: str | None = None


@dataclass(frozen=True)
class ClassDetail:
    """Extracted class definition."""

    name: str
    bases: list[str]
    decorators: list[str]
    docstring: str | None
    methods: list[str]
    location: SourceLoc
    nesting_depth: int
    parent_class: str | None = None


@dataclass(frozen=True)
class ImportAliasDetail:
    """Imported symbol name and optional alias."""

    name: str
    alias: str | None = None


@dataclass(frozen=True)
class ImportDetail:
    """Extracted import or from-import statement."""

    kind: str  # import | from_import
    module: str | None
    names: list[ImportAliasDetail]
    level: int
    location: SourceLoc


@dataclass(frozen=True)
class ControlFlowDetail:
    """Extracted control-flow construct."""

    kind: str
    location: SourceLoc
    enclosing_function: str | None = None


@dataclass(frozen=True)
class FunctionCallDetail:
    """Extracted static function or method call site."""

    callee: str
    callee_name: str | None
    positional_arg_count: int
    keyword_arg_names: list[str]
    location: SourceLoc
    enclosing_function: str | None = None


@dataclass(frozen=True)
class ReturnStatementDetail:
    """Extracted return statement distinguishing bare, None, and value returns."""

    kind: str  # bare_return | return_none | return_value
    value_repr: str | None
    location: SourceLoc
    enclosing_function: str | None = None


@dataclass(frozen=True)
class ProgramSummaryDetail:
    """Aggregate structural metrics for a Python program."""

    total_lines: int
    non_empty_lines: int
    comment_lines: int
    function_count: int
    async_function_count: int
    class_count: int
    import_count: int
    function_call_count: int
    conditional_count: int
    loop_count: int
    return_count: int
    exception_block_count: int


@dataclass(frozen=True)
class AstAnalysisResult:
    """Complete static AST analysis output."""

    program_summary: ProgramSummaryDetail
    functions: list[FunctionDetail] = field(default_factory=list)
    classes: list[ClassDetail] = field(default_factory=list)
    imports: list[ImportDetail] = field(default_factory=list)
    control_flow: list[ControlFlowDetail] = field(default_factory=list)
    function_calls: list[FunctionCallDetail] = field(default_factory=list)
    return_statements: list[ReturnStatementDetail] = field(default_factory=list)
    analyzer_version: str = ANALYZER_VERSION
    python_version: str = field(default_factory=platform.python_version)

    def to_frontend_ast_summary(self) -> dict[str, object]:
        """Build a summary dict compatible with the frontend AstSummary interface."""
        primary_fn = next((fn for fn in self.functions if fn.nesting_depth == 0), None)
        if primary_fn is None and self.functions:
            primary_fn = self.functions[0]

        fn_name = primary_fn.name if primary_fn is not None else "<module>"
        args = [p.name for p in primary_fn.parameters] if primary_fn is not None else []
        imported_modules: list[str] = []
        for imp in self.imports:
            if imp.kind == "import":
                imported_modules.extend(alias.name for alias in imp.names)
            elif imp.module:
                imported_modules.append(imp.module)

        return {
            "functionName": fn_name,
            "arguments": args,
            "returnStatements": self.program_summary.return_count,
            "conditionals": self.program_summary.conditional_count,
            "loops": self.program_summary.loop_count,
            "imports": imported_modules,
        }


def _loc(node: ast.AST) -> SourceLoc:
    return SourceLoc(
        lineno=getattr(node, "lineno", 1),
        col_offset=getattr(node, "col_offset", 0),
        end_lineno=getattr(node, "end_lineno", None),
        end_col_offset=getattr(node, "end_col_offset", None),
    )


def _safe_unparse(node: ast.AST | None) -> str | None:
    if node is None:
        return None
    return ast.unparse(node)


def count_comment_lines(source_code: str) -> int:
    """Count distinct lines containing Python comments using `tokenize`."""
    comment_lines: set[int] = set()
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source_code).readline)
        for tok in tokens:
            if tok.type == tokenize.COMMENT:
                comment_lines.add(tok.start[0])
    except tokenize.TokenError:
        pass
    return len(comment_lines)


def _extract_parameters(args: ast.arguments) -> list[ParameterDetail]:
    params: list[ParameterDetail] = []

    # Positional-only + positional-or-keyword share `args.defaults` aligned to the right.
    positional = list(args.posonlyargs) + list(args.args)
    num_defaults = len(args.defaults)
    first_default_idx = len(positional) - num_defaults

    for idx, arg in enumerate(positional):
        kind = "positional_only" if idx < len(args.posonlyargs) else "positional_or_keyword"
        has_default = idx >= first_default_idx
        default_node = args.defaults[idx - first_default_idx] if has_default else None
        params.append(
            ParameterDetail(
                name=arg.arg,
                kind=kind,
                has_default=has_default,
                default_repr=_safe_unparse(default_node),
                annotation=_safe_unparse(arg.annotation),
            )
        )

    if args.vararg is not None:
        params.append(
            ParameterDetail(
                name=args.vararg.arg,
                kind="var_positional",
                annotation=_safe_unparse(args.vararg.annotation),
            )
        )

    for kw_arg, kw_default in zip(args.kwonlyargs, args.kw_defaults, strict=True):
        params.append(
            ParameterDetail(
                name=kw_arg.arg,
                kind="keyword_only",
                has_default=kw_default is not None,
                default_repr=_safe_unparse(kw_default),
                annotation=_safe_unparse(kw_arg.annotation),
            )
        )

    if args.kwarg is not None:
        params.append(
            ParameterDetail(
                name=args.kwarg.arg,
                kind="var_keyword",
                annotation=_safe_unparse(args.kwarg.annotation),
            )
        )

    return params


class _ProgramAstVisitor(ast.NodeVisitor):
    """Single-pass AST visitor extracting functions, classes, imports, CF, calls, returns."""

    def __init__(self) -> None:
        self.functions: list[FunctionDetail] = []
        self.classes: list[ClassDetail] = []
        self.imports: list[ImportDetail] = []
        self.control_flow: list[ControlFlowDetail] = []
        self.function_calls: list[FunctionCallDetail] = []
        self.return_statements: list[ReturnStatementDetail] = []

        self.async_function_count = 0
        self.conditional_count = 0
        self.loop_count = 0
        self.exception_block_count = 0

        self._function_stack: list[str] = []
        self._class_stack: list[str] = []
        self._elif_node_ids: set[int] = set()

    @property
    def _current_function(self) -> str | None:
        return self._function_stack[-1] if self._function_stack else None

    @property
    def _current_class(self) -> str | None:
        return self._class_stack[-1] if self._class_stack else None

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef, is_async: bool) -> None:
        if is_async:
            self.async_function_count += 1

        parent_fn = self._current_function
        parent_cls = self._current_class
        depth = len(self._function_stack) + len(self._class_stack)

        self.functions.append(
            FunctionDetail(
                name=node.name,
                is_async=is_async,
                parameters=_extract_parameters(node.args),
                return_annotation=_safe_unparse(node.returns),
                decorators=[ast.unparse(d) for d in node.decorator_list],
                docstring=ast.get_docstring(node),
                location=_loc(node),
                nesting_depth=depth,
                parent_function=parent_fn,
                parent_class=parent_cls,
            )
        )

        self._function_stack.append(node.name)
        self.generic_visit(node)
        self._function_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node, is_async=False)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node, is_async=True)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        parent_cls = self._current_class
        depth = len(self._class_stack) + len(self._function_stack)
        methods = [
            stmt.name
            for stmt in node.body
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        self.classes.append(
            ClassDetail(
                name=node.name,
                bases=[ast.unparse(b) for b in node.bases],
                decorators=[ast.unparse(d) for d in node.decorator_list],
                docstring=ast.get_docstring(node),
                methods=methods,
                location=_loc(node),
                nesting_depth=depth,
                parent_class=parent_cls,
            )
        )
        self._class_stack.append(node.name)
        self.generic_visit(node)
        self._class_stack.pop()

    def visit_Import(self, node: ast.Import) -> None:
        self.imports.append(
            ImportDetail(
                kind="import",
                module=None,
                names=[ImportAliasDetail(name=a.name, alias=a.asname) for a in node.names],
                level=0,
                location=_loc(node),
            )
        )

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        self.imports.append(
            ImportDetail(
                kind="from_import",
                module=node.module,
                names=[ImportAliasDetail(name=a.name, alias=a.asname) for a in node.names],
                level=node.level,
                location=_loc(node),
            )
        )

    def visit_If(self, node: ast.If) -> None:
        is_elif = id(node) in self._elif_node_ids
        kind = "elif" if is_elif else "if"
        self.conditional_count += 1
        self.control_flow.append(
            ControlFlowDetail(
                kind=kind,
                location=_loc(node),
                enclosing_function=self._current_function,
            )
        )
        if len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If):
            self._elif_node_ids.add(id(node.orelse[0]))
        self.generic_visit(node)

    def visit_For(self, node: ast.For) -> None:
        self.loop_count += 1
        self.control_flow.append(
            ControlFlowDetail(
                kind="for",
                location=_loc(node),
                enclosing_function=self._current_function,
            )
        )
        self.generic_visit(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        self.loop_count += 1
        self.control_flow.append(
            ControlFlowDetail(
                kind="async_for",
                location=_loc(node),
                enclosing_function=self._current_function,
            )
        )
        self.generic_visit(node)

    def visit_While(self, node: ast.While) -> None:
        self.loop_count += 1
        self.control_flow.append(
            ControlFlowDetail(
                kind="while",
                location=_loc(node),
                enclosing_function=self._current_function,
            )
        )
        self.generic_visit(node)

    def visit_Try(self, node: ast.Try) -> None:
        self.exception_block_count += 1
        self.control_flow.append(
            ControlFlowDetail(
                kind="try",
                location=_loc(node),
                enclosing_function=self._current_function,
            )
        )
        self.generic_visit(node)

    def visit_With(self, node: ast.With) -> None:
        self.control_flow.append(
            ControlFlowDetail(
                kind="with",
                location=_loc(node),
                enclosing_function=self._current_function,
            )
        )
        self.generic_visit(node)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        self.control_flow.append(
            ControlFlowDetail(
                kind="async_with",
                location=_loc(node),
                enclosing_function=self._current_function,
            )
        )
        self.generic_visit(node)

    def visit_Match(self, node: ast.Match) -> None:
        self.conditional_count += 1
        self.control_flow.append(
            ControlFlowDetail(
                kind="match",
                location=_loc(node),
                enclosing_function=self._current_function,
            )
        )
        self.generic_visit(node)

    def visit_Raise(self, node: ast.Raise) -> None:
        self.control_flow.append(
            ControlFlowDetail(
                kind="raise",
                location=_loc(node),
                enclosing_function=self._current_function,
            )
        )
        self.generic_visit(node)

    def visit_Break(self, node: ast.Break) -> None:
        self.control_flow.append(
            ControlFlowDetail(
                kind="break",
                location=_loc(node),
                enclosing_function=self._current_function,
            )
        )

    def visit_Continue(self, node: ast.Continue) -> None:
        self.control_flow.append(
            ControlFlowDetail(
                kind="continue",
                location=_loc(node),
                enclosing_function=self._current_function,
            )
        )

    def visit_Return(self, node: ast.Return) -> None:
        self.control_flow.append(
            ControlFlowDetail(
                kind="return",
                location=_loc(node),
                enclosing_function=self._current_function,
            )
        )
        if node.value is None:
            ret_kind = "bare_return"
            value_repr = None
        elif isinstance(node.value, ast.Constant) and node.value.value is None:
            ret_kind = "return_none"
            value_repr = "None"
        else:
            ret_kind = "return_value"
            value_repr = ast.unparse(node.value)

        self.return_statements.append(
            ReturnStatementDetail(
                kind=ret_kind,
                value_repr=value_repr,
                location=_loc(node),
                enclosing_function=self._current_function,
            )
        )
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        callee_str = ast.unparse(node.func)
        if isinstance(node.func, ast.Name):
            callee_name = node.func.id
        elif isinstance(node.func, ast.Attribute):
            callee_name = node.func.attr
        else:
            callee_name = None

        self.function_calls.append(
            FunctionCallDetail(
                callee=callee_str,
                callee_name=callee_name,
                positional_arg_count=len(node.args),
                keyword_arg_names=[kw.arg for kw in node.keywords if kw.arg is not None],
                location=_loc(node),
                enclosing_function=self._current_function,
            )
        )
        self.generic_visit(node)


def analyze_python_ast(tree: ast.Module, source_code: str) -> AstAnalysisResult:
    """Perform static structural extraction on a validated `ast.Module`."""
    visitor = _ProgramAstVisitor()
    visitor.visit(tree)

    lines = source_code.splitlines()
    non_empty_lines = sum(1 for line in lines if line.strip())
    comment_lines = count_comment_lines(source_code)

    summary = ProgramSummaryDetail(
        total_lines=len(lines),
        non_empty_lines=non_empty_lines,
        comment_lines=comment_lines,
        function_count=len(visitor.functions),
        async_function_count=visitor.async_function_count,
        class_count=len(visitor.classes),
        import_count=len(visitor.imports),
        function_call_count=len(visitor.function_calls),
        conditional_count=visitor.conditional_count,
        loop_count=visitor.loop_count,
        return_count=len(visitor.return_statements),
        exception_block_count=visitor.exception_block_count,
    )

    return AstAnalysisResult(
        program_summary=summary,
        functions=visitor.functions,
        classes=visitor.classes,
        imports=visitor.imports,
        control_flow=visitor.control_flow,
        function_calls=visitor.function_calls,
        return_statements=visitor.return_statements,
    )
