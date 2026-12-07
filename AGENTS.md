# KWIC 事件驱动实现架构契约

姓名：唐远航  
学号：2026140745  
用途：实验二 Round 2，在本仓库生成产物 B 时遵守。

功能范围以同目录 REQUIREMENT.md 为准。本文件约束实现结构与工作方式，不增加业务功能。

## 1 质量属性优先级与理由

可修改性 > 可测试性 > 性能；功能正确性和输入输出契约一致是前提。

- 可修改性：替换排序策略或插入处理阶段时，应能定位处理模块和组合根，不修改无关的解码与输出逻辑。理由：本实验要测量真实变更的修改扩散，边界必须可辨认。
- 可测试性：分词、移位、排序与事件分发可在不打开真实文件或 Socket 的情况下测试，同时保留真实 Socket 集成测试。理由：区分业务错误和适配错误。
- 性能：允许同步分发与内存排序，不引入线程池或消息中间件；README 说明全局排序的内存限制，不得声称常量内存。

上述是目标，不预先声称达到某个改动行数或耗时；实际变更后测量。

## 2 模块划分与职责

生产源码使用 kwic 包：

| 模块 | 一句话职责 |
|---|---|
| kwic/events.py | 定义不可变事件及 payload，不包含处理或 I/O。 |
| kwic/bus.py | 实例级同步事件总线，按注册顺序通知匹配事件的订阅者。 |
| kwic/input.py | 遍历注入的文本流，发布原始行及最终完成事件。 |
| kwic/normalize.py | 订阅原始行，按 Unicode 空白分词、跳过空行并发布词事件。 |
| kwic/shift.py | 订阅词事件，按起始位置生成全部循环移位并逐条发布。 |
| kwic/sort.py | 收集移位，收到完成事件后稳定排序并发布有序结果。 |
| kwic/output.py | 订阅有序结果，向注入的文本 sink 输出 LF 结尾的行。 |
| kwic/app.py | 唯一组合根，解析 CLI、装配组件、管理文件与 Socket 生命周期。 |
| kwic/__main__.py | 仅调用 app.main，提供 python -m kwic 入口。 |
| tests/ | 保存总线、阶段及文件与 Socket 端到端测试。 |

允许必要的 __init__.py，不另建配置中心、插件框架、仓储或其他生产模块；认为清单有冲突时先说明，不静默增加模块。

依赖方向：events 只依赖标准库；bus 可依赖 events；input、normalize、shift、sort、output 只依赖 events 和标准库，不导入彼此或 app；app 可导入上述模块装配；__main__ 只依赖 app。处理器通过注入的 publish 回调发布事件，不查找全局总线或同伴实例。

## 3 关键接口与数据格式

### 3.1 事件契约

事件使用 frozen=True 的 dataclass；事件与嵌套业务 payload 不含可变 list、dict、set，不携带文件句柄、Socket 或处理器引用。

- RawLine(text: str)：已解码的一行，允许带行结束符。
- Words(items: tuple[str, ...])：非空词元组，保持原拼写。
- Shift(text: str)：一条以单空格连接的完整移位行。
- InputComplete()：本次输入事件已全部发布。
- SortedLines(items: tuple[str, ...])：稳定排序后的完整结果，可为空。

事件链为 RawLine → Words → Shift；InputComplete 触发排序并发布 SortedLines。空输入仍发布完成事件并输出空结果。

### 3.2 总线契约

- EventBus.subscribe(event_type: type, handler: Callable[[object], None]) -> None。
- EventBus.publish(event: object) -> None。

仅投递给事件实际类型对应的订阅者；同步按注册顺序调用。一次发布固定当前订阅者快照；嵌套发布立即同步执行。处理器异常向调用者传播，不静默吞掉。订阅表属于实例，每次运行创建新总线。

### 3.3 处理和应用接口

- publish_input(lines: Iterable[str], publish: Callable[[object], None]) -> None：遍历、发布 RawLine，最后发布 InputComplete；不做实际 I/O 或排序。
- Normalizer、CircularShifter、Alphabetizer 通过构造函数接收 publish 回调；分别提供 on_line(RawLine)、on_words(Words)、on_shift(Shift) 与 on_complete(InputComplete) 等对应处理入口。注册集中在 app。Alphabetizer 可以保留自己的实例级移位列表，不跨模块共享该列表。
- TextOutput(sink: TextIO).on_sorted(event: SortedLines) -> None：只写入注入的 sink。
- app.run(lines: Iterable[str], sink: TextIO) -> None：创建新总线和组件、注册并触发输入；供无 OS I/O 集成测试调用。
- app.main(argv: list[str] | None = None) -> int：CLI 入口，管理实际资源和退出码。

CLI 参数名可自行选择并在 README 写明；不修改需求中的功能与字节契约。文件和 Socket 使用 utf-8-sig 文本流去除起始 BOM；输出明确使用 UTF-8 和 LF。

## 4 明确禁止项及核查方式

1. 禁止模块级可变业务状态和单例总线；检查顶层赋值及全局引用，常量不在此限。
2. 禁止处理模块直接导入或调用同伴处理模块；检查 import 和调用，订阅装配仅在 app。
3. events、bus、input、normalize、shift、sort、output 不得实际打开文件、创建 Socket、读取 CLI 参数或打印状态；检查调用位置，I/O 由 app 创建并注入。
4. 禁止修改已发布事件的 payload；检查冻结 dataclass 与 tuple，处理器私有实例状态允许变化。
5. 仅使用 Python 标准库，不引入消息代理、异步框架、数据库或第三方依赖。
6. 单个生产 Python 文件最多 200 个物理行，含空行与注释；tests 不限，不拆成清单外文件规避职责约束。
7. 禁止增加未来业务功能或未使用扩展点；本同步小系统不增加插件发现、持久化与重试框架。
8. 未实际执行测试不得称通过；无法执行时保留错误并说明，不删除失败证据。

## 5 对 AI 工作方式的要求

1. 编码前在会话中列出模块、关键接口与事件链，先自检契约，再自主完成实现；不额外等待确认。
2. 每完成可测试模块或总线，编写或运行相关测试，记录真实命令和结果。
3. 最后执行全量测试，至少覆盖：空行与单词行、重复移位、稳定同键排序、Unicode 空白与 casefold、BOM 与输出字节、总线顺序及异常传播、两次运行状态隔离、文件和多行 Socket 一致性及 EOF。
4. 最后检查模块清单、依赖方向、实际 I/O 位置、不可变事件及生产文件行数，并在会话报告；不满足则修正并重测。
5. README 包含真实文件/Socket 命令、客户端结束输入方法、测试命令与结果、同步事件链和内存限制。保持 REQUIREMENT.md 与本 AGENTS.md 不变。
