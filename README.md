# cronlens

把 cron 表达式翻译成人话（中文 + 英文），并算出接下来几次运行时间。
零第三方依赖，Python 3.10+ 标准库即可。

Parse, explain (in Chinese and English) and predict cron expressions.
Zero third-party dependencies; Python 3.10+ standard library only.

**在线演示 / Live demo:** https://manwcismo.github.io/cronlens/

## 功能 / Features

- 解析标准 5 字段 cron（分 时 日 月 周）：`*`、`*/n`、`a-b`、`a-b/n`、
  逗号列表、单值，支持 `a/n` 简写
- 月份名 `JAN`–`DEC`、星期名 `SUN`–`SAT`（大小写不敏感），周日可用 0 或 7
- 别名：`@hourly` `@daily` `@midnight` `@weekly` `@monthly` `@yearly` `@annually`
- 非法表达式给出清楚的报错，指出是哪个字段、什么问题
- 中英文人话翻译：「每天 09:00」「每周一至周五 09:30」「每 15 分钟」
- 计算接下来 N 次运行时间，正确处理日/周的 OR 语义、闰年、月末
- 命令行工具 + Python 库 + 纯 JS 网页演示（`docs/index.html`，无 CDN）

## 安装 / Install

```bash
git clone https://github.com/manwcismo/cronlens.git
cd cronlens
pip install .
```

不安装也能直接在项目目录里用：`python -m cronlens "..."`。

You can also run it straight from the project directory without
installing: `python -m cronlens "..."`.

## 用法 / Usage

```bash
$ cronlens "*/15 9-17 * * 1-5" --from 2026-12-26T10:00:00
表达式 / Expression: */15 9-17 * * 1-5
中文: 每周一至周五 09:00–17:59，每 15 分钟
English: Every 15 minutes, 09:00–17:59, every Monday through Friday
接下来 5 次运行（起点 2026-12-26 10:00:00）:
  2026-12-28 09:00 (周一 Mon)
  2026-12-28 09:15 (周一 Mon)
  2026-12-28 09:30 (周一 Mon)
  2026-12-28 09:45 (周一 Mon)
  2026-12-28 10:00 (周一 Mon)
```

选项 / Options:

| 选项 | 说明 |
| --- | --- |
| `--next N` | 显示接下来 N 次运行（默认 5）/ show N upcoming runs (default 5) |
| `--lang zh\|en\|both` | 描述语言（默认 both）/ description language (default both) |
| `--validate` | 只校验，退出码 0 = 有效、1 = 无效 / validate only; exit 0 = valid, 1 = invalid |
| `--from ISO` | 起点时间，如 `2026-12-26T10:00:00`，也接受 `2026-12-26`、`...Z`（默认现在）/ start time (default: now) |
| `--version` | 打印版本 / print version |

```bash
cronlens "@daily" --validate        # valid / 有效: @daily  (exit 0)
cronlens "61 * * * *" --validate    # invalid / 无效: ...   (exit 1)
cronlens "30 9 * * MON-FRI" --next 3 --lang zh
cronlens "0 0 30 2 *"               # 描述照常打印，但无下次运行，exit 1
```

退出码：0 = 成功（或 `--validate` 有效）；1 = 表达式无效 / `--from`
无效 / 10 年内无下次运行；2 = 参数错误（如 `--next 0`）。
Exit codes: 0 = ok, 1 = invalid expression / bad `--from` / no run
within 10 years, 2 = bad option value.

## Python 库 / Library API

```python
from datetime import datetime
from cronlens import parse, describe, next_runs, CronError

describe("30 9 * * 1-5", "zh")   # '每周一至周五 09:30'
describe("30 9 * * 1-5", "en")   # 'Every Monday through Friday at 09:30'

next_runs("0 0 29 2 *", datetime(2025, 1, 1), 1)
# [datetime.datetime(2028, 2, 29, 0, 0)]

expr = parse("*/15 9-17 * * 1-5")
expr.minutes          # frozenset({0, 15, 30, 45})
expr.matches(datetime(2026, 12, 28, 9, 30))   # True (Monday)
expr.next_after(datetime(2026, 12, 26, 10, 0))

try:
    parse("61 * * * *")
except CronError as e:
    print(e)  # invalid minute field '61': value 61 out of range 0-59
```

## 语义说明 / Semantics

- **日与周的 OR 规则**：当「日」和「周」两个字段都受限（都不是覆盖全范围）
  时，满足任意一个就运行，这是标准 cron 的行为。例如 `0 9 15 * 1`
  在每月 15 日**以及**每个周一的 09:00 都运行。只有一个受限时由它决定。
- 下一次运行是**严格晚于**起点的第一次运行：起点正好落在运行时刻，
  返回的是下一次。
- 搜索采用逐字段跳步（跳月/跳日/跳时/跳分），不是逐分钟扫描；
  四年一遇的 2 月 29 日也能瞬间算出。不可能的表达式（如 `0 0 30 2 *`）
  在向前搜索 10 年无结果后报错。

- **Day-of-month / day-of-week OR rule:** when both fields are restricted,
  a day matches if *either* matches (classic cron behaviour). For example
  `0 9 15 * 1` fires at 09:00 on the 15th *and* on every Monday.
- Next runs are strictly after the start time.
- The search jumps field by field rather than scanning minute by minute;
  impossible expressions (e.g. `0 0 30 2 *`) raise `CronError` after a
  10-year search horizon.

## 限制 / Limitations

- 只支持标准 5 字段：不支持秒字段、年字段，也不支持 Quartz 风格的
  `L`、`W`、`#`、`?` 和 `@reboot`。
- 范围不能跨界回绕：`FRI-MON` 不合法，请写成 `5,6,0,1` 或 `FRI-SUN,MON`。
- 时间按本地朴素时间（naive datetime）计算，不处理时区与夏令时；
  传入带时区的 `datetime` 时结果保留同一时区，但不做 DST 修正。
- 人话翻译覆盖常见模式；非常复杂的组合会给出可读的字段拼接描述，
  而不是一句自然的句子。

- Standard 5 fields only: no seconds/year fields, no Quartz `L`/`W`/`#`/`?`,
  no `@reboot`.
- Ranges do not wrap: `FRI-MON` is invalid; write `5,6,0,1` instead.
- Times are naive local times; time zones and DST transitions are not
  adjusted.
- Descriptions cover common patterns; very complex combinations fall back
  to a readable field-by-field description.

## 测试 / Tests

```bash
python -m unittest discover -v
```

## 许可证 / License

MIT © manwcismo
