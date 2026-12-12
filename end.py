#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
End 语言解释器 v0.10
====================

理念：凡有开始，必有终结（Everything that begins must end）。
所有代码块都以 `end` 收尾——这就是语言名字的来源。

用法:
    python end.py 程序.end      运行程序
    python end.py               进入交互式 REPL
"""

import sys
import random as _random

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass


# ============================================================
# 错误类型
# ============================================================

class EndError(Exception):
    """End 语言的编译/运行错误，带行号。"""
    def __init__(self, message, line=None):
        self.line = line
        super().__init__(message if line is None else "第 %d 行：%s" % (line, message))


# ============================================================
# 词法分析
# ============================================================

KEYWORDS = {
    "let", "be", "to", "function", "end", "if", "elif", "else", "while", "for",
    "from", "in", "by", "return", "break", "continue", "forget",
    "true", "false", "nothing", "and", "or", "not",
    "fn", "try", "catch", "raise", "switch", "case", "match", "struct",
    "lambda",
}

TWO_CHAR_OPS = {"**", "==", "!=", "<=", ">=", ">>"}
ONE_CHAR_OPS = set("+-*/%<>=()[]{},:.")

ESCAPES = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "'": "'", "\\": "\\"}


def tokenize(src):
    """返回 token 列表：(kind, value, line)。kind ∈ {NUM, STR, NAME, KW, OP, NEWLINE, EOF}"""
    toks = []
    i, n, line = 0, len(src), 1
    depth = 0  # 括号深度 > 0 时忽略换行，允许跨行表达式

    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
            i += 1
            if depth == 0 and toks and toks[-1][0] != "NEWLINE":
                toks.append(("NEWLINE", "\\n", line))
            continue
        if c in " \t\r":
            i += 1
            continue
        if c == "#" or c == "~":  # 注释（# 或 ~，到行尾）
            while i < n and src[i] != "\n":
                i += 1
            continue
        if c.isdigit():
            j = i
            while j < n and src[j].isdigit():
                j += 1
            if j < n and src[j] == "." and j + 1 < n and src[j + 1].isdigit():
                j += 1
                while j < n and src[j].isdigit():
                    j += 1
                toks.append(("NUM", float(src[i:j]), line))
            else:
                toks.append(("NUM", int(src[i:j]), line))
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i
            while j < n and (src[j].isalnum() or src[j] == "_"):
                j += 1
            word = src[i:j]
            toks.append(("KW" if word in KEYWORDS else "NAME", word, line))
            i = j
            continue
        if c in "\"'":
            quote = c
            j = i + 1
            buf = []
            parts = []   # 插值部分：(kind, payload)，kind ∈ {"s", "e"}

            def flush():
                if buf:
                    parts.append(("s", "".join(buf)))
                    buf.clear()

            while True:
                if j >= n or src[j] == "\n":
                    raise EndError("字符串没有闭合", line)
                ch = src[j]
                if ch == quote:
                    j += 1
                    break
                if ch == "\\":
                    if j + 1 >= n:
                        raise EndError("字符串没有闭合", line)
                    esc = src[j + 1]
                    if esc == "{" and quote == '"':
                        buf.append("{")  # \{ 转义为字面 {
                        j += 2
                        continue
                    if esc not in ESCAPES:
                        raise EndError("未知转义字符 \\%s" % esc, line)
                    buf.append(ESCAPES[esc])
                    j += 2
                    continue
                # 双引号字符串支持 {表达式} 插值（v0.4）
                if ch == "{" and quote == '"':
                    k = j + 1
                    while k < n and src[k] not in "}" and src[k] != "\n":
                        k += 1
                    if k >= n or src[k] != "}":
                        raise EndError("插值 {表达式} 没有用 } 闭合", line)
                    expr_src = src[j + 1:k].strip()
                    if not expr_src:
                        raise EndError("插值表达式不能为空 {}", line)
                    flush()
                    parts.append(("e", expr_src))
                    j = k + 1
                    continue
                buf.append(ch)
                j += 1
            flush()
            if any(p[0] == "e" for p in parts):
                toks.append(("STRI", parts, line))  # 带插值的字符串
            else:
                toks.append(("STR", "".join(p[1] for p in parts), line))
            i = j
            continue
        if src[i:i + 2] in TWO_CHAR_OPS:
            toks.append(("OP", src[i:i + 2], line))
            i += 2
            continue
        if c in ONE_CHAR_OPS:
            if c in "([{":
                depth += 1
            elif c in ")]}":
                depth = max(0, depth - 1)
            toks.append(("OP", c, line))
            i += 1
            continue
        raise EndError("无法识别的字符 %r" % c, line)

    if toks and toks[-1][0] != "NEWLINE":
        toks.append(("NEWLINE", "\\n", line))
    toks.append(("EOF", "", line))
    return toks


# ============================================================
# 语法分析（递归下降）
# ============================================================
#
# AST 用 tuple 表示，例如:
#   ('num', 3) ('str', "hi") ('name', 'x') ('bool', True) ('nil',)
#   ('list', [item...]) ('map', [(key_expr, val_expr)...])
#   ('bin', op, l, r) ('un', op, e) ('call', callee, [args], line)
#   ('index', obj, idx)
# 语句:
#   ('let', name, expr, line) ('assign', target, expr, line)
#   ('idx_assign', obj, idx, expr, line)
#   ('if', [(cond, block)...], else_block|None)
#   ('while', cond, block) ('forin', name, iter_expr, block)
#   ('forfrom', name, start, stop, step, block)
#   ('func', name, params, block) ('return', expr|None)
#   ('break',) ('continue',) ('forget', name, line) ('expr', e)

class Parser:
    # C 风格类型字（用于声明：int val = 1、long long x = 2、unsigned int n = 3）
    TYPE_WORDS = {"int", "long", "short", "float", "double", "char", "string",
                  "bool", "boolean", "unsigned", "signed", "byte", "var", "auto"}
    IMPORT_WORDS = {"Import", "import", "Include", "include", "use"}

    def __init__(self, toks):
        self.toks = toks
        self.pos = 0

    # ---- 基础工具 ----
    def peek(self, k=0):
        return self.toks[min(self.pos + k, len(self.toks) - 1)]

    def next(self):
        t = self.toks[self.pos]
        if t[0] != "EOF":
            self.pos += 1
        return t

    def at(self, kind, value=None):
        t = self.peek()
        return t[0] == kind and (value is None or t[1] == value)

    def accept(self, kind, value=None):
        if self.at(kind, value):
            return self.next()
        return None

    def expect(self, kind, value=None, what=None):
        if self.at(kind, value):
            return self.next()
        t = self.peek()
        if t[0] == "EOF":
            raise EndError("意外结束：代码块可能没有用 end 收尾")
        want = what or (value if value else kind)
        raise EndError("应为 %s，但看到 %r" % (want, t[1]), t[2])

    def skip_newlines(self):
        while self.accept("NEWLINE"):
            pass

    # ---- 程序 / 语句块 ----
    def parse_program(self):
        stmts = []
        self.skip_newlines()
        while not self.at("EOF"):
            stmts.append(self.parse_statement())
            self.skip_newlines()
        return stmts

    def parse_block(self, stop_words):
        """解析语句块，遇到 stop_words 中的关键字（或 EOF）停止。"""
        stmts = []
        self.skip_newlines()
        while True:
            t = self.peek()
            if t[0] == "EOF":
                raise EndError("意外结束：代码块没有用 end 收尾")
            if t[0] == "KW" and t[1] in stop_words:
                return stmts
            stmts.append(self.parse_statement())
            self.skip_newlines()

    # ---- 语句 ----
    def parse_statement(self):
        t = self.peek()

        # ... 占位符（无操作语句）
        if t[0] == "OP" and t[1] == "." and \
           self.peek(1)[0] == "OP" and self.peek(1)[1] == "." and \
           self.peek(2)[0] == "OP" and self.peek(2)[1] == ".":
            self.next(); self.next(); self.next()
            return ("nop",)

        # [[属性]] 声明标注：[[noreturn]] / [[deprecated = "提示", cache]]
        if t[0] == "OP" and t[1] == "[" and \
           self.peek(1)[0] == "OP" and self.peek(1)[1] == "[":
            self.next()
            self.next()
            attrs = []
            while True:
                self.skip_newlines()
                aname = self.expect("NAME", what="属性名")[1]
                aval = None
                if self.accept("OP", "="):
                    aval = self.parse_expr()
                attrs.append((aname, aval))
                if not self.accept("OP", ","):
                    break
            self.expect("OP", "]", what="]")
            self.expect("OP", "]", what="]")
            self.skip_newlines()
            inner = self.parse_statement()
            if inner[0] not in ("func", "structdef", "let"):
                raise EndError("[[...]] 属性只能标注 to/function/struct/let 声明", t[2])
            return ("attributed", attrs, inner, t[2])

        # Import <XXX.end> [as 别名] —— 模块导入
        if t[0] == "NAME" and t[1] in self.IMPORT_WORDS and \
           self.peek(1)[0] == "OP" and self.peek(1)[1] == "<":
            self.next()  # Import
            self.next()  # <
            parts = []
            while not self.at("OP", ">"):
                tok = self.next()
                if tok[0] == "EOF":
                    raise EndError("Import 路径没有闭合", tok[2])
                parts.append(str(tok[1]))
            self.next()  # >
            alias = None
            if self.at("NAME", "as") and self.peek(1)[0] == "NAME":
                self.next()
                alias = self.next()[1]
            return ("import", "".join(parts), alias, t[2])

        # C 风格类型声明：int val = 1 / long long x = 2 / unsigned int n = 3
        if t[0] == "NAME" and t[1] in self.TYPE_WORDS:
            k = 1
            while True:
                nt = self.peek(k)
                if nt[0] == "NAME" and nt[1] in self.TYPE_WORDS:
                    k += 1
                else:
                    break
            if self.peek(k)[0] == "NAME":  # 类型字后面跟变量名 → 声明
                while self.at("NAME") and self.peek()[1] in self.TYPE_WORDS:
                    self.next()  # 吃掉类型字（支持 long long / unsigned int 等）
                name = self.expect("NAME", what="变量名")[1]
                line = t[2]
                if self.accept("OP", "="):
                    return ("let", name, self.parse_expr(), line)
                return ("let", name, ("nil",), line)  # int val; → 初值为 nothing

        # print val / print val >> 文件 —— 无括号打印（print(...) 走普通函数调用）
        if t[0] == "NAME" and t[1] == "print" and \
           not (self.peek(1)[0] == "OP" and self.peek(1)[1] == "("):
            self.next()
            expr = self.parse_expr()
            if self.accept("OP", ">>"):
                return ("print_to", expr, self.parse_expr(), t[2])
            return ("print_stmt", expr, t[2])

        if t[0] == "KW":
            kw = t[1]
            if kw == "let":
                return self.parse_let()
            if kw == "if":
                return self.parse_if()
            if kw == "while":
                return self.parse_while()
            if kw == "for":
                return self.parse_for()
            if kw in ("to", "function"):
                return self.parse_func()
            if kw == "return":
                self.next()
                if self.at("NEWLINE") or self.at("EOF"):
                    return ("return", None)
                return ("return", self.parse_expr())
            if kw == "break":
                self.next()
                return ("break",)
            if kw == "continue":
                self.next()
                return ("continue",)
            if kw == "forget":
                self.next()
                name = self.expect("NAME", what="变量名")[1]
                return ("forget", name, t[2])
            if kw == "raise":
                self.next()
                if self.at("NEWLINE") or self.at("EOF"):
                    return ("raise", ("str", "error"), t[2])
                return ("raise", self.parse_expr(), t[2])
            if kw == "switch":
                return self.parse_switch()
            if kw == "match":
                return self.parse_match()
            if kw == "struct":
                return self.parse_struct()
            if kw == "try":
                self.next()
                self.expect("OP", ":", what=":")
                try_block = self.parse_block({"catch", "end"})
                catch_name = None
                catch_block = None
                if self.accept("KW", "catch"):
                    if self.at("NAME"):
                        catch_name = self.next()[1]
                    self.expect("OP", ":", what=":")
                    catch_block = self.parse_block({"end"})
                self.expect("KW", "end")
                return ("try", try_block, catch_name, catch_block)
        # 表达式语句 / 赋值 / >> 打印重定向
        expr = self.parse_expr()
        if self.accept("OP", ">>"):
            # 任意表达式 >> 目标：把值打印到文件（print(...) >> f 也走这里）
            return ("print_to", expr, self.parse_expr(), t[2])
        if self.accept("OP", "="):
            line = self.peek()[2]
            if expr[0] == "name":
                return ("assign", expr[1], self.parse_expr(), line)
            if expr[0] == "index":
                return ("idx_assign", expr[1], expr[2], self.parse_expr(), line)
            raise EndError("不能对表达式赋值", line)
        return ("expr", expr)

    def parse_switch(self):
        """switch 表达式: case 值1, 值2: ... else: ... end"""
        line = self.next()[2]
        subject = self.parse_expr()
        self.expect("OP", ":", what=":")
        cases = []
        while True:
            self.skip_newlines()
            if not self.at("KW", "case"):
                break
            self.next()
            values = [self.parse_expr()]
            while self.accept("OP", ","):
                values.append(self.parse_expr())
            self.expect("OP", ":", what=":")
            cases.append((values, self.parse_block({"case", "else", "end"})))
        self.skip_newlines()
        else_block = None
        if self.accept("KW", "else"):
            self.expect("OP", ":", what=":")
            else_block = self.parse_block({"end"})
            self.skip_newlines()
        self.expect("KW", "end")
        return ("switch", subject, cases, else_block, line)

    def parse_match(self):
        """match: case 条件: ... else: ... end（条件为真即命中）"""
        line = self.next()[2]
        self.expect("OP", ":", what=":")
        cases = []
        while True:
            self.skip_newlines()
            if not self.at("KW", "case"):
                break
            self.next()
            cond = self.parse_expr()
            self.expect("OP", ":", what=":")
            cases.append((cond, self.parse_block({"case", "else", "end"})))
        self.skip_newlines()
        else_block = None
        if self.accept("KW", "else"):
            self.expect("OP", ":", what=":")
            else_block = self.parse_block({"end"})
            self.skip_newlines()
        self.expect("KW", "end")
        return ("match", cases, else_block, line)

    def parse_struct(self):
        """struct 名字: 字段 = 默认值 / to 方法(): ... end ... end"""
        line = self.next()[2]
        name = self.expect("NAME", what="结构体名")[1]
        self.expect("OP", ":", what=":")
        fields, methods = [], {}
        while True:
            self.skip_newlines()
            if self.at("KW", "end"):
                self.next()
                break
            t = self.peek()
            if t[0] == "EOF":
                raise EndError("结构体 %s 没有用 end 收尾" % name, line)
            if t[0] == "KW" and t[1] in ("to", "function"):
                st = self.parse_func()
                methods[st[1]] = (st[2], st[3])
                continue
            if t[0] == "NAME":
                fname = self.next()[1]
                if not self.accept("OP", "="):
                    raise EndError("结构体字段应写成 字段名 = 默认值", self.peek()[2])
                fields.append((fname, self.parse_expr()))
                continue
            raise EndError("结构体里只能写字段（x = 0）或方法（to f(): ... end）", t[2])
        return ("structdef", name, fields, methods, line)

    def parse_let(self):
        line = self.next()[2]  # let
        name = self.expect("NAME", what="变量名")[1]
        if self.accept("KW", "be") or self.accept("OP", "="):
            return ("let", name, self.parse_expr(), line)
        raise EndError("let 后应为 be 或 =", self.peek()[2])

    def parse_if(self):
        line = self.next()[2]  # if
        branches = []
        cond = self.parse_expr()
        self.expect("OP", ":", what=":")
        block = self.parse_block({"elif", "else", "end"})
        branches.append((cond, block))
        else_block = None
        while True:
            if self.accept("KW", "elif"):
                cond = self.parse_expr()
                self.expect("OP", ":", what=":")
                block = self.parse_block({"elif", "else", "end"})
                branches.append((cond, block))
                continue
            if self.accept("KW", "else"):
                self.expect("OP", ":", what=":")
                else_block = self.parse_block({"end"})
                self.expect("KW", "end")
                return ("if", branches, else_block)
            self.expect("KW", "end")
            return ("if", branches, None)

    def parse_while(self):
        self.next()  # while
        cond = self.parse_expr()
        self.expect("OP", ":", what=":")
        block = self.parse_block({"end"})
        self.expect("KW", "end")
        return ("while", cond, block)

    def parse_for(self):
        self.next()  # for
        name = self.expect("NAME", what="循环变量名")[1]
        if self.accept("KW", "in"):
            iterable = self.parse_expr()
            self.expect("OP", ":", what=":")
            block = self.parse_block({"end"})
            self.expect("KW", "end")
            return ("forin", name, iterable, block)
        if self.accept("KW", "from"):
            start = self.parse_expr()
            self.expect("KW", "to", what="to")
            stop = self.parse_expr()
            step = ("num", 1)
            if self.accept("KW", "by"):
                step = self.parse_expr()
            self.expect("OP", ":", what=":")
            block = self.parse_block({"end"})
            self.expect("KW", "end")
            return ("forfrom", name, start, stop, step, block)
        raise EndError("for 后应为 in 或 from", self.peek()[2])

    def parse_func(self):
        line = self.next()[2]  # to / function
        name = self.expect("NAME", what="函数名")[1]
        self.expect("OP", "(", what="(")
        params = self._parse_params()
        self.expect("OP", ")", what=")")
        self.expect("OP", ":", what=":")
        block = self.parse_block({"end"})
        self.expect("KW", "end")
        return ("func", name, params, block, line)

    def _parse_params(self):
        """参数列表：name / name = 默认值 / **name（收集剩余关键字参数为 map）。
        返回 [(名字, 默认值AST|None)...]，**参数的名字以 ** 开头，必须放最后。"""
        params = []
        if not self.at("OP", ")"):
            while True:
                if self.accept("OP", "**"):
                    pname = self.expect("NAME", what="参数名")[1]
                    params.append(("**" + pname, None))
                    if not self.at("OP", ")"):
                        raise EndError("**%s 必须是最后一个参数" % pname, self.peek()[2])
                    break
                pname = self.expect("NAME", what="参数名")[1]
                default = None
                if self.accept("OP", "="):
                    default = self.parse_expr()
                params.append((pname, default))
                if not self.accept("OP", ","):
                    break
        return params

    # ---- 表达式（优先级从低到高）----
    def parse_expr(self):
        return self.parse_or()

    def parse_or(self):
        left = self.parse_and()
        while self.accept("KW", "or"):
            left = ("bin", "or", left, self.parse_and())
        return left

    def parse_and(self):
        left = self.parse_not()
        while self.accept("KW", "and"):
            left = ("bin", "and", left, self.parse_not())
        return left

    def parse_not(self):
        if self.accept("KW", "not"):
            return ("un", "not", self.parse_not())
        return self.parse_comparison()

    def parse_comparison(self):
        left = self.parse_arith()
        while self.peek()[0] == "OP" and self.peek()[1] in ("==", "!=", "<", "<=", ">", ">="):
            op = self.next()[1]
            left = ("bin", op, left, self.parse_arith())
        return left

    def parse_arith(self):
        left = self.parse_term()
        while self.peek()[0] == "OP" and self.peek()[1] in ("+", "-"):
            op = self.next()[1]
            left = ("bin", op, left, self.parse_term())
        return left

    def parse_term(self):
        left = self.parse_unary()
        while self.peek()[0] == "OP" and self.peek()[1] in ("*", "/", "%"):
            op = self.next()[1]
            left = ("bin", op, left, self.parse_unary())
        return left

    def parse_unary(self):
        if self.at("OP", "-"):
            line = self.next()[2]
            return ("un", "-", self.parse_unary())
        return self.parse_power()

    def parse_power(self):
        left = self.parse_postfix()
        if self.accept("OP", "**"):
            return ("bin", "**", left, self.parse_unary())  # 右结合
        return left

    def parse_postfix(self):
        expr = self.parse_atom()
        while True:
            if self.accept("OP", "("):
                args = []
                kwargs = []   # [(名字, 值AST)...]
                if not self.at("OP", ")"):
                    while True:
                        # **map —— 展开为关键字参数（key None 作标记）
                        if self.accept("OP", "**"):
                            kwargs.append((None, self.parse_expr()))
                        # 关键字参数：name = 值（"end" 是关键字，也允许作参数名）
                        elif (self.at("NAME") or self.at("KW", "end")) and \
                           self.peek(1)[0] == "OP" and self.peek(1)[1] == "=":
                            kname = self.next()[1]
                            self.next()  # =
                            if any(k == kname for k, _v in kwargs):
                                raise EndError("关键字参数 %r 重复了" % kname, self.peek()[2])
                            kwargs.append((kname, self.parse_expr()))
                        else:
                            if kwargs:
                                raise EndError("位置参数不能出现在关键字参数之后", self.peek()[2])
                            args.append(self.parse_expr())
                        if not self.accept("OP", ","):
                            break
                self.expect("OP", ")", what=")")
                expr = ("call", expr, args, kwargs, self.peek()[2])
            elif self.accept("OP", "."):
                # 成员访问：x.name 等价于 x["name"]（模块、map 通用；
                # 成员名可以是关键字，如 fnmatch.match）
                t = self.next()
                if t[0] not in ("NAME", "KW"):
                    raise EndError("应为成员名，但看到 %r" % t[1], t[2])
                expr = ("index", expr, ("str", str(t[1])))
            elif self.accept("OP", "["):
                first = None
                if not self.at("OP", ":"):
                    first = self.parse_expr()
                if self.accept("OP", ":"):
                    # 切片 a[start:end]（支持负下标，end 不含）
                    second = None
                    if not self.at("OP", "]"):
                        second = self.parse_expr()
                    self.expect("OP", "]", what="]")
                    expr = ("slice", expr, first, second)
                else:
                    self.expect("OP", "]", what="]")
                    expr = ("index", expr, first)
            else:
                break
        return expr

    def parse_atom(self):
        t = self.peek()
        if t[0] == "NUM":
            self.next()
            return ("num", t[1])
        if t[0] == "STR":
            self.next()
            return ("str", t[1])
        if t[0] == "STRI":
            self.next()
            nodes = []
            for kind, payload in t[1]:
                if kind == "s":
                    nodes.append(("str", payload))
                else:
                    sub = Parser(tokenize(payload))
                    node = sub.parse_expr()
                    sub.skip_newlines()
                    if not sub.at("EOF"):
                        raise EndError("插值表达式不完整：%r" % payload, t[2])
                    nodes.append(node)
            return ("interp", nodes)
        if t[0] == "KW" and t[1] == "lambda":
            # lambda：Python 风格 lambda x, y = 2: 表达式 end；lambda(...): 也兼容
            self.next()
            if self.accept("OP", "("):
                params = self._parse_params()
                self.expect("OP", ")", what=")")
            else:
                params = []
                while self.at("NAME"):
                    pname = self.next()[1]
                    default = None
                    if self.accept("OP", "="):
                        default = self.parse_expr()
                    params.append((pname, default))
                    if not self.accept("OP", ","):
                        break
            self.expect("OP", ":", what=":")
            body = self.parse_expr()
            self.expect("KW", "end")
            return ("lambda", params, body, t[2])
        if t[0] == "KW" and t[1] == "function":
            # function 匿名函数（fn 别名）；function 名字(...) 为命名函数表达式
            name = None
            self.next()
            if self.at("NAME"):
                name = self.next()[1]
            self.expect("OP", "(", what="(")
            params = self._parse_params()
            self.expect("OP", ")", what=")")
            self.expect("OP", ":", what=":")
            nxt = self.peek()
            is_stmt_body = nxt[0] == "NEWLINE" or (nxt[0] == "KW" and nxt[1] in (
                "return", "if", "while", "for", "let", "print", "raise",
                "try", "break", "continue", "to", "function", "forget"))
            if is_stmt_body:
                # 多行函数体（to 风格）：语句... end
                block = self.parse_block({"end"})
                self.expect("KW", "end")
                return ("funcexpr", name, params, block, t[2])
            body = self.parse_expr()
            self.expect("KW", "end")
            return ("lambda", params, body, t[2], name)
        if t[0] == "KW" and t[1] == "fn":
            # lambda：fn(参数 = 默认值, ...): 表达式 end
            self.next()
            self.expect("OP", "(", what="(")
            params = self._parse_params()
            self.expect("OP", ")", what=")")
            self.expect("OP", ":", what=":")
            body = self.parse_expr()
            self.expect("KW", "end")
            return ("lambda", params, body, t[2])
        if t[0] == "NAME":
            self.next()
            return ("name", t[1])
        if t[0] == "KW":
            if t[1] == "true":
                self.next()
                return ("bool", True)
            if t[1] == "false":
                self.next()
                return ("bool", False)
            if t[1] == "nothing":
                self.next()
                return ("nil",)
        if t[0] == "OP" and t[1] == "(":
            self.next()
            expr = self.parse_expr()
            self.expect("OP", ")", what=")")
            return expr
        if t[0] == "OP" and t[1] == "[":
            self.next()
            items = []
            self.skip_newlines()
            if not self.at("OP", "]"):
                while True:
                    items.append(self.parse_expr())
                    self.skip_newlines()
                    if not self.accept("OP", ","):
                        break
                    self.skip_newlines()
                    if self.at("OP", "]"):
                        break
            self.expect("OP", "]", what="]")
            return ("list", items)
        if t[0] == "OP" and t[1] == "{":
            self.next()
            pairs = []
            self.skip_newlines()
            if not self.at("OP", "}"):
                while True:
                    kt = self.peek()
                    if kt[0] == "STR" or kt[0] == "NUM":
                        key = self.parse_atom()
                    elif kt[0] == "NAME":
                        key = ("str", kt[1])
                        self.next()
                    else:
                        raise EndError("映射的键应为字符串或名字", kt[2])
                    self.expect("OP", ":", what=":")
                    val = self.parse_expr()
                    pairs.append((key, val))
                    self.skip_newlines()
                    if not self.accept("OP", ","):
                        break
                    self.skip_newlines()
                    if self.at("OP", "}"):
                        break
            self.expect("OP", "}", what="}")
            return ("map", pairs)
        if t[0] == "EOF":
            raise EndError("意外结束：表达式不完整")
        raise EndError("意外的符号 %r" % (t[1],), t[2])


# ============================================================
# 运行时
# ============================================================

class Function:
    __slots__ = ("name", "params", "block", "env", "attributes")

    def __init__(self, name, params, block, env):
        self.name, self.params, self.block, self.env = name, params, block, env
        self.attributes = None


class StructType:
    """结构体类型：可调用为构造函数，实例是 StructInstance。"""
    __slots__ = ("name", "fields", "methods", "env", "attributes")

    def __init__(self, name, fields, methods, env):
        self.name, self.fields, self.methods, self.env = name, fields, methods, env
        self.attributes = None


class StructInstance:
    __slots__ = ("stype", "fields", "methods", "env")

    def __init__(self, stype, fields, env):
        self.stype, self.fields, self.env = stype, fields, env
        self.methods = stype.methods
        env.define("self", self)

    def set_field(self, name, value):
        if name not in self.fields:
            raise EndError("结构体 %s 没有字段 %r" % (self.stype.name, name))
        self.fields[name] = value
        self.env.vars[name] = value


class Builtin:
    __slots__ = ("name", "fn")

    def __init__(self, name, fn):
        self.name, self.fn = name, fn


class ReturnEx(Exception):
    def __init__(self, value):
        self.value = value


class BreakEx(Exception):
    pass


class ContinueEx(Exception):
    pass


class EndRaise(Exception):
    """raise 抛出的异常。"""
    def __init__(self, value):
        self.value = value
        super().__init__(value)


class Env:
    __slots__ = ("vars", "parent")

    def __init__(self, parent=None):
        self.vars = {}
        self.parent = parent

    def get(self, name, line):
        e = self
        while e is not None:
            if name in e.vars:
                return e.vars[name]
            e = e.parent
        raise EndError("变量 '%s' 未定义" % name, line)

    def has(self, name):
        e = self
        while e is not None:
            if name in e.vars:
                return True
            e = e.parent
        return False

    def set(self, name, value, line):
        e = self
        while e is not None:
            if name in e.vars:
                e.vars[name] = value
                return
            e = e.parent
        raise EndError("变量 '%s' 未定义（赋值前要先用 let 声明）" % name, line)

    def define(self, name, value):
        self.vars[name] = value


def truthy(v):
    return not (v is None or v is False or v == 0 or v == "" or v == [] or v == {})


def fmt(v, top=True):
    """把值格式化为 End 风格的字符串。"""
    if v is None:
        return "nothing"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, str):
        if top:
            return v
        return '"%s"' % v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    if isinstance(v, EndImage):
        return "<EndImage %dx%d>" % (len(v.arr[0]), len(v.arr))
    if isinstance(v, StructInstance):
        return "%s(%s)" % (v.stype.name, ", ".join(
            "%s=%s" % (k, fmt(x, False)) for k, x in v.fields.items()))
    if isinstance(v, StructType):
        return "<结构体 %s>" % v.name
    if isinstance(v, EndFile):
        return "<文件 %s（%s 模式）>" % (v.path, v.mode)
    if isinstance(v, EndDB):
        return "<数据库 %s>" % v.path
    if isinstance(v, list):
        return "[" + ", ".join(fmt(x, False) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join("%s: %s" % (fmt(k, False), fmt(x, False)) for k, x in v.items()) + "}"
    if isinstance(v, (Function, Builtin)):
        return "<函数 %s>" % v.name
    return str(v)


def type_name(v):
    if v is None:
        return "nothing"
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, (int, float)):
        return "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "list"
    if isinstance(v, dict):
        return "map"
    if isinstance(v, EndImage):
        return "image"
    if isinstance(v, StructInstance):
        return v.stype.name
    if isinstance(v, StructType):
        return "struct"
    if isinstance(v, EndFile):
        return "file"
    if isinstance(v, EndDB):
        return "database"
    if isinstance(v, (Function, Builtin)):
        return "function"
    return "unknown"


def num_check(v, op, line):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise EndError("运算符 %s 只能用于数字，但收到 %s" % (op, type_name(v)), line)
    return v


def binary_op(op, l, r, line):
    if op == "+":
        if isinstance(l, bool) or isinstance(r, bool):
            raise EndError("+ 不能用于布尔值", line)
        if isinstance(l, (int, float)) and isinstance(r, (int, float)):
            return l + r
        if isinstance(l, str) and isinstance(r, str):
            return l + r
        if isinstance(l, list) and isinstance(r, list):
            return l + r
        hint = "（想拼接字符串和数字的话，先用 text() 转换）" if isinstance(l, str) or isinstance(r, str) else ""
        raise EndError("+ 不能用于 %s 和 %s %s" % (type_name(l), type_name(r), hint), line)
    if op == "-":
        num_check(l, op, line); num_check(r, op, line)
        return l - r
    if op == "*":
        if isinstance(l, str) and isinstance(r, int) and not isinstance(r, bool):
            return l * r
        if isinstance(l, list) and isinstance(r, int) and not isinstance(r, bool):
            return l * r
        num_check(l, op, line); num_check(r, op, line)
        return l * r
    if op == "/":
        num_check(l, op, line); num_check(r, op, line)
        if r == 0:
            raise EndError("除数为零", line)
        return l / r
    if op == "%":
        num_check(l, op, line); num_check(r, op, line)
        if r == 0:
            raise EndError("模运算的除数为零", line)
        return l % r
    if op == "**":
        num_check(l, op, line); num_check(r, op, line)
        return l ** r
    if op == "==":
        return l == r
    if op == "!=":
        return l != r
    if op in ("<", "<=", ">", ">="):
        ok = (isinstance(l, (int, float)) and isinstance(r, (int, float))
              and not isinstance(l, bool) and not isinstance(r, bool)) \
             or (isinstance(l, str) and isinstance(r, str)) \
             or (isinstance(l, list) and isinstance(r, list))
        if not ok:
            raise EndError("%s 不能比较 %s 和 %s" % (op, type_name(l), type_name(r)), line)
        if op == "<":
            return l < r
        if op == "<=":
            return l <= r
        if op == ">":
            return l > r
        return l >= r
    raise EndError("未知运算符 %s" % op, line)


# ============================================================
# 原生模块：opencv（Import <opencv.end>）
# ============================================================
#
# 双模式：
#   1. 已安装 opencv-python  → 直接封装 cv2（完整功能，含 GUI）
#   2. 未安装               → 纯 Python 降级实现（内置 PNG 编解码 + 软件绘图，
#                             不需要 numpy/cv2，仅不支持 GUI 窗口）
# 图像对象 EndImage 对 End 程序是不透明的，只能传给本模块的函数。
# 颜色一律用 [B, G, R] 列表（与 OpenCV 一致）。

class EndImage:
    __slots__ = ("arr",)

    def __init__(self, arr):
        self.arr = arr


# Image 原生模块为图像对象挂的方法表（Import <Image.end> 后填充）
_IMAGE_METHODS = {}


def _img_arg(v):
    if isinstance(v, EndImage):
        return v.arr
    raise EndError("需要图像参数（imread/new_image 的返回值），但收到 %s" % type_name(v))


def _color_arg(v):
    if isinstance(v, list) and len(v) == 3 and all(
            isinstance(c, (int, float)) and not isinstance(c, bool) and 0 <= c <= 255
            for c in v):
        return [int(c) for c in v]
    raise EndError("颜色应为 [B, G, R] 列表（每个分量 0~255），但收到 %s" % fmt(v, False))


def _int_arg(v, name, minimum=0):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise EndError("%s 应为数字，但收到 %s" % (name, type_name(v)))
    v = int(v)
    if v < minimum:
        raise EndError("%s 不能小于 %d" % (name, minimum))
    return v


# ---------- 纯 Python PNG 编解码（fallback 模式） ----------

def _png_write_fallback(path, rows):
    import zlib
    import struct
    h = len(rows)
    w = len(rows[0]) if h else 0
    raw = bytearray()
    for row in rows:
        raw.append(0)  # filter: none
        for px in row:
            raw += bytes((px[2] & 0xFF, px[1] & 0xFF, px[0] & 0xFF))  # BGR -> RGB
    def chunk(t, body):
        return (struct.pack(">I", len(body)) + t + body
                + struct.pack(">I", zlib.crc32(t + body) & 0xFFFFFFFF))
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n"
                + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
                + chunk(b"IEND", b""))


def _png_read_fallback(path):
    import zlib
    import struct
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise EndError("imread：不是 PNG 文件（纯 Python 模式只支持 PNG，"
                       "安装 opencv-python 后可读 JPG/BMP 等）")
    pos = 8
    w = h = depth = ctype = inter = None
    idat = b""
    while pos + 8 <= len(data):
        (ln,) = struct.unpack(">I", data[pos:pos + 4])
        typ = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if typ == b"IHDR":
            w, h, depth, ctype, _comp, _filt, inter = struct.unpack(">IIBBBBB", body)
        elif typ == b"IDAT":
            idat += body
        elif typ == b"IEND":
            break
    if w is None:
        raise EndError("imread：PNG 缺少 IHDR")
    if depth != 8 or inter != 0:
        raise EndError("imread：纯 Python 模式只支持 8 位非隔行 PNG")
    if ctype == 2:
        bpp = 3
    elif ctype == 6:
        bpp = 4
    elif ctype == 0:
        bpp = 1
    else:
        raise EndError("imread：纯 Python 模式只支持灰度/RGB/RGBA PNG（色型 %d）" % ctype)
    raw = zlib.decompress(idat)
    stride = w * bpp
    rows = []
    prev = bytearray(stride)
    p = 0
    for _y in range(h):
        ft = raw[p]
        p += 1
        line = bytearray(raw[p:p + stride])
        p += stride
        if ft == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif ft == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif ft == 3:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif ft == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 0xFF
        prev = line
        row = []
        for x in range(w):
            if ctype == 0:
                g = line[x]
                px = [g, g, g]  # 灰度 -> BGR
            elif ctype == 2:
                px = [line[x * 3 + 2], line[x * 3 + 1], line[x * 3]]  # RGB -> BGR
            else:
                px = [line[x * 4 + 2], line[x * 4 + 1], line[x * 4]]  # RGBA -> BGR
            row.append(px)
        rows.append(row)
    return rows


# ---------- 纯 Python 软件绘图（两种模式通用，通过 arr[y][x] 操作） ----------

def _line_generic(arr, x1, y1, x2, y2, color, t):
    h, w = len(arr), len(arr[0])
    half = t // 2
    dx = abs(x2 - x1)
    dy = -abs(y2 - y1)
    sx = 1 if x1 < x2 else -1
    sy = 1 if y1 < y2 else -1
    err = dx + dy
    x, y = x1, y1
    while True:
        for by in range(-half, t - half):
            for bx in range(-half, t - half):
                px, py = x + bx, y + by
                if 0 <= px < w and 0 <= py < h:
                    arr[py][px] = color
        if x == x2 and y == y2:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x += sx
        if e2 <= dx:
            err += dx
            y += sy


def _rect_generic(arr, x1, y1, x2, y2, color, t):
    h, w = len(arr), len(arr[0])
    if t == -1:  # FILLED
        for y in range(max(0, min(y1, y2)), min(h, max(y1, y2) + 1)):
            for x in range(max(0, min(x1, x2)), min(w, max(x1, x2) + 1)):
                arr[y][x] = color
        return
    _line_generic(arr, x1, y1, x2, y1, color, t)
    _line_generic(arr, x2, y1, x2, y2, color, t)
    _line_generic(arr, x2, y2, x1, y2, color, t)
    _line_generic(arr, x1, y2, x1, y1, color, t)


def _circle_generic(arr, cx, cy, r, color, t):
    h, w = len(arr), len(arr[0])
    half = t // 2

    def plot(px, py):
        for by in range(-half, t - half):
            for bx in range(-half, t - half):
                qx, qy = px + bx, py + by
                if 0 <= qx < w and 0 <= qy < h:
                    arr[qy][qx] = color

    if t == -1:
        for dy in range(-r, r + 1):
            span = int((r * r - dy * dy) ** 0.5)
            py = cy + dy
            if 0 <= py < h:
                for px in range(max(0, cx - span), min(w, cx + span + 1)):
                    arr[py][px] = color
        return
    x, y, err = r, 0, 1 - r
    while x >= y:
        for px, py in ((cx + x, cy + y), (cx - x, cy + y), (cx + x, cy - y), (cx - x, cy - y),
                       (cx + y, cy + x), (cx - y, cy + x), (cx + y, cy - x), (cx - y, cy - x)):
            plot(px, py)
        y += 1
        if err < 0:
            err += 2 * y - 1
        else:
            x -= 1
            err += 2 * (y - x) - 1


# 纯 Python 位图字体：5x7（bit0 = 最左列，行自上而下）
_FALLBACK_FONT = {
    "A": (0x7E, 0x11, 0x11, 0x11, 0x7E), "B": (0x7F, 0x49, 0x49, 0x49, 0x36),
    "C": (0x3E, 0x41, 0x41, 0x41, 0x22), "D": (0x7F, 0x41, 0x41, 0x22, 0x1C),
    "E": (0x7F, 0x49, 0x49, 0x49, 0x41), "F": (0x7F, 0x09, 0x09, 0x09, 0x01),
    "G": (0x3E, 0x41, 0x49, 0x49, 0x7A), "H": (0x7F, 0x08, 0x08, 0x08, 0x7F),
    "I": (0x00, 0x41, 0x7F, 0x41, 0x00), "J": (0x20, 0x40, 0x41, 0x3F, 0x01),
    "K": (0x7F, 0x08, 0x14, 0x22, 0x41), "L": (0x7F, 0x40, 0x40, 0x40, 0x40),
    "M": (0x7F, 0x02, 0x0C, 0x02, 0x7F), "N": (0x7F, 0x04, 0x08, 0x10, 0x7F),
    "O": (0x3E, 0x41, 0x41, 0x41, 0x3E), "P": (0x7F, 0x09, 0x09, 0x09, 0x06),
    "Q": (0x3E, 0x41, 0x51, 0x21, 0x5E), "R": (0x7F, 0x09, 0x19, 0x29, 0x46),
    "S": (0x46, 0x49, 0x49, 0x49, 0x31), "T": (0x01, 0x01, 0x7F, 0x01, 0x01),
    "U": (0x3F, 0x40, 0x40, 0x40, 0x3F), "V": (0x1F, 0x20, 0x40, 0x20, 0x1F),
    "W": (0x3F, 0x40, 0x38, 0x40, 0x3F), "X": (0x63, 0x14, 0x08, 0x14, 0x63),
    "Y": (0x07, 0x08, 0x70, 0x08, 0x07), "Z": (0x31, 0x43, 0x45, 0x49, 0x61),
    "0": (0x3E, 0x51, 0x49, 0x45, 0x3E), "1": (0x00, 0x42, 0x7F, 0x40, 0x00),
    "2": (0x42, 0x61, 0x51, 0x49, 0x46), "3": (0x21, 0x41, 0x45, 0x4B, 0x31),
    "4": (0x18, 0x14, 0x12, 0x7F, 0x10), "5": (0x27, 0x45, 0x45, 0x45, 0x39),
    "6": (0x3C, 0x4A, 0x49, 0x49, 0x30), "7": (0x01, 0x71, 0x09, 0x05, 0x03),
    "8": (0x36, 0x49, 0x49, 0x49, 0x36), "9": (0x06, 0x49, 0x49, 0x29, 0x1E),
    " ": (0, 0, 0, 0, 0), "!": (0x00, 0x00, 0x5F, 0x00, 0x00),
    ".": (0x00, 0x00, 0x00, 0x00, 0x60), ",": (0x00, 0x00, 0x00, 0x08, 0x30),
    ":": (0x00, 0x36, 0x36, 0x00, 0x00), "-": (0x08, 0x08, 0x08, 0x08, 0x08),
    "+": (0x08, 0x08, 0x3E, 0x08, 0x08), "/": (0x20, 0x10, 0x08, 0x04, 0x02),
    "?": (0x02, 0x01, 0x51, 0x09, 0x06),
}


def _put_text_generic(arr, text, x, y, color, scale):
    h, w = len(arr), len(arr[0])
    cx = x
    for ch in str(text):
        glyph = _FALLBACK_FONT.get(ch.upper())
        if glyph is None:
            raise EndError("put_text：纯 Python 字体只支持 A-Z、0-9 和 ! . , : - + / ? "
                           "（收到 %r；安装 opencv-python 可用 Hershey 字体）" % ch)
        for gx in range(5):        # 每字节是一列
            bits = glyph[gx]
            for gy in range(7):    # 每位是一行（bit0 在上）
                if bits & (1 << gy):
                    for sy in range(scale):
                        for sx in range(scale):
                            px, py = cx + gx * scale + sx, y + gy * scale + sy
                            if 0 <= px < w and 0 <= py < h:
                                arr[py][px] = color
        cx += 6 * scale


# ---------- 原生模块注册 ----------

def _load_opencv_module():
    try:
        import cv2 as _cv2
        have_cv2 = True
    except Exception:
        _cv2 = None
        have_cv2 = False

    def need_cv2(feature):
        if not have_cv2:
            raise EndError("%s 需要安装 opencv-python（pip install opencv-python）" % feature)

    # ---- 图像 I/O ----
    def imread(path):
        if have_cv2:
            data = _cv2.imread(str(path))
            return None if data is None else EndImage(data)
        try:
            return EndImage(_png_read_fallback(str(path)))
        except EndError:
            raise
        except OSError as e:
            raise EndError("imread：%s" % e)

    def imwrite(path, img):
        arr = _img_arg(img)
        if have_cv2:
            return bool(_cv2.imwrite(str(path), arr))
        _png_write_fallback(str(path), arr)
        return True

    # ---- GUI（仅 cv2 模式）----
    def imshow(title, img):
        need_cv2("imshow")
        _cv2.imshow(str(title), _img_arg(img))

    def waitkey(delay=0):
        need_cv2("waitkey")
        return int(_cv2.waitKey(_int_arg(delay, "delay", 0)))

    def destroy_all_windows():
        need_cv2("destroy_all_windows")
        _cv2.destroyAllWindows()

    def show(img, title="End", delay=0):
        need_cv2("show")
        _cv2.imshow(str(title), _img_arg(img))
        k = int(_cv2.waitKey(_int_arg(delay, "delay", 0)))
        _cv2.destroyAllWindows()
        return k

    # ---- 基本操作 ----
    def size(img):
        arr = _img_arg(img)
        return [len(arr[0]), len(arr)]  # [宽, 高]

    def new_image(w, h, color):
        w = _int_arg(w, "宽", 1)
        h = _int_arg(h, "高", 1)
        color = _color_arg(color)
        if have_cv2:
            import numpy as np
            arr = np.zeros((h, w, 3), np.uint8)
            arr[:, :] = color
            return EndImage(arr)
        return EndImage([[list(color) for _ in range(w)] for _ in range(h)])

    def resize(img, w, h):
        arr = _img_arg(img)
        w = _int_arg(w, "宽", 1)
        h = _int_arg(h, "高", 1)
        if have_cv2:
            return EndImage(_cv2.resize(arr, (w, h)))
        old_h, old_w = len(arr), len(arr[0])
        out = []
        for y in range(h):
            srow = arr[min(old_h - 1, y * old_h // h)]
            out.append([list(srow[min(old_w - 1, x * old_w // w)]) for x in range(w)])
        return EndImage(out)

    def flip(img, code):
        arr = _img_arg(img)
        if have_cv2:
            return EndImage(_cv2.flip(arr, int(code)))
        if code == 0:  # 垂直翻转（上下颠倒）
            return EndImage([list(r) for r in reversed(arr)])
        if code == 1:  # 水平翻转（镜像）
            return EndImage([list(reversed(r)) for r in arr])
        return EndImage([list(reversed(r)) for r in reversed(arr)])

    def rotate(img, degrees):
        arr = _img_arg(img)
        d = _int_arg(degrees, "degrees")
        if d not in (90, 180, 270):
            raise EndError("rotate 只支持 90 / 180 / 270 度")
        if have_cv2:
            cvcode = {90: _cv2.ROTATE_90_CLOCKWISE, 180: _cv2.ROTATE_180,
                      270: _cv2.ROTATE_90_COUNTERCLOCKWISE}[d]
            return EndImage(_cv2.rotate(arr, cvcode))
        old_h, old_w = len(arr), len(arr[0])
        if d == 180:
            return EndImage([list(reversed(r)) for r in reversed(arr)])
        out = [[None] * old_h for _ in range(old_w)]
        for y in range(old_w):
            for x in range(old_h):
                out[y][x] = list(arr[old_h - 1 - x][y]) if d == 90 else list(arr[x][old_w - 1 - y])
        return EndImage(out)

    def cvtcolor(img, code):
        arr = _img_arg(img)
        if have_cv2:
            try:
                return EndImage(_cv2.cvtColor(arr, int(code)))
            except _cv2.error as e:
                raise EndError("cvtcolor：%s" % e)
        h, w = len(arr), len(arr[0])
        if code == COLOR_BGR2GRAY[0]:
            out = [[[int(0.114 * px[0] + 0.587 * px[1] + 0.299 * px[2])] * 3 for px in row]
                   for row in arr]
        elif code == COLOR_GRAY2BGR[0]:
            out = [[list(px) for px in row] for row in arr]
        elif code in (COLOR_BGR2RGB[0], COLOR_RGB2BGR[0]):
            out = [[[px[2], px[1], px[0]] for px in row] for row in arr]
        else:
            raise EndError("cvtcolor：纯 Python 模式只支持 COLOR_BGR2GRAY / COLOR_GRAY2BGR / "
                           "COLOR_BGR2RGB / COLOR_RGB2BGR（安装 opencv-python 可用全部转换）")
        return EndImage(out)

    def blur(img, k):
        arr = _img_arg(img)
        k = _int_arg(k, "核大小", 1)
        if have_cv2:
            return EndImage(_cv2.blur(arr, (k, k)))
        h, w = len(arr), len(arr[0])
        half = k // 2
        out = []
        for y in range(h):
            orow = []
            for x in range(w):
                b = g = r = n = 0
                for yy in range(max(0, y - half), min(h, y + half + 1)):
                    rrow = arr[yy]
                    for xx in range(max(0, x - half), min(w, x + half + 1)):
                        px = rrow[xx]
                        b += px[0]
                        g += px[1]
                        r += px[2]
                        n += 1
                orow.append([b // n, g // n, r // n])
            out.append(orow)
        return EndImage(out)

    # ---- 绘图（两种模式通用，原地修改）----
    def rectangle(img, x1, y1, x2, y2, color, thickness=1):
        arr = _img_arg(img)
        _rect_generic(arr, _int_arg(x1, "x1"), _int_arg(y1, "y1"),
                      _int_arg(x2, "x2"), _int_arg(y2, "y2"),
                      _color_arg(color), _int_arg(thickness, "thickness", -1))
        return EndImage(arr)

    def circle(img, cx, cy, r, color, thickness=1):
        arr = _img_arg(img)
        _circle_generic(arr, _int_arg(cx, "cx"), _int_arg(cy, "cy"),
                        _int_arg(r, "r", 0), _color_arg(color),
                        _int_arg(thickness, "thickness", -1))
        return EndImage(arr)

    def line(img, x1, y1, x2, y2, color, thickness=1):
        arr = _img_arg(img)
        _line_generic(arr, _int_arg(x1, "x1"), _int_arg(y1, "y1"),
                      _int_arg(x2, "x2"), _int_arg(y2, "y2"),
                      _color_arg(color), _int_arg(thickness, "thickness", -1))
        return EndImage(arr)

    def put_text(img, text, x, y, color, scale=1, thickness=1):
        arr = _img_arg(img)
        if have_cv2:
            _cv2.putText(arr, str(text), (_int_arg(x, "x"), _int_arg(y, "y")),
                         _cv2.FONT_HERSHEY_SIMPLEX, max(0.5, float(scale)),
                         tuple(_color_arg(color)), _int_arg(thickness, "thickness", 1))
        else:
            s = _int_arg(scale, "scale", 1)
            _put_text_generic(arr, text, _int_arg(x, "x"), _int_arg(y, "y"),
                              _color_arg(color), s)
        return EndImage(arr)

    # ---- 常量 ----
    COLOR_BGR2GRAY = [getattr(_cv2, "COLOR_BGR2GRAY", 6) if have_cv2 else 6]
    COLOR_GRAY2BGR = [getattr(_cv2, "COLOR_GRAY2BGR", 8) if have_cv2 else 8]
    COLOR_BGR2RGB = [getattr(_cv2, "COLOR_BGR2RGB", 4) if have_cv2 else 4]
    COLOR_RGB2BGR = [getattr(_cv2, "COLOR_RGB2BGR", 3) if have_cv2 else 3]
    COLOR_BGR2HSV = [getattr(_cv2, "COLOR_BGR2HSV", 40) if have_cv2 else 40]
    COLOR_HSV2BGR = [getattr(_cv2, "COLOR_HSV2BGR", 54) if have_cv2 else 54]

    members = {
        "mode": "opencv-python" if have_cv2 else "pure-python (仅 PNG，无 GUI)",
        "imread": imread, "imwrite": imwrite,
        "imshow": imshow, "waitkey": waitkey, "destroy_all_windows": destroy_all_windows,
        "show": show,
        "size": size, "new_image": new_image, "resize": resize,
        "flip": flip, "rotate": rotate, "cvtcolor": cvtcolor, "blur": blur,
        "rectangle": rectangle, "circle": circle, "line": line, "put_text": put_text,
        "COLOR_BGR2GRAY": COLOR_BGR2GRAY[0], "COLOR_GRAY2BGR": COLOR_GRAY2BGR[0],
        "COLOR_BGR2RGB": COLOR_BGR2RGB[0], "COLOR_RGB2BGR": COLOR_RGB2BGR[0],
        "COLOR_BGR2HSV": COLOR_BGR2HSV[0], "COLOR_HSV2BGR": COLOR_HSV2BGR[0],
        "FLIP_V": 0, "FLIP_H": 1, "FLIP_BOTH": -1,
        "ROTATE_90": 90, "ROTATE_180": 180, "ROTATE_270": 270,
        "FILLED": -1,
    }
    for name, fn in members.items():
        if callable(fn):
            members[name] = Builtin(name, fn)
    return members


def _load_image_module():
    """Image 原生模块：面向对象风格封装 opencv 的双模式底层。"""
    cv = _load_opencv_module()

    def cvcall(name):
        fn = cv[name].fn

        def call(*args):
            return fn(*args)
        call.__name__ = name
        return call

    # 图像对象的方法（img.save(...) / img.resize(...) 等）
    for name in ("save", "size", "resize", "flip", "rotate", "cvtcolor",
                 "blur", "rectangle", "circle", "line", "put_text"):
        target = "imwrite" if name == "save" else name

        def method(img, *args, _target=target):
            fn = cvcall(_target)
            if _target == "imwrite":  # imwrite(path, img) 参数顺序特殊
                fn(args[0], img)
                return img
            result = fn(img, *args)
            return img if _target in ("rectangle", "circle", "line", "put_text") else result

        method.__name__ = name
        _IMAGE_METHODS[name] = Builtin(name, method)

    def pixel(img, x, y):
        arr = _img_arg(img)
        x, y = _int_arg(x, "x"), _int_arg(y, "y")
        if y >= len(arr) or x >= len(arr[0]):
            raise EndError("pixel 坐标越界")
        return list(arr[y][x])

    members = {
        "mode": cv["mode"],
        "open": cvcall("imread"), "read": cvcall("imread"),
        "new": cvcall("new_image"), "new_image": cvcall("new_image"),
        "save": cvcall("imwrite"), "write": cvcall("imwrite"),
        "size": cvcall("size"), "resize": cvcall("resize"),
        "flip": cvcall("flip"), "rotate": cvcall("rotate"),
        "cvtcolor": cvcall("cvtcolor"), "blur": cvcall("blur"),
        "rectangle": cvcall("rectangle"), "circle": cvcall("circle"),
        "line": cvcall("line"), "put_text": cvcall("put_text"),
        "imshow": cvcall("imshow"), "show": cvcall("show"), "waitkey": cvcall("waitkey"),
        "pixel": pixel,
        "BLACK": [0, 0, 0], "WHITE": [255, 255, 255],
        "RED": [0, 0, 255], "GREEN": [0, 255, 0], "BLUE": [255, 0, 0],
        "FLIP_V": 0, "FLIP_H": 1, "FLIP_BOTH": -1,
        "ROTATE_90": 90, "ROTATE_180": 180, "ROTATE_270": 270,
        "FILLED": -1,
        "BGR2GRAY": cv["COLOR_BGR2GRAY"], "GRAY2BGR": cv["COLOR_GRAY2BGR"],
        "BGR2RGB": cv["COLOR_BGR2RGB"], "RGB2BGR": cv["COLOR_RGB2BGR"],
    }
    for name, value in list(members.items()):
        if callable(value):
            members[name] = Builtin(name, value)
    return members


NATIVE_MODULES = {"opencv": _load_opencv_module, "Image": _load_image_module}
NATIVE_MODULES["image"] = _load_image_module


# ---------- 原生模块：标准库（math / string / list / json / time / os / statistics / random） ----------

def _native_members(members):
    """把模块成员里的 Python 可调用对象包装成 End 内置函数。"""
    for name, value in list(members.items()):
        if callable(value) and not isinstance(value, Builtin):
            members[name] = Builtin(name, value)
    return members


def _narg(v, fname):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise EndError("函数 %s 需要 number，但收到 %s" % (fname, type_name(v)))
    return v


def _iarg(v, fname):
    n = _narg(v, fname)
    if isinstance(n, float) and not n.is_integer():
        raise EndError("函数 %s 需要整数，但收到 %s" % (fname, fmt(n)))
    return int(n)


def _sarg(v, fname):
    if not isinstance(v, str):
        raise EndError("函数 %s 需要 string，但收到 %s" % (fname, type_name(v)))
    return v


def _larg(v, fname):
    if not isinstance(v, list):
        raise EndError("函数 %s 需要 list，但收到 %s" % (fname, type_name(v)))
    return v


def _nums(v, fname, nonempty=False):
    seq = _larg(v, fname)
    if nonempty and not seq:
        raise EndError("函数 %s 需要非空 list" % fname)
    return [_narg(x, fname) for x in seq]


def _os_error(e, what):
    raise EndError("%s：%s" % (what, e))


def _load_math_module():
    import math as m

    def sqrt(x):
        x = _narg(x, "sqrt")
        if x < 0:
            raise EndError("sqrt 不能对负数开方")
        return m.sqrt(x)

    def cbrt(x):
        return m.cbrt(_narg(x, "cbrt"))

    def pow_(x, y):
        return m.pow(_narg(x, "pow"), _narg(y, "pow"))

    def log(x, base=None):
        x = _narg(x, "log")
        if x <= 0:
            raise EndError("log 的真数必须大于 0")
        if base is None:
            return m.log(x)
        b = _narg(base, "log")
        if b <= 0 or b == 1:
            raise EndError("log 的底数必须大于 0 且不能是 1")
        return m.log(x, b)

    def log2(x):
        x = _narg(x, "log2")
        if x <= 0:
            raise EndError("log2 的真数必须大于 0")
        return m.log2(x)

    def log10(x):
        x = _narg(x, "log10")
        if x <= 0:
            raise EndError("log10 的真数必须大于 0")
        return m.log10(x)

    def gcd(*xs):
        return m.gcd(*[_iarg(x, "gcd") for x in xs]) if xs else 0

    def lcm(*xs):
        return m.lcm(*[_iarg(x, "lcm") for x in xs]) if xs else 1

    def factorial(n):
        n = _iarg(n, "factorial")
        if n < 0:
            raise EndError("factorial 需要非负整数")
        return m.factorial(n)

    def clamp(x, lo, hi):
        x, lo, hi = _narg(x, "clamp"), _narg(lo, "clamp"), _narg(hi, "clamp")
        if lo > hi:
            raise EndError("clamp 的下界不能大于上界")
        return min(max(x, lo), hi)

    def lerp(a, b, t):
        a, b, t = _narg(a, "lerp"), _narg(b, "lerp"), _narg(t, "lerp")
        return a + (b - a) * t

    def sign(x):
        x = _narg(x, "sign")
        return (x > 0) - (x < 0)

    def dist(x1, y1, x2, y2):
        a, b, c, d = (_narg(v, "dist") for v in (x1, y1, x2, y2))
        return m.hypot(c - a, d - b)

    unary = ("exp", "sin", "cos", "tan", "asin", "acos", "atan",
             "degrees", "radians", "trunc", "isfinite", "isinf", "isnan")
    members = {
        "pi": m.pi, "e": m.e, "tau": m.tau, "inf": m.inf, "nan": m.nan,
        "sqrt": sqrt, "cbrt": cbrt, "pow": pow_,
        "log": log, "log2": log2, "log10": log10,
        "atan2": lambda y, x: m.atan2(_narg(y, "atan2"), _narg(x, "atan2")),
        "hypot": lambda x, y: m.hypot(_narg(x, "hypot"), _narg(y, "hypot")),
        "gcd": gcd, "lcm": lcm, "factorial": factorial,
        "fmod": lambda x, y: m.fmod(_narg(x, "fmod"), _narg(y, "fmod")),
        "clamp": clamp, "lerp": lerp, "sign": sign, "dist": dist,
    }
    for name in unary:
        fn = getattr(m, name)

        def wrapper(x, _name=name, _fn=fn):
            return _fn(_narg(x, _name))
        wrapper.__name__ = name
        members[name] = wrapper
    return _native_members(members)


def _load_string_module():
    def strip(s, chars=None):
        s = _sarg(s, "strip")
        return s.strip(chars) if chars is not None else s.strip()

    def lstrip(s, chars=None):
        s = _sarg(s, "lstrip")
        return s.lstrip(chars) if chars is not None else s.lstrip()

    def rstrip(s, chars=None):
        s = _sarg(s, "rstrip")
        return s.rstrip(chars) if chars is not None else s.rstrip()

    def replace(s, old, new, count=-1):
        return _sarg(s, "replace").replace(_sarg(old, "replace"),
                                          _sarg(new, "replace"), _iarg(count, "replace"))

    def find(s, sub):
        return _sarg(s, "find").find(_sarg(sub, "find"))

    def rfind(s, sub):
        return _sarg(s, "rfind").rfind(_sarg(sub, "rfind"))

    def count(s, sub):
        return _sarg(s, "count").count(_sarg(sub, "count"))

    def starts_with(s, prefix):
        return _sarg(s, "starts_with").startswith(_sarg(prefix, "starts_with"))

    def ends_with(s, suffix):
        return _sarg(s, "ends_with").endswith(_sarg(suffix, "ends_with"))

    def zfill(s, width):
        return _sarg(s, "zfill").zfill(_iarg(width, "zfill"))

    def pad(s, width, fill=" ", align="center"):
        s, fill = _sarg(s, "pad"), _sarg(fill, "pad")
        width = _iarg(width, "pad")
        if len(fill) != 1:
            raise EndError("pad 的填充字符必须正好一个字符")
        if align == "left":
            return s.ljust(width, fill)
        if align == "right":
            return s.rjust(width, fill)
        if align == "center":
            return s.center(width, fill)
        raise EndError("pad 的对齐方式只能是 left / right / center")

    def repeat(s, n):
        n = _iarg(n, "repeat")
        if n < 0:
            raise EndError("repeat 的次数不能是负数")
        return _sarg(s, "repeat") * n

    def ord_(ch):
        ch = _sarg(ch, "ord")
        if len(ch) != 1:
            raise EndError("ord 需要单个字符")
        return ord(ch)

    def chr_(code):
        try:
            return chr(_iarg(code, "chr"))
        except ValueError:
            raise EndError("chr 的码点超出有效范围")

    members = {
        "strip": strip, "lstrip": lstrip, "rstrip": rstrip,
        "replace": replace, "find": find, "rfind": rfind, "count": count,
        "starts_with": starts_with, "ends_with": ends_with,
        "startswith": starts_with, "endswith": ends_with,
        "capitalize": lambda s: _sarg(s, "capitalize").capitalize(),
        "title": lambda s: _sarg(s, "title").title(),
        "swapcase": lambda s: _sarg(s, "swapcase").swapcase(),
        "is_alpha": lambda s: _sarg(s, "is_alpha").isalpha(),
        "is_digit": lambda s: _sarg(s, "is_digit").isdigit(),
        "is_space": lambda s: _sarg(s, "is_space").isspace(),
        "zfill": zfill, "pad": pad,
        "reverse": lambda s: _sarg(s, "reverse")[::-1],
        "repeat": repeat, "chars": lambda s: list(_sarg(s, "chars")),
        "split_lines": lambda s: _sarg(s, "split_lines").splitlines(),
        "ord": ord_, "chr": chr_,
    }
    return _native_members(members)


def _load_list_module():
    def sum_(lst, start=0):
        vals = _nums(lst, "sum")
        try:
            return sum(vals, start)
        except TypeError:
            raise EndError("sum 只能对数字列表求和")

    def any_(lst):
        return any(truthy(x) for x in _larg(lst, "any"))

    def all_(lst):
        return all(truthy(x) for x in _larg(lst, "all"))

    def sort(lst, reverse=False):
        vals = _larg(lst, "sort")[:]
        if any(isinstance(x, bool) or not isinstance(x, (int, float, str)) for x in vals):
            raise EndError("sort 只能排序数字或字符串列表")
        if any(isinstance(x, (int, float)) for x in vals) and \
           any(isinstance(x, str) for x in vals):
            raise EndError("sort 不能混排数字和字符串")
        vals.sort(reverse=truthy(reverse))
        return vals

    def reverse(lst):
        return _larg(lst, "reverse")[::-1]

    def shuffle(lst):
        lst = _larg(lst, "shuffle")
        _random.shuffle(lst)
        return lst

    def unique(lst):
        out = []
        for x in _larg(lst, "unique"):
            if not any(x == y for y in out):
                out.append(x)
        return out

    def flatten(lst):
        out = []
        for x in _larg(lst, "flatten"):
            if isinstance(x, list):
                out.extend(x)
            else:
                out.append(x)
        return out

    def zip_(*seqs):
        if not seqs:
            return []
        seqs = [_larg(s, "zip") for s in seqs]
        return [list(items) for items in zip(*seqs)]

    def enumerate_(lst, start=0):
        return [[i, v] for i, v in enumerate(_larg(lst, "enumerate"), _iarg(start, "enumerate"))]

    def chunk(lst, size):
        size = _iarg(size, "chunk")
        if size <= 0:
            raise EndError("chunk 的块大小必须大于 0")
        vals = _larg(lst, "chunk")
        return [vals[i:i + size] for i in range(0, len(vals), size)]

    def index(lst, value):
        for i, x in enumerate(_larg(lst, "index")):
            if x == value:
                return i
        return -1

    def count(lst, value):
        return sum(1 for x in _larg(lst, "count") if x == value)

    def insert(lst, i, value):
        lst = _larg(lst, "insert")
        lst.insert(_iarg(i, "insert"), value)
        return lst

    def remove_value(lst, value):
        lst = _larg(lst, "remove")
        for i, x in enumerate(lst):
            if x == value:
                del lst[i]
                return lst
        raise EndError("remove：列表中没有这个值")

    def extend(a, b):
        a, b = _larg(a, "extend"), _larg(b, "extend")
        a.extend(b)
        return a

    def take(lst, n):
        return _larg(lst, "take")[:_iarg(n, "take")]

    def drop(lst, n):
        return _larg(lst, "drop")[_iarg(n, "drop"):]

    members = {
        "sum": sum_, "any": any_, "all": all_, "sort": sort, "sorted": sort,
        "reverse": reverse, "shuffle": shuffle, "unique": unique, "flatten": flatten,
        "zip": zip_, "enumerate": enumerate_, "chunk": chunk,
        "first": lambda lst: _larg(lst, "first")[0] if _larg(lst, "first") else None,
        "last": lambda lst: _larg(lst, "last")[-1] if _larg(lst, "last") else None,
        "index": index, "count": count, "insert": insert, "remove": remove_value,
        "extend": extend, "copy": lambda lst: _larg(lst, "copy")[:],
        "clear": lambda lst: (_larg(lst, "clear").clear() or lst),
        "take": take, "drop": drop,
    }
    return _native_members(members)


def _load_json_module():
    import json as _json

    def _jsonable(v):
        if v is None or isinstance(v, (bool, str, int, float)):
            return v
        if isinstance(v, list):
            return [_jsonable(x) for x in v]
        if isinstance(v, dict):
            return {str(k): _jsonable(x) for k, x in v.items()}
        raise EndError("json：不能序列化 %s" % type_name(v))

    def dumps(v, indent=None):
        if indent is not None:
            indent = _iarg(indent, "dumps")
        return _json.dumps(_jsonable(v), ensure_ascii=False, indent=indent)

    def loads(s):
        try:
            return _json.loads(_sarg(s, "loads"))
        except ValueError as e:
            raise EndError("json：格式错误（%s）" % e)

    members = {"dumps": dumps, "loads": loads,
               "pretty": lambda v: dumps(v, 2),
               "parse": loads}
    return _native_members(members)


def _load_time_module():
    import time as t
    import datetime as dt

    def now():
        return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def sleep(seconds):
        seconds = _narg(seconds, "sleep")
        if seconds < 0:
            raise EndError("sleep 的秒数不能是负数")
        t.sleep(seconds)
        return None

    def strftime(fmt, ts=None):
        fmt = _sarg(fmt, "strftime")
        ts = t.time() if ts is None else _narg(ts, "strftime")
        try:
            return t.strftime(fmt, t.localtime(ts))
        except ValueError as e:
            raise EndError("strftime：%s" % e)

    def strptime(text, fmt):
        try:
            d = dt.datetime.strptime(_sarg(text, "strptime"), _sarg(fmt, "strptime"))
        except ValueError as e:
            raise EndError("strptime：%s" % e)
        return {
            "year": d.year, "month": d.month, "day": d.day,
            "hour": d.hour, "minute": d.minute, "second": d.second,
            "weekday": d.isoweekday(), "timestamp": d.timestamp(),
        }

    members = {
        "now": now, "sleep": sleep, "strftime": strftime, "strptime": strptime,
        "timestamp": t.time, "clock": t.perf_counter, "monotonic": t.monotonic,
    }
    return _native_members(members)


def _load_os_module():
    import os as o

    def patharg(v, fname):
        return _sarg(v, fname)

    def list_dir(path="."):
        try:
            return sorted(o.listdir(patharg(path, "list_dir")))
        except OSError as e:
            _os_error(e, "list_dir")

    def mkdir(path):
        try:
            o.mkdir(patharg(path, "mkdir"))
        except OSError as e:
            _os_error(e, "mkdir")
        return True

    def makedirs(path):
        try:
            o.makedirs(patharg(path, "makedirs"), exist_ok=True)
        except OSError as e:
            _os_error(e, "makedirs")
        return True

    def remove(path):
        try:
            o.remove(patharg(path, "remove"))
        except OSError as e:
            _os_error(e, "remove")
        return True

    def rename(src, dst):
        try:
            o.rename(patharg(src, "rename"), patharg(dst, "rename"))
        except OSError as e:
            _os_error(e, "rename")
        return True

    def join(*parts):
        return o.path.join(*[patharg(p, "join") for p in parts])

    def splitext(path):
        root, ext = o.path.splitext(patharg(path, "splitext"))
        return {"root": root, "ext": ext}

    def size(path):
        try:
            return o.path.getsize(patharg(path, "size"))
        except OSError as e:
            _os_error(e, "size")

    def getenv(name, default=None):
        return o.environ.get(patharg(name, "getenv"), default)

    members = {
        "cwd": o.getcwd, "chdir": lambda p: o.chdir(patharg(p, "chdir")),
        "list_dir": list_dir, "exists": lambda p: o.path.exists(patharg(p, "exists")),
        "is_file": lambda p: o.path.isfile(patharg(p, "is_file")),
        "is_dir": lambda p: o.path.isdir(patharg(p, "is_dir")),
        "mkdir": mkdir, "makedirs": makedirs, "remove": remove, "rename": rename,
        "join": join, "basename": lambda p: o.path.basename(patharg(p, "basename")),
        "dirname": lambda p: o.path.dirname(patharg(p, "dirname")),
        "splitext": splitext, "abspath": lambda p: o.path.abspath(patharg(p, "abspath")),
        "size": size, "getenv": getenv,
        "name": o.name, "sep": o.sep, "linesep": o.linesep,
    }
    return _native_members(members)


def _load_statistics_module():
    import statistics as s

    def _stat(fn, v, name, nonempty=True):
        nums = _nums(v, name, nonempty=nonempty)
        try:
            return fn(nums)
        except s.StatisticsError as e:
            raise EndError("%s：%s" % (name, e))

    members = {
        "mean": lambda v: _stat(s.mean, v, "mean"),
        "fmean": lambda v: _stat(s.fmean, v, "fmean"),
        "median": lambda v: _stat(s.median, v, "median"),
        "median_low": lambda v: _stat(s.median_low, v, "median_low"),
        "median_high": lambda v: _stat(s.median_high, v, "median_high"),
        "mode": lambda v: _stat(s.mode, v, "mode"),
        "multimode": lambda v: _stat(s.multimode, v, "multimode"),
        "variance": lambda v: _stat(s.variance, v, "variance"),
        "stdev": lambda v: _stat(s.stdev, v, "stdev"),
        "pvariance": lambda v: _stat(s.pvariance, v, "pvariance"),
        "pstdev": lambda v: _stat(s.pstdev, v, "pstdev"),
        "harmonic_mean": lambda v: _stat(s.harmonic_mean, v, "harmonic_mean"),
    }
    return _native_members(members)


def _load_random_module():
    def choice(lst):
        lst = _larg(lst, "choice")
        if not lst:
            raise EndError("choice 不能从空列表里选")
        return _random.choice(lst)

    def sample(lst, k):
        lst = _larg(lst, "sample")
        k = _iarg(k, "sample")
        if k < 0 or k > len(lst):
            raise EndError("sample 的个数超出范围")
        return _random.sample(lst, k)

    def randint(a, b):
        return _random.randint(_iarg(a, "randint"), _iarg(b, "randint"))

    def uniform(a, b):
        return _random.uniform(_narg(a, "uniform"), _narg(b, "uniform"))

    def gauss(mu, sigma):
        return _random.gauss(_narg(mu, "gauss"), _narg(sigma, "gauss"))

    members = {
        "seed": lambda n=None: (_random.seed(n) or None),
        "float": _random.random, "randint": randint, "uniform": uniform,
        "gauss": gauss, "choice": choice, "sample": sample,
        "shuffle": lambda lst: (lambda x: (_random.shuffle(x) or x))(_larg(lst, "shuffle")),
    }
    return _native_members(members)


def _register_native(name, loader):
    """注册原生模块，同时允许大写写法（math.end / Math.end 均可）。"""
    for key in (name, name.lower(), name.upper(), name.capitalize()):
        NATIVE_MODULES[key] = loader


for _modname, _loader in (
    ("math", _load_math_module), ("string", _load_string_module),
    ("list", _load_list_module), ("json", _load_json_module),
    ("time", _load_time_module), ("os", _load_os_module),
    ("statistics", _load_statistics_module), ("random", _load_random_module),
):
    _register_native(_modname, _loader)


# ---------- 原生模块：标准库第二批（67 个） ----------

def _varg(kind, v, fname):
    """按类型说明校验单个参数；kind 带问号表示可省略。"""
    if v is None:
        return None
    k = kind[:-1] if kind.endswith("?") else kind
    if k == "num":
        return _narg(v, fname)
    if k == "int":
        return _iarg(v, fname)
    if k == "str":
        return _sarg(v, fname)
    if k == "list":
        return _larg(v, fname)
    if k == "map":
        if not isinstance(v, dict):
            raise EndError("函数 %s 需要 map，但收到 %s" % (fname, type_name(v)))
        return v
    if k == "bool":
        if not isinstance(v, bool):
            raise EndError("函数 %s 需要 boolean，但收到 %s" % (fname, type_name(v)))
        return v
    return v


def _fn(name, pyfn, spec):
    """按 spec 构建带类型校验的 End 内置函数；spec 为 [(参数名, 类型), ...]，
    spec 为 None 表示变长参数（仅位置参数）。"""
    if spec is None:
        def call(*args, **kwargs):
            if kwargs:
                raise EndError("函数 %s 不接受关键字参数" % name)
            return pyfn(*args)
        call.__name__ = name
        return Builtin(name, call)
    req = [s[0] for s in spec if not s[1].endswith("?")]
    names = [s[0] for s in spec]

    def call(*args, **kwargs):
        if len(args) > len(spec):
            raise EndError("函数 %s 最多接受 %d 个参数，但收到 %d 个"
                           % (name, len(spec), len(args)))
        vals = {}
        for (an, _k), a in zip(spec, args):
            if an in vals:
                raise EndError("函数 %s 的参数 %r 重复了" % (name, an))
            vals[an] = a
        for k, v in kwargs.items():
            if k not in names:
                raise EndError("函数 %s 没有参数 %r" % (name, k))
            if k in vals:
                raise EndError("参数 %r 同时按位置和名字传入了" % k)
            vals[k] = v
        missing = [a for a in req if a not in vals]
        if missing:
            raise EndError("函数 %s 缺少参数 %s" % (name, "、".join(missing)))
        out = []
        for an, k in spec:
            if an in vals:
                out.append(_varg(k, vals[an], name))
            elif not k.endswith("?"):
                out.append(None)  # 必选参数理论已在 missing 拦截，兜底
            # 可选参数缺省时省略，让 Python 侧的默认值生效
        return pyfn(*out)
    call.__name__ = name
    return Builtin(name, call)


def _mod(table, consts=None):
    members = {n: _fn(n, *e) for n, e in table.items()}
    if consts:
        members.update(consts)
    return _native_members(members)


def _sortable(vals, fname):
    has_num = any(isinstance(x, (int, float)) and not isinstance(x, bool) for x in vals)
    has_str = any(isinstance(x, str) for x in vals)
    if has_num and has_str:
        raise EndError("函数 %s 不能混排数字和字符串" % fname)
    for x in vals:
        if isinstance(x, bool) or not isinstance(x, (int, float, str)):
            raise EndError("函数 %s 只支持数字或字符串列表" % fname)


def _load_re_module():
    import re as r

    def _rx(e):
        raise EndError("正则错误（%s）" % e)

    def m2map(m):
        if m is None:
            return None
        return {"matched": m.group(0), "groups": list(m.groups()),
                "start": m.start(), "end": m.end()}

    def match(pattern, text):
        try:
            return m2map(r.match(pattern, text))
        except r.error as e:
            _rx(e)

    def search(pattern, text):
        try:
            return m2map(r.search(pattern, text))
        except r.error as e:
            _rx(e)

    def fullmatch(pattern, text):
        try:
            return m2map(r.fullmatch(pattern, text))
        except r.error as e:
            _rx(e)

    def findall(pattern, text):
        try:
            return [x if isinstance(x, str) else list(x)
                    for x in r.findall(pattern, text)]
        except r.error as e:
            _rx(e)

    def sub(pattern, repl, text, count=0):
        try:
            return r.sub(pattern, repl, text, count=count)
        except r.error as e:
            _rx(e)

    def split(pattern, text, maxsplit=0):
        try:
            return r.split(pattern, text, maxsplit=maxsplit)
        except r.error as e:
            _rx(e)

    return _mod({
        "match": (match, [("pattern", "str"), ("text", "str")]),
        "search": (search, [("pattern", "str"), ("text", "str")]),
        "fullmatch": (fullmatch, [("pattern", "str"), ("text", "str")]),
        "findall": (findall, [("pattern", "str"), ("text", "str")]),
        "sub": (sub, [("pattern", "str"), ("repl", "str"), ("text", "str"), ("count", "int?")]),
        "split": (split, [("pattern", "str"), ("text", "str"), ("maxsplit", "int?")]),
        "escape": (r.escape, [("s", "str")]),
    })


def _load_datetime_module():
    import datetime as dtm

    def _base(ts):
        if ts is None:
            return dtm.datetime.now()
        return dtm.datetime.fromtimestamp(_narg(ts, "parts"))

    def parts(ts=None):
        t = _base(ts)
        return {"year": t.year, "month": t.month, "day": t.day,
                "hour": t.hour, "minute": t.minute, "second": t.second,
                "microsecond": t.microsecond, "weekday": t.isoweekday(),
                "timestamp": t.timestamp()}

    def iso(ts=None):
        return _base(ts).strftime("%Y-%m-%d %H:%M:%S")

    def _pdate(s, fname):
        try:
            return dtm.datetime.strptime(_sarg(s, fname), "%Y-%m-%d")
        except ValueError:
            raise EndError("%s：日期格式应为 YYYY-MM-DD，收到 %s" % (fname, s))

    def add_days(datestr, n):
        return (_pdate(datestr, "add_days") + dtm.timedelta(days=_iarg(n, "add_days"))).strftime("%Y-%m-%d")

    def diff_days(a, b):
        return (_pdate(b, "diff_days") - _pdate(a, "diff_days")).days

    def weekday(datestr):
        return _pdate(datestr, "weekday").isoweekday()

    def add(datestr, seconds=0, minutes=0, hours=0, days=0):
        t = _pdate(datestr, "add")
        t += dtm.timedelta(days=_iarg(days, "add"), hours=_iarg(hours, "add"),
                           minutes=_iarg(minutes, "add"), seconds=_iarg(seconds, "add"))
        return t.strftime("%Y-%m-%d %H:%M:%S")

    return _mod({
        "parts": (parts, [("ts", "num?")]),
        "iso": (iso, [("ts", "num?")]),
        "add_days": (add_days, [("date", "str"), ("n", "int")]),
        "diff_days": (diff_days, [("a", "str"), ("b", "str")]),
        "weekday": (weekday, [("date", "str")]),
        "add": (add, [("date", "str"), ("seconds", "int?"), ("minutes", "int?"),
                      ("hours", "int?"), ("days", "int?")]),
    })


def _load_collections_module():
    def _key(x):
        try:
            hash(x)
            return x
        except TypeError:
            return fmt(x)

    def counter(lst):
        out = {}
        for x in _larg(lst, "counter"):
            k = _key(x)
            out[k] = out.get(k, 0) + 1
        return out

    def most_common(lst, n=None):
        c = counter(lst)
        items = sorted(c.items(), key=lambda kv: kv[1], reverse=True)
        if n is not None:
            items = items[:_iarg(n, "most_common")]
        return [[k, v] for k, v in items]

    return _mod({
        "counter": (counter, [("lst", "list")]),
        "most_common": (most_common, [("lst", "list"), ("n", "int?")]),
    })


def _load_itertools_module():
    import itertools as it

    def product(*seqs):
        seqs = [_larg(s, "product") for s in seqs]
        return [list(t) for t in it.product(*seqs)]

    def permutations(seq, r=None):
        n = len(seq) if r is None else _iarg(r, "permutations")
        return [list(t) for t in it.permutations(_larg(seq, "permutations"), n)]

    def combinations(seq, r):
        return [list(t) for t in it.combinations(_larg(seq, "combinations"), _iarg(r, "combinations"))]

    def chain(*seqs):
        out = []
        for s in seqs:
            out.extend(_larg(s, "chain"))
        return out

    def accumulate(seq):
        total = 0
        out = []
        for x in _nums(seq, "accumulate"):
            total += x
            out.append(total)
        return out

    def repeat(item, n):
        n = _iarg(n, "repeat")
        if n < 0:
            raise EndError("repeat 的次数不能是负数")
        return [item] * n

    def islice(seq, start=0, stop=None, step=1):
        seq = _larg(seq, "islice")
        s = _iarg(start, "islice")
        e = None if stop is None else _iarg(stop, "islice")
        st = _iarg(step, "islice")
        if st <= 0:
            raise EndError("islice 的步长必须大于 0")
        return list(it.islice(seq, s, e, st))

    def pairwise(seq):
        seq = _larg(seq, "pairwise")
        return [[a, b] for a, b in zip(seq, seq[1:])]

    def zip_longest(*seqs, fill=None):
        seqs = [_larg(s, "zip_longest") for s in seqs]
        if not seqs:
            return []
        mx = max(len(s) for s in seqs)
        out = []
        for i in range(mx):
            out.append([(s[i] if i < len(s) else fill) for s in seqs])
        return out

    return _mod({
        "product": (product, None),
        "permutations": (permutations, [("seq", "list"), ("r", "int?")]),
        "combinations": (combinations, [("seq", "list"), ("r", "int")]),
        "chain": (chain, None),
        "accumulate": (accumulate, [("seq", "list")]),
        "repeat": (repeat, [("item", "any"), ("n", "int")]),
        "islice": (islice, [("seq", "list"), ("start", "int?"), ("stop", "int?"), ("step", "int?")]),
        "pairwise": (pairwise, [("seq", "list")]),
        "zip_longest": (zip_longest, None),
    })


def _load_secrets_module():
    import secrets as sc

    def choice(lst):
        lst = _larg(lst, "choice")
        if not lst:
            raise EndError("choice 不能从空列表里选")
        return sc.choice(lst)

    def randbelow(n):
        n = _iarg(n, "randbelow")
        if n <= 0:
            raise EndError("randbelow 需要正整数")
        return sc.randbelow(n)

    return _mod({
        "token_hex": (lambda n=16: sc.token_hex(_iarg(n, "token_hex")), [("n", "int?")]),
        "token_url": (lambda n=16: sc.token_urlsafe(_iarg(n, "token_url")), [("n", "int?")]),
        "randbelow": (randbelow, [("n", "int")]),
        "choice": (choice, [("lst", "list")]),
        "compare": (lambda a, b: sc.compare_digest(str(a), str(b)), [("a", "any"), ("b", "any")]),
    })


def _load_hashlib_module():
    import hashlib as hl

    def digest(text, algo="sha256"):
        try:
            return hl.new(_sarg(algo, "digest"),
                          _sarg(text, "digest").encode("utf-8")).hexdigest()
        except ValueError:
            raise EndError("digest：未知算法 %r（可用：%s）"
                           % (algo, ", ".join(sorted(hl.algorithms_available))))

    def digest_file(path, algo="sha256"):
        h = None
        try:
            h = hl.new(_sarg(algo, "digest_file"))
            with open(_sarg(path, "digest_file"), "rb") as f:
                for chunk in iter(lambda: f.read(65536), b""):
                    h.update(chunk)
        except ValueError:
            raise EndError("digest_file：未知算法 %r" % algo)
        except OSError as e:
            raise EndError("digest_file：%s" % e)
        return h.hexdigest()

    return _mod({
        "digest": (digest, [("text", "str"), ("algo", "str?")]),
        "digest_file": (digest_file, [("path", "str"), ("algo", "str?")]),
    }, {"algorithms": sorted(hl.algorithms_guaranteed)})


def _load_base64_module():
    import base64 as b64

    def encode(s):
        return b64.b64encode(_sarg(s, "encode").encode("utf-8")).decode("ascii")

    def decode(s):
        try:
            return b64.b64decode(_sarg(s, "decode")).decode("utf-8")
        except Exception:
            raise EndError("decode：不是有效的 base64 文本")

    def url_encode(s):
        return b64.urlsafe_b64encode(_sarg(s, "url_encode").encode("utf-8")).decode("ascii")

    def url_decode(s):
        try:
            return b64.urlsafe_b64decode(_sarg(s, "url_decode")).decode("utf-8")
        except Exception:
            raise EndError("url_decode：不是有效的 base64url 文本")

    def b32_encode(s):
        return b64.b32encode(_sarg(s, "b32_encode").encode("utf-8")).decode("ascii")

    def b32_decode(s):
        try:
            return b64.b32decode(_sarg(s, "b32_decode")).decode("utf-8")
        except Exception:
            raise EndError("b32_decode：不是有效的 base32 文本")

    return _mod({
        "encode": (encode, [("s", "str")]),
        "decode": (decode, [("s", "str")]),
        "url_encode": (url_encode, [("s", "str")]),
        "url_decode": (url_decode, [("s", "str")]),
        "b32_encode": (b32_encode, [("s", "str")]),
        "b32_decode": (b32_decode, [("s", "str")]),
    })


def _load_hex_module():
    def hex_encode(s):
        return _sarg(s, "hex_encode").encode("utf-8").hex()

    def hex_decode(s):
        try:
            return bytes.fromhex(_sarg(s, "hex_decode")).decode("utf-8")
        except ValueError:
            raise EndError("hex_decode：不是有效的十六进制文本")

    def to_hex(n):
        n = _iarg(n, "to_hex")
        if n < 0:
            raise EndError("to_hex 不接受负数")
        return hex(n)

    def from_hex(s):
        try:
            return int(_sarg(s, "from_hex"), 16)
        except ValueError:
            raise EndError("from_hex：不是有效的十六进制文本")

    def to_bin(n):
        n = _iarg(n, "to_bin")
        if n < 0:
            raise EndError("to_bin 不接受负数")
        return bin(n)

    def from_bin(s):
        try:
            return int(_sarg(s, "from_bin"), 2)
        except ValueError:
            raise EndError("from_bin：不是有效的二进制文本")

    def b36_encode(n):
        n = _iarg(n, "b36_encode")
        if n < 0:
            raise EndError("b36_encode 不接受负数")
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"
        out = ""
        while True:
            out = digits[n % 36] + out
            n //= 36
            if n == 0:
                return out or "0"

    def b36_decode(s):
        try:
            return int(_sarg(s, "b36_decode"), 36)
        except ValueError:
            raise EndError("b36_decode：不是有效的 36 进制文本")

    return _mod({
        "hex_encode": (hex_encode, [("s", "str")]),
        "hex_decode": (hex_decode, [("s", "str")]),
        "to_hex": (to_hex, [("n", "int")]),
        "from_hex": (from_hex, [("s", "str")]),
        "to_bin": (to_bin, [("n", "int")]),
        "from_bin": (from_bin, [("s", "str")]),
        "b36_encode": (b36_encode, [("n", "int")]),
        "b36_decode": (b36_decode, [("s", "str")]),
    })


def _load_uuid_module():
    import uuid as uu

    def parse(s):
        try:
            d = uu.UUID(_sarg(s, "parse"))
        except (ValueError, AttributeError, TypeError):
            raise EndError("parse：不是有效的 UUID")
        return {"version": d.version, "hex": d.hex, "urn": d.urn}

    def is_valid(s):
        try:
            uu.UUID(_sarg(s, "is_valid"))
            return True
        except (ValueError, AttributeError, TypeError):
            return False

    return _mod({
        "new4": (lambda: str(uu.uuid4()), []),
        "parse": (parse, [("s", "str")]),
        "is_valid": (is_valid, [("s", "str")]),
    }, {"nil": "00000000-0000-0000-0000-000000000000"})


def _load_zlib_module():
    import zlib as zl
    import base64 as b64

    def compress(text):
        return b64.b64encode(zl.compress(_sarg(text, "compress").encode("utf-8"))).decode("ascii")

    def decompress(s):
        try:
            return zl.decompress(b64.b64decode(_sarg(s, "decompress"))).decode("utf-8")
        except Exception:
            raise EndError("decompress：数据无效（应传 compress 返回的文本）")

    return _mod({
        "compress": (compress, [("text", "str")]),
        "decompress": (decompress, [("s", "str")]),
        "crc32": (lambda s: zl.crc32(_sarg(s, "crc32").encode("utf-8")), [("s", "str")]),
        "adler32": (lambda s: zl.adler32(_sarg(s, "adler32").encode("utf-8")), [("s", "str")]),
    })


def _load_csv_module():
    import csv as c
    import io as _io

    def rows(text):
        return list(c.reader(_io.StringIO(_sarg(text, "rows"))))

    def parse(text):
        rs = rows(text)
        if not rs:
            return []
        head = rs[0]
        return [dict(zip(head, r)) for r in rs[1:]]

    def _cell(v):
        return "" if v is None else (v if isinstance(v, str) else fmt(v))

    def dumps(table):
        table = _larg(table, "dumps")
        if not table:
            return ""
        head = list(table[0].keys())
        buf = _io.StringIO()
        w = c.writer(buf)
        w.writerow(head)
        for row in table:
            if not isinstance(row, dict):
                raise EndError("dumps：每行都需要是 map")
            w.writerow([_cell(row.get(k)) for k in head])
        return buf.getvalue()

    def write(path, table):
        try:
            with open(_sarg(path, "write"), "w", newline="", encoding="utf-8") as f:
                f.write(dumps(table))
        except OSError as e:
            raise EndError("write：%s" % e)
        return True

    def read(path):
        try:
            with open(_sarg(path, "read"), "r", encoding="utf-8") as f:
                return parse(f.read())
        except OSError as e:
            raise EndError("read：%s" % e)

    return _mod({
        "rows": (rows, [("text", "str")]),
        "parse": (parse, [("text", "str")]),
        "dumps": (dumps, [("table", "list")]),
        "write": (write, [("path", "str"), ("table", "list")]),
        "read": (read, [("path", "str")]),
    })


def _load_textwrap_module():
    import textwrap as tw

    return _mod({
        "wrap": (lambda s, width=70: tw.wrap(_sarg(s, "wrap"), width=_iarg(width, "wrap")),
                 [("s", "str"), ("width", "int?")]),
        "fill": (lambda s, width=70: tw.fill(_sarg(s, "fill"), width=_iarg(width, "fill")),
                 [("s", "str"), ("width", "int?")]),
        "shorten": (lambda s, width=70: tw.shorten(_sarg(s, "shorten"), width=_iarg(width, "shorten"),
                                                   placeholder="..."),
                    [("s", "str"), ("width", "int?")]),
        "dedent": (lambda s: tw.dedent(_sarg(s, "dedent")), [("s", "str")]),
        "indent": (lambda s, prefix="    ": tw.indent(_sarg(s, "indent"), _sarg(prefix, "indent")),
                   [("s", "str"), ("prefix", "str?")]),
    })


def _load_difflib_module():
    import difflib as dl

    def close_matches(word, possibilities, n=3, cutoff=0.6):
        return dl.get_close_matches(_sarg(word, "close_matches"),
                                    [_sarg(p, "close_matches") for p in _larg(possibilities, "close_matches")],
                                    n=_iarg(n, "close_matches"), cutoff=_narg(cutoff, "close_matches"))

    return _mod({
        "ratio": (lambda a, b: dl.SequenceMatcher(None, _sarg(a, "ratio"), _sarg(b, "ratio")).ratio(),
                  [("a", "str"), ("b", "str")]),
        "close_matches": (close_matches, [("word", "str"), ("possibilities", "list"),
                                          ("n", "int?"), ("cutoff", "num?")]),
    })


def _load_unicodedata_module():
    import unicodedata as ud

    def name_(ch):
        ch = _sarg(ch, "name")
        if len(ch) != 1:
            raise EndError("name 需要单个字符")
        try:
            return ud.name(ch)
        except ValueError:
            raise EndError("name：字符 %r 没有正式名称" % ch)

    def category(ch):
        ch = _sarg(ch, "category")
        if len(ch) != 1:
            raise EndError("category 需要单个字符")
        return ud.category(ch)

    def normalize(form, s):
        return ud.normalize(_sarg(form, "normalize"), _sarg(s, "normalize"))

    def eaw(ch):
        ch = _sarg(ch, "east_asian_width")
        if len(ch) != 1:
            raise EndError("east_asian_width 需要单个字符")
        return ud.east_asian_width(ch)

    return _mod({
        "name": (name_, [("ch", "str")]),
        "category": (category, [("ch", "str")]),
        "normalize": (normalize, [("form", "str"), ("s", "str")]),
        "east_asian_width": (eaw, [("ch", "str")]),
    })


def _load_calendar_module():
    import calendar as cal

    def days_in_month(y, m):
        y, m = _iarg(y, "days_in_month"), _iarg(m, "days_in_month")
        if not 1 <= m <= 12:
            raise EndError("days_in_month：月份应在 1~12")
        return cal.monthrange(y, m)[1]

    def weekday(y, m, d):
        return cal.weekday(_iarg(y, "weekday"), _iarg(m, "weekday"), _iarg(d, "weekday")) + 1

    def month_name(m):
        m = _iarg(m, "month_name")
        if not 1 <= m <= 12:
            raise EndError("month_name：月份应在 1~12")
        return cal.month_name[m]

    def month_matrix(y, m):
        y, m = _iarg(y, "month_matrix"), _iarg(m, "month_matrix")
        if not 1 <= m <= 12:
            raise EndError("month_matrix：月份应在 1~12")
        return cal.monthcalendar(y, m)

    return _mod({
        "is_leap": (lambda y: cal.isleap(_iarg(y, "is_leap")), [("y", "int")]),
        "days_in_month": (days_in_month, [("y", "int"), ("m", "int")]),
        "weekday": (weekday, [("y", "int"), ("m", "int"), ("d", "int")]),
        "month_name": (month_name, [("m", "int")]),
        "month_matrix": (month_matrix, [("y", "int"), ("m", "int")]),
    }, {"months": list(cal.month_name[1:]), "weekdays": list(cal.day_name)})


def _load_path_module():
    import os as o

    def walk(root):
        root = _sarg(root, "walk")
        if not o.path.isdir(root):
            raise EndError("walk：%s 不是目录" % root)
        files = []
        for dirpath, _dirs, names in o.walk(root):
            for n in names:
                files.append(o.path.join(dirpath, n))
        return sorted(files)

    return _mod({
        "home": (lambda: o.path.expanduser("~"), []),
        "expanduser": (lambda p: o.path.expanduser(_sarg(p, "expanduser")), [("p", "str")]),
        "parent": (lambda p: o.path.dirname(_sarg(p, "parent")), [("p", "str")]),
        "stem": (lambda p: o.path.basename(o.path.splitext(_sarg(p, "stem"))[0]), [("p", "str")]),
        "suffix": (lambda p: o.path.splitext(_sarg(p, "suffix"))[1], [("p", "str")]),
        "walk": (walk, [("root", "str")]),
        "absolute": (lambda p: o.path.abspath(_sarg(p, "absolute")), [("p", "str")]),
        "is_absolute": (lambda p: o.path.isabs(_sarg(p, "is_absolute")), [("p", "str")]),
        "normalize": (lambda p: o.path.normpath(_sarg(p, "normalize")), [("p", "str")]),
    })


def _load_shutil_module():
    import shutil as sh

    def copy(src, dst):
        try:
            return sh.copy(_sarg(src, "copy"), _sarg(dst, "copy"))
        except OSError as e:
            raise EndError("copy：%s" % e)

    def move(src, dst):
        try:
            return sh.move(_sarg(src, "move"), _sarg(dst, "move"))
        except OSError as e:
            raise EndError("move：%s" % e)

    def disk_usage(path):
        try:
            t, u, fr = sh.disk_usage(_sarg(path, "disk_usage"))
        except OSError as e:
            raise EndError("disk_usage：%s" % e)
        return {"total": t, "used": u, "free": fr}

    return _mod({
        "copy": (copy, [("src", "str"), ("dst", "str")]),
        "move": (move, [("src", "str"), ("dst", "str")]),
        "disk_usage": (disk_usage, [("path", "str")]),
        "which": (lambda cmd: (sh.which(_sarg(cmd, "which")) or None), [("cmd", "str")]),
    })


def _load_tempfile_module():
    import tempfile as tf

    def tmp_file():
        f = tf.NamedTemporaryFile(delete=False)
        f.close()
        return f.name

    return _mod({
        "tmp_file": (tmp_file, []),
        "tmp_dir": (lambda: tf.mkdtemp(), []),
    }, {"dir": tf.gettempdir()})


def _load_glob_module():
    import glob as g
    return _mod({
        "find": (lambda pattern: sorted(g.glob(_sarg(pattern, "find"))), [("pattern", "str")]),
    })


def _load_fnmatch_module():
    import fnmatch as fm
    return _mod({
        "match": (lambda name, pattern: fm.fnmatch(_sarg(name, "match"), _sarg(pattern, "match")),
                  [("name", "str"), ("pattern", "str")]),
    })


def _load_heapq_module():
    import heapq as hq

    def nlargest(n, lst):
        vals = _larg(lst, "nlargest")[:]
        _sortable(vals, "nlargest")
        return hq.nlargest(_iarg(n, "nlargest"), vals)

    def nsmallest(n, lst):
        vals = _larg(lst, "nsmallest")[:]
        _sortable(vals, "nsmallest")
        return hq.nsmallest(_iarg(n, "nsmallest"), vals)

    return _mod({
        "nlargest": (nlargest, [("n", "int"), ("lst", "list")]),
        "nsmallest": (nsmallest, [("n", "int"), ("lst", "list")]),
    })


def _load_bisect_module():
    import bisect as bs

    def find(lst, x):
        vals = _nums(lst, "find")
        return bs.bisect_left(vals, _narg(x, "find"))

    def insert(lst, x):
        lst = _larg(lst, "insert")
        _sortable(lst, "insert")
        bs.insort(lst, _narg(x, "insert"))
        return lst

    return _mod({
        "find": (find, [("lst", "list"), ("x", "num")]),
        "insert": (insert, [("lst", "list"), ("x", "num")]),
    })


def _load_copy_module():
    import copy as cp

    def deepcopy(v):
        try:
            return cp.deepcopy(v)
        except Exception:
            raise EndError("deepcopy：该类型不支持深拷贝")

    return _mod({
        "deepcopy": (deepcopy, [("v", "any")]),
        "shallow": (lambda v: cp.copy(v) if isinstance(v, (list, dict)) else v, [("v", "any")]),
    })


def _load_sys_module():
    import sys as s

    def exit_(code=0):
        raise SystemExit(_iarg(code, "exit"))

    return _mod({
        "exit": (exit_, [("code", "int?")]),
    }, {
        "argv": [str(a) for a in s.argv[1:]],
        "platform": s.platform,
        "version": s.version,
        "maxsize": s.maxsize,
        "executable": s.executable or "",
        "prefix": s.prefix or "",
    })


def _load_platform_module():
    import platform as p
    return _mod({
        "system": (p.system, []),
        "release": (p.release, []),
        "machine": (p.machine, []),
        "node": (p.node, []),
        "processor": (p.processor, []),
        "python_version": (p.python_version, []),
    })


def _load_socket_module():
    import socket as sk

    def lookup(host):
        try:
            return sk.gethostbyname(_sarg(host, "lookup"))
        except OSError as e:
            raise EndError("lookup：域名解析失败（%s）" % e)

    return _mod({
        "hostname": (sk.gethostname, []),
        "lookup": (lookup, [("host", "str")]),
    })


def _load_url_module():
    import urllib.parse as up
    import urllib.request as ureq

    def encode_query(m):
        if not isinstance(m, dict):
            raise EndError("encode_query 需要 map，但收到 %s" % type_name(m))
        return up.urlencode({str(k): str(v) for k, v in m.items()})

    def parse_query(s):
        parsed = up.parse_qs(_sarg(s, "parse_query"), keep_blank_values=True)
        return {k: (v[0] if len(v) == 1 else v) for k, v in parsed.items()}

    def open_text(url, timeout=10):
        url = _sarg(url, "open_text")
        if not (url.startswith("http://") or url.startswith("https://")):
            raise EndError("open_text：只支持 http/https 地址")
        try:
            with ureq.urlopen(url, timeout=_narg(timeout, "open_text")) as resp:
                return resp.read().decode("utf-8", "replace")
        except OSError as e:
            raise EndError("open_text：请求失败（%s）" % e)

    return _mod({
        "quote": (lambda s, safe="": up.quote(_sarg(s, "quote"), safe=_sarg(safe, "quote")),
                  [("s", "str"), ("safe", "str?")]),
        "unquote": (lambda s: up.unquote(_sarg(s, "unquote")), [("s", "str")]),
        "encode_query": (encode_query, [("m", "map")]),
        "parse_query": (parse_query, [("s", "str")]),
        "open_text": (open_text, [("url", "str"), ("timeout", "num?")]),
        "join": (lambda base, path: up.urljoin(_sarg(base, "join"), _sarg(path, "join")),
                 [("base", "str"), ("path", "str")]),
    })


def _load_xml_module():
    import xml.etree.ElementTree as ET

    def _node(el):
        return {"tag": el.tag, "attrs": dict(el.attrib),
                "text": (el.text or "").strip(),
                "children": [_node(c) for c in el]}

    def parse(text):
        try:
            return _node(ET.fromstring(_sarg(text, "parse")))
        except ET.ParseError as e:
            raise EndError("parse：XML 格式错误（%s）" % e)

    def parse_file(path):
        try:
            return _node(ET.parse(_sarg(path, "parse_file")).getroot())
        except ET.ParseError as e:
            raise EndError("parse_file：XML 格式错误（%s）" % e)
        except OSError as e:
            raise EndError("parse_file：%s" % e)

    return _mod({
        "parse": (parse, [("text", "str")]),
        "parse_file": (parse_file, [("path", "str")]),
    })


def _load_html_module():
    import html as h
    return _mod({
        "escape": (lambda s: h.escape(_sarg(s, "escape")), [("s", "str")]),
        "unescape": (lambda s: h.unescape(_sarg(s, "unescape")), [("s", "str")]),
    })


def _load_ipaddress_module():
    import ipaddress as ip

    def parse(s):
        try:
            a = ip.ip_address(_sarg(s, "parse"))
        except ValueError:
            raise EndError("parse：不是有效的 IP 地址")
        return {"address": str(a), "version": a.version,
                "is_private": a.is_private, "is_loopback": a.is_loopback,
                "is_multicast": a.is_multicast, "is_global": a.is_global}

    def is_valid(s):
        try:
            ip.ip_address(_sarg(s, "is_valid"))
            return True
        except ValueError:
            return False

    return _mod({
        "parse": (parse, [("s", "str")]),
        "is_valid": (is_valid, [("s", "str")]),
    })


class EndDB:
    """sqlite 连接对象：db.exec(...) / db.query(...) / db.close()。"""
    __slots__ = ("conn", "path", "methods")

    def __init__(self, conn, path):
        self.conn = conn
        self.path = path
        self.methods = {
            "exec": Builtin("exec", self._exec),
            "query": Builtin("query", self._query),
            "close": Builtin("close", self._close),
        }

    def _exec(self, sql, *params):
        try:
            cur = self.conn.execute(str(sql), params)
            self.conn.commit()
            return cur.rowcount if cur.rowcount >= 0 else True
        except Exception as e:
            raise EndError("exec：%s" % e)

    def _query(self, sql, *params):
        try:
            cur = self.conn.execute(str(sql), params)
            cols = [d[0] for d in cur.description] if cur.description else []
            rows = [dict(zip(cols, row)) for row in cur.fetchall()]
            self.conn.commit()
            return rows
        except Exception as e:
            raise EndError("query：%s" % e)

    def _close(self):
        self.conn.close()
        return True


def _load_sqlite_module():
    import sqlite3 as sq

    def connect(path):
        try:
            return EndDB(sq.connect(_sarg(path, "connect")), _sarg(path, "connect"))
        except Exception as e:
            raise EndError("connect：%s" % e)

    return _mod({"connect": (connect, [("path", "str")])})


def _load_zipfile_module():
    import zipfile as zf
    import os as o

    def list_(path):
        try:
            with zf.ZipFile(_sarg(path, "list")) as z:
                return z.namelist()
        except (OSError, zf.BadZipFile) as e:
            raise EndError("list：%s" % e)

    def add(zippath, file):
        zp, fp = _sarg(zippath, "add"), _sarg(file, "add")
        if not o.path.isfile(fp):
            raise EndError("add：找不到文件 %s" % fp)
        mode = "a" if o.path.isfile(zp) else "w"
        try:
            with zf.ZipFile(zp, mode) as z:
                z.write(fp, arcname=o.path.basename(fp))
                return z.namelist()
        except (OSError, zf.BadZipFile) as e:
            raise EndError("add：%s" % e)

    def extract_all(zippath, dest):
        try:
            with zf.ZipFile(_sarg(zippath, "extract_all")) as z:
                z.extractall(_sarg(dest, "extract_all"))
        except (OSError, zf.BadZipFile) as e:
            raise EndError("extract_all：%s" % e)
        return True

    return _mod({
        "list": (list_, [("path", "str")]),
        "add": (add, [("zippath", "str"), ("file", "str")]),
        "extract_all": (extract_all, [("zippath", "str"), ("dest", "str")]),
    })


def _load_process_module():
    import subprocess as sp

    def run(cmd, args=None, timeout=30):
        shell = isinstance(cmd, str) and args is None
        if isinstance(cmd, list):
            parts = [str(x) for x in cmd]
        elif args is not None:
            parts = [str(cmd)] + [str(a) for a in _larg(args, "run")]
        else:
            parts = str(cmd)
        try:
            p = sp.run(parts, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=_narg(timeout, "run"), shell=shell)
        except sp.TimeoutExpired:
            raise EndError("run：命令超时（%s 秒）" % timeout)
        except OSError as e:
            raise EndError("run：%s" % e)
        return {"code": p.returncode, "stdout": p.stdout, "stderr": p.stderr,
                "ok": p.returncode == 0}

    return _mod({
        "run": (run, [("cmd", "any"), ("args", "list?"), ("timeout", "num?")]),
    })


_LOG_STATE = {"file": None}


def _load_log_module():
    import datetime as dtm

    def set_file(path):
        _LOG_STATE["file"] = _sarg(path, "set_file")
        return True

    def _write(level, msg):
        ts = dtm.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = "[%s %s] %s" % (level.upper(), ts, msg if isinstance(msg, str) else fmt(msg))
        if _LOG_STATE["file"]:
            try:
                with open(_LOG_STATE["file"], "a", encoding="utf-8") as f:
                    f.write(line + "\n")
            except OSError as e:
                raise EndError("log：%s" % e)
        sys.stdout.write(line + "\n")
        return None

    return _mod({
        "set_file": (set_file, [("path", "str")]),
        "clear_file": (lambda: (_LOG_STATE.__setitem__("file", None) or True), []),
        "info": (lambda msg: _write("info", msg), [("msg", "any")]),
        "warn": (lambda msg: _write("warn", msg), [("msg", "any")]),
        "error": (lambda msg: _write("error", msg), [("msg", "any")]),
        "debug": (lambda msg: _write("debug", msg), [("msg", "any")]),
    })


def _load_colorsys_module():
    import colorsys as cs

    def hsv_to_rgb(h, s, v):
        h, s, v = _narg(h, "hsv_to_rgb"), _narg(s, "hsv_to_rgb"), _narg(v, "hsv_to_rgb")
        r, g, b = cs.hsv_to_rgb(h % 1, min(max(s, 0), 1), min(max(v, 0), 1))
        return [round(r * 255), round(g * 255), round(b * 255)]

    def rgb_to_hsv(r, g, b):
        r, g, b = (_narg(x, "rgb_to_hsv") / 255 for x in (r, g, b))
        return list(cs.rgb_to_hsv(r, g, b))

    def hls_to_rgb(h, l, s):
        h, l, s = _narg(h, "hls_to_rgb"), _narg(l, "hls_to_rgb"), _narg(s, "hls_to_rgb")
        r, g, b = cs.hls_to_rgb(h % 1, min(max(l, 0), 1), min(max(s, 0), 1))
        return [round(r * 255), round(g * 255), round(b * 255)]

    def rgb_to_hls(r, g, b):
        r, g, b = (_narg(x, "rgb_to_hls") / 255 for x in (r, g, b))
        return list(cs.rgb_to_hls(r, g, b))

    return _mod({
        "hsv_to_rgb": (hsv_to_rgb, [("h", "num"), ("s", "num"), ("v", "num")]),
        "rgb_to_hsv": (rgb_to_hsv, [("r", "num"), ("g", "num"), ("b", "num")]),
        "hls_to_rgb": (hls_to_rgb, [("h", "num"), ("l", "num"), ("s", "num")]),
        "rgb_to_hls": (rgb_to_hls, [("r", "num"), ("g", "num"), ("b", "num")]),
    })


def _load_webbrowser_module():
    import webbrowser as wb
    return _mod({
        "open": (lambda url: wb.open(_sarg(url, "open")), [("url", "str")]),
    })


def _load_units_module():
    _LEN = {"mm": 0.001, "cm": 0.01, "m": 1, "km": 1000, "in": 0.0254, "inch": 0.0254,
            "ft": 0.3048, "mile": 1609.344, "mi": 1609.344}
    _WGT = {"mg": 0.001, "g": 1, "kg": 1000, "t": 1e6, "lb": 453.59237, "oz": 28.349523125}
    _DATA = {"b": 1, "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3, "tb": 1024 ** 4}

    def _to_c(v, u):
        if u == "c":
            return v
        if u == "f":
            return (v - 32) * 5 / 9
        if u == "k":
            return v - 273.15
        return None

    def _from_c(c, u):
        if u == "c":
            return c
        if u == "f":
            return c * 9 / 5 + 32
        if u == "k":
            return c + 273.15
        return None

    def convert(value, frm, to):
        value = _narg(value, "convert")
        frm = _sarg(frm, "convert").strip().lower()
        to = _sarg(to, "convert").strip().lower()
        for table in (_LEN, _WGT, _DATA):
            if frm in table and to in table:
                return value * table[frm] / table[to]
        c = _to_c(value, frm)
        if c is not None:
            out = _from_c(c, to)
            if out is not None:
                return out
        raise EndError("convert：无法从 %r 换算到 %r（支持长度 mm cm m km in ft mile、"
                       "重量 mg g kg t lb oz、温度 c f k、数据 b kb mb gb tb）" % (frm, to))

    return _mod({"convert": (convert, [("value", "num"), ("frm", "str"), ("to", "str")])})


def _load_roman_module():
    _ROMAN = [("M", 1000), ("CM", 900), ("D", 500), ("CD", 400), ("C", 100),
              ("XC", 90), ("L", 50), ("XL", 40), ("X", 10), ("IX", 9),
              ("V", 5), ("IV", 4), ("I", 1)]

    def to_roman(n):
        n = _iarg(n, "to_roman")
        if not 1 <= n <= 3999:
            raise EndError("to_roman：只支持 1~3999")
        out = ""
        for sym, val in _ROMAN:
            while n >= val:
                out += sym
                n -= val
        return out

    def from_roman(s):
        s = _sarg(s, "from_roman").upper()
        vals = dict(_ROMAN)
        total, i = 0, 0
        while i < len(s):
            if i + 1 < len(s) and s[i:i + 2] in vals:
                total += vals[s[i:i + 2]]
                i += 2
            elif s[i] in vals:
                total += vals[s[i]]
                i += 1
            else:
                raise EndError("from_roman：不是有效的罗马数字")
        return total

    return _mod({
        "to_roman": (to_roman, [("n", "int")]),
        "from_roman": (from_roman, [("s", "str")]),
    })


def _load_slug_module():
    import re as r

    def slugify(s, sep="-"):
        sep = _sarg(sep, "slugify")
        text = _sarg(s, "slugify").lower()
        text = r.sub(r"[^a-z0-9]+", sep, text)
        return text.strip(sep) if sep else text

    return _mod({"slugify": (slugify, [("s", "str"), ("sep", "str?")])})


def _load_humanize_module():
    def bytes_(n):
        n = _narg(n, "bytes")
        if n < 0:
            raise EndError("bytes 不接受负数")
        units = ["B", "KB", "MB", "GB", "TB", "PB"]
        size = float(n)
        for i, u in enumerate(units):
            if size < 1024 or i == len(units) - 1:
                if u == "B":
                    return "%d B" % int(size)
                return "%.1f %s" % (size, u)
            size /= 1024

    def comma(n):
        n = _iarg(n, "comma")
        return "{:,}".format(n)

    def ordinal(n):
        n = _iarg(n, "ordinal")
        if 10 <= n % 100 <= 20:
            suf = "th"
        else:
            suf = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        return "%d%s" % (n, suf)

    def percent(part, total, digits=1):
        part, total = _narg(part, "percent"), _narg(total, "percent")
        if total == 0:
            raise EndError("percent：总数不能为 0")
        return "%.*f%%" % (_iarg(digits, "percent"), part / total * 100)

    return _mod({
        "bytes": (bytes_, [("n", "num")]),
        "comma": (comma, [("n", "int")]),
        "ordinal": (ordinal, [("n", "int")]),
        "percent": (percent, [("part", "num"), ("total", "num"), ("digits", "int?")]),
    })


_CN_LOW = "零一二三四五六七八九"
_CN_UP = "零壹贰叁肆伍陆柒捌玖"


def _section_cn(n, digits, units, strip_one_ten=False):
    out = []
    zero_pending = False
    started = False
    for pos in (3, 2, 1, 0):
        d = (n // 10 ** pos) % 10
        if d == 0:
            if started:
                zero_pending = True
        else:
            if zero_pending:
                out.append(digits[0])
                zero_pending = False
            if strip_one_ten and pos == 1 and d == 1 and not out:
                out.append(units[1])
            else:
                out.append(digits[d])
                if pos:
                    out.append(units[pos])
            started = True
    return "".join(out)


def _int_to_cn(n, digits, units, groups, strip_one_ten):
    if n == 0:
        return digits[0]
    gs = []
    while n > 0:
        gs.append(n % 10000)
        n //= 10000
    if len(gs) > len(groups):
        raise EndError("数值超出可转换范围")
    parts = []
    last = None
    for gi in range(len(gs) - 1, -1, -1):
        g = gs[gi]
        if g == 0:
            continue
        prefix = ""
        if last is not None:
            if gi < last - 1 or (gi == last - 1 and g < 1000):
                prefix = digits[0]
        parts.append(prefix + _section_cn(g, digits, units, strip_one_ten) + groups[gi])
        last = gi
    text = "".join(parts)
    return text.rstrip(digits[0]) or digits[0]


def _load_chinese_module():
    def to_cn(n):
        return _int_to_cn(_iarg(n, "to_cn"), _CN_LOW, ["", "十", "百", "千"],
                          ["", "万", "亿", "万亿"], True)

    def to_cn_upper(n):
        return _int_to_cn(_iarg(n, "to_cn_upper"), _CN_UP, ["", "拾", "佰", "仟"],
                          ["", "万", "亿", "万亿"], False)

    def money(x):
        x = _narg(x, "money")
        if x < 0:
            raise EndError("money 不接受负数")
        fen = int(round(x * 100))
        yuan, rest = divmod(fen, 100)
        jiao, fenn = divmod(rest, 10)
        if yuan == 0 and jiao == 0 and fenn == 0:
            return "零元整"
        parts = []
        if yuan > 0:
            parts.append(_int_to_cn(yuan, _CN_UP, ["", "拾", "佰", "仟"],
                                    ["", "万", "亿", "万亿"], False) + "元")
        if jiao == 0 and fenn == 0:
            parts.append("整")
        else:
            if jiao > 0:
                parts.append(_CN_UP[jiao] + "角")
            elif yuan > 0 and fenn > 0:
                parts.append("零")
            if fenn > 0:
                parts.append(_CN_UP[fenn] + "分")
        return "".join(parts)

    return _mod({
        "to_cn": (to_cn, [("n", "int")]),
        "to_cn_upper": (to_cn_upper, [("n", "int")]),
        "money": (money, [("x", "num")]),
    })


def _load_validate_module():
    import re as r

    def phone(s):
        return bool(r.fullmatch(r"1[3-9]\d{9}", _sarg(s, "phone")))

    def email(s):
        return bool(r.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
                                _sarg(s, "email")))

    def luhn(s):
        s = _sarg(s, "luhn")
        if not s.isdigit() or len(s) < 2:
            return False
        total = 0
        for i, ch in enumerate(reversed(s)):
            d = int(ch)
            if i % 2 == 1:
                d *= 2
                if d > 9:
                    d -= 9
            total += d
        return total % 10 == 0

    def idcard(s):
        s = _sarg(s, "idcard").upper()
        if not r.fullmatch(r"\d{17}[\dX]", s):
            return False
        weights = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
        codes = "10X98765432"
        total = sum(int(s[i]) * weights[i] for i in range(17))
        return codes[total % 11] == s[17]

    return _mod({
        "phone": (phone, [("s", "str")]),
        "email": (email, [("s", "str")]),
        "luhn": (luhn, [("s", "str")]),
        "idcard": (idcard, [("s", "str")]),
    })


def _load_lorem_module():
    import random as rnd
    _WORDS = ("lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod "
              "tempor incididunt ut labore et dolore magna aliqua enim ad minim veniam "
              "quis nostrud exercitation ullamco laboris nisi aliquip ex ea commodo").split()

    def sentence():
        n = rnd.randint(8, 14)
        ws = rnd.choices(_WORDS, k=n)
        s = " ".join(ws)
        return s[0].upper() + s[1:] + "."

    def sentences(n):
        n = _iarg(n, "sentences")
        if n < 0:
            raise EndError("sentences 的数量不能是负数")
        return " ".join(sentence() for _ in range(n))

    def paragraph(n=3):
        return sentences(_iarg(n, "paragraph"))

    return _mod({
        "sentence": (lambda: sentence(), []),
        "sentences": (sentences, [("n", "int")]),
        "paragraph": (paragraph, [("n", "int?")]),
    })


def _load_fake_module():
    import random as rnd
    _EN_FIRST = ["James", "Mary", "John", "Linda", "Mike", "Sarah", "David", "Emma"]
    _EN_LAST = ["Smith", "Johnson", "Brown", "Taylor", "Clark", "Lewis", "Walker", "Hall"]
    _CN_SUR = ["王", "李", "张", "刘", "陈", "杨", "赵", "黄", "周", "吴"]
    _CN_GIVEN = ["伟", "芳", "娜", "敏", "静", "磊", "军", "洋", "勇", "艳"]

    def name(locale="en"):
        locale = _sarg(locale, "name").lower()
        if locale in ("cn", "zh", "china"):
            return rnd.choice(_CN_SUR) + rnd.choice(_CN_GIVEN)
        if locale in ("en", "us", "english"):
            return "%s %s" % (rnd.choice(_EN_FIRST), rnd.choice(_EN_LAST))
        raise EndError("name：locale 只支持 en / cn")

    return _mod({
        "name": (name, [("locale", "str?")]),
        "email": (lambda: "%s.%s%d@example.com" % (rnd.choice(_EN_FIRST).lower(),
                                                   rnd.choice(_EN_LAST).lower(),
                                                   rnd.randint(1, 999)), []),
        "phone": (lambda: "1%09d" % rnd.randint(300000000, 999999999), []),
        "ipv4": (lambda: "%d.%d.%d.%d" % tuple(rnd.randint(1, 254) for _ in range(4)), []),
    })


def _load_markdown_module():
    import re as r
    import html as h

    def _inline(s):
        s = h.escape(s, quote=False)
        s = r.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        s = r.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
        s = r.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
        s = r.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
        return s

    def to_html(text):
        lines = _sarg(text, "to_html").replace("\r\n", "\n").replace("\r", "\n").split("\n")
        out = []
        para = []
        code = None
        code_lines = []
        list_tag = None
        list_items = []

        def flush_para():
            if para:
                out.append("<p>%s</p>" % _inline(" ".join(para)))
                para.clear()

        def flush_list():
            nonlocal list_tag
            if list_tag:
                out.append("<%s>%s</%s>" % (list_tag, "".join(list_items), list_tag))
                list_tag = None
                list_items.clear()

        for line in lines:
            stripped = line.strip()
            if code is not None:
                if stripped.startswith("```"):
                    out.append("<pre><code>%s</code></pre>" % h.escape("\n".join(code_lines)))
                    code = None
                    code_lines = []
                else:
                    code_lines.append(line)
                continue
            if stripped.startswith("```"):
                flush_para()
                flush_list()
                code = True
                continue
            m = r.match(r"(#{1,6})\s+(.*)", stripped)
            if m:
                flush_para()
                flush_list()
                out.append("<h%d>%s</h%d>" % (len(m.group(1)), _inline(m.group(2)), len(m.group(1))))
                continue
            m = r.match(r"[-*+]\s+(.*)", stripped)
            if m:
                flush_para()
                if list_tag != "ul":
                    flush_list()
                    list_tag = "ul"
                list_items.append("<li>%s</li>" % _inline(m.group(1)))
                continue
            m = r.match(r"\d+\.\s+(.*)", stripped)
            if m:
                flush_para()
                if list_tag != "ol":
                    flush_list()
                    list_tag = "ol"
                list_items.append("<li>%s</li>" % _inline(m.group(1)))
                continue
            if stripped.startswith(">"):
                flush_para()
                flush_list()
                out.append("<blockquote>%s</blockquote>" % _inline(stripped.lstrip("> ").strip()))
                continue
            if r.fullmatch(r"(-{3,}|\*{3,})", stripped):
                flush_para()
                flush_list()
                out.append("<hr>")
                continue
            if stripped == "":
                flush_para()
                flush_list()
                continue
            flush_list()
            para.append(stripped)
        if code is not None:
            out.append("<pre><code>%s</code></pre>" % h.escape("\n".join(code_lines)))
        flush_para()
        flush_list()
        return "\n".join(out)

    return _mod({"to_html": (to_html, [("text", "str")])})


def _load_cipher_module():
    def caesar(s, n):
        n = _iarg(n, "caesar") % 26
        out = []
        for ch in _sarg(s, "caesar"):
            if "a" <= ch <= "z":
                out.append(chr((ord(ch) - 97 + n) % 26 + 97))
            elif "A" <= ch <= "Z":
                out.append(chr((ord(ch) - 65 + n) % 26 + 65))
            else:
                out.append(ch)
        return "".join(out)

    def rot13(s):
        return caesar(s, 13)

    def vigenere(s, key, decode=False):
        key = _sarg(key, "vigenere").lower()
        if not key.isalpha():
            raise EndError("vigenere：密钥只能是字母")
        shifts = [ord(c) - 97 for c in key]
        out = []
        i = 0
        for ch in _sarg(s, "vigenere"):
            if "a" <= ch <= "z":
                k = shifts[i % len(shifts)] * (-1 if decode else 1)
                out.append(chr((ord(ch) - 97 + k) % 26 + 97))
                i += 1
            elif "A" <= ch <= "Z":
                k = shifts[i % len(shifts)] * (-1 if decode else 1)
                out.append(chr((ord(ch) - 65 + k) % 26 + 65))
                i += 1
            else:
                out.append(ch)
        return "".join(out)

    return _mod({
        "caesar": (caesar, [("s", "str"), ("n", "int")]),
        "rot13": (rot13, [("s", "str")]),
        "vigenere": (vigenere, [("s", "str"), ("key", "str"), ("decode", "bool?")]),
    })


_MORSE = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.",
    "G": "--.", "H": "....", "I": "..", "J": ".---", "K": "-.-", "L": ".-..",
    "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.",
    "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-",
    "Y": "-.--", "Z": "--..", "0": "-----", "1": ".----", "2": "..---",
    "3": "...--", "4": "....-", "5": ".....", "6": "-....", "7": "--...",
    "8": "---..", "9": "----.", ".": ".-.-.-", ",": "--..--", "?": "..--..",
    "!": "-.-.--", "/": "-..-.", "@": ".--.-.", "-": "-....-",
}


def _load_morse_module():
    rev = {v: k for k, v in _MORSE.items()}

    def encode(s):
        words = []
        for w in _sarg(s, "encode").upper().split():
            letters = []
            for ch in w:
                if ch not in _MORSE:
                    raise EndError("encode：无法编码字符 %r" % ch)
                letters.append(_MORSE[ch])
            words.append(" ".join(letters))
        return " / ".join(words)

    def decode(s):
        words = []
        for w in _sarg(s, "decode").split("/"):
            letters = []
            for code in w.split():
                if code not in rev:
                    raise EndError("decode：无法解码码字 %r" % code)
                letters.append(rev[code])
            words.append("".join(letters))
        return " ".join(words)

    return _mod({
        "encode": (encode, [("s", "str")]),
        "decode": (decode, [("s", "str")]),
    })


def _load_config_module():
    import configparser as cpr
    import io as _io

    def parse(text):
        c = cpr.ConfigParser()
        c.optionxform = str
        try:
            c.read_string(_sarg(text, "parse"))
        except cpr.Error as e:
            raise EndError("parse：INI 格式错误（%s）" % e)
        out = {}
        if c.defaults():
            out["DEFAULT"] = dict(c.defaults())
        for sec in c.sections():
            out[sec] = dict(c.items(sec))
        return out

    def write(m):
        if not isinstance(m, dict):
            raise EndError("write 需要 map，但收到 %s" % type_name(m))
        c = cpr.ConfigParser()
        c.optionxform = str
        for sec, kv in m.items():
            if not isinstance(kv, dict):
                raise EndError("write：每个 section 的值都需要是 map")
            c[sec if sec != "DEFAULT" else cpr.DEFAULTSECT] = {str(k): str(v) for k, v in kv.items()}
        buf = _io.StringIO()
        c.write(buf)
        return buf.getvalue()

    return _mod({
        "parse": (parse, [("text", "str")]),
        "write": (write, [("m", "map")]),
    })


def _load_dotenv_module():
    def _parse_text(text):
        out = {}
        for line in _sarg(text, "parse").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]
            out[k] = v
        return out

    def load(path):
        try:
            with open(_sarg(path, "load"), "r", encoding="utf-8") as f:
                return _parse_text(f.read())
        except OSError as e:
            raise EndError("load：%s" % e)

    return _mod({
        "parse": (_parse_text, [("text", "str")]),
        "load": (load, [("path", "str")]),
    })


def _load_toml_module():
    import tomllib as tl
    import datetime as dtm

    def _san(v):
        if isinstance(v, dict):
            return {k: _san(x) for k, x in v.items()}
        if isinstance(v, list):
            return [_san(x) for x in v]
        if isinstance(v, (dtm.datetime, dtm.date, dtm.time)):
            return v.isoformat()
        return v

    def parse(text):
        try:
            return _san(tl.loads(_sarg(text, "parse")))
        except tl.TOMLDecodeError as e:
            raise EndError("parse：TOML 格式错误（%s）" % e)

    def load(path):
        try:
            with open(_sarg(path, "load"), "rb") as f:
                return _san(tl.load(f))
        except OSError as e:
            raise EndError("load：%s" % e)
        except tl.TOMLDecodeError as e:
            raise EndError("load：TOML 格式错误（%s）" % e)

    return _mod({
        "parse": (parse, [("text", "str")]),
        "load": (load, [("path", "str")]),
    })


def _load_chart_module():
    def bar(values, labels=None, width=40, char="█"):
        vals = _nums(values, "bar", nonempty=True)
        width = _iarg(width, "bar")
        if width <= 0:
            raise EndError("bar 的宽度必须大于 0")
        mx = max(abs(v) for v in vals) or 1
        if labels is not None:
            labels = _larg(labels, "bar")
            if len(labels) != len(vals):
                raise EndError("bar：标签数量与数据数量不一致")
            lw = max(len(str(x)) for x in labels)
        else:
            lw = 0
        lines = []
        for i, v in enumerate(vals):
            filled = int(round(abs(v) / mx * width))
            lab = ("%*s " % (lw, labels[i])) if labels is not None else ""
            lines.append("%s|%s %s" % (lab, _sarg(char, "bar") * filled, fmt(v)))
        return "\n".join(lines)

    def sparkline(values):
        vals = _nums(values, "sparkline", nonempty=True)
        blocks = "▁▂▃▄▅▆▇█"
        lo, hi = min(vals), max(vals)
        if hi == lo:
            return blocks[0] * len(vals)
        return "".join(blocks[int((v - lo) / (hi - lo) * (len(blocks) - 1))] for v in vals)

    return _mod({
        "bar": (bar, [("values", "list"), ("labels", "list?"), ("width", "int?"), ("char", "str?")]),
        "sparkline": (sparkline, [("values", "list")]),
    })


def _disp_width(s):
    import unicodedata as ud
    return sum(2 if ud.east_asian_width(ch) in "FW" else 1 for ch in s)


def _pad_cell(s, width, align):
    gap = width - _disp_width(s)
    if gap <= 0:
        return s
    if align == "right":
        return " " * gap + s
    if align == "center":
        left = gap // 2
        return " " * left + s + " " * (gap - left)
    return s + " " * gap


def _load_table_module():
    def make(headers, rows, align=None):
        headers = [_sarg(h, "make") for h in _larg(headers, "make")]
        rows = _larg(rows, "make")
        if align is None:
            aligns = ["left"] * len(headers)
        else:
            aligns = _larg(align, "make")
            if len(aligns) != len(headers):
                raise EndError("make：对齐方式数量与列数不一致")
        cells = [[fmt(v) for v in (_larg(row, "make") if isinstance(row, list) else [])] for row in rows]
        for row in cells:
            if len(row) != len(headers):
                raise EndError("make：每行的列数需要与表头一致")
        ncol = len(headers)
        widths = [_disp_width(headers[i]) for i in range(ncol)]
        for row in cells:
            for i in range(ncol):
                widths[i] = max(widths[i], _disp_width(row[i]))

        def sep():
            return "+" + "+".join("-" * (w + 2) for w in widths) + "+"

        def line(vals):
            parts = []
            for i in range(ncol):
                parts.append(" " + _pad_cell(vals[i], widths[i], aligns[i]) + " ")
            return "|" + "|".join(parts) + "|"

        out = [sep(), line(headers), sep()]
        for row in cells:
            out.append(line(row))
        out.append(sep())
        return "\n".join(out)

    return _mod({"make": (make, [("headers", "list"), ("rows", "list"), ("align", "list?")])})


def _load_progress_module():
    def bar(frac, width=30, fill="█", empty="░"):
        frac = _narg(frac, "bar")
        width = _iarg(width, "bar")
        if width <= 0:
            raise EndError("bar 的宽度必须大于 0")
        frac = min(max(frac, 0), 1)
        filled = int(round(frac * width))
        return "[%s%s] %d%%" % (_sarg(fill, "bar") * filled,
                                _sarg(empty, "bar") * (width - filled),
                                int(frac * 100))

    return _mod({"bar": (bar, [("frac", "num"), ("width", "int?"), ("fill", "str?"), ("empty", "str?")])})


def _load_dice_module():
    import random as rnd
    import re as r

    def roll(spec="1d6"):
        m = r.fullmatch(r"(\d+)d(\d+)([+-]\d+)?", _sarg(spec, "roll").lower().replace(" ", ""))
        if not m:
            raise EndError("roll：骰子格式应为 XdY[±Z]，如 2d6+1")
        count, sides, mod = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
        if count < 1 or count > 1000 or sides < 2:
            raise EndError("roll：骰子数量应在 1~1000，面数至少为 2")
        rolls = [rnd.randint(1, sides) for _ in range(count)]
        return sum(rolls) + mod

    def d(n):
        n = _iarg(n, "d")
        if n < 1:
            raise EndError("d 至少要 1 面")
        return rnd.randint(1, n)

    return _mod({
        "roll": (roll, [("spec", "str?")]),
        "d": (d, [("n", "int")]),
        "coin": (lambda: rnd.choice(["正面", "反面"]), []),
    })


def _load_cards_module():
    import random as rnd

    def deck(jokers=False):
        ranks = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
        suits = ["♠", "♥", "♦", "♣"]
        cards = [r + s for s in suits for r in ranks]
        if truthy(jokers):
            cards += ["小王", "大王"]
        rnd.shuffle(cards)
        return cards

    def deal(d, n):
        d = _larg(d, "deal")
        n = _iarg(n, "deal")
        if n < 0 or n > len(d):
            raise EndError("deal：数量超出牌数")
        return [d[:n], d[n:]]

    return _mod({
        "deck": (deck, [("jokers", "bool?")]),
        "deal": (deal, [("d", "list"), ("n", "int")]),
    })


def _load_bit_module():
    return _mod({
        "band": (lambda a, b: _iarg(a, "band") & _iarg(b, "band"), [("a", "int"), ("b", "int")]),
        "bor": (lambda a, b: _iarg(a, "bor") | _iarg(b, "bor"), [("a", "int"), ("b", "int")]),
        "bxor": (lambda a, b: _iarg(a, "bxor") ^ _iarg(b, "bxor"), [("a", "int"), ("b", "int")]),
        "bnot": (lambda a: ~_iarg(a, "bnot"), [("a", "int")]),
        "shl": (lambda a, n: _iarg(a, "shl") << _iarg(n, "shl"), [("a", "int"), ("n", "int")]),
        "shr": (lambda a, n: _iarg(a, "shr") >> _iarg(n, "shr"), [("a", "int"), ("n", "int")]),
        "popcount": (lambda a: bin(_iarg(a, "popcount")).count("1"), [("a", "int")]),
        "bit_length": (lambda a: _iarg(a, "bit_length").bit_length(), [("a", "int")]),
    })


def _load_matrix_module():
    import math as m

    def _mat(v, fname):
        v = _larg(v, fname)
        cols = None
        for row in v:
            row = _larg(row, fname)
            if cols is None:
                cols = len(row)
            elif len(row) != cols:
                raise EndError("函数 %s：矩阵每行的列数需要一致" % fname)
            for x in row:
                _narg(x, fname)
        if cols == 0:
            raise EndError("函数 %s：矩阵不能为空" % fname)
        return v

    def add(a, b):
        a, b = _mat(a, "add"), _mat(b, "add")
        if len(a) != len(b) or len(a[0]) != len(b[0]):
            raise EndError("add：两个矩阵的尺寸需要一致")
        return [[x + y for x, y in zip(ra, rb)] for ra, rb in zip(a, b)]

    def sub(a, b):
        a, b = _mat(a, "sub"), _mat(b, "sub")
        if len(a) != len(b) or len(a[0]) != len(b[0]):
            raise EndError("sub：两个矩阵的尺寸需要一致")
        return [[x - y for x, y in zip(ra, rb)] for ra, rb in zip(a, b)]

    def scale(a, k):
        k = _narg(k, "scale")
        return [[x * k for x in row] for row in _mat(a, "scale")]

    def mul(a, b):
        a, b = _mat(a, "mul"), _mat(b, "mul")
        if len(a[0]) != len(b):
            raise EndError("mul：左矩阵的列数需要等于右矩阵的行数")
        return [[sum(x * y for x, y in zip(ra, cb)) for cb in zip(*b)] for ra in a]

    def transpose(a):
        return [list(col) for col in zip(*_mat(a, "transpose"))]

    def identity(n):
        n = _iarg(n, "identity")
        if n <= 0:
            raise EndError("identity 的尺寸必须是正整数")
        return [[1 if i == j else 0 for j in range(n)] for i in range(n)]

    def det(a):
        a = _mat(a, "det")
        if len(a) != len(a[0]):
            raise EndError("det：只支持方阵")
        if len(a) == 2:
            return a[0][0] * a[1][1] - a[0][1] * a[1][0]
        if len(a) == 3:
            return (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1])
                    - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
                    + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
        raise EndError("det：只支持 2x2 与 3x3 矩阵")

    return _mod({
        "add": (add, [("a", "list"), ("b", "list")]),
        "sub": (sub, [("a", "list"), ("b", "list")]),
        "scale": (scale, [("a", "list"), ("k", "num")]),
        "mul": (mul, [("a", "list"), ("b", "list")]),
        "transpose": (transpose, [("a", "list")]),
        "identity": (identity, [("n", "int")]),
        "det": (det, [("a", "list")]),
    })


def _load_vector_module():
    import math as m

    def _vec(v, fname):
        v = _larg(v, fname)
        if len(v) not in (2, 3):
            raise EndError("函数 %s：向量长度只能是 2 或 3" % fname)
        return [_narg(x, fname) for x in v]

    def _same(a, b, fname):
        a, b = _vec(a, fname), _vec(b, fname)
        if len(a) != len(b):
            raise EndError("函数 %s：两个向量的维度需要一致" % fname)
        return a, b

    def add(a, b):
        a, b = _same(a, b, "add")
        return [x + y for x, y in zip(a, b)]

    def sub(a, b):
        a, b = _same(a, b, "sub")
        return [x - y for x, y in zip(a, b)]

    def scale(v, k):
        k = _narg(k, "scale")
        return [x * k for x in _vec(v, "scale")]

    def dot(a, b):
        a, b = _same(a, b, "dot")
        return sum(x * y for x, y in zip(a, b))

    def cross(a, b):
        a, b = _vec(a, "cross"), _vec(b, "cross")
        if len(a) != 3 or len(b) != 3:
            raise EndError("cross：只支持三维向量")
        return [a[1] * b[2] - a[2] * b[1],
                a[2] * b[0] - a[0] * b[2],
                a[0] * b[1] - a[1] * b[0]]

    def length(v):
        v = _vec(v, "length")
        return m.sqrt(sum(x * x for x in v))

    def normalize(v):
        v = _vec(v, "normalize")
        n = m.sqrt(sum(x * x for x in v))
        if n == 0:
            raise EndError("normalize：零向量无法归一化")
        return [x / n for x in v]

    def angle(a, b):
        a, b = _same(a, b, "angle")
        na = m.sqrt(sum(x * x for x in a))
        nb = m.sqrt(sum(x * x for x in b))
        if na == 0 or nb == 0:
            raise EndError("angle：零向量没有方向")
        cosv = sum(x * y for x, y in zip(a, b)) / (na * nb)
        return m.degrees(m.acos(min(max(cosv, -1), 1)))

    return _mod({
        "add": (add, [("a", "list"), ("b", "list")]),
        "sub": (sub, [("a", "list"), ("b", "list")]),
        "scale": (scale, [("v", "list"), ("k", "num")]),
        "dot": (dot, [("a", "list"), ("b", "list")]),
        "cross": (cross, [("a", "list"), ("b", "list")]),
        "length": (length, [("v", "list")]),
        "normalize": (normalize, [("v", "list")]),
        "angle": (angle, [("a", "list"), ("b", "list")]),
    })


def _load_shapes_module():
    import math as m

    def _positive(v, fname):
        v = _narg(v, fname)
        if v <= 0:
            raise EndError("函数 %s 的参数必须是正数" % fname)
        return v

    def heron(a, b, c):
        a, b, c = (_positive(x, "heron") for x in (a, b, c))
        s = (a + b + c) / 2
        area2 = s * (s - a) * (s - b) * (s - c)
        if area2 <= 0:
            raise EndError("heron：这三条边构不成三角形")
        return m.sqrt(area2)

    return _mod({
        "circle_area": (lambda r: m.pi * _positive(r, "circle_area") ** 2, [("r", "num")]),
        "circle_circumference": (lambda r: 2 * m.pi * _positive(r, "circle_circumference"), [("r", "num")]),
        "rect_area": (lambda w, h: _positive(w, "rect_area") * _positive(h, "rect_area"),
                      [("w", "num"), ("h", "num")]),
        "triangle_area": (lambda b, h: _positive(b, "triangle_area") * _positive(h, "triangle_area") / 2,
                          [("b", "num"), ("h", "num")]),
        "heron": (heron, [("a", "num"), ("b", "num"), ("c", "num")]),
        "sphere_volume": (lambda r: 4 / 3 * m.pi * _positive(r, "sphere_volume") ** 3, [("r", "num")]),
    })


def _load_primes_module():
    import math as m

    def is_prime(n):
        n = _iarg(n, "is_prime")
        if n < 2:
            return False
        if n < 4:
            return True
        if n % 2 == 0:
            return False
        for i in range(3, int(m.isqrt(n)) + 1, 2):
            if n % i == 0:
                return False
        return True

    def factorize(n):
        n = _iarg(n, "factorize")
        if n <= 0:
            raise EndError("factorize 需要正整数")
        out = []
        d = 2
        while d * d <= n:
            while n % d == 0:
                out.append(d)
                n //= d
            d += 1 if d == 2 else 2
        if n > 1:
            out.append(n)
        return out

    def primes_below(n):
        n = _iarg(n, "primes_below")
        if n < 0:
            raise EndError("primes_below 不接受负数")
        sieve = [True] * max(n, 2)
        sieve[0] = sieve[1] = False
        for i in range(2, int(m.isqrt(n)) + 1):
            if sieve[i]:
                sieve[i * i::i] = [False] * len(sieve[i * i::i])
        return [i for i, ok in enumerate(sieve) if ok]

    def nth_prime(i):
        i = _iarg(i, "nth_prime")
        if i < 1:
            raise EndError("nth_prime 从 1 开始计数")
        found = 0
        n = 1
        while True:
            n += 1
            if is_prime(n):
                found += 1
                if found == i:
                    return n

    return _mod({
        "is_prime": (is_prime, [("n", "int")]),
        "factorize": (factorize, [("n", "int")]),
        "primes_below": (primes_below, [("n", "int")]),
        "nth_prime": (nth_prime, [("i", "int")]),
    })


def _load_fuzzy_module():
    def levenshtein(a, b):
        a, b = _sarg(a, "levenshtein"), _sarg(b, "levenshtein")
        if len(a) < len(b):
            a, b = b, a
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a):
            cur = [i + 1]
            for j, cbv in enumerate(b):
                cur.append(min(prev[j + 1] + 1, cur[j] + 1,
                               prev[j] + (ca != cbv)))
            prev = cur
        return prev[-1]

    def similarity(a, b):
        a, b = _sarg(a, "similarity"), _sarg(b, "similarity")
        mx = max(len(a), len(b))
        if mx == 0:
            return 1.0
        return 1 - levenshtein(a, b) / mx

    def soundex(s):
        s = _sarg(s, "soundex").upper()
        codes = "01230120022455012623010202"
        first = ""
        digits = []
        for ch in s:
            if not ch.isalpha():
                continue
            if not first:
                first = ch
                continue
            c = codes[ord(ch) - 65]
            if c != "0" and (not digits or digits[-1] != c):
                digits.append(c)
        return (first + "".join(digits) + "000")[:4]

    return _mod({
        "levenshtein": (levenshtein, [("a", "str"), ("b", "str")]),
        "similarity": (similarity, [("a", "str"), ("b", "str")]),
        "soundex": (soundex, [("s", "str")]),
    })


def _load_physics_module():
    import math as m
    C = 299792458.0
    return _mod({
        "kinetic": (lambda mass, v: 0.5 * _narg(mass, "kinetic") * _narg(v, "kinetic") ** 2,
                    [("mass", "num"), ("v", "num")]),
        "potential": (lambda mass, h, g=9.8: _narg(mass, "potential") * _narg(g, "potential") * _narg(h, "potential"),
                      [("mass", "num"), ("h", "num"), ("g", "num?")]),
        "force": (lambda mass, a: _narg(mass, "force") * _narg(a, "force"),
                  [("mass", "num"), ("a", "num")]),
        "rest_energy": (lambda mass: _narg(mass, "rest_energy") * C ** 2, [("mass", "num")]),
        "momentum": (lambda mass, v: _narg(mass, "momentum") * _narg(v, "momentum"),
                     [("mass", "num"), ("v", "num")]),
    }, {"c": C, "g": 9.80665, "h_planck": 6.62607015e-34,
        "avogadro": 6.02214076e23, "electron_mass": 9.1093837015e-31})


def _load_strcase_module():
    import re as r

    def words(s):
        s = r.sub(r"([a-z0-9])([A-Z])", r"\1 \2", _sarg(s, "words"))
        return [w.lower() for w in r.findall(r"[A-Za-z0-9]+", s)]

    def snake(s):
        return "_".join(words(s))

    def kebab(s):
        return "-".join(words(s))

    def camel(s):
        ws = words(s)
        if not ws:
            return ""
        return ws[0] + "".join(w.capitalize() for w in ws[1:])

    def pascal(s):
        return "".join(w.capitalize() for w in words(s))

    return _mod({
        "words": (lambda s: words(s), [("s", "str")]),
        "snake": (snake, [("s", "str")]),
        "kebab": (kebab, [("s", "str")]),
        "camel": (camel, [("s", "str")]),
        "pascal": (pascal, [("s", "str")]),
    })


def _load_maps_module():
    def merge(*ms):
        out = {}
        for m in ms:
            if not isinstance(m, dict):
                raise EndError("merge 的每个参数都需要是 map")
            out.update(m)
        return out

    def pick(m, keys):
        if not isinstance(m, dict):
            raise EndError("pick 需要 map，但收到 %s" % type_name(m))
        return {k: m[k] for k in _larg(keys, "pick") if k in m}

    def omit(m, keys):
        if not isinstance(m, dict):
            raise EndError("omit 需要 map，但收到 %s" % type_name(m))
        keys = _larg(keys, "omit")
        return {k: v for k, v in m.items() if k not in keys}

    def invert(m):
        if not isinstance(m, dict):
            raise EndError("invert 需要 map，但收到 %s" % type_name(m))
        return {v: k for k, v in m.items()}

    def get(m, k, default=None):
        if not isinstance(m, dict):
            raise EndError("get 需要 map，但收到 %s" % type_name(m))
        return m.get(k, default)

    def set_default(m, k, v):
        if not isinstance(m, dict):
            raise EndError("set_default 需要 map，但收到 %s" % type_name(m))
        return m.setdefault(k, v)

    def from_pairs(pairs):
        out = {}
        for p in _larg(pairs, "from_pairs"):
            p = _larg(p, "from_pairs")
            if len(p) != 2:
                raise EndError("from_pairs：每一对都应是 [键, 值]")
            out[p[0]] = p[1]
        return out

    return _mod({
        "merge": (merge, None),
        "pick": (pick, [("m", "map"), ("keys", "list")]),
        "omit": (omit, [("m", "map"), ("keys", "list")]),
        "invert": (invert, [("m", "map")]),
        "get": (get, [("m", "map"), ("k", "any"), ("default", "any?")]),
        "set_default": (set_default, [("m", "map"), ("k", "any"), ("v", "any")]),
        "from_pairs": (from_pairs, [("pairs", "list")]),
    })


def _load_textstat_module():
    import re as r

    def _wordlist(s):
        s = _sarg(s, "words")
        en = r.findall(r"[A-Za-z0-9']+", s)
        cn = r.findall(r"[\u4e00-\u9fff]", s)
        return en + cn

    def words(s):
        return len(_wordlist(s))

    def sentences(s):
        parts = r.split(r"[.!?。！？]+", _sarg(s, "sentences"))
        return sum(1 for p in parts if p.strip())

    def chars(s):
        return len(r.sub(r"\s+", "", _sarg(s, "chars")))

    def reading_time(s, wpm=200):
        wpm = _iarg(wpm, "reading_time")
        if wpm <= 0:
            raise EndError("reading_time 的阅读速度需要是正数")
        return len(_wordlist(s)) / wpm

    def top_words(s, n=5):
        cnt = {}
        for w in (w.lower() for w in _wordlist(s)):
            cnt[w] = cnt.get(w, 0) + 1
        items = sorted(cnt.items(), key=lambda kv: kv[1], reverse=True)
        return [[k, v] for k, v in items[:_iarg(n, "top_words")]]

    return _mod({
        "words": (words, [("s", "str")]),
        "sentences": (sentences, [("s", "str")]),
        "chars": (chars, [("s", "str")]),
        "reading_time": (reading_time, [("s", "str"), ("wpm", "int?")]),
        "top_words": (top_words, [("s", "str"), ("n", "int?")]),
    })


def _load_password_module():
    import secrets as sc
    import string as pystr
    import random as rndmod

    def generate(length=16, upper=True, lower=True, digits=True, symbols=True):
        length = _iarg(length, "generate")
        if length < 4:
            raise EndError("generate：密码长度至少为 4")
        pools = []
        if truthy(upper):
            pools.append(pystr.ascii_uppercase)
        if truthy(lower):
            pools.append(pystr.ascii_lowercase)
        if truthy(digits):
            pools.append(pystr.digits)
        if truthy(symbols):
            pools.append("!@#$%^&*_-+=")
        if not pools:
            raise EndError("generate：至少启用一种字符集")
        all_chars = "".join(pools)
        pw = [sc.choice(p) for p in pools]
        pw += [sc.choice(all_chars) for _ in range(length - len(pw))]
        rndmod.SystemRandom().shuffle(pw)
        return "".join(pw)

    def strength(s):
        s = _sarg(s, "strength")
        score = 0
        if len(s) >= 8:
            score += 1
        if len(s) >= 12:
            score += 1
        classes = sum(bool(c) for c in (
            any(ch.islower() for ch in s),
            any(ch.isupper() for ch in s),
            any(ch.isdigit() for ch in s),
            any(not ch.isalnum() for ch in s),
        ))
        score += classes
        labels = ["很弱", "弱", "中", "强", "很强"]
        return {"score": min(score, 5), "label": labels[min(score, 4)]}

    return _mod({
        "generate": (generate, [("length", "int?"), ("upper", "bool?"), ("lower", "bool?"),
                                ("digits", "bool?"), ("symbols", "bool?")]),
        "strength": (strength, [("s", "str")]),
    })


def _load_shortid_module():
    import time as t
    import secrets as sc
    import string as pystr
    _ALPHA = pystr.ascii_letters + pystr.digits + "_-"

    def new(length=8):
        length = _iarg(length, "new")
        if length < 1:
            raise EndError("new：长度至少为 1")
        return "".join(sc.choice(_ALPHA) for _ in range(length))

    def time_id():
        return str(int(t.time() * 1000))

    return _mod({
        "new": (new, [("length", "int?")]),
        "time_id": (time_id, []),
    })


for _modname, _loader in (
    ("re", _load_re_module), ("datetime", _load_datetime_module),
    ("collections", _load_collections_module), ("itertools", _load_itertools_module),
    ("secrets", _load_secrets_module), ("hashlib", _load_hashlib_module),
    ("base64", _load_base64_module), ("hex", _load_hex_module),
    ("uuid", _load_uuid_module), ("zlib", _load_zlib_module),
    ("csv", _load_csv_module), ("textwrap", _load_textwrap_module),
    ("difflib", _load_difflib_module), ("unicodedata", _load_unicodedata_module),
    ("calendar", _load_calendar_module), ("path", _load_path_module),
    ("shutil", _load_shutil_module), ("tempfile", _load_tempfile_module),
    ("glob", _load_glob_module), ("fnmatch", _load_fnmatch_module),
    ("heapq", _load_heapq_module), ("bisect", _load_bisect_module),
    ("copy", _load_copy_module), ("sys", _load_sys_module),
    ("platform", _load_platform_module), ("socket", _load_socket_module),
    ("url", _load_url_module), ("xml", _load_xml_module),
    ("html", _load_html_module), ("ipaddress", _load_ipaddress_module),
    ("sqlite", _load_sqlite_module), ("zipfile", _load_zipfile_module),
    ("process", _load_process_module), ("log", _load_log_module),
    ("colorsys", _load_colorsys_module), ("webbrowser", _load_webbrowser_module),
    ("units", _load_units_module), ("roman", _load_roman_module),
    ("slug", _load_slug_module), ("humanize", _load_humanize_module),
    ("chinese", _load_chinese_module), ("validate", _load_validate_module),
    ("lorem", _load_lorem_module), ("fake", _load_fake_module),
    ("markdown", _load_markdown_module), ("cipher", _load_cipher_module),
    ("morse", _load_morse_module), ("config", _load_config_module),
    ("dotenv", _load_dotenv_module), ("toml", _load_toml_module),
    ("chart", _load_chart_module), ("table", _load_table_module),
    ("progress", _load_progress_module), ("dice", _load_dice_module),
    ("cards", _load_cards_module), ("bit", _load_bit_module),
    ("matrix", _load_matrix_module), ("vector", _load_vector_module),
    ("shapes", _load_shapes_module), ("primes", _load_primes_module),
    ("fuzzy", _load_fuzzy_module), ("physics", _load_physics_module),
    ("strcase", _load_strcase_module), ("maps", _load_maps_module),
    ("textstat", _load_textstat_module), ("password", _load_password_module),
    ("shortid", _load_shortid_module),
):
    _register_native(_modname, _loader)




# ---------- 原生模块：file（Import <file.end>） ----------

class EndFile:
    """文件句柄：file.open(path, mode) 返回；支持成员访问 f.write(...) / f.close() 等。"""
    __slots__ = ("f", "path", "mode", "methods")

    def __init__(self, f, path, mode):
        self.f = f
        self.path = path
        self.mode = mode
        self.methods = {}


def _load_file_module():
    def read(path):
        if isinstance(path, EndFile):
            if path.f.closed or "r" not in path.mode:
                raise EndError("read：文件只读句柄才能读（open 时用 \"r\" 模式）")
            return path.f.read()
        try:
            with open(str(path), "r", encoding="utf-8") as f:
                return f.read()
        except OSError as e:
            raise EndError("read：%s" % e)

    def write(path, text):
        if not isinstance(text, str):
            raise EndError("write 需要 string 内容，但收到 %s（可用 text() 转换）" % type_name(text))
        if isinstance(path, EndFile):
            if path.f.closed or "r" in path.mode:
                raise EndError("write：文件句柄已关闭或只读")
            path.f.write(text)
            return True
        try:
            with open(str(path), "w", encoding="utf-8") as f:
                f.write(text)
        except OSError as e:
            raise EndError("write：%s" % e)
        return True

    def append(path, text):
        if not isinstance(text, str):
            raise EndError("append 需要 string 内容，但收到 %s（可用 text() 转换）" % type_name(text))
        if isinstance(path, EndFile):
            if path.f.closed or "r" in path.mode:
                raise EndError("append：文件句柄已关闭或只读")
            path.f.write(text)
            return True
        try:
            with open(str(path), "a", encoding="utf-8") as f:
                f.write(text)
        except OSError as e:
            raise EndError("append：%s" % e)
        return True

    def open_(path, mode="r"):
        mode = str(mode)
        if mode not in ("r", "w", "a"):
            raise EndError("open 的 mode 只支持 \"r\" / \"w\" / \"a\"，收到 %r" % mode)
        try:
            fh = open(str(path), mode, encoding="utf-8")
        except OSError as e:
            raise EndError("open：%s" % e)
        ef = EndFile(fh, str(path), mode)
        ef.methods = {
            "read": Builtin("read", lambda: read(ef)),
            "write": Builtin("write", lambda t: write(ef, t)),
            "append": Builtin("append", lambda t: append(ef, t)),
            "lines": Builtin("lines", lambda: lines(ef)),
            "close": Builtin("close", lambda: close(ef)),
        }
        return ef

    def close(handle):
        if not isinstance(handle, EndFile):
            raise EndError("close 需要 file.open 返回的文件对象，但收到 %s" % type_name(handle))
        if not handle.f.closed:
            handle.f.close()
        return True

    def exists(path):
        import os
        return os.path.isfile(str(path))

    def lines(path):
        if isinstance(path, EndFile):
            if path.f.closed or "r" not in path.mode:
                raise EndError("lines：文件句柄已关闭或只读")
            return path.f.read().splitlines()
        return read(path).splitlines()

    members = {
        "read": read, "write": write, "append": append,
        "open": open_, "close": close,
        "exists": exists, "lines": lines,
    }
    for name, fn in members.items():
        members[name] = Builtin(name, fn)
    return members


NATIVE_MODULES["file"] = _load_file_module


# ============================================================
# 解释器
# ============================================================

class Interpreter:
    def __init__(self, base_dir=None, module_cache=None):
        self.base_dir = base_dir
        # 模块缓存：跨多次导入去重，同一文件只加载一次
        self.module_cache = module_cache if module_cache is not None else {}
        self.global_env = Env()
        self.install_builtins()

    # ---- 内置函数 ----
    def install_builtins(self):
        def need(cond, msg, line):
            if not cond:
                raise EndError(msg, line)

        def bi_print(*args, sep=" ", end="\n", file=None):
            """print：与 Python 一致。sep 分隔符、end 结尾符、file 目标文件。"""
            text = sep.join(fmt(a) for a in args)
            if file is None:
                sys.stdout.write(text + end)
            elif isinstance(file, EndFile):
                if file.f.closed or "r" in file.mode:
                    raise EndError("print 的 file 参数是只读或已关闭的文件句柄"
                                   "（用 file.open(path, \"w\") 或 \"a\" 打开）")
                file.f.write(text + end)
            elif isinstance(file, str):
                try:
                    with open(file, "a", encoding="utf-8") as fh:
                        fh.write(text + end)
                except OSError as e:
                    raise EndError("print file=%r：%s" % (file, e))
            else:
                raise EndError("print 的 file 参数应为文件对象或路径字符串，但收到 %s"
                               % type_name(file))
            return None

        def bi_attributes(v):
            """attributes：查询 [[...]] 声明标注，返回 map（无标注则空 map）。"""
            if isinstance(v, (Function, StructType)) and v.attributes:
                return dict(v.attributes)
            return {}

        def bi_input_from(prompt="", file=None, line=None):
            """input_from：从标准输入（带提示）或文件/句柄读一行；EOF 返回 ""。"""
            if file is not None:
                if isinstance(file, EndFile):
                    if "w" in file.mode or "a" in file.mode:
                        raise EndError("input_from 的 file 句柄必须是读模式（r）", line)
                    return file.f.readline().rstrip("\n")
                if isinstance(file, str):
                    try:
                        with open(file, "r", encoding="utf-8") as fh:
                            return fh.readline().rstrip("\n")
                    except OSError as e:
                        raise EndError("input_from file=%r：%s" % (file, e), line)
                raise EndError("input_from 的 file 参数应为文件对象或路径字符串", line)
            try:
                return input(str(prompt))
            except EOFError:
                return ""

        def bi_length(v, line=None):
            need(isinstance(v, (str, list, dict)), "length() 需要 string/list/map，但收到 %s" % type_name(v), line)
            return len(v)

        def bi_text(v):
            return fmt(v)

        def bi_number(v, line=None):
            if isinstance(v, bool):
                raise EndError("number() 不能转换布尔值", line)
            if isinstance(v, (int, float)):
                return v
            if isinstance(v, str):
                try:
                    return int(v)
                except ValueError:
                    try:
                        return float(v)
                    except ValueError:
                        return None  # 转换失败返回 nothing，让程序自己处理
            raise EndError("number() 不能转换 %s" % type_name(v), line)

        def bi_type(v):
            return type_name(v)

        def bi_push(lst, v, line=None):
            need(isinstance(lst, list), "push() 第一个参数需要 list，但收到 %s" % type_name(lst), line)
            lst.append(v)
            return lst

        def bi_pop(lst, line=None):
            need(isinstance(lst, list), "pop() 需要 list，但收到 %s" % type_name(lst), line)
            need(len(lst) > 0, "pop() 不能弹出空列表", line)
            return lst.pop()

        def bi_keys(m, line=None):
            need(isinstance(m, dict), "keys() 需要 map，但收到 %s" % type_name(m), line)
            return list(m.keys())

        def bi_values(m, line=None):
            need(isinstance(m, dict), "values() 需要 map，但收到 %s" % type_name(m), line)
            return list(m.values())

        def bi_has(m, k, line=None):
            need(isinstance(m, dict), "has() 第一个参数需要 map，但收到 %s" % type_name(m), line)
            return k in m

        def bi_remove(m, k, line=None):
            need(isinstance(m, dict), "remove() 第一个参数需要 map，但收到 %s" % type_name(m), line)
            return m.pop(k, None)

        def bi_range(a, b=None):
            if b is None:
                return list(range(int(a)))
            return list(range(int(a), int(b)))

        def bi_random(a, b=None):
            if b is None:
                return _random.randrange(int(a))
            return _random.randint(int(a), int(b))

        def bi_join(lst, sep, line=None):
            need(isinstance(lst, list) and isinstance(sep, str), "join(list, sep) 参数类型不对", line)
            return sep.join(fmt(x) for x in lst)

        def bi_split(s, sep, line=None):
            need(isinstance(s, str) and isinstance(sep, str), "split(s, sep) 参数类型不对", line)
            return s.split(sep)

        def bi_sum(lst, start=0, line=None):
            need(isinstance(lst, list), "sum() 需要 list，但收到 %s" % type_name(lst), line)
            try:
                return sum(lst, start)
            except TypeError:
                raise EndError("sum() 只能对数字列表求和", line)

        def bi_any(lst, line=None):
            need(isinstance(lst, list), "any() 需要 list，但收到 %s" % type_name(lst), line)
            return any(truthy(x) for x in lst)

        def bi_all(lst, line=None):
            need(isinstance(lst, list), "all() 需要 list，但收到 %s" % type_name(lst), line)
            return all(truthy(x) for x in lst)

        def bi_assert(cond, msg="断言失败", line=None):
            if not truthy(cond):
                raise EndError(str(msg), line)
            return None

        import math
        builtins = {
            "print": bi_print, "input_from": bi_input_from,
            "length": bi_length, "text": bi_text, "attributes": bi_attributes,
            "number": bi_number, "type": bi_type,
            "push": bi_push, "pop": bi_pop,
            "keys": bi_keys, "values": bi_values, "has": bi_has, "remove": bi_remove,
            "abs": abs, "floor": lambda x: num_check(x, "floor", None) and math.floor(x),
            "ceil": lambda x: num_check(x, "ceil", None) and math.ceil(x),
            "round": lambda x: num_check(x, "round", None) and round(x),
            "min": min, "max": max, "range": bi_range, "random": bi_random,
            "join": bi_join, "split": bi_split,
            "sum": bi_sum, "any": bi_any, "all": bi_all, "assert": bi_assert,
            "upper": lambda s: s.upper(), "lower": lambda s: s.lower(),
        }
        for name, fn in builtins.items():
            self.global_env.define(name, Builtin(name, fn))

    # ---- 执行 ----
    def run(self, program):
        self.exec_block(program, self.global_env)

    def exec_block(self, stmts, env):
        for stmt in stmts:
            self.exec_stmt(stmt, env)

    def exec_stmt(self, stmt, env):
        tag = stmt[0]

        if tag == "let":
            _, name, expr, line = stmt
            # let X = X 自引用：若该名字在任何作用域都未定义，先置 nothing
            if not env.has(name):
                env.define(name, None)
            env.define(name, self.eval(expr, env))
        elif tag == "assign":
            _, name, expr, line = stmt
            env.set(name, self.eval(expr, env), line)
        elif tag == "idx_assign":
            _, obj_e, idx_e, expr, line = stmt
            obj = self.eval(obj_e, env)
            idx = self.eval(idx_e, env)
            value = self.eval(expr, env)
            if isinstance(obj, list):
                if not isinstance(idx, int) or isinstance(idx, bool):
                    raise EndError("列表下标必须是整数，但收到 %s" % type_name(idx), line)
                if idx < 0 or idx >= len(obj):
                    raise EndError("列表下标 %d 越界（长度 %d）" % (idx, len(obj)), line)
                obj[idx] = value
            elif isinstance(obj, StructInstance):
                obj.set_field(idx, value)
            elif isinstance(obj, dict):
                obj[idx] = value
            else:
                raise EndError("%s 不支持下标赋值" % type_name(obj), line)
        elif tag == "expr":
            self.eval(stmt[1], env)
        elif tag == "attributed":
            _, attr_asts, inner, line = stmt
            attrs = {}
            for an, av in attr_asts:
                if an in attrs:
                    raise EndError("属性 %r 重复了" % an, line)
                attrs[an] = self.eval(av, env) if av is not None else True
            self.exec_stmt(inner, env)
            target = None
            if inner[0] in ("func", "structdef"):
                target = env.vars.get(inner[1])
            elif inner[0] == "let":
                v = env.vars.get(inner[1])
                if isinstance(v, (Function, StructType)):
                    target = v
            if isinstance(target, (Function, StructType)):
                target.attributes = attrs
        elif tag == "switch":
            _, subject_e, cases, else_block, line = stmt
            subject = self.eval(subject_e, env)
            hit = False
            for values, block in cases:
                for ve in values:
                    try:
                        matched = truthy(binary_op("==", subject, self.eval(ve, env), line))
                    except EndError:
                        matched = False
                    if matched:
                        self.exec_block(block, Env(env))
                        hit = True
                        break
                if hit:
                    break
            if not hit and else_block is not None:
                self.exec_block(else_block, Env(env))
        elif tag == "match":
            _, cases, else_block, line = stmt
            hit = False
            for cond, block in cases:
                if truthy(self.eval(cond, env)):
                    self.exec_block(block, Env(env))
                    hit = True
                    break
            if not hit and else_block is not None:
                self.exec_block(else_block, Env(env))
        elif tag == "structdef":
            _, name, fields, methods, line = stmt
            env.define(name, StructType(name, fields, methods, env))
        elif tag == "if":
            _, branches, else_block = stmt
            for cond, block in branches:
                if truthy(self.eval(cond, env)):
                    self.exec_block(block, Env(env))
                    return
            if else_block is not None:
                self.exec_block(else_block, Env(env))
        elif tag == "while":
            _, cond, block = stmt
            while truthy(self.eval(cond, env)):
                try:
                    self.exec_block(block, Env(env))
                except BreakEx:
                    break
                except ContinueEx:
                    continue
        elif tag == "forin":
            _, name, iter_e, block = stmt
            it = self.eval(iter_e, env)
            if isinstance(it, (str, list)):
                seq = list(it)
            elif isinstance(it, dict):
                seq = list(it.keys())
            else:
                raise EndError("for-in 需要 string/list/map，但收到 %s" % type_name(it), None)
            for item in seq:
                child = Env(env)
                child.define(name, item)
                try:
                    self.exec_block(block, child)
                except BreakEx:
                    break
                except ContinueEx:
                    continue
        elif tag == "forfrom":
            _, name, start_e, stop_e, step_e, block = stmt
            start = num_check(self.eval(start_e, env), "for-from", None)
            stop = num_check(self.eval(stop_e, env), "for-from", None)
            step = num_check(self.eval(step_e, env), "for-from", None)
            if step == 0:
                raise EndError("for-from 的步长不能为 0")
            i = start
            while (i <= stop) if step > 0 else (i >= stop):
                child = Env(env)
                child.define(name, i)
                try:
                    self.exec_block(block, child)
                except BreakEx:
                    break
                except ContinueEx:
                    pass
                i += step
        elif tag == "func":
            _, name, params, block, line = stmt
            env.define(name, Function(name, params, block, env))
        elif tag == "return":
            value = self.eval(stmt[1], env) if stmt[1] is not None else None
            raise ReturnEx(value)
        elif tag == "break":
            raise BreakEx()
        elif tag == "continue":
            raise ContinueEx()
        elif tag == "print_stmt":
            print(fmt(self.eval(stmt[1], env)))
        elif tag == "print_to":
            _, value_e, target_e, line = stmt
            text = fmt(self.eval(value_e, env))
            target = self.eval(target_e, env)
            if isinstance(target, EndFile):
                if target.f.closed or "r" in target.mode:
                    raise EndError(">> 的目标是只读或已关闭的文件", line)
                target.f.write(text + "\n")
            elif isinstance(target, str):
                try:
                    with open(target, "a", encoding="utf-8") as fh:
                        fh.write(text + "\n")
                except OSError as e:
                    raise EndError(">>：%s" % e, line)
            else:
                raise EndError(">> 的目标应是文件对象（file.open）或路径字符串，但收到 %s"
                               % type_name(target), line)
        elif tag == "nop":
            pass
        elif tag == "import":
            _, path, alias, line = stmt
            self.do_import(path, env, line, alias)
        elif tag == "try":
            _, try_block, catch_name, catch_block = stmt
            try:
                self.exec_block(try_block, Env(env))
            except (EndError, EndRaise) as e:
                if catch_block is None:
                    raise
                val = e.value if isinstance(e, EndRaise) else str(e)
                child = Env(env)
                if catch_name:
                    child.define(catch_name, val)
                self.exec_block(catch_block, child)
        elif tag == "raise":
            raise EndRaise(self.eval(stmt[1], env))
        elif tag == "forget":
            _, name, line = stmt
            e = env
            while e is not None and name not in e.vars:
                e = e.parent
            if e is None:
                raise EndError("forget：变量 '%s' 未定义" % name, line)
            del e.vars[name]
        else:
            raise EndError("未知语句 %r" % tag)

    # ---- 模块导入 ----
    def do_import(self, path, env, line, alias=None):
        import os
        modname = os.path.splitext(os.path.basename(path))[0]
        # 原生模块优先（如 opencv.end → 内置 opencv 绑定）
        if modname in NATIVE_MODULES:
            key = "native:" + modname
            if key in self.module_cache:
                mod = self.module_cache[key]
            else:
                mod = NATIVE_MODULES[modname]()
                self.module_cache[key] = mod
            env.define(alias or modname, mod)
            return
        base = self.base_dir or os.getcwd()
        full = os.path.normpath(os.path.join(base, path))
        if full in self.module_cache:
            mod = self.module_cache[full]
        else:
            if not os.path.isfile(full):
                raise EndError("Import：找不到模块 %s（在 %s 中查找）" % (path, base), line)
            try:
                with open(full, "r", encoding="utf-8") as f:
                    src = f.read()
                program = Parser(tokenize(src)).parse_program()
            except EndError as e:
                raise EndError("Import %s 失败：%s" % (path, e), line)
            sub = Interpreter(base_dir=os.path.dirname(full), module_cache=self.module_cache)
            sub.exec_block(program, sub.global_env)
            mod = {k: v for k, v in sub.global_env.vars.items() if not isinstance(v, Builtin)}
            self.module_cache[full] = mod
        env.define(alias or modname, mod)

    # ---- 求值 ----
    def eval(self, node, env):
        tag = node[0]
        if tag == "num" or tag == "str":
            return node[1]
        if tag == "bool":
            return node[1]
        if tag == "nil":
            return None
        if tag == "name":
            return env.get(node[1], None)
        if tag == "list":
            return [self.eval(x, env) for x in node[1]]
        if tag == "map":
            return {self.eval(k, env): self.eval(v, env) for k, v in node[1]}
        if tag == "bin":
            op = node[1]
            if op == "and":
                left = self.eval(node[2], env)
                return self.eval(node[3], env) if truthy(left) else left
            if op == "or":
                left = self.eval(node[2], env)
                return left if truthy(left) else self.eval(node[3], env)
            return binary_op(op, self.eval(node[2], env), self.eval(node[3], env), None)
        if tag == "un":
            if node[1] == "not":
                return not truthy(self.eval(node[2], env))
            v = self.eval(node[2], env)
            num_check(v, "-", None)
            return -v
        if tag == "interp":
            return "".join(fmt(self.eval(n, env)) if n[0] != "str" else n[1]
                           for n in node[1])
        if tag == "slice":
            obj = self.eval(node[1], env)
            start = self.eval(node[2], env) if node[2] is not None else None
            stop = self.eval(node[3], env) if node[3] is not None else None
            if isinstance(obj, (list, str)):
                return obj[start:stop]
            raise EndError("%s 不支持切片（只有 list 和 string 可以）" % type_name(obj))
        if tag == "lambda":
            # (params, body, line) 来自 fn；(params, body, line, name) 来自 function
            name = node[3] if len(node) > 4 else None
            fn = Function(name or "<fn>", node[1], [("return", node[2])], env)
            if name:
                env.define(name, fn)
            return fn
        if tag == "funcexpr":
            fn = Function(node[1] or "<function>", node[2], node[3], env)
            if node[1]:
                env.define(node[1], fn)
            return fn
        if tag == "index":
            obj = self.eval(node[1], env)
            idx = self.eval(node[2], env)
            if isinstance(obj, EndImage):
                m = _IMAGE_METHODS.get(idx)
                if m is None:
                    raise EndError("图像对象没有方法 %r（可用：%s）"
                                   % (idx, " ".join(sorted(_IMAGE_METHODS))))
                return Builtin(idx, lambda *args, _m=m, _img=obj: _m.fn(_img, *args))
            if isinstance(obj, StructInstance):
                if idx in obj.fields:
                    return obj.fields[idx]
                if idx in obj.methods:
                    params, block = obj.methods[idx]
                    return Function(idx, params, block, obj.env)
                raise EndError("结构体 %s 没有字段或方法 %r"
                               % (obj.stype.name, idx))
            if isinstance(obj, EndFile):
                m = obj.methods.get(idx)
                if m is None:
                    raise EndError("文件对象没有成员 %r（可用：read write append lines close）" % idx)
                return m
            if isinstance(obj, EndDB):
                m = obj.methods.get(idx)
                if m is None:
                    raise EndError("数据库对象没有成员 %r（可用：exec query close）" % idx)
                return m
            if isinstance(obj, list):
                if not isinstance(idx, int) or isinstance(idx, bool):
                    raise EndError("列表下标必须是整数，但收到 %s" % type_name(idx))
                if idx < 0:
                    idx += len(obj)
                if idx < 0 or idx >= len(obj):
                    raise EndError("列表下标越界：%s（长度 %d）" % (node[2], len(obj)))
                return obj[idx]
            if isinstance(obj, dict):
                if idx not in obj:
                    raise EndError("映射中没有键 %s" % fmt(idx, False))
                return obj[idx]
            if isinstance(obj, str):
                if not isinstance(idx, int) or isinstance(idx, bool):
                    raise EndError("字符串下标必须是整数")
                if idx < 0:
                    idx += len(obj)
                if idx < 0 or idx >= len(obj):
                    raise EndError("字符串下标越界：%d（长度 %d）" % (idx, len(obj)))
                return obj[idx]
            raise EndError("%s 不支持取下标" % type_name(obj))
        if tag == "call":
            callee = self.eval(node[1], env)
            args = [self.eval(a, env) for a in node[2]]
            kwargs = {}
            for k, v_ast in node[3]:
                if k is None:
                    spread = self.eval(v_ast, env)
                    if not isinstance(spread, dict):
                        raise EndError("** 展开需要 map，但收到 %s" % type_name(spread), node[4])
                    for sk, sv in spread.items():
                        if str(sk) in kwargs:
                            raise EndError("展开 map 时关键字参数 %r 重复了" % str(sk), node[4])
                        kwargs[str(sk)] = sv
                else:
                    if k in kwargs:
                        raise EndError("关键字参数 %r 重复了" % k, node[4])
                    kwargs[k] = self.eval(v_ast, env)
            return self.call(callee, args, kwargs, node[4])
        raise EndError("未知表达式 %r" % tag)

    def call(self, callee, args, kwargs, line):
        if isinstance(callee, Builtin):
            try:
                return callee.fn(*args, **kwargs)
            except EndError as e:
                if e.line is None:
                    raise EndError(str(e), line)
                raise
            except TypeError as e:
                msg = str(e)
                import re as _re
                m = _re.search(r"unexpected keyword argument '(\w+)'", msg)
                if m:
                    raise EndError("函数 %s 没有参数 %r" % (callee.name, m.group(1)), line)
                raise EndError("函数 %s 的参数不对：%s" % (callee.name, msg), line)
        if isinstance(callee, StructType):
            fields_def = [(p, d) for p, d in callee.fields]
            names = [p for p, _d in fields_def]
            if len(args) > len(names):
                raise EndError("结构体 %s 最多接受 %d 个字段值，但收到 %d 个"
                               % (callee.name, len(names), len(args)), line)
            bound = {p: a for (p, _d), a in zip(fields_def, args)}
            for k, v in kwargs.items():
                if k not in names:
                    raise EndError("结构体 %s 没有字段 %r" % (callee.name, k), line)
                if k in bound:
                    raise EndError("字段 %r 同时按位置和名字传入了" % k, line)
                bound[k] = v
            local = Env(callee.env)
            for p, d in fields_def:
                local.define(p, bound[p] if p in bound else self.eval(d, local))
            return StructInstance(callee, {p: local.vars[p] for p in names}, local)
        if isinstance(callee, Function):
            named_params = [(p, d) for p, d in callee.params if not p.startswith("**")]
            param_names = [p for p, _d in named_params]
            var_kw = next((p[2:] for p, _d in callee.params if p.startswith("**")), None)
            if len(args) > len(param_names):
                raise EndError("函数 %s 最多接受 %d 个参数，但收到 %d 个"
                               % (callee.name, len(param_names), len(args)), line)
            bound = {}
            for (p, _d), a in zip(named_params, args):
                bound[p] = a
            extra = {}
            for k, v in kwargs.items():
                if k in param_names:
                    if k in bound:
                        raise EndError("参数 %r 同时按位置和名字传入了" % k, line)
                    bound[k] = v
                elif var_kw is not None:
                    extra[k] = v
                else:
                    raise EndError("函数 %s 没有参数 %r" % (callee.name, k), line)
            missing = [p for p, d in named_params if p not in bound and d is None]
            if missing:
                raise EndError("函数 %s 缺少参数 %s" % (callee.name, "、".join(missing)), line)
            local = Env(callee.env)
            for p, d in named_params:
                if p in bound:
                    local.define(p, bound[p])
                else:
                    local.define(p, self.eval(d, local))  # 默认参数按调用时求值
            if var_kw is not None:
                local.define(var_kw, extra)
            try:
                self.exec_block(callee.block, local)
            except ReturnEx as r:
                return r.value
            return None
        raise EndError("%s 不是函数，不能调用" % type_name(callee), line)


# ============================================================
# CLI 与 REPL
# ============================================================

def run_file(path):
    import os
    try:
        with open(path, "r", encoding="utf-8") as f:
            src = f.read()
    except OSError as e:
        print("无法读取文件 %s：%s" % (path, e))
        return 1
    try:
        toks = tokenize(src)
        program = Parser(toks).parse_program()
        base_dir = os.path.dirname(os.path.abspath(path))
        Interpreter(base_dir=base_dir).run(program)
    except EndError as e:
        print("✗ " + str(e))
        return 1
    except EndRaise as e:
        print("✗ 未捕获的 raise：" + fmt(e.value))
        return 1
    return 0


def repl():
    print("End 语言 v0.10 交互式解释器（凡有开始，必有终结）")
    print("输入代码回车执行；代码块写完 end 结束；Ctrl+C / Ctrl+Z 退出。")
    interp = Interpreter()
    buf = []
    while True:
        try:
            line = input("end> " if not buf else ".... ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        buf.append(line + "\n")
        src = "".join(buf)
        if not src.strip():
            buf = []
            continue
        try:
            program = Parser(tokenize(src)).parse_program()
        except EndError as e:
            if "意外结束" in str(e):
                continue  # 块还没写完，继续输入
            print("✗ " + str(e))
            buf = []
            continue
        buf = []
        try:
            interp.exec_block(program, interp.global_env)
        except EndError as e:
            print("✗ " + str(e))
        except EndRaise as e:
            print("✗ 未捕获的 raise：" + fmt(e.value))
        except (BreakEx, ContinueEx):
            print("✗ break/continue 只能用在循环里")
        except ReturnEx:
            print("✗ return 只能用在函数里")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(run_file(sys.argv[1]))
    else:
        repl()
