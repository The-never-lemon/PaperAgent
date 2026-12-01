# 知枢 Paper-Agent · 个性化科研工作台

Paper-Agent 是面向科研人员和学生的本地论文调研工具。输入研究主题后，可以从 arXiv、OpenAlex 和 Semantic Scholar 检索论文，也能上传自己的 PDF，在同一工作台精读、追问和生成综述。调研进度实时显示，历史会话可以继续使用。

3.0 版延续了 [@GreatZack](https://github.com/GreatZack) 旧版项目的「检索 → 阅读 → 分析 → 写作」思路。

[快速启动](#快速启动) · [首次配置模型](#首次配置模型) · [技术架构](#技术架构)

## 界面展示

### 调研工作台

![论文调研与文献工作区](https://github.com/user-attachments/assets/97ce510d-6b7d-4f81-8173-6d3193ad3bed)

![调研结果与综述进度](https://github.com/user-attachments/assets/22c298cf-2748-432b-91a0-88330596a56e)

### 模型配置

![系统设置中的模型服务与调研助手](https://github.com/user-attachments/assets/76896c8f-1023-418d-8da8-40409a8bda20)

## 快速启动

在 **Windows** 上，解压项目后双击 [start.bat](start.bat)。首次启动需要联网下载依赖和全文阅读组件。如果提示下载 Node.js，按窗口提示操作。

**从源码手动启动**时，先准备 uv 和 Node.js（含 npm），再在项目根目录运行以下命令。

```sh
uv run python scripts/launch.py
```

启动后打开 [本机工作台](http://127.0.0.1:8000/)。关闭启动窗口或按 `Ctrl+C` 停止服务。

## 首次配置模型

1. 打开「系统设置 → 模型服务」，选择或添加服务商，填写服务地址与 API Key，点击「保存服务商」。
2. 在「调研助手」中选择服务商和模型，保存 `default_agent`。
3. 点击「测试连通性」，通过后开始调研。

## 常用操作

- 点击「新建调研」并输入主题，例如「查找近三年关于 KV Cache 压缩的论文」。
- 在「研究文献」中查看结果或上传 PDF。点击「精读」生成报告，也可以在对话中继续追问。
- 在对话中要求根据工作区论文生成综述，完成后可查看或下载 Markdown。
- 如需在新对话沿用偏好或研究主题，前往「系统设置 → 个人记忆」保存并开启。开关默认关闭。启用后，本轮用到的记忆会随请求发送给配置的模型服务。

会话和论文资料默认保存在本机 `data/` 目录。遇到启动、配置或使用问题，请查看 [使用说明](使用说明.md)。

## 技术架构

前端使用 Vue 3、TypeScript 和 Vite，后端使用 Python 3.12+ 和 FastAPI。前端通过 REST 发起操作，通过 SSE 接收实时进度。模型可通过 OpenAI 或 Anthropic 兼容接口接入。

```mermaid
flowchart LR
    UI["Vue 3 工作台"] <-->|"REST / SSE"| API["FastAPI"]
    API --> Agent["主调研 Agent（ReAct）"]
    API --> Data["SQLite 与本地文件"]
    Agent --> Search["论文检索"]
    Agent --> Read["全文精读与追问"]
    Agent --> Review["LangGraph 综述流程"]
```

主调研助手按问题调用检索、精读、追问或综述工具。综述用 LangGraph 组织分析、大纲和逐节写作，中断后可从最近保存的进度继续。SQLite 与本地文件保存会话、论文资料和个人记忆。

[后端设计说明](doc/后端优化实施方案.md) · [个人长期记忆设计](doc/个人长期记忆技术选型与MVP设计.md)
