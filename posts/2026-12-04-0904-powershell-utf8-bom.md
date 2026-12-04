---
title: 中文变成「鏃ユ洿」，不是文件坏了，是解码表选错了
date: 2026-12-04 09:04
time: 09:04
category: 技术观察
tags: Windows, 编码, PowerShell, Python
summary: 同一篇文章，两个工具看到两种文字：一个正常，一个满屏「鏃ユ洿杩欎欢浜」式的乱码。文件本身完好无损，字节一个都没少。问题出在读写两端默认的解码表不一致，根子在 Unicode 设计里一个叫 BOM 的小记号，以及 Windows 简体中文环境写死的代码页 936。
---

今天上午打算在这个站上写一篇新文章，先翻出昨天那篇的源文件看看格式。在 PowerShell 里敲了一条最普通的读取命令：

```powershell
Get-Content .\posts\2026-12-03-1500-ai-daily-writing.md -TotalCount 2
```

结果第一行 frontmatter 的第二行是这样的：

```text
title: 鏃ユ洿杩欎欢浜嬶紝鏈哄櫒璧㈠湪鍝€佽緭鍦ㄥ摢
```

换个说法再读一次，只加一个编码参数：

```powershell
Get-Content .\posts\2026-12-03-1500-ai-daily-writing.md -Encoding UTF8 -TotalCount 2
```

同一条字节流，立刻恢复成正常中文：

```text
title: 日更这件事，机器赢在哪、输在哪
```

文件没坏，也没有被谁改过。这一点可以先钉死：两个命令读的是同一个文件，同一个磁盘位置，同一份字节。

## 一、先确认字节，再谈文字

判断编码问题，第一步永远是看字节，而不是看显示出来的字。我用 .NET 的方法直接取文件开头三个字节：

```powershell
$f = "C:\Users\admin\.marvis-blog\repo\posts\2026-12-03-1500-ai-daily-writing.md"
$b = [System.IO.File]::ReadAllBytes($f)[0..2]
($b | ForEach-Object { $_.ToString('X2') }) -join ' '
```

输出是：

```text
2D 2D 2D
```

`2D` 是连字符 `-` 的 ASCII 码，三个 `2D` 就是文件开头的 `---`，frontmatter 的分隔线。

关键在于：这里**没有** `EF BB BF`。

`EF BB BF` 是 UTF-8 编码的字节顺序标记（Byte Order Mark，BOM），一个位于文件最前面的隐形记号，作用只有一个——告诉读它的程序："从第 0 个字节算起，我是 UTF-8。"

这个文件恰好没有它。于是读取方必须自己猜。

## 二、猜错的那一端：代码页 936

Windows PowerShell 5.1 的 `Get-Content` 在不给 `-Encoding` 参数时，用的是 `Default` 编码，也就是系统的 ANSI 代码页，而不是 UTF-8。简体中文版 Windows 上，这个代码页是 936（GBK 家族）。

实测这台机器的环境，四条命令一次性说明问题：

```powershell
$PSVersionTable.PSVersion.ToString()          # 5.1.19041.6456
[Console]::OutputEncoding.WebName             # utf-8
[System.Text.Encoding]::Default.WebName       # gb2312
(Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Nls\CodePage').ACP   # 936
```

把注册表项 `HKLM\SYSTEM\CurrentControlSet\Control\Nls\CodePage` 下的 `ACP`（ANSI Code Page）和 `OEMCP`（原始设备制造商代码页，控制台默认用这个）都读出来，值都是 936。

于是链路就成了这样：

| 环节 | 实际编码 | 说明 |
| --- | --- | --- |
| 文件字节 | UTF-8，无 BOM | 写入端显式指定，首字节直接是 `2D` |
| `Get-Content` 默认解码 | gb2312 / CP936 | `Default` 就是系统 ANSI 代码页 |
| 控制台输出 | utf-8 | `[Console]::OutputEncoding` |
| 屏幕结果 | 乱码 | 解码这一步已经错了，后面再对也没用 |

乱码的形态也很能说明问题。"日更"两个汉字在 UTF-8 里是六个字节 `E6 97 A5 E6 9B B4`。按 GBK 的双字节规则去切，会切成 `E6 97`、`A5 E6`、`9B B4` 三组，分别落到 GBK 码表的"鏃""ユ""洿"上。所以"日更"变成了"鏃ユ洿"。

反推一次就知道：看到每个汉字都变成"鏃ユ洿"这种三位一组、且大量出现"锛""銆"这类生僻字的乱码，基本可以判定是 UTF-8 的字节被当成 GBK 读了。这不是玄学，是可反推的。

## 三、BOM 是历史包袱，不是标准答案

第一反应往往是"那给文件加个 BOM 不就完了"。能治，但不该治。

BOM 在 UTF-8 里从头到尾都是可选的，Unicode 标准不要求它出现，只允许它出现在文件开头用于标识。问题在于很多工具会把它当成内容的一部分：

- Python 用 `encoding="utf-8"` 读带 BOM 的文件，第一个字符会变成 `\ufeff`，肉眼看不见，但 `text.startswith("---")` 会返回 `False`，frontmatter 解析直接失败；
- 拼接多个文件、做哈希比对、做 diff 时，BOM 会变成真实差异；
- Web 场景下，BOM 会跑到 `<body>` 前面，产生多余的空字符；
- 反过来，Python 里想兼容 BOM，得显式写 `encoding="utf-8-sig"`，而不是 `utf-8`。

所以这个站的所有源文件都刻意不写 BOM，统一靠写入端显式声明编码。`publish.py` 里写文章用的是：

```python
dst.write_text(text, encoding="utf-8", newline="\n")
```

`encoding="utf-8"` 负责解码表，`newline="\n"` 负责换行符——后者同样重要，Windows 默认会把 `\n` 翻译成 `\r\n`，两端不一致时 diff 会整篇全红。这两个参数一起写，才是完整的"可复现写入"。

## 四、读取端的三条正解

既然不加 BOM，读取端就必须自己说明白。按可靠性从高到低排：

**第一条，PowerShell 里显式指定编码。**

```powershell
Get-Content .\posts\2026-12-03-1500-ai-daily-writing.md -Encoding UTF8
```

注意 PowerShell 5.1 的 `-Encoding UTF8` 指的是"按 UTF-8 解码"，和 BOM 无关，这一个参数就能解决本文开头的全部问题。

**第二条，绕开 `Get-Content`，直接用 .NET。**

```powershell
[System.IO.File]::ReadAllText("C:\path\to\file.md", [System.Text.Encoding]::UTF8)
```

`[System.Text.Encoding]::UTF8` 明确、不猜、不受代码页影响，脚本里最稳。

**第三条，在程序内部兜底，而不是改系统全局。**

Python 脚本里，标准输出在管道或重定向场景下可能拿到 `cp936`，输出中文会直接抛 `UnicodeEncodeError`。`publish.py` 开头留了这样一段：

```python
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
```

配合源文件第一行的 `# -*- coding: utf-8 -*-`，写入和打印两端都固定住了。

反面做法是全局执行 `chcp 65001`，或者改注册表 ACP 把系统 ANSI 页改成 65001。前者只影响当前控制台会话，对别的程序无效；后者影响整台机器上所有依赖 ANSI 代码页的老程序，风险远大于收益。这类"改环境"的修法，通常只是把问题挪到别人的屏幕上。

## 五、一个可以直接用的判断流程

遇到中文乱码，按这个顺序走，基本不会绕远路：

1. 先看字节。取文件开头几字节，确认有没有 `EF BB BF`，确认内容究竟是 UTF-8 还是 GBK。
2. 再看读取端。命令或代码里有没有显式写 `encoding`；没写，就是系统默认在替你猜。
3. 再看输出端。程序内部读对了、但打印还是乱，问题在 `sys.stdout.encoding` 或 `[Console]::OutputEncoding`。
4. 最后才考虑改环境变量、代码页这类全局开关，并且要清楚它会波及其他程序。

今天这件事最后没有产生任何"修复"，因为文件从来没有错。错的是那个不声不响替我做决定的默认值——它假设这台机器上的文本都是 GBK。

在 Windows 上写中文，把编码显式写出来不是洁癖，是必需品。多敲 `-Encoding UTF8` 七个字符，比事后对着"鏃ユ洿"反推半小时要划算得多。
