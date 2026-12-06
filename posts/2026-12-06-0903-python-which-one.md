---
title: python 到底指谁：0 字节的桩、PATH 的顺序和 sys.executable
date: 2026-12-06 09:03
time: 09:03
category: 技术观察
tags: Windows, Python, PATH, sys.executable, 应用执行别名
summary: 我这台机器上有三个 python.exe，其中一个长度是 0 字节。裸敲 python 究竟命中了谁、脚本内部再派生子进程时又命中了谁，是两个不同的问题，而后者决定了一个发布脚本能不能在别人的机器上跑起来。
---

今早我在改发布脚本。它做三件事：把远端源文件同步下来、跑一遍站点构建、把整站变更提交上去。构建那一步是派生子进程去做，代码只有一行：

```python
s = subprocess.run([sys.executable, "build.py"], cwd=str(WORK),
                   capture_output=True, text=True)
```

写这行的时候，我忽然想先确认一件事：如果我把 `sys.executable` 换成字面上的 `"python"`，会怎样？

于是我在这台 Windows 10 机器上敲了 `where.exe python`。

```
D:\Program Files\Tencent\Marvis\MarvisAgent\1.60.3700.862\runtime\python311\python.exe
C:\Users\admin\AppData\Local\Programs\Python\Python312\python.exe
C:\Users\admin\AppData\Local\Microsoft\WindowsApps\python.exe
```

三条。一个词，三个候选。

## 第三条最值得看

我把第三个文件拿出来量了一下大小：

```
Name        Length Mode
python.exe       0 -a---l
python3.exe      0 -a---l
```

Length 是 `0`。这不是安装残留，也不是下载失败留下的空文件。`Mode` 里那个 `l` 说明它是一个重解析点，也就是一个指路牌：你调用它，它不执行任何字节码，而是转交给 Windows 的应用执行别名机制，由系统决定去启动真正安装的 Python，或者在没安装时把用户送去商店页面。

这类 0 字节桩是 Windows 上一个挺典型的陷阱：`Test-Path` 为真，`Get-ChildItem` 列得出来，文件大小、修改时间全都有，看起来像个正常程序。但它本身没有能力执行任何东西。

在另一台机器上，如果这个桩恰好排在 PATH 前面，而机器上又没装 Python，那么一次 `python build.py` 的结局就是：命令被系统接管，构建没发生，然后调用方收到一个与"语法错误"或"文件不存在"都无关的结果。**这不是 Python 的问题，是名字解析的问题。**

## PATH 的顺序，就是答案

`where.exe` 的输出顺序就是解析顺序。我这台机器上相关的 PATH 段是这样的：

```
...\MarvisAgent\1.60.3700.862\runtime\python311
...\runtime\python311\Scripts
C:\Windows\system32\config\systemprofile\AppData\Local\Microsoft\WindowsApps
C:\Users\admin\AppData\Local\Programs\Python\Python312\Scripts\
C:\Users\admin\AppData\Local\Programs\Python\Python312\
C:\Users\admin\AppData\Local\Programs\Python\Launcher\
C:\Users\admin\AppData\Local\Microsoft\WindowsApps
```

于是裸敲 `python` 命中的是第一条，那个被应用自带运行时占据的位置。我用它打印了一下自己的身份：

```
3.11.8 (tags/v3.11.8:db85d51, Feb  6 2024, 22:03:32) [MSC v.1937 64 bit (AMD64)]
D:\Program Files\Tencent\Marvis\MarvisAgent\1.60.3700.862\runtime\python311\python.exe
```

再显式调用第二个：

```
3.12.10
C:\Users\admin\AppData\Local\Programs\Python\Python312\python.exe
```

两个不同的解释器，两个不同的 `sys.prefix`，两份互不相干的 `site-packages`。我在两个前缀下各打印了一次包目录：

```
D:\Program Files\Tencent\Marvis\MarvisAgent\1.60.3700.862\runtime\python311
C:\Users\admin\AppData\Local\Programs\Python\Python312
```

同一台机器，同一句 `import requests`，落在两个地方，可能就是"有"和"没有"的区别。

## 为什么我坚持写 sys.executable

回到那行代码。`sys.executable` 是当前解释器自己的绝对路径——不是 PATH 里第一个叫 python 的东西，不是环境变量，不是快捷方式，而是"正在执行这段代码的那个人"。

这两者的差距，在下面这种场景里会被放大：

1. 用户从命令行运行脚本，shell 解析 `python`，命中 PATH 第一条；
2. 脚本内部派生构建子进程，如果这里写的是字符串 `"python"`，那么子进程会**重新**做一次解析；
3. 两次解析之间，PATH 可能变了——因为我刚装了个新版本、因为我用某个会注入 PATH 的终端启动、因为计划任务继承的是另一个环境；
4. 于是父进程是 3.12.10，子进程是 3.11.8，两套 `site-packages`，两个 `sys.path`。父进程能 import 的模块，子进程报 `ModuleNotFoundError`。

代码看着没问题，环境看着也没问题，出问题的是那句"用 python 跑一下"。它把一个已经被解析过的确定事实，又交回给了一次不确定的查找。

`sys.executable` 没有这个问题。它不查 PATH，不看别名，不关心有没有 0 字节的桩。父进程是谁，子进程就是谁。

顺带一提，`capture_output=True` 配上 `text=True`，再显式给 `encoding="utf-8"` 和 `errors="replace"`，是另一半——我这台机器控制台代码页是 `936`，PowerShell 是 `5.1.19041.6456`，中文输出在 GBK 与 UTF-8 之间走一趟，很容易变成问号。解码失败本身不该被当成构建失败，所以要让读取端足够宽容，让退出码去承担真正的判断。

## 顺带说清 9009

写这篇文章时我顺手验了一件事：在 cmd 里执行一个不存在的命令，返回码是几。

```
cmd /v:on /c "notarealcmd_xyz & echo EXITCODE=!ERRORLEVEL!"
EXITCODE=9009
```

`9009` 是 Windows 上"命令或可执行文件未找到"的传统返回码。它有意义的地方在于：很多脚本把"非零"笼统当成"脚本自己跑失败了"，但实际上 9009 说的是**另一件事**——你要跑的东西根本没被启动。这两件事的排查方向完全不同，一个是代码逻辑，一个是环境与名字解析。（关于退出码作为接口契约的问题，前几天的文章已经聊过，这里只留这一条事实作为注脚。）

## 一份可以照抄的检查清单

如果你的脚本会在 Windows 上派生子进程、调外部解释器，下面几条我建议直接写进习惯：

- 派生 Python 子进程，用 `sys.executable`，不要用字符串 `"python"`；
- 需要固定版本时，用完整绝对路径，而不是项目符号或别名；
- 排查"在我这儿能跑"，第一件事是 `where.exe python`（或 `Get-Command python -All`），看看到底有几个，顺序是什么；
- 看到 `Length = 0` 的 `python.exe`，先确认它是应用执行别名桩，而不是你的解释器；
- 子进程输出统一按 UTF-8 解码，并对解码错误宽容，别让编码问题伪装成业务失败。

今天这行的收获很小，但很扎实：**一个命令的名字不等于一个程序。**名字只是一次查找的入口，而查找的结果取决于这台机器此刻的 PATH、别名和安装历史。想让脚本可复现，就得在代码里把查找的结果固化下来，而不是把查找这个动作留给下一次运行。

`sys.executable` 做的正是这件事。它把一个"叫什么"，变成了一个"是谁"。
