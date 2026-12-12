# End 语言

> 凡有开始，必有终结。End 是一门所有代码块都用 `end` 收尾的脚本语言（当前版本 v0.10）。

## 快速开始

```bash
python end.py examples/hello.end      # 运行程序
python end.py                         # 进入交互式 REPL
```

## 语法一览

```text
# 变量（支持插值字符串）
let x be 10
let name = "End"

# 函数（to ... end，支持默认参数）
to add(a, b): return a + b end
to greet(who, greeting = "Hello"): return greeting + ", " + who end

# 条件（if ... end）
if x > 5:
    print("大")
else:
    print("小")
end

# 循环（while / for ... end）
for i from 1 to 3:
    print("i = {i}")                    # 字符串插值
end
for item in [1, 2, 3]:
    print(item)
end

# lambda、切片、错误处理
let double be fn(x): x * 2 end
print([1, 2, 3, 4][1:3])                # [2, 3]
try:
    raise "出错了"
catch e:
    print("捕获：" + e)
end

# 模块（Import 标准库或自定义 .end 模块）
Import <math.end>
print(math.sqrt(16))
Import <opencv.end>
print(opencv.mode)
```

完整规范见 [SPEC.md](SPEC.md)。

## 目录结构

```text
end.py              解释器（词法 + 语法 + 执行 + 内置原生模块，单文件）
SPEC.md             语言规范 v0.10（语法 EBNF、类型、内置函数、原生模块、标准库、留白清单）
example.end         用户语法草案（可运行）
XXX.end             被导入的 End 模块示例
examples/
  hello.end         入门示例
  fizzbuzz.end      FizzBuzz
  fib.end           递归 + map 记忆化
  structures.end    list / map / 字符串操作
  guess.end         猜数字游戏（交互）
  advanced.end      v0.4 新特性：插值 / lambda / 默认参数 / 切片 / try-catch / file 模块
  print_demo.end    v0.5 新特性：print 关键字参数与 >> 文件重定向
  function_demo.end v0.6 新特性：function 关键字与 let 自引用
  opencv_demo.end   opencv 模块绘图演示（生成 6 张 PNG）
  image_demo.end    v0.7：Image.end 面向对象绘图演示（生成 5 张 PNG）
  v07_features.end  v0.7：switch/match / struct / **kwargs / input_from 总览
  lambda_attr_demo.end v0.8：lambda 匿名函数与 [[属性]] 声明标注
  stdlib_demo.end   v0.9：8 个标准库模块与新增内置函数总览
  stdlib2_demo.end  v0.10：67 个新标准库模块全部 assert 校验
```

## 标准库

```text
Import <math.end>        ~ pi e sqrt pow log sin cos gcd factorial clamp ...
Import <string.end>      ~ strip replace find pad chars split_lines ord/chr ...
Import <list.end>        ~ sort unique flatten zip chunk shuffle ...
Import <json.end>        ~ dumps loads pretty（JSON 文本用单引号写）
Import <time.end>        ~ now timestamp sleep strftime strptime
Import <os.end>          ~ cwd list_dir exists mkdir remove join splitext ...
Import <statistics.end>  ~ mean median mode variance stdev ...
Import <random.end>      ~ seed float randint uniform choice sample shuffle

print(sum([1, 2, 3]), any([false, 2]), all([true, 1]))
assert(1 == 1, "没问题")
```

模块名大小写均可（`math.end` / `Math.end`），成员用 `math.sqrt(9)` 或 `math["sqrt"](9)` 访问。
完整 API 见 [SPEC.md](SPEC.md) 第 14 节；运行 `python end.py examples/stdlib_demo.end` 看全部演示。

### 标准库第二批（v0.10，67 个模块）

```text
re  datetime  collections  itertools  secrets  hashlib  base64  hex  uuid  zlib
csv  textwrap  difflib  unicodedata  calendar  path  shutil  tempfile  glob  fnmatch
heapq  bisect  copy  sys  platform  socket  url  xml  html  ipaddress
sqlite  zipfile  process  log  colorsys  webbrowser  units  roman  slug  humanize
chinese  validate  lorem  fake  markdown  cipher  morse  config  dotenv  toml
chart  table  progress  dice  cards  bit  matrix  vector  shapes  primes
fuzzy  physics  strcase  maps  textstat  password  shortid
```

亮点：`sqlite` 参数化查询（`db.query(sql, 参数)`）、`markdown.to_html`、
`chinese.money`（金额大写）、`process.run`、`url.open_text`、`re` 正则、
ASCII 图表（`chart` / `table` / `progress`）。完整 API 见 SPEC.md 第 15 节；
运行 `python end.py examples/stdlib2_demo.end` 验证全部 67 个模块。

## opencv 模块

```text
Import <opencv.end>
print(opencv.mode)                        # 当前模式（. 访问等价于 ["名字"]）
let imwrite be opencv.imwrite
let img be opencv.new_image(400, 300, [40, 40, 40])
opencv.rectangle(img, 40, 40, 360, 260, [0, 200, 255], 2)
imwrite("demo.png", img)
```

- 已安装 `opencv-python`（`pip install opencv-python`）→ 完整 cv2 功能 + GUI 弹窗
- 未安装 → 自动降级为纯 Python 模式：内置 PNG 编解码 + 软件绘图，无 GUI，功能一致
- 完整 API 见 SPEC.md 第 10 节；运行 `python end.py examples/opencv_demo.end` 可生成示例图

## 示例

```text
$ python end.py examples/fib.end
fib(1) = 1
fib(2) = 1
...
fib_fast(30) = 832040
```
