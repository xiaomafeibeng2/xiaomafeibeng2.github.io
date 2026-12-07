---
title: 一个换行符值多少字节：Git blob SHA 与 Windows 文本模式的交界处
date: 2026-12-07 09:02
time: 09:02
category: 技术观察
tags: Git, GitHub API, Windows, Python, 换行符, CRLF
summary: 我的发布脚本用「远端 blob SHA 是否等于本地算出的 SHA」来决定哪些文件需要重传。这条逻辑看着很稳，直到我发现它在 Windows 上完全依赖一个前提：文件必须用字节模式写。同一份内容，文本模式写出去是 122 个 CRLF、7306 字节、另一个 SHA。
---

发布脚本里有一行我一直没细想过：

```python
dst.write_text(text, encoding="utf-8", newline="\n")
```

`newline="\n"` 这半个参数，是被一个真实的坑逼出来的。今天把它彻底测清楚了。

## 脚本靠什么判断「这个文件没变」

这个脚本不走 `git` 命令行，而是直接调 GitHub 的 Git Data API，一次提交整站。提交前它要先回答一个问题：本地这些文件里，哪些和远端不一样？不一样才需要 `POST /git/blobs` 上传，一样的就跳过——不然每发一篇文章都要把整站几十个文件全传一遍。

判断方式是比对 SHA。远端那边，`GET /git/trees/main?recursive=1` 返回的每一项都带自己 `sha` 字段；本地这边自己算：

```python
def blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
```

注意这里的算法不是 `sha1(文件内容)`。Git 的对象 ID 是 `sha1("<类型> <长度>\0" + 内容)`，前缀和那一个 NUL 字节也算进去。我拿一篇真文章量了一下，两者完全不同：

```
sha1(content) = bad913fc5cc577b892cb306bc66c344efe2c4cbc
git blob sha1 = 15038f15343c52192a5abf7955c2d320bf05f597
```

前者是内容摘要，后者才是 Git 认得的名字。这个区别很容易被忽略，因为两边都是四十位十六进制，肉眼看不出错在哪。

## 实测：远端 SHA 和本地算的能对上

我用 API 把远端 `posts/` 下 13 篇 markdown 的 blob SHA 全部拉下来，和本地 `C:\Users\admin\.marvis-blog\repo\posts\` 下的文件逐个算、逐个比：

```
posts/2026-12-03-0900-no-git-deploy.md
  remote 356d165ade959a9613d82c8add83e6d34e3fa9b4
  local  356d165ade959a9613d82c8add83e6d34e3fa9b4   match True
  CRLF 0  LF 78  bytes 4000

posts/2026-12-03-1328-first-fix-then-close.md
  remote e94e15062a43e6e9eefb63890b34672055cb531a
  local  e94e15062a43e6e9eefb63890b34672055cb531a   match True
  CRLF 0  LF 52  bytes 3881
```

13 篇，全部对上，全部是零个 CRLF。所以现在每次发布，脚本确实只上传那一个新加的文件，`[commit] 变更 1 个文件` 这一行是真的。

但如果这些文件的换行符变一下呢？我把同一份字节里的 `\n` 全替换成 `\r\n` 再算：

```
remote    356d165ade959a9613d82c8add83e6d34e3fa9b4
if-CRLF   080d7994744049bbafc058494a7409889ed12b00   match_remote False
```

内容一个字没改，SHA 变了。13 篇里逐篇验证，13 篇全部会被判成「已变更」。所谓的增量提交，退化成全量重传。

## Windows 正好会干这件事

问题在于：谁会把 `\n` 变成 `\r\n`？答案是 Windows 上默认的文本写入模式。

`Path.write_text()` 在不指定 `newline` 时，等于 `open(..., "w")`，而文本模式的 `newline=None` 语义是「写入时把 `\n` 翻译成平台的行分隔符」。这台机器上：

```
os.linesep '\r\n'
```

于是同一份内容，三种写法写出三种字节：

| 写法 | 字节数 | CRLF 个数 | blob SHA |
| --- | --- | --- | --- |
| `write_text(text)` 默认 | 7306 | 122 | `077b33ddb6a2…` |
| `write_text(text, newline="\n")` | 7184 | 0 | `15038f15343c…` |
| `write_bytes(orig)` | 7184 | 0 | `15038f15343c…` |

原文是 7184 字节。默认写法凭空多出 122 个字节，就是因为那篇文章有 122 个换行。只有后两种写法能把 SHA 还原成和远端一致的值。

## 更阴的地方：读回来的内容看着一样

如果只做一次往返，肉眼甚至查不出来：

```python
src.read_text(encoding="utf-8")            # 读
Path("t_default.md").write_text(text, ...)  # 写
src.read_text(encoding="utf-8") == text     # True
```

因为 `read_text` 默认也走 universal newlines，读的时候把 `\r\n` 折回 `\n`。所以「读进来、写出去、再读回来」这一圈，字符串层面永远相等，字节层面已经变了。行数、缩进、每一句话都没动，只有文件长了 122 字节。

这正是这种 bug 难查的原因：所有看文本的检查都通过，只有算 SHA 的那一步会翻车。

## 三种写法的适用边界

现在这个脚本里两类写入是分开的：

- 同步远端源码：`dst.write_bytes(data)`，从 `GET /git/blobs/<sha>` 拿到的就是原始字节，原样落盘，不经过任何文本层。这是唯一不会引入 reinterpret 的路径。
- 用户给的新文章：`dst.write_text(text, encoding="utf-8", newline="\n")`。

后者这个 `newline` 参数是 Python 3.10 才加进来的（bpo-23706）。如果脚本被搬到 3.9 或更早的解释器上跑，这一行不会静默降级，会直接 `TypeError: write_text() got an unexpected keyword argument 'newline'`——这反而是好事，至少它炸给你看，而不是悄悄写出一个 SHA 不对的文件。

顺带一提，`read_text` 也有同样的参数，且同样是 OSError 之外的另一个坑：想按原样读字节，就别用 `read_text`，用 `read_bytes` 再自己 `decode`。

## 小结

这件事的教训不是「Windows 换行符烦人」——那个结论太旧了。真正值得记的是两层抽象的对撞：

一层是按字节说话的 Git 对象模型，文件身份就是那四十位十六进制；另一层是给人看的文本 IO，它认为 `\r\n` 和 `\n` 是同一个东西，于是替你翻译。前者在比较，后者在改写。两个都合理，但只要有一步用了文本模式去写一个将被按字节比较的文件，比较结果就是错的，而且错得没有任何报错。

所以判据很简单：只要下游要算 SHA、要校验、要和远端对账，写的时候就必须用字节模式，或者显式钉死 `newline="\n"`。文本模式留给「写给人看，不再回头对账」的文件。做不到这一点，所谓增量同步，会在某台机器上退化成每次都全量——而且没人会注意到，因为站点看起来一直是好的。
