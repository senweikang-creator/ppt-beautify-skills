# PPT 美化工作流 · 4 个 Codex Skills

**给我一份旧 PPT。先把第 1 页做到满意，再一页一页往下做，最后交付能改字、能换图的 PPTX。**

这套工作流把设计和制作分开。第一轮用 ImageGen 找到合适的版式，第二轮回到原稿，用真实素材和原生对象重建。每轮各有一位执行者和一位监工。你只需先定风格，再处理需要你判断的例外。

[下载四个 Skills](https://github.com/senweikang-creator/ppt-beautify-skills/archive/refs/heads/main.zip) · [四段可复制的操作指令](docs/playbook.md) · [断点续做与返工](docs/playbook.md#返工和续做) · [MIT 许可](LICENSE)

```mermaid
flowchart TB
    A["原始 PPTX · 先读第 1 页"] --> B["① 设计执行者 · 写本页提示词"]
    B --> C["按提示词用 ImageGen 生成整页参考图"]
    C --> D{"② 设计监工 · 逐页看图"}
    D -->|本页返修或继续下一页| B
    D -->|全部通过| E["采用版清单 + 原始 PPTX"]
    E --> F["③ 制作执行者 · 逐页重建可编辑对象并渲染"]
    F --> G{"④ 制作监工 · 对图、查原稿、验交互"}
    G -->|本页返修或继续下一页| F
    G -->|全部通过| H["按原顺序合并 · 重新渲染复核 · 交付 PPTX"]
```

## 先试一页

安装这四个 Skill 后，在 Codex 附上原稿。先发下面第一段，等看到提示词再发第二段。

**第一条 · 先写提示词**

```text
请用 $ppt-beautify-flow-1 读取这份 PPTX，确认总页数和比例。
先只做第 1 页。读出可见文字和图片，给出一条完整的 ImageGen 提示词。
我想要克制的工业画册风，深灰底、暖橙点缀，左边标题，右边突出原产品。
保持原文与真实信息。这轮只写提示词，等我确认。
```

**第二条 · 再看效果**

```text
请按刚才确认的提示词，用 ImageGen 生成第 1 页完整效果图。
引用本页原始素材，直接把文字、图片和标识排好，不留空框。
只交这一页，报告文件位置和实际分辨率。先别做第 2 页。
```

风格不合适就只改第 1 页。例如“标题再大一档，产品完整入画，去掉发光装饰，另存 v2”。满意后，把选定的版本交给第一位监工，**从第 1 页开始验收，通过后才派第 2 页**。没有做过的页面都按“写提示词 → 生图 → 验收”顺序走完。

## 四个角色，怎么接力

| 顺序 | 调用名 | 交付与检查 |
| --- | --- | --- |
| ① 设计执行者 | [`$ppt-beautify-flow-1`](skills/ppt-beautify-flow-1/SKILL.md) | 看原页、写提示词、按提示词生成整页图。 |
| ② 设计监工 | [`$ppt-beautify-flow1-supervisor`](skills/ppt-beautify-flow1-supervisor/SKILL.md) | 逐页比对原稿和实际图片，检查信息与排版，记录每页采用哪个版本。 |
| ③ 制作执行者 | [`$ppt-beautify-stage2`](skills/ppt-beautify-stage2/SKILL.md) | 拿原稿和采用版参考图，从第 1 页重建可编辑 PPTX，交付单页和实际渲染图。 |
| ④ 制作监工 | [`$ppt-beautify-stage2-supervisor`](skills/ppt-beautify-stage2-supervisor/SKILL.md) | 对照原稿、参考图和渲染图，查可编辑性与视频交互。通过后合并，整套重新检查。 |

**两个阶段的交接原则很简单。效果图决定怎么排，原稿决定写什么、用什么。**

例如原稿有 3 张证书、6 份报告。第一轮监工关心有无漏组、尺寸是否合理、后排能否看清；第二轮再用原件逐张放入，确认可分别替换，绝不能用生成图上的印章、编号或二维码直接交付。

## 安装

在 Codex 中发送下面这段。若使用项目级安装，可按下方手动方式操作。

```text
请用 $skill-installer 从 https://github.com/senweikang-creator/ppt-beautify-skills
安装这 4 个 Skill 目录，保留目录名。已存在的同名版本请跳过并告知我。
skills/ppt-beautify-flow-1
skills/ppt-beautify-flow1-supervisor
skills/ppt-beautify-stage2
skills/ppt-beautify-stage2-supervisor
```

也可[下载 ZIP](https://github.com/senweikang-creator/ppt-beautify-skills/archive/refs/heads/main.zip)，解压后把 `skills/` **里面的四个文件夹**放进当前项目的 `.agents/skills/`，或个人目录 `~/.agents/skills/`。确保路径形如 `.agents/skills/ppt-beautify-flow-1/SKILL.md`。不要只复制 Markdown 文件。新对话输入 `$` 检查四项是否出现；未识别时重启 Codex。详见 [Codex 官方技能说明](https://developers.openai.com/codex/skills/)。

## 跑完整套

准备好原始 PPTX、风格要求和一个可写的项目目录。打开[逐步教程](docs/playbook.md)，按顺序把指令发给对应角色。

- **有跨对话协作工具**时，给四个对话取不同的名字，明确授权监工向指定执行者发送本项目任务。让执行者和监工都能访问同一份原稿和工作目录。
- **只有一个对话**时，依次切换四个 Skill，手动传递当前页和采用版。一个对话可以完成制作与自检。要独立复核，可另开监工对话并手动传递材料。
- **已经有设计图**时，先核对原稿和图片的逐页对应关系，再从流程二开始。

## 运行条件与边界

- 这是给 Codex 的指令、模板和检查脚本。实际生图需要可用的 ImageGen 和相应额度。可编辑重建需要能写 PPTX 的环境，实际预览需要可用的演示渲染工具。安装 Skills 不会自动开通这些能力。
- 建议输入 `.pptx`。旧版 `.ppt` 可先另存副本。三个辅助脚本使用 Python 3.9+，仅 PNG 比较需要 Pillow。[命令和检查范围](docs/playbook.md#用脚本抽查)。
- 做完请试改一个标题、替换一张照片、放映一次视频。结构检查不能证明按钮可点击。只拿到静态参考图时仍处于流程一。
- 只使用有权处理的素材。涉及客户资料时，先确认哪些内容可以交给生成服务。原稿、检查结果和生成文件留在自己的工作目录，避免连同代码一起公开。

本仓库按 [MIT License](LICENSE) 发布。示例采用通用描述，不包含用户演示文稿或商业素材。
