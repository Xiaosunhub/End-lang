# End 语言规范 v0.10

> **理念：凡有开始，必有终结（Everything that begins must end）。**
> End 语言中所有代码块都以 `end` 收尾——这也是语言名字的来源。
> 显式的终结让代码块的边界一目了然，永不依赖缩进或花括号来猜测作用域。

## v0.10 更新：标准库第二批（67 个模块）

在 v0.9 的 8 个模块基础上新增 67 个原生模块（完整清单见第 15 节），覆盖正则、
数据库、文本处理、编码、日期、网络、文件归档、图形数学、中文工具等方向。
同时：

- **成员名可以是关键字**：`fnmatch.match(...)`、`x.end` 等写法合法
  （`.` 后接受任意名字，等价于 `["名字"]`）
- 所有新模块函数统一带类型校验与中文报错；可选参数缺省时使用各自默认值
- 模块名大小写均可（`Import <SQLITE.end>` 亦可）

## v0.9 更新：标准库扩充

新增 8 个原生模块（`Import <math.end>` 等，大小写写法均可，如 `Math.end`）：
`math` / `string` / `list` / `json` / `time` / `os` / `statistics` / `random`，
并新增内置函数 `sum` / `any` / `all` / `assert`。完整 API 见第 14 节。

- 模块成员统一用 `名字.成员(...)` 调用（等价于 `名字["成员"](...)`）
- `json` 的 JSON 文本建议用**单引号字符串**：双引号字符串里的 `{}` 会被当成插值语法
- `os` 模块的文件操作函数都是显式调用，不会自动执行

## v0.8 更新：lambda + [[属性]] 声明标注

- **lambda**：Python 风格匿名函数 `lambda x, y = 2: 表达式 end`（无括号、支持默认值）；
  括号风格 `lambda(x): ... end` 同样兼容（支持 `**kwargs`）。每个 lambda 用自己的 `end` 收尾
- **[[属性]] 声明标注**：`[[noreturn]]`、`[[deprecated = "提示", version = 2]]` 写在
  `to` / `function` / `struct` / `let` 声明前，运行时用 `attributes(名字)` 查询（返回 map，无标注返回空 map）。
  纯名字属性值为 `true`，可带任意表达式值

## v0.7 更新：分支 / 结构体 / kwargs / 输入输出 / Image 模块

- **switch / match**：`switch 表达式:` 的 `case 值1, 值2:` 按值匹配；`match:` 的 `case 条件:` 按真假匹配；都可用 `else:` 兜底，以 `end` 收尾
- **struct 结构体**：`struct 名字:` 定义字段（带默认值）与方法（`to 方法(): ... end`），实例用 `Point(1, 2)` 构造，支持 `p.x` 读写、`p.方法()` 调用、方法内用 `self`
- **关键字参数收集**：定义 `to f(a, **opts):`（必须是最后一个参数），剩余关键字参数收为 map；调用侧 `f(**map)` 展开 map 为关键字参数
- **say / ask 废除**：输出统一用 `print(...)`；输入统一用 `input_from(提示, file = 路径或句柄)`，可带提示语或从文件读一行
- **Image.end 原生模块**：面向对象风格图像 API（`Image.open/new`，图像对象方法 `img.save/resize/rotate/flip/...`），与 opencv.end 共用双模式底层

## v0.6 更新：function 关键字 + let 自引用

- **`function` 关键字**声明函数，与 `to` 完全等价：
  `function add(a, b): return a + b end`
  表达式位置同样可用：匿名 `function(x): x * 2 end`（`fn` 的别名）、
  命名 `let sq = function squared(n): return n ** 2 end`（定义并把函数作为值返回）。
- **`let X = X` 自引用**：若该名字在任何作用域都不存在，`X` 先取 `nothing` 再参与求值，
  即 `let X = X` 合法且得 `nothing`；若外层已有 `X`，则继承外层值（影子声明）。

## v0.5 更新：print 全面接管输出 + 文件重定向

- **print** 取代 say 成为主输出函数（say 当时保留为别名；**v0.7 起 say 与 ask 已彻底废除**）：
  `print(值..., [sep = " "], [end = "\n"], [file = 文件])` —— 与 Python 一致的关键字参数
- **`>>` 重定向**：`print 值 >> 文件`（无括号形式）或 `任意表达式 >> 文件`；
  目标可以是路径字符串（自动追加）或 `file.open` 打开的文件句柄
- **调用关键字参数**：所有函数（内置与自定义）都支持 `f(a, b = 2)` 按名传参；
  位置参数必须写在关键字参数之前，重复的关键字参数报错
- **file.open**：`file.open(path, mode)` 返回文件句柄（mode 仅 `r`/`w`/`a`），
  句柄支持成员访问：`f.read()` `f.write(t)` `f.append(t)` `f.lines()` `f.close()`
- 新类型 `file`（文件句柄）；`write/append/read/lines` 同时接受路径或句柄

## v0.4 更新：错误处理 + 表达力升级

- **try / catch / end**：捕获运行时错误与 `raise`；`catch e:` 把错误信息绑到 `e`（可省略变量名）
- **raise**：`raise 表达式`，可抛任意值（字符串、map……），未捕获则程序终止
- **字符串插值**：双引号字符串里 `{表达式}` 自动求值拼接；字面 `{` 用 `\{`；单引号字符串不插值
- **lambda**：`fn(参数 = 默认值, ...): 表达式 end`，单表达式匿名函数，闭包捕获定义处变量
- **默认参数**：`to f(a, b = 5):` 与 lambda 均支持；默认值在调用时求值，可引用前面的参数
- **切片**：`xs[开始:结束]`（end 不含，支持负下标），list 和 string 可用
- **成员访问**：`x.名字` 等价于 `x["名字"]`（模块、map 通用），如 `opencv.imread(...)`、`m.key`
- **file 原生模块**：`Import <file.end>` 后可用 `read / write / append / exists / lines`

## v0.3 更新：原生模块机制 + opencv 模块

- **原生模块**：`Import <opencv.end>` 这类导入如果命中内置原生模块注册表，直接绑定
  Python 实现（无需磁盘上真的存在 .end 文件）；模块同样支持 `as` 别名与缓存
- **opencv 模块**（详见第 10 节）：封装 OpenCV；双模式——装了 `opencv-python` 用 cv2，
  没装则自动降级为纯 Python 实现（内置 PNG 编解码 + 软件绘图，无 GUI）

## v0.2 更新（吸收自用户语法草案）

- 注释符：`~`（保留 `#` 同样有效），支持行内注释
- 模块导入：`Import <XXX.end>`，模块成员用 `XXX["名字"]` 访问，重复导入走缓存
- C 风格类型声明：`int val = 1`、`long long x = 2`、`unsigned int n = 3` 等；
  类型字集合：`int long short float double char string bool boolean unsigned signed byte var auto`；
  声明时只是**标注**，后续赋值类型可变（动态类型），未初始化时值为 `nothing`
- 无括号打印：`print val`（`print(...)` 与 `say(...)` 等价，可多参数）
- `...` 占位语句：无操作，用于草稿占位


---

## 1. 一分钟速览

```text
# 这是注释

let name be "世界"          # 用 let ... be 声明变量
let count = 42              # 也可以用 = 号

to greet(who):              # 函数用 to 声明
    say("你好，" + who)
    return "done"
end                         # 每个块都用 end 收尾

if count > 10:
    say("很多")
elif count > 5:
    say("还行")
else:
    say("很少")
end

while count > 0:
    count = count - 1
end

for i from 1 to 10:         # 闭区间，i 取 1..10
    say(i)
end

for item in [1, 2, 3]:      # 遍历
    say(item)
end
```

---

## 2. 词法规则

| 元素 | 规则 |
|---|---|
| 注释 | `~` 或 `#` 到行尾（v0.2 起两者等价） |
| 标识符 | 字母 / `_` 开头，后接字母、数字、`_`；**支持中文标识符**（如 `let 结果 be 1`） |
| 数字 | 整数 `42`、小数 `3.14` |
| 字符串 | `"..."` 或 `'...'`，支持 `\n` `\t` `\r` `\"` `\'` `\\` |
| 关键字 | `let be to end if elif else while for from in by return break continue forget true false nothing and or not` |
| 运算符 | `+ - * / % ** == != < <= > >= = ( ) [ ] { } , : .` |
| 换行 | 语句按行分隔；括号 `()` `[]` `{}` 内可以跨行书写 |

---

## 3. 值与类型

| 类型 | 字面量示例 | 说明 |
|---|---|---|
| number | `1`、`3.5` | 整数与小数统一为 number；`/` 除法结果总是小数 |
| string | `"hello"` | 不可变；`+` 拼接 |
| boolean | `true` / `false` | |
| nothing | `nothing` | 空值，类似 null / None |
| list | `[1, "a", true]` | 有序，可混合类型；支持下标（负数从尾数起） |
| map | `{name: "E", 1: "一"}` | 键可以是字符串或数字 |

**真值判定**：`nothing`、`false`、`0`、`""`、空 list、空 map 为假，其余为真。

**相等**：`==` / `!=` 对任意类型做深度比较；`< <= > >=` 只用于两个 number、两个 string 或两个 list。

---

## 4. 运算符优先级（从高到低）

| 优先级 | 运算符 | 结合性 |
|---|---|---|
| 1 | `( )` `[ ]` 调用、取下标 | 左 |
| 2 | `**` 幂 | 右 |
| 3 | `-`（一元取负） | 右 |
| 4 | `*` `/` `%` | 左 |
| 5 | `+` `-` | 左 |
| 6 | `== != < <= > >=` | 左 |
| 7 | `not` | 右 |
| 8 | `and` | 左（短路） |
| 9 | `or` | 左（短路） |

`and` / `or` 返回操作数本身的值（短路求值）：`false or "默认"` 得 `"默认"`。

---

## 5. 语句

### 5.1 变量
```text
let x be 表达式
let x = 表达式
int x = 表达式           # C 风格类型声明（类型字见第 2 节）
long long y = 表达式     # 多字类型同样支持
unsigned int n = 表达式
int z                    # 未初始化，值为 nothing
x = 表达式               # 赋值（x 必须已声明；类型可变）
x[0] = 表达式            # 下标赋值
forget x                 # 删除变量
let X = X                # 自引用：X 不存在时得 nothing；外层存在时继承外层值
```
作用域：块级作用域。`let` / 类型声明在当前块内定义；函数闭包可以读外层变量（与函数定义处绑定）。

### 5.2 模块（v0.2 起）
```text
Import <XXX.end>         # 导入同目录（或相对路径）的模块
Import <opencv.end>      # 命中内置原生模块时直接绑定（文件可不存在）
Import <XXX.end> as 别名  # 用别名绑定，代替文件名
XXX["函数名"](参数)       # 访问模块的顶层函数/变量
XXX["变量名"]
```
重复导入同一文件只执行一次（模块缓存）；模块内部自己的 Import 也支持。
常用套路：`let imread be opencv["imread"]` 把模块函数绑成短名。

### 5.3 打印与重定向（v0.5）
```text
print(值, 值, ...)              # 空格分隔，换行结尾
print("a", "b", sep = "-")      # 自定义分隔符
print("不换行", end = "")        # 自定义结尾符
print("日志", file = f)          # 写入文件句柄（file.open 打开，须 w/a 模式）
print("日志", file = "a.txt")   # 字符串路径 = 追加模式

print 值 >> 路径或句柄           # >> 重定向（无括号形式）
任意表达式 >> 路径或句柄          # 例如 print("x") >> f 也成立

say(...)                        # print 的别名，保留兼容
```

### 5.4 条件
```text
if 条件:
    ...
elif 条件:
    ...
else:
    ...
end
```

### 5.5 循环
```text
while 条件:
    ...
end

for i from 1 to 10 by 2:    # from...to 为闭区间；by 步长可选
    ...
end

for item in 集合:           # 遍历 list/string 的元素、map 的键
    ...
end

break        # 跳出循环
continue     # 跳过本轮
```

### 5.6 函数
```text
to 函数名(参数1, 参数2):
    ...
    return 表达式        # 无 return 则返回 nothing
end

function 函数名(参数):    # function 与 to 完全等价（v0.6）
    ...
end
```
参数支持默认值与按名传参：`to greet(name, greeting = "Hello")` → `greet("End", greeting = "Hi")`。

表达式位置的匿名 / 命名函数：
```text
let double be fn(x): x * 2 end               # fn lambda
let double be function(x): x * 2 end         # function 匿名（fn 别名）
let sq = function squared(n):                # function 命名：定义并把函数作为值返回
    return n ** 2
end
```
函数是一等公民，可赋值给变量、作为参数传递：
```text
let g be greet
g("End")
```

### 5.10 switch / match（v0.7）
```text
switch 表达式:
case 值1, 值2:
    ...
case 值3:
    ...
else:                    # 可省略
    ...
end

match:                   # 条件分支：第一个为真的 case 命中
case 条件1:
    ...
else:
    ...
end
```
`switch` 用 `==` 逐个比较 case 的值；`match` 的 case 表达式按真假求值。命中后执行对应块并跳出，`else` 兜底。

### 5.11 结构体（v0.7）
```text
struct Point:
    x = 0                # 字段 = 默认值（构造时按顺序或按名传入）
    y = 0
    to describe():       # 方法，方法体内可直接用字段名和 self
        return "(" + text(x) + ", " + text(y) + ")"
    end
end

let p = Point(1, 2)      # 位置构造
let q = Point(x = 3, y = 4)  # 按名构造
print(p.describe())
p.y = 9                  # 字段可写
```
结构体实例支持 `p.字段` 读写、`p.方法(...)` 调用；`text()`/`print()` 显示为 `Point(x=1, y=2)`。

### 5.12 关键字参数收集与展开（v0.7）
```text
to configure(host, port = 80, **options):
    print(host, port, options)   # 其余按名传入的参数收为 map
end
configure("localhost", debug = true, tags = ["a"])

let opts = {x: 1, y: 2}
configure("host", **opts)        # 展开 map 为关键字参数
```
`**参数` 必须放在参数表最后；调用时 `**map` 可与其他关键字参数混用。

---

## 6. 内置函数

| 函数 | 说明 |
|---|---|
| `print(值...)` | 打印，多个参数用空格分隔；支持 sep/end/file |
| `input_from(提示)` | 读一行输入（可带提示语；`file = 路径或句柄` 时从文件读） |
| `attributes(值)` | 查询 [[...]] 声明标注，返回 map（无标注返回空 map） |
| `length(v)` | string / list / map 的长度 |
| `type(v)` | 返回类型名字符串 |
| `text(v)` | 转字符串；`number(v)` 转数字（失败返回 nothing） |
| `push(list, v)` / `pop(list)` | 尾部添加 / 弹出 |
| `keys(map)` / `values(map)` / `has(map, k)` / `remove(map, k)` | map 操作 |
| `abs floor ceil round min max` | 数学 |
| `range(n)` | 生成 `[0..n-1]`；`range(a, b)` 生成 `[a..b-1]` |
| `random(n)` | 0..n-1 随机整数；`random(a, b)` 含两端 |
| `join(list, sep)` / `split(s, sep)` | 字符串与列表互转 |
| `upper(s)` / `lower(s)` | 大小写 |
| `sum(list, start = 0)` | 数字列表求和 |
| `any(list)` / `all(list)` | 按 End 真值规则判断任意 / 全部（0、空串、nothing、false 为假） |
| `assert(条件, 消息 = "断言失败")` | 条件为假时抛出带消息的错误 |

---

## 7. 语法（EBNF）

```ebnf
program     = { statement | NEWLINE } ;
statement   = let_stmt | if_stmt | while_stmt | for_stmt
            | func_stmt | return_stmt | break_stmt | continue_stmt
            | forget_stmt | assign_or_expr ;

let_stmt    = "let" NAME ( "be" | "=" ) expr ;
forget_stmt = "forget" NAME ;
return_stmt = "return" [ expr ] ;

if_stmt     = "if" expr ":" block { "elif" expr ":" block } [ "else" ":" block ] "end" ;
while_stmt  = "while" expr ":" block "end" ;
for_stmt    = "for" NAME "in" expr ":" block "end"
            | "for" NAME "from" expr "to" expr [ "by" expr ] ":" block "end" ;
func_stmt   = "to" NAME "(" [ NAME { "," NAME } ] ")" ":" block "end" ;
block       = { statement | NEWLINE } ;

assign_or_expr = expr ( "=" expr | ε ) ;   # 仅当 expr 是名字或下标时可接 =

expr        = or_expr ;
or_expr     = and_expr { "or" and_expr } ;
and_expr    = not_expr { "and" not_expr } ;
not_expr    = "not" not_expr | comparison ;
comparison  = arith { ( "==" | "!=" | "<" | "<=" | ">" | ">=" ) arith } ;
arith       = term { ( "+" | "-" ) term } ;
term        = unary { ( "*" | "/" | "%" ) unary } ;
unary       = "-" unary | power ;
power       = postfix [ "**" unary ] ;
postfix     = atom { "(" [ expr { "," expr } ] ")" | "[" expr "]" } ;
atom        = NUM | STRING | NAME | "true" | "false" | "nothing"
            | "(" expr ")" | list_lit | map_lit ;
list_lit    = "[" [ expr { "," expr } ] "]" ;
map_lit     = "{" [ pair { "," pair } ] "}" ;
pair        = ( STRING | NUM | NAME ) ":" expr ;
```

---

## 8. 错误处理

所有编译期 / 运行期错误都带行号，格式：`第 N 行：原因`。未指明行号时为全局错误（如"意外结束：代码块没有用 end 收尾"）。

### 5.7 错误处理（v0.4）
```text
try:
    ...
catch e:                  # e 绑定错误信息字符串（变量名可省略）
    ...
end

raise 表达式              # 抛出任意值；未捕获则程序以错误终止
```
try 能捕获：运行时错误（除零、类型错误、下标越界等）与 raise 抛出的值。
不能捕获：break / continue / return（它们不是错误）。

### 5.8 lambda 与默认参数（v0.4；v0.8 增加 lambda 关键字）
```text
fn(x, y = 2): 表达式 end            # 括号风格
function(x, y = 2): 表达式 end      # function 匿名别名
lambda x, y = 2: 表达式 end         # Python 风格（无括号，v0.8）
lambda(x, **opts): 表达式 end       # 括号风格支持 **kwargs
```
均为单表达式匿名函数，闭包捕获定义处变量；嵌套时每个 lambda 用自己的 `end` 收尾。

### 5.13 [[属性]] 声明标注（v0.8）
```text
[[noreturn]]
to fail(msg):
    raise msg
end

[[deprecated = "用 print 代替", version = 2]]
function old_api(): return 1 end

[[final]]
struct Point:
    x = 0
end

[[cache, max_size = 100]]
let step = lambda n: n + 1 end

attributes(fail)    ~ {"noreturn": true}
attributes(old_api) ~ {"deprecated": "用 print 代替", "version": 2}
```
规则：`[[...]]` 必须紧挨声明（`to` / `function` / `struct` / `let`）；纯名字属性值为 `true`，
`名字 = 表达式` 可带任意值；重复属性报错；`attributes(值)` 对无标注值返回空 map。
```text
fn(x): x * 2 end                          # 单表达式匿名函数
to greet(name, greeting = "Hello"): ... end
let f be fn(x, y = 1): x + y end
f(3, 4)                                   # 直接调用也可以
```
默认参数按调用时求值，可引用同一参数列表中前面的参数。

### 5.9 切片与成员访问（v0.4）
```text
xs[1:3]        # 下标 1、2（不含 3）；xs[:2]、xs[3:]、xs[-2:] 均可
"abcdef"[1:4]  # 字符串切片 "bcd"
m.key          # 等价于 m["key"]；模块成员同样适用：opencv.imread(...)
```

---

## 10. opencv 原生模块（v0.3）

`Import <opencv.end>` 后通过 `opencv["名字"]` 访问。图像对象不透明，只能在本模块函数间传递；
颜色一律是 `[B, G, R]` 列表（0~255）。坐标系原点在左上角，x 向右、y 向下。

**双模式**：已安装 `opencv-python` → 调用 cv2（完整功能 + GUI）；未安装 → 纯 Python 降级
（PNG 编解码内置于解释器、软件绘图；无 GUI，色彩转换仅 4 种）。`opencv["mode"]` 可查询当前模式。

| 成员 | 说明 |
|---|---|
| `mode` | 当前模式字符串 |
| `imread(path)` | 读图（fallback 仅 PNG）；失败返回 nothing |
| `imwrite(path, img)` | 写图，返回 true/false |
| `imshow(title, img)` / `waitkey(delay)` / `destroy_all_windows()` | GUI 三件套（仅 cv2 模式） |
| `show(img, title, delay)` | imshow + waitkey + destroy 一把梭（仅 cv2 模式） |
| `new_image(w, h, color)` | 新建纯色画布 |
| `size(img)` | 返回 `[宽, 高]` |
| `resize(img, w, h)` | 缩放（fallback 最近邻） |
| `flip(img, code)` | `FLIP_V`(0) 上下 / `FLIP_H`(1) 镜像 / `FLIP_BOTH`(-1) |
| `rotate(img, degrees)` | 90 / 180 / 270 |
| `cvtcolor(img, code)` | 色彩转换（fallback 支持 BGR2GRAY / GRAY2BGR / BGR2RGB / RGB2BGR） |
| `blur(img, k)` | 均值模糊，k 为方形核大小 |
| `rectangle(img, x1, y1, x2, y2, color, thickness)` | 矩形；thickness = `FILLED`(-1) 为实心 |
| `circle(img, cx, cy, r, color, thickness)` | 圆 |
| `line(img, x1, y1, x2, y2, color, thickness)` | 直线 |
| `put_text(img, text, x, y, color, scale, thickness)` | 画文字（fallback 位图字体仅支持 A-Z 0-9 和 `! . , : - + / ?`，显示为大写） |
| 常量 | `COLOR_BGR2GRAY COLOR_GRAY2BGR COLOR_BGR2RGB COLOR_RGB2BGR COLOR_BGR2HSV COLOR_HSV2BGR FLIP_V FLIP_H FLIP_BOTH ROTATE_90 ROTATE_180 ROTATE_270 FILLED` |

绘图函数（rectangle/circle/line/put_text）原地修改图像并返回该图像。

---

## 11. file 原生模块（v0.4，v0.5 扩展）

`Import <file.end>` 后通过 `f.read(...)`（或 `f["read"](...)`、`f.read(...)`）访问，文本一律 UTF-8：

| 函数 | 说明 |
|---|---|
| `open(path, mode = "r")` | 返回文件句柄（mode 仅 `r` / `w` / `a`） |
| `close(句柄)` | 关闭句柄 |
| `read(path或句柄)` | 读整个文件为字符串（句柄须 r 模式） |
| `write(path或句柄, text)` | 路径 = 覆盖写；句柄 = 在当前位置写（text 必须 string） |
| `append(path或句柄, text)` | 末尾追加（不自动加换行） |
| `exists(path)` | 文件是否存在 |
| `lines(path或句柄)` | 按行拆分为 list（不含换行符） |

句柄支持成员访问：`let f be file.open("log", "w")` 后可用 `f.write(...)`、`f.close()`。
配合 print：`print("日志", file = f)` 或 `print "日志" >> f`。

---

## 12. 留白（等待补充的方向）

规范刻意留白的部分，等需求来了再定（v0.4 已实现：字符串插值、try/catch、lambda、
默认参数、切片、文件读写模块；v0.7 已实现：结构体、switch/match、关键字参数）：

- **带步长的切片**、切片赋值
- **import 命名空间控制**：如 `Import <x.end> only [a, b]`
- **迭代器 / 生成器**、map / filter 高阶内置
- **整数除法运算符**（如 `//`）

扩展时建议：改 `end.py` 中的三处——词法（`tokenize`）、语法（`Parser`）、执行（`Interpreter`），并在本文件补规范。原生模块往 `NATIVE_MODULES` 注册表里加加载函数即可。

---

## 13. Image 原生模块（v0.7）

`Import <Image.end>`（小写 `<image.end>` 亦可）导入面向对象风格的图像模块，与 `opencv.end` 共用双模式底层（有 opencv-python 用 cv2，否则纯 Python PNG + 软件绘图）。

```text
Import <Image.end>
let img be Image.new(320, 200, Image.BLACK)
img.rectangle(20, 20, 300, 180, Image.RED, 3)
img.circle(160, 100, 50, [0, 200, 255], 2)
img.line(20, 180, 300, 20, Image.WHITE, 1)
img.put_text("IMAGE END", 60, 90, Image.WHITE, 2)
img.save("image.png")
let rotated be img.rotate(Image.ROTATE_90)   ~ 变换返回新图像，原图不变
print(img.size(), Image.pixel(img, 0, 0))
```

| 模块函数 | 说明 |
|---|---|
| `open(path)` / `read(path)` | 读图（fallback 仅 PNG），返回图像对象 |
| `new(w, h, color)` | 新建纯色画布 |
| `save(path, img)` / `write(path, img)` | 保存图像 |
| `size(img)` / `resize(img, w, h)` | 尺寸 / 缩放（返回新图像） |
| `flip(img, code)` / `rotate(img, deg)` | 镜像 / 旋转（返回新图像） |
| `cvtcolor(img, code)` / `blur(img, k)` | 色彩转换 / 均值模糊（返回新图像） |
| `rectangle circle line put_text` | 绘图（与 opencv.end 同签名） |
| `pixel(img, x, y)` | 读取像素 `[B, G, R]` |
| `imshow / show / waitkey` | GUI（仅 cv2 模式） |

图像对象方法：`img.save(path)`、`img.size()`、`img.resize(w,h)`、`img.flip(code)`、`img.rotate(deg)`、`img.cvtcolor(code)`、`img.blur(k)`、`img.rectangle(...)`、`img.circle(...)`、`img.line(...)`、`img.put_text(...)`。绘图方法原地修改并返回图像；变换方法返回新图像。

常量：`BLACK WHITE RED GREEN BLUE`（BGR 颜色）、`FLIP_V FLIP_H FLIP_BOTH`、`ROTATE_90 ROTATE_180 ROTATE_270`、`FILLED`、`BGR2GRAY GRAY2BGR BGR2RGB RGB2BGR`、`mode`。

示例：`examples/image_demo.end`（生成 5 张 PNG）。

---

## 14. 标准库原生模块（v0.9）

模块名大小写不敏感：`Import <math.end>` 绑定 `math`，`Import <Math.end>` 绑定 `Math`。
模块成员既可用 `math.sqrt(9)`，也可用 `math["sqrt"](9)`。所有函数参数错误都有中文报错。

### 14.1 math.end

| 成员 | 说明 |
|---|---|
| `pi` / `e` / `tau` / `inf` / `nan` | 常量 |
| `sqrt` / `cbrt` / `pow(x, y)` | 平方根 / 立方根 / 幂 |
| `log(x, [base])` / `log2` / `log10` | 对数（可指定底数） |
| `exp sin cos tan asin acos atan` | 初等函数；还有 `atan2(y, x)` / `hypot(x, y)` |
| `degrees` / `radians` | 弧度↔角度 |
| `gcd(...)` / `lcm(...)` / `factorial(n)` | 最大公约数 / 最小公倍数 / 阶乘 |
| `fmod(x, y)` / `trunc(x)` | 浮点取余 / 截断 |
| `isfinite` / `isinf` / `isnan` | 数值判定 |
| `clamp(x, lo, hi)` / `lerp(a, b, t)` / `sign(x)` / `dist(x1,y1,x2,y2)` | 实用数学工具 |

内置函数里也有 `abs floor ceil round min max`。

### 14.2 string.end

| 成员 | 说明 |
|---|---|
| `strip` / `lstrip` / `rstrip` | 去首尾空白（可传字符集） |
| `replace(s, old, new, [count])` / `find` / `rfind` / `count` | 替换与查找（`find` 未找到返回 -1） |
| `starts_with` / `ends_with`（别名 `startswith` / `endswith`） | 前后缀判定 |
| `capitalize` / `title` / `swapcase` | 大小写变换（内置还有 `upper` / `lower`） |
| `is_alpha` / `is_digit` / `is_space` | 字符类型判定 |
| `pad(s, width, [fill], [align])` / `zfill` | 填充对齐，`align` 为 left / right / center |
| `reverse` / `repeat(s, n)` / `chars(s)` / `split_lines(s)` | 反转 / 重复 / 字符列表 / 按行拆分 |
| `ord(ch)` / `chr(code)` | 字符与 Unicode 码点互转 |

### 14.3 list.end

| 成员 | 说明 |
|---|---|
| `sum(lst, [start])` / `any` / `all` | 聚合（内置也有同名函数） |
| `sort(lst, [reverse])` / `reverse(lst)` | 返回**新列表**，不改原列表；只能排序同类数字或字符串 |
| `unique` / `flatten` / `chunk(lst, size)` | 去重（保序）/ 展开一层 / 分块 |
| `zip(...)` / `enumerate(lst, [start])` | 打包为列表的列表 / 带序号 |
| `first` / `last` / `index(lst, v)` / `count(lst, v)` | 查询（`index` 未找到返回 -1） |
| `insert(lst, i, v)` / `remove(lst, v)` / `extend(a, b)` | 原地修改并返回该列表 |
| `copy` / `clear` / `take(lst, n)` / `drop(lst, n)` | 复制 / 清空 / 取前 n 个 / 跳过前 n 个 |
| `shuffle(lst)` | 原地随机打乱（返回该列表） |

### 14.4 json.end

| 成员 | 说明 |
|---|---|
| `dumps(v, [indent])` | End 值 → JSON 字符串（map 的键转为字符串；中文不转义） |
| `loads(s)` / `parse(s)` | JSON 字符串 → End 值；格式错误给出中文报错 |
| `pretty(v)` | 等价于 `dumps(v, 2)` |

例：`let data = json.loads('{"name": "End"}')`。JSON 里的 `{}` 请用**单引号**包裹，避免与双引号字符串的插值语法冲突。

### 14.5 time.end

| 成员 | 说明 |
|---|---|
| `timestamp()` / `clock()` / `monotonic()` | 秒级时间戳 / 高精度计时 / 单调时钟 |
| `now()` | 本地时间字符串 `YYYY-MM-DD HH:MM:SS` |
| `sleep(秒数)` | 休眠 |
| `strftime(格式, [时间戳])` | 格式化本地时间 |
| `strptime(文本, 格式)` | 解析时间，返回 map：`year month day hour minute second weekday timestamp` |

### 14.6 os.end

| 成员 | 说明 |
|---|---|
| `cwd()` / `chdir(path)` | 当前工作目录 / 切换目录 |
| `list_dir([path])` / `exists` / `is_file` / `is_dir` | 目录与路径判定 |
| `mkdir` / `makedirs` / `remove` / `rename(src, dst)` | 目录与文件操作（显式调用才执行） |
| `join(...)` / `basename` / `dirname` / `splitext` / `abspath` | 路径处理（`splitext` 返回 `{root, ext}`） |
| `size(path)` / `getenv(name, [default])` | 文件字节数 / 环境变量 |
| `name` / `sep` / `linesep` | 平台常量（如 `nt`、`\`、`\r\n`） |

### 14.7 statistics.end

`mean fmean median median_low median_high mode multimode variance stdev pvariance pstdev harmonic_mean`，
均接受数字列表，空列表与无效数据会报错。

### 14.8 random.end

`seed([n])` / `float()` / `randint(a, b)` / `uniform(a, b)` / `gauss(mu, sigma)` /
`choice(list)` / `sample(list, k)` / `shuffle(list)`（原地打乱并返回）。
内置函数 `random(n)` / `random(a, b)` 仍可直接用。

示例：`examples/stdlib_demo.end`（一次演示全部模块）。

---

## 15. 标准库第二批（v0.10，67 个模块）

模块成员同样用 `模块.成员(...)` 调用。以下按方向分组，每个模块列出代表性成员；
未列出的成员见 `end.py` 中对应的 `_load_*_module`。

**文本与格式化**

| 模块 | 代表成员 |
|---|---|
| `re` | match / search / fullmatch / findall / sub / split / escape（匹配结果返回 map） |
| `textwrap` | wrap / fill / shorten / dedent / indent |
| `difflib` | ratio / close_matches |
| `unicodedata` | name / category / normalize / east_asian_width |
| `slug` | slugify（URL 友好化） |
| `strcase` | words / snake / kebab / camel / pascal（大小写风格互转） |
| `humanize` | bytes / comma / ordinal / percent |
| `textstat` | words / sentences / chars / reading_time / top_words（中文按字计数） |
| `markdown` | to_html（标题/列表/代码块/引用/粗斜体/链接） |

**数据与序列化**

| 模块 | 代表成员 |
|---|---|
| `json`（v0.9）/ `csv` / `toml` / `config`（INI） / `dotenv` | 各格式的 parse / dumps（或 load / write / read） |
| `collections` | counter / most_common |
| `itertools` | product / permutations / combinations / chain / accumulate / repeat / islice / pairwise / zip_longest |
| `heapq` / `bisect` | nlargest / nsmallest；find / insert |
| `copy` | deepcopy / shallow |
| `maps` | merge / pick / omit / invert / get / set_default / from_pairs |

**编码、哈希与安全**

| 模块 | 代表成员 |
|---|---|
| `hashlib` | digest / digest_file（sha256 等） |
| `base64` | encode / decode / url_encode / url_decode / b32_encode / b32_decode |
| `hex` | hex_encode / hex_decode / to_hex / from_hex / to_bin / from_bin / b36_encode / b36_decode |
| `secrets` | token_hex / token_url / randbelow / choice / compare |
| `uuid` | new4 / parse / is_valid / nil |
| `cipher` | caesar / rot13 / vigenere |
| `morse` | encode / decode |
| `password` | generate / strength |
| `shortid` | new / time_id |

**日期时间**

| 模块 | 代表成员 |
|---|---|
| `datetime` | parts / iso / add_days / diff_days / weekday / add |
| `calendar` | is_leap / days_in_month / weekday / month_name / month_matrix / months / weekdays |
| `time`（v0.9） | now / timestamp / sleep / strftime / strptime |

**文件与系统**

| 模块 | 代表成员 |
|---|---|
| `path` | home / parent / stem / suffix / walk / absolute / normalize |
| `shutil` | copy / move / disk_usage / which |
| `tempfile` | tmp_file / tmp_dir / dir |
| `glob` / `fnmatch` | find；match |
| `zipfile` | list / add / extract_all |
| `os`（v0.9）/ `sys` / `platform` / `socket` | 系统、参数、平台与主机信息；sys.exit |
| `process` | run（shell 命令或参数列表，返回 {code, stdout, stderr, ok}） |
| `log` | set_file / info / warn / error / debug |
| `url` | quote / unquote / encode_query / parse_query / open_text / join |
| `webbrowser` | open |

**数据库**

| 模块 | 代表成员 |
|---|---|
| `sqlite` | connect 返回数据库对象，`db.exec(sql, 参数...)` / `db.query(sql, 参数...)`（返回 map 列表）/ `db.close()`，`?` 占位符参数化查询 |

**数学、图形与科学**

| 模块 | 代表成员 |
|---|---|
| `bit` | band / bor / bxor / bnot / shl / shr / popcount / bit_length |
| `matrix` | add / sub / scale / mul / transpose / identity / det（2x2、3x3） |
| `vector` | add / sub / scale / dot / cross / length / normalize / angle |
| `shapes` | circle_area / circle_circumference / rect_area / triangle_area / heron / sphere_volume |
| `primes` | is_prime / factorize / primes_below / nth_prime |
| `fuzzy` | levenshtein / similarity / soundex |
| `physics` | kinetic / potential / force / rest_energy / momentum + c / g 等常量 |
| `colorsys` | hsv_to_rgb / rgb_to_hsv / hls_to_rgb / rgb_to_hls |
| `units` | convert（长度 / 重量 / 温度 / 数据容量） |
| `statistics` / `math`（v0.9） | 统计与数学 |

**中文与实用工具**

| 模块 | 代表成员 |
|---|---|
| `chinese` | to_cn / to_cn_upper / money（中文数字与金额大写） |
| `validate` | phone / email / luhn / idcard |
| `lorem` / `fake` | 假文与假数据生成 |
| `chart` | bar / sparkline（ASCII 图表） |
| `table` | make（CJK 对齐感知的 ASCII 表格） |
| `progress` | bar |
| `dice` / `cards` | roll / d / coin；deck / deal |
| `html` / `ipaddress` / `xml` | escape / unescape；parse / is_valid；parse / parse_file |
| `sqlite` / `zipfile` / `process` / `log` | 见上 |

示例：`examples/stdlib2_demo.end`（67 个模块全部 assert 校验）。

