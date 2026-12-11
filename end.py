#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
End 语言解释器 v0.9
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
                # 成员访问：x.name 等价于 x["name"]（模块、map 通用）
                name = self.expect("NAME", what="成员名")[1]
                expr = ("index", expr, ("str", name))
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
    print("End 语言 v0.9 交互式解释器（凡有开始，必有终结）")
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
