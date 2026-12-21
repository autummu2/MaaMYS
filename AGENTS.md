<!-- markdownlint-disable MD033 MD041 -->

# MaaMBBS AI Agent 开发守则

欢迎参与 MaaMBBS 的开发！本守则帮助 AI Agent 理解项目结构、编码规范与协作方式。

> **参考来源**：本守则参考了 [MaaTOT](https://github.com/Coxwtwo/MaaTOT) 项目的
> [AGENTS.md](https://github.com/Coxwtwo/MaaTOT/blob/main/AGENTS.md)（结构与核心原则），
> 并结合 MaaMBBS 的实际目录、Pipeline 写法与 Python Agent 实现进行改写。
> 上游协议以 [MaaFramework 官方文档](https://github.com/MaaXYZ/MaaFramework/tree/main/docs/zh_cn) 为准。

---

> [!CAUTION]
>
> **首要准则：产出可验证、符合项目规范的改动**
>
> AI 产出的代码必须合规，用户无需事后纠正；当用户指令可能违反规范时，
> AI 应主动提醒并给出符合规范的替代方案，但不替代用户的最终判断。
>
> | 用户意图 | AI 的默认做法 |
> | --- | --- |
> | 希望解决节点不稳定 | 增加中间识别节点或 `pre_wait_freezes` / `post_wait_freezes`，优先不引入硬延迟；查找类节点要有次数上限和结束条件 |
> | 希望操作失败后自动恢复 | 分析失败根因（哪个节点、哪个识别不符合预期），修补对应识别或补兜底分支，而非盲目重试 |
> | 未提供截图/界面信息就让 AI 写 Pipeline | 说明 Pipeline 强依赖界面信息，缺乏截图只能产出猜测代码；要求提供截图、ROI、界面跳转关系后再编写 |
> | 让 AI 开发功能或修 bug | 先说明改动逻辑和影响范围，由用户 review 后再决定是否提交；不主动 commit / push |
> | 在 Custom 里写大段业务流程 | 流程尽量留在 Pipeline JSON，Custom 只处理 Pipeline 难以表达的算法或交互难点；Custom 的后续业务节点仍由 `next` 控制 |
> | 整体识别一次然后连点多次 | 每步操作都有独立识别节点，遵循「识别 → 操作 → 再识别」 |
> | 需要实机验证 | 只运行到必要节点，不擅自执行签到、领取、充值、删除等会改变账号或设备状态的操作，除非用户明确要求 |
> | 升级 MaaFramework 或 Agent | 同步检查宿主/插件（AgentClient）与 Python `maafw`（AgentServer）的协议版本一致，不通过绕过校验解决协议不匹配 |
>
> **核心原则：不清楚界面就不写节点，不盲目重试，不写死可变的界面状态，不提交未经 review 的改动。**

---

## 项目概览

MaaMBBS 是基于 [MaaFramework](https://github.com/MaaXYZ/MaaFramework) 开发的**米游社签到小助手**。

- **Pipeline**：`assets/resource/pipeline/` 下的 JSON 定义任务链（识别 → 操作 → 再识别）。
  - `启动米游社.json`：启动应用、首页/弹窗处理。
  - `原神签到.json` / `崩铁签到.json` / `未定签到.json` / `绝区零签到.json`：各游戏签到流程。
  - `通用节点.json`：跨任务复用的节点（返回首页、弹窗、`停止任务` 等）。
- **图片模板**：`assets/resource/image/`，按界面/游戏分目录存放。
- **Custom 扩展**：`agent/` 下的 Python 代码，通过 `AgentServer` 注册自定义动作/识别；
  目前 `enter_channel.py` 提供 `EnterGameChannel`（顶部频道栏查找并进入游戏频道）。
- **配置入口**：`assets/interface.json` 定义任务列表、控制器、资源组和 Agent 启动项。
- **工具与依赖**：`tools/` 为安装/校验脚本，`deps/tools/` 为 MaaFramework 的 JSON Schema。
- **当前 MaaFramework 版本**：`v6.0.0`（见 `.github/workflows/install.yml` 与 `check.yml`）。

## 关键文件

| 文档 / 文件 | 什么时候看 |
| --- | --- |
| [assets/interface.json](assets/interface.json) | 新增任务、修改控制器或 Agent 启动配置 |
| [assets/resource/pipeline/通用节点.json](assets/resource/pipeline/通用节点.json) | 新增可复用节点前，先确认是否已有同类节点 |
| [agent/enter_channel.py](agent/enter_channel.py) | 编写或修改频道栏查找等 Custom 逻辑 |
| [tools/install.py](tools/install.py) / [tools/install_mxu.py](tools/install_mxu.py) | 修改安装目录布局或 Agent 路径时同步更新 |
| [tools/validate_schema.py](tools/validate_schema.py) | 提交前校验 Pipeline / interface 是否符合 Schema |
| [deps/tools/pipeline.schema.json](deps/tools/pipeline.schema.json) | 核对 Pipeline 字段名称、类型与取值范围 |
| [docs/zh_cn/develop/how_to_develop.md](docs/zh_cn/develop/how_to_develop.md) | 了解开发环境与 MaaFramework 基础 |
| [docs/zh_cn/develop/custom_configure.md](docs/zh_cn/develop/custom_configure.md) | 格式化与开发工具说明 |
| [docs/zh_cn/develop/pull_request_guidelines.md](docs/zh_cn/develop/pull_request_guidelines.md) | 分支、提交信息与 PR 约定 |

## 编码规范要点

### Pipeline JSON

- **禁止无界面信息编写 Pipeline**：严禁在没有界面截图、ROI/模板、界面跳转关系的情况下直接编写 Pipeline。
  充分的信息至少包括：每个识别节点的 `roi` 与模板图片（如需要），以及「从哪个界面、点击什么、跳转到何处」。
- **协议合规性**：所有字段必须符合当前 MaaFramework 版本（v6.0.0）的 Pipeline 协议，
  修改后运行 `tools/validate_schema.py` 校验。
- **节点命名**：沿用现有前缀约定 `Click_` / `ClickKey_` / `Swipe_` / `Flag_` / `Node_` / `StartApp_`，
  任务入口节点无前缀（如 `原神签到`）；名称使用中文并可读，避免重复造已存在节点。
- **防死循环**：
  - 盲动作节点（无 `recognition` 的 Swipe/Click）必须用 `max_hit` 或自定义动作内部上限限制次数。
  - 循环找不到目标时要能结束，并通过 `on_error` 走 `停止任务`（`StopTask`），不能无限重试。
  - 参考：`通用节点.json` 的 `停止任务`，以及 `enter_channel.py` 的 `max_swipes` / `max_clicks`。
- **识别驱动**：每一步操作基于识别。推荐 `识别 A → 点击 A → 识别 B → 点击 B`，
  禁止 `整体识别一次 → 点击 A → 点击 B → 点击 C`。
- **减少硬延迟**：优先 `pre_wait_freezes` / `post_wait_freezes` 等等画面稳定机制；
  只有轮询间隔、动作本身确实需要时（如 Custom 中的轮询）才使用延迟。
- **OCR 容错与去歧义**：
  - `expected` 优先使用有区分度的关键词或正则，避免单字匹配和会命中其他界面的词
    （例如崩铁使用 `星穹铁道` / `崩坏[:：]?星穹`，不要用单独的 `崩坏`）。
  - ROI 左右留安全边距，避免点在系统手势区或被裁切的半截文字上。
  - 注意 OCR 可能把相邻频道合并成一行的情况，必要时在 Custom 中按字符比例拆分定位。
- **分辨率与布局**：所有 ROI / 坐标基于**短边 720** 归一化（本项目竖屏参考尺寸 720×1280）。
  不要假设频道顺序、入口位置等用户可自定义的布局；优先模板锚点或按画面比例计算。
- **复用与统一**：
  - 写新节点前先查 `通用节点.json` 和其他任务链。
  - 多个游戏/任务共用的逻辑应抽到 `通用节点.json` 或参数化的 Custom 动作，避免四份复制粘贴产生分叉 bug。
- **JSON 格式**：遵循 `.prettierrc`（4 空格缩进、数组换行阈值等），保持文件可读性。

### Python Agent

- Custom Action 入口方法 `run()`，Custom Recognition 入口方法 `analyze()`；
  通过 `@AgentServer.custom_action("名称")` / `@AgentServer.custom_recognition("名称")` 注册，
  并在 `agent/main.py` 中导入对应模块（使装饰器生效）。
- 参数统一从 `argv.custom_action_param` / `argv.custom_recognition_param` 以 JSON 解析，
  做好缺省值与合法性校验并在日志中说明；业务参数（目标、验证节点、上限等）写在 Pipeline 节点里。
- 日志统一带 `[类名]` 前缀并 `flush=True`，便于在插件日志中定位问题。
- 路径使用 `pathlib.Path` 构建；`sys.stdout.reconfigure(encoding="utf-8")` 避免 Windows 中文输出异常。
- **跨进程数据兼容**：Agent 通过 IPC 与宿主通信，OCR 结果中的 `box` 可能表现为 `Rect` 对象或 `list`/`tuple`，
  处理前应统一转换（见 `enter_channel.py` 的 `_rect()`）。
- **版本一致**：宿主/插件使用的 MaaFramework（AgentClient）与 Python `maafw`（AgentServer）协议版本必须一致。
  当前项目固定为 `maafw==6.0.0`；升级时同步更新 `.github/workflows/install.yml`、`check.yml` 与 `deps/tools/` schema。
  若出现 `Protocol version mismatch`，应升级对应一端，而不是忽略错误。
- **安装布局**：开发目录中 `interface.json` 位于 `assets/`，安装后位于根目录；
  修改 `agent` 启动参数时同步更新 `tools/install.py` 与 `tools/install_mxu.py` 中的路径改写逻辑。
- 新增依赖需有明确必要，优先使用标准库和 `maafw` 自带能力。

## 审查重点

- **禁止无界面信息编写 Pipeline**：缺少截图 / ROI / 界面跳转关系的 Pipeline 改动不合并。
- **无死循环**：所有循环、滑动、重试都有次数上限或到达尽头的判定，失败可停止任务。
- **减少硬延迟**：检查是否出现了不必要的 `pre_delay` / `post_delay` / `timeout`。
- **next 覆盖率**：`next` 列表是否覆盖所有可能的预期画面与弹窗兜底，「一次截图，立即命中」。
- **坐标合法性**：所有 ROI / target 基于短边 720 基准，并注意边缘安全区与不同分辨率。
- **识别健壮性**：OCR 关键词是否唯一、有区分度，是否处理了裁切、合并、加载中等情况。
- **逻辑边界**：是否处理了弹窗、广告、加载慢、频道顺序自定义、首次启动等异常情况。
- **接口同步**：新增任务时 `interface.json`、Pipeline 入口节点、Agent 配置是否同步更新。
- **Agent 同步**：新增 Custom 模块是否在 `agent/main.py` 导入，安装脚本是否仍能找到它。
- **Schema 校验通过**：改动后运行校验脚本，结果全部通过。

## 验证流程

```bash
# 校验 Pipeline 与 interface.json（Windows 终端注意 UTF-8 输出）
PYTHONIOENCODING=utf-8 python tools/validate_schema.py \
  --schema-dir deps/tools \
  --resource-dirs assets/resource \
  --exclude-dirs assets/resource/announcement \
  --interface-files assets/interface.json
```

- 涉及界面逻辑的改动应在模拟器上实际验证；测试时不要触发真实签到/领取等账号操作，
  可通过 `pipeline_override` 截断后续 `next` 只验证到目标节点。
- 涉及 Agent 的改动要确认 `python -m pip show maafw` 的版本与宿主客户端一致。

## 相关协议文档

MaaFramework 协议细节请直接查阅上游文档（访问网页），本项目不重复编写：

- [任务流水线协议](https://github.com/MaaXYZ/MaaFramework/blob/main/docs/zh_cn/3.1-%E4%BB%BB%E5%8A%A1%E6%B5%81%E6%B0%B4%E7%BA%BF%E5%8D%8F%E8%AE%AE.md)（Pipeline JSON 字段、算法类型、动作类型）
- [ProjectInterface V2 协议](https://github.com/MaaXYZ/MaaFramework/blob/main/docs/zh_cn/3.3-ProjectInterfaceV2%E5%8D%8F%E8%AE%AE.md)（interface.json 配置）
- [回调协议](https://github.com/MaaXYZ/MaaFramework/blob/main/docs/zh_cn/2.3-%E5%9B%9E%E8%B0%83%E5%8D%8F%E8%AE%AE.md)（focus 消息类型）
- [Custom & Agent 文档](https://github.com/MaaXYZ/MaaFramework/blob/main/docs/zh_cn/1.3-Custom%26Agent.md)（Python Agent 基础）

## 参考来源

- MaaTOT 项目 AI Agent 开发指南：<https://github.com/Coxwtwo/MaaTOT/blob/main/AGENTS.md>
  （本守则沿用其「首要准则」「编码规范要点」「审查重点」的组织方式与核心原则，并按 MaaMBBS 的目录与现状调整）。
- MaaFramework 官方文档与 JSON Schema（`deps/tools/*.schema.json`，版本 v6.0.0）。
- MaaMBBS 现有文档：`docs/zh_cn/develop/`。
