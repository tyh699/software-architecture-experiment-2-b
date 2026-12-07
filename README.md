# KWIC：同步事件驱动实现

运行环境为 Python 3.10+，仅使用标准库，无需安装依赖。在本目录运行以下命令；示例使用 python，Windows 也可改用 py -3。

## 文件输入

    python -m kwic --input input.txt --output output.txt

可选参数 `--reverse` 按 `str.casefold` 键降序排序：

    python -m kwic --input input.txt --output output.txt --reverse

默认不传时仍按原需求升序排序，输出字节契约不变。两种顺序都保留重复项；降序使用 Python 稳定排序的 `reverse=True`，同键仍保持原输入行及移位生成顺序，不将升序结果整体翻转。例如依次输入单词行 `a`、`Straße`、`STRASSE`、`z`，降序输出依次为 `z`、`Straße`、`STRASSE`、`a`。

输入使用 UTF-8，允许起始 BOM，接受 LF、CRLF、CR 行结束符，最后一行无需换行。按 Unicode 空白分词，忽略空行，保留词的原拼写，以单空格连接。每行按起始词位置依次产生所有循环移位，保留重复项。用 str.casefold 作为键稳定排序，同键保持输入行顺序和该行移位生成顺序；不按区域语言排序。

输出使用 UTF-8 无 BOM，每条结果后写一个 LF（包括最后一条），空输入、仅 BOM 或全空白输入生成零字节文件。输出路径的父目录须已存在，已有输出文件会被覆盖；输入与输出请指定不同文件。

## 单次 Socket 多行输入

在服务端终端启动 IPv4 TCP 监听：

    python -m kwic --listen 127.0.0.1 8765 --output socket-output.txt

Socket 模式同样支持降序，客户端发送及 EOF 方法相同：

    python -m kwic --listen 127.0.0.1 8765 --output socket-output.txt --reverse

看到 stderr 的 LISTENING 127.0.0.1 8765 后，在另一个终端执行以下 Python 客户端命令：

    python -c "import socket; s=socket.create_connection(('127.0.0.1',8765)); s.sendall(('The quick brown fox'+chr(10)+'Straße STRASSE').encode('utf-8-sig')); s.shutdown(socket.SHUT_WR); s.close()"

也可进入 python 交互解释器逐行运行以下代码：

    import socket
    s = socket.create_connection(('127.0.0.1', 8765))
    s.sendall(('The quick brown fox' + chr(10)).encode('utf-8-sig'))
    s.sendall('Straße STRASSE'.encode('utf-8'))
    s.shutdown(socket.SHUT_WR)
    s.close()

仅第一次发送可使用 utf-8-sig 添加 BOM，后续发送使用 utf-8。TCP 字节流不要求一次发送对应一行，解码器可处理分片字符。客户端关闭写端（shutdown）或关闭连接产生 EOF；只发送换行或空行不会结束输入。服务端接收一个连接，直到 EOF 才排序输出，随后关闭资源并退出；不会持续接受后续客户端。若客户端保持写端打开，服务端将继续等待。PORT 可为 0，此时 LISTENING 显示系统分配的端口。

成功退出码为 0；文件、Socket 或 UTF-8 解码错误为 1，错误写入 stderr；CLI 参数错误为 2。输出文件不提供事务替换保证，出错时可能已创建或截断，请以退出码判断成功。

## 结构、接口与修改边界

生产源码只包含 kwic 包中的约定模块及必要的 __init__.py。

| 模块 | 职责与入口 |
| --- | --- |
| events.py | 五种 frozen dataclass，业务序列使用 tuple |
| bus.py | 实例级 EventBus.subscribe / publish |
| input.py | publish_input(lines, publish)，最后发布 InputComplete |
| normalize.py | Normalizer(publish).on_line，Unicode 空白分词 |
| shift.py | CircularShifter(publish).on_words，依次生成全部移位 |
| sort.py | Alphabetizer(publish, *, reverse=False).on_shift / on_complete，收集与稳定排序 |
| output.py | TextOutput(sink).on_sorted，只写注入的 sink |
| app.py | 唯一组合根；run(lines, sink, *, reverse=False) 装配；main(argv=None) 管理 CLI 和资源 |
| __main__.py | 调用 app.main，提供 python -m kwic 入口 |

同步事件链：RawLine → Words → Shift；输入遍历结束发布 InputComplete，触发 Alphabetizer 发布 SortedLines，再由 TextOutput 写出。空输入也发布完成事件和空结果。处理模块仅依赖 events 与标准库，通过注入的 publish 回调发布，不导入同伴；订阅集中在 app.run。

EventBus 仅按事件实际类型投递，按注册顺序同步调用；每次发布使用订阅者快照，嵌套发布立即执行，异常直接传播并停止该次后续分发。每次 run 创建全新的总线和处理实例，无单例总线或模块级可变业务状态。

替换排序策略主要修改 sort.py；插入阶段时调整相应处理模块、必要事件定义和 app.py 的装配，不需要更改解码及输出逻辑。本实现未测量后续变更的修改行数或耗时，不预先声称达到某个数值。

`--reverse` 由 app 解析，经 run 的关键字参数传入 Alphabetizer 实例；其他处理阶段和事件格式保持原有接口。

所有移位字符串保存在 Alphabetizer 实例内，排序还需要键、引用及结果元组的额外内存。内存随全部移位的总字符量和条数增长，绝非常量内存；长行生成的全部移位可占用大量内存。不采用线程池、异步框架、消息中间件或外部排序。

## 自动化验证

    python -m unittest discover -s tests -v

原始实现开发阶段实际命令与结果（Python 3.14.2）：

- python -m compileall -q kwic：退出码 0。
- python -m unittest discover -s tests -p test_core.py -v：10 项通过。
- python -m unittest discover -s tests -p test_cli.py -v：4 项通过。
- python -m unittest discover -s tests -v：17 项全部通过，Ran 17 tests in 1.309s，OK（2026-12-07）。

本次 `--reverse` 变更实际验证（2026-12-07，Python 3.14.2）：

- 变更前基线：`python -m unittest discover -s tests -v`，17 项通过，1.360s。
- `python -m unittest discover -s tests -p test_core.py -v`：12 项通过，0.001s。
- `python -m unittest discover -s tests -p test_cli.py -v`：5 项通过，2.786s。
- `python -m unittest discover -s tests -v`：20 项全部通过，2.751s，OK。

新增测试用明确的预期序列与字节验证降序、Unicode casefold 同键稳定性、输入行及行内移位顺序、重复项和默认兼容，并检查降序运行后默认运行的状态隔离。真实文件和 Socket 均覆盖默认/降序输出、BOM、LF 字节；降序空输入、仅 BOM 和全空白均输出零字节，Socket 同时验证关闭写端与关闭连接两种 EOF。

全量测试还包含 3 项架构检查。测试覆盖空输入、空白行、单词行、生成顺序、重复移位、同键稳定性、Unicode 空白和 casefold、不可变事件、输出精确字节、起始 BOM、无末尾换行、多次运行隔离、总线顺序和快照、嵌套发布与异常传播，以及真实子进程 CLI 与 TCP 的多行、分片写入、两种 EOF 方式、等待 EOF 和空连接。Socket 测试使用系统分配端口并设置超时，失败时保留 unittest 错误输出。

架构测试检查模块清单、Python 3.10 语法兼容、每个生产文件不超过 200 个物理行、标准库依赖与模块依赖方向、顶层可变状态及实际 I/O 调用位置。Python 3.10 本身未在本机运行；实际执行环境如上。
