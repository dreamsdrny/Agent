# Jarvis — Python 个人 AI 助手

一个"贾维斯"式的本地 Agent：通过自然语言驱动 LLM 调用工具，实际操作你的电脑 ——
读写文件、执行命令、写代码、文件整理、量化分析、控制鼠标键盘，支持语音对话、唤醒词与定时任务。

## 快速开始

```powershell
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置 API (复制模板后填入你的 Key)
Copy-Item .env.example .env
notepad .env

# 3. 启动 (四种模式)
python main.py           # 文字 CLI
python main.py --voice   # CLI 语音模式 (方案 A)
python main.py --wake    # 唤醒词模式 (说 "贾维斯" 激活)
python main.py --web     # Web 界面 + 浏览器语音 (方案 B, 推荐 Edge)
```

默认接入 DeepSeek (`deepseek-chat`)。改 `.env` 三个值即可切换任何 OpenAI 兼容接口
（通义千问 / OpenAI / Ollama 本地模型，见 `.env.example` 注释）。

## 语音对话

### 方案 A：CLI 语音模式 (`--voice`)

```powershell
pip install -r requirements-voice.txt
```

- **耳朵 (ASR)**：硅基流动 SenseVoice（免费），[注册](https://cloud.siliconflow.cn)后在 `.env` 填 `ASR_API_KEY`
- **嘴巴 (TTS)**：edge-tts 微软神经网络音色（免费免 Key），`TTS_VOICE` 可换音色
- **交互**：回车开始说话 → 停顿 0.8s 自动结束 → 回答自动朗读；也可直接打字
- 录音断句用能量 VAD（零重型依赖），嘈杂环境调高 `VOICE_THRESHOLD`
- 危险操作确认仍在终端按键（y/a/n）

### 方案 B：Web 界面 (`--web`)

```powershell
pip install -r requirements-web.txt
python main.py --web     # 打开 http://127.0.0.1:8000
```

- **零额外 Key**：语音识别/朗读用浏览器 Web Speech API（**推荐 Edge**，中文识别走微软服务，国内可用）
- 🎤 按钮开关连续聆听；朗读时自动暂停收音防回声，可随时打断
- 朗读音色可选：浏览器自带 / 服务端 edge-tts 晓晓（更自然）/ 关闭
- 危险操作在网页弹窗确认（允许一次 / 始终允许 / 拒绝）
- 每个浏览器连接独立会话，互不串扰

### 语音架构（可插拔，便于后续开发）

```
voice/recorder.py   麦克风录音 + 能量VAD断句 (sounddevice)
voice/asr.py        ASR 后端工厂: cloud (OpenAI兼容接口), 可扩展 local whisper
voice/tts.py        edge-tts 合成 + Windows MCI 播放 + 朗读文本清洗
voice/loop.py       CLI 语音主循环
web/server.py       FastAPI + WebSocket, 每连接独立 Agent
web/static/         前端: 流式对话 / 工具可视化 / 确认弹窗 / Web Speech API
core/safety.py      确认通道抽象: TerminalChannel / WebChannel (可扩展语音确认)
```

换 ASR/TTS 供应商只需改 `voice/asr.py` / `voice/tts.py` 一个文件；
`Agent.run()` 返回最终回答文本，任何新交互层（语音/网页/IM机器人）都能直接复用。

## 内置命令

| 命令 | 说明 |
|---|---|
| `/help` | 帮助 |
| `/tools` | 列出可用工具 |
| `/clear` `/new` | 开启新对话 |
| `/sessions` | 列出已保存的历史会话 |
| `/load <id>` | 恢复指定历史会话 |
| `/delete <id>` | 删除指定会话 |
| `/tasks` | 查看定时任务 |
| `/exit` | 退出 |

## 内置工具

| 工具 | 风险 | 说明 |
|---|---|---|
| `read_file` | 🟢 read | 读取文本文件 |
| `list_directory` | 🟢 read | 列目录 |
| `find_files` | 🟢 read | 通配符搜索文件 |
| `find_duplicates` | 🟢 read | 按大小+SHA256 查重复文件 |
| `write_file` | 🟡 write | 写文件（可配置免确认） |
| `move_files` | 🟡 write | 批量移动/重命名 |
| `organize_files` | 🟡 write | 按类型/日期归类（默认先预览） |
| `delete_file` | 🔴 danger | 删除文件（始终确认） |
| `run_command` | 🔴 danger | PowerShell 命令（始终确认） |
| `run_python` | 🔴 danger | 直接运行 Python（代码自修复） |

安全确认选项：`y` 允许一次 / `a` 本会话始终允许该工具 / `n` 拒绝（默认）。

## 可靠性 (P1)

- **会话持久化**：对话自动存入 `data/sessions.db`（SQLite，零依赖），重启后 `/sessions` 查看、`/load <id>` 恢复，含完整工具调用历史。`--no-save` 可关闭。
- **上下文压缩**：对话超 ~24k token 自动把旧历史摘要成备注，保留最近消息；在 user 边界切割，绝不拆散工具调用组。
- **代码自修复**：`run_python` 运行代码，报错读 traceback 自动修改重跑（最多 3 轮），交付前验证。
- **文件整理**：`organize_files` 按类型/日期归类（先 `dry_run` 预览再执行）；`find_duplicates` 精确查重。

## 智能增强 (P2)

### 量化模块 (`tools/quant/`)

```powershell
pip install -r requirements-quant.txt
```

免费无需 Key（akshare 数据源）。直接说「茅台最近 MACD 怎么样」「回测茅台均线策略」：

| 工具 | 说明 |
|---|---|
| `search_stock` | 名称→代码（茅台→600519），代码名称表本地缓存 7 天 |
| `get_kline` | 日/周/月K线（前/后复权），存 CSV 供 `run_python` 自定义分析 |
| `get_quote` | 最新报价（最近交易日收盘，避开易限流的实时端点） |
| `calc_indicator` | MA/EMA/MACD/RSI/KDJ/BOLL（MACD 用国内惯例 柱=2×(DIF−DEA)） |
| `backtest_strategy` | 均线交叉/RSI/买入持有回测，**次日成交防前视**、含手续费，输出年化/回撤/夏普/胜率 |

> 数据源用稳定的历史端点；东财偶发 IP 限流时返回友好提示（等几分钟重试），不会抛原始异常。回测仅供参考，不构成投资建议。

### 任务规划器 (`core/planner.py`)

复杂多步任务先 `create_plan` 拆成 TODO，逐步执行并 `update_plan` 更新进度（⬜🔄✅❌），`show_plan` 查看。简单任务直接做。

### 长期记忆 (`memory/knowledge.py`)

`remember` 记下用户偏好/事实（跨会话），`recall` 回忆，`forget_memory` 删除。记忆自动注入系统提示词，与对话历史（sessions）互补：sessions 记"聊过什么"，knowledge 记"用户是谁/偏好什么"。

## 主动交互 (P3)

### 唤醒词 (`--wake`)

```powershell
python main.py --wake    # 说 "贾维斯" 激活，再说指令
```

- 待机时**本地能量检测**（免费），有人说话才调 ASR 匹配唤醒词，省流量
- 唤醒词可自定义（`.env` 的 `WAKE_WORD`，逗号分隔多个，默认 `贾维斯,jarvis`）
- 支持同句「贾维斯，打开记事本」或分两句（唤醒后说"在的，请说"再听指令）
- 零新依赖（复用录音器+ASR）；相比 onnxruntime 唤醒词模型，避开 Python 3.14 兼容风险、支持任意中文词

### 语音确认

语音模式下危险操作（删除/命令/鼠标键盘）**朗读询问** → 你语音回答：
- 「确认/确定/允许/是」→ 执行一次
- 「始终/一直/都允许」→ 本会话始终允许该工具
- 「取消/不」或超时未回应 → 拒绝

`.env` 的 `VOICE_CONFIRM=false` 可改回终端按键确认。与终端/网页确认共用同一套安全分级。

### 定时任务

```
你：每天早上8点汇总茅台行情
Jarvis：add_task(prompt="汇总茅台行情", schedule="daily 08:00")
```

| 工具 | 说明 |
|---|---|
| `add_task` | 添加任务，日程 `daily 08:00` / `every 30m` / `every 2h` |
| `list_tasks` | 查看任务与下次执行时间（CLI 也可 `/tasks`） |
| `remove_task` / `toggle_task` | 删除 / 启停任务 |

- 后台线程调度，任务持久化到 `data/schedules.json`（重启保留），结果记入 `logs/scheduled.log`
- **无人值守安全**：定时任务拒绝一切危险操作（删除/命令/鼠标键盘），只读/写入放行
- 每次执行用独立 Agent，不干扰交互会话；CLI/语音模式启动时自动运行调度器

## 电脑控制 (Computer Use)

让 Jarvis 看懂屏幕并操作鼠标键盘，像人一样用电脑。

```powershell
pip install -r requirements-computer.txt
python main.py    # 直接说「打开记事本写首诗保存到桌面」
```

**三条观察路线**（DeepSeek 无视觉能力，故优先文本路线）：

| 路线 | 原理 | 模型 |
|---|---|---|
| ⭐ UIA 元素树 | `get_ui_tree` 把窗口按钮/输入框导出成带编号文本 → `click_element(编号)` | DeepSeek 即可，零额外 Key |
| 截图 + 视觉 | `screenshot` → `analyze_screen` 让 VLM 定位坐标 → `click(x,y)` | 需配 `VISION_*`（qwen-vl-max 等） |
| Set-of-Mark | `screenshot_marked` 给元素画框标号 → VLM 选编号 → `click_element` | 需配 `VISION_*` |

标准 Win32/WPF/Office/资源管理器走 UIA 最稳；Electron/游戏/自绘界面 UIA 可能为空，自动提示转视觉路线。

**五重安全保护**（`core/guard.py`，所有输入动作强制经过）：
1. 紧急停止：全局热键 **Ctrl+Alt+Q**（或说"停下"触发 `emergency_stop`）；鼠标甩到屏幕左上角也中断
2. 速率限制：动作间隔 ≥0.3s
3. 动作预算：30s 内最多 50 次，防死循环乱点
4. 敏感窗口：标题含 密码/银行/支付 等自动拦截
5. 审计日志：每次动作记入 `logs/actions.jsonl`

所有鼠标键盘工具为 🔴 danger 级，需确认；屏幕内容视为数据而非指令（防提示注入）。

## 架构

```
main.py            入口 (文字 / --voice / --wake / --web)
core/
  llm.py           OpenAI 兼容客户端 (流式 + 工具调用 + 重试 + 摘要)
  agent.py         ReAct 主循环 + 持久化 + 上下文压缩
  context.py       token 估算 + 超长自动摘要压缩
  safety.py        风险分级确认网关 (终端/Web 通道)
  guard.py         电脑控制安全守卫 (急停/限速/预算/敏感窗口/审计)
memory/
  sessions.py      SQLite 会话持久化 (列出/恢复/删除)
  knowledge.py     长期记忆 (用户偏好/事实, 注入提示词)
core/planner.py    任务规划器状态 (TODO 拆解/进度)
core/scheduler.py  定时任务调度器 (后台线程/持久化/无人值守安全)
tools/
  base.py          Tool 基类 + @register 注册中心
  filesystem.py    文件工具
  shell.py         命令执行
  coding.py        run_python (代码自修复)
  organizer.py     文件整理 + 查重
  planner.py       规划工具 (create/update/show_plan)
  memory.py        记忆工具 (remember/recall/forget)
  scheduler.py     定时任务工具 (add/list/remove/toggle_task)
  quant/           量化: market/indicators/backtest
  computer/        电脑控制: screen/input/ui_tree/windows/vision
ui/
  cli.py           rich 终端 (流式 Markdown + 工具过程可视化)
voice/             方案 A: recorder/asr/tts/loop + confirm(语音确认)/wakeword(唤醒词)
web/               方案 B: server.py + static/index.html
```

**新增工具**：在 `tools/` 下写一个继承 `Tool` 的类，加 `@register` 装饰器，
在 `tools/__init__.py` 中 import 该模块即可，核心代码零改动。

## 路线图

- [x] P0: 对话 + 流式输出 + 工具循环 + 文件/命令工具 + 安全确认
- [x] P1: 会话持久化、上下文压缩、代码自修复、文件整理工具
- [x] P3(部分): 语音对话 —— 方案 A (CLI 语音) + 方案 B (Web 界面 + 浏览器语音)
- [x] Computer Use: 电脑控制 G1(输入/截图/窗口) + G2(UIA元素树) + G3(视觉/Set-of-Mark)
- [x] P2: 任务规划器、长期记忆、量化模块 (行情/指标/回测)
- [x] P3: 唤醒词、语音确认、定时任务
- [ ] 后续可选: G4 操作宏录制回放、本地唤醒词模型(openWakeWord)、完整 cron 日程、Web 端定时任务管理