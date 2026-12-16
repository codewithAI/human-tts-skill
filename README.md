# `human-tts-skill` — AI 活人感配音导演 Skill（防社死多音字 + 情绪避雷 + 自动混音）

<p align="center">
  <img src="assets/social_preview.png" alt="human-tts-skill banner" width="100%">
</p>

> **开源作者**：B 站 UP 主 **`nn思嗒嘀`**（GitHub: `codewithAI`）  
> **兼容智能体**：**DeepSeek Harness** · Claude Code · OpenAI Codex CLI · OpenCode · Cursor · Google Antigravity  
> **核心定位**：零第三方 Python 依赖的**中文/双语“活人感”配音导演 Skill**——不改画面字幕原文，在调用 TTS 接口前自动拦截英文术语乱读、中文多音字社死（如把 `五行(háng)代码` 读成风水 `五行(xíng)`）与“阴阳怪气”的嘲讽情绪标签（如 `[chuckles]` 冷笑），并导出毫秒级词时间戳与 `-17 LUFS` 成片混音。

如果这个 Skill 帮你避开了配音翻车坑，欢迎右上角点个 **Star ⭐** 支持持续迭代！

---

## 一、为什么需要一个「配音导演 Skill」而不只是裸调 API？

很多自媒体创作者、讲师和职场人直接把文稿丢给 AI 配音，最常踩 **3 个当场社死的大坑**：

1. **英文专业词乱读**：把 `PyTorch` 念成 `P-Torch`、把 `Seed TTS` 连读糊成 `CTTS`  
   👉 **Skill 自动解法**：画面/字幕原文不动，发送 API 前自动过 `references/pronunciation_dict.json` 映射发音（`PyTorch → PieTorch`）。
2. **中文多音字爆笑翻车**：把 `五行(háng)代码` 直接念成算命 `风水五行(xíng)`  
   👉 **Skill 自动解法**：自动识别上下文词组并包裹原生 SSML 拼音标签 `<speak>...五<phoneme alphabet="py" ph="hang2">行</phoneme>代码...</speak>`，精准锁死声调且不读出任何标签字符。
3. **盲目塞轻笑标签变“嘲讽脸”，全删又“平淡无起伏”**：在偏低沉男声上加 `[chuckles]` / `[轻笑]`（非语言发声标签）会合成鼻音 **“哼哼”** 像在嘲讽观众；但一个标签都不加又容易平铺直叙催眠  
   👉 **Skill 自动解法**：内置 `--check-only` 预检拦截 `[chuckles]` 等冷笑标签，并在 [voice_emotion_guardrails.md](references/voice_emotion_guardrails.md) 给出实测验证的**「三档语调情绪起伏法」**——用 `[curious]`（好奇引入）→ `[surprised]`（惊讶吐槽）→ `[happy]` / `[excited]`（明亮揭晓与预告）调控音高曲线，**既有鲜活真人起伏、又零喘气冷笑杂音**。

---

## 二、一键安装与使用方式

### 方式 A：作为 Agent Skill 安装（推荐，零代码门槛）
将本仓库放入对应智能体框架的 Skills 发现目录即可自动激活：
- **DeepSeek Harness (`dsh`)**：`~/.dsh/skills/human-tts-skill`（全局）或 `<project>/.dsh/skills/human-tts-skill`（项目级；亦兼容通用 `.agents/skills/human-tts-skill`，支持 `skill({ name: "human-tts-skill" })` 按需解析 `resourceBase`）
- **Claude Code**：`~/.claude/skills/human-tts-skill`
- **Codex CLI**：`~/.codex/skills/human-tts-skill`
- **OpenCode**：`~/.config/opencode/skills/human-tts-skill`
- **Cursor / 通用 `.agents` 规范**：`<project>/.cursor/skills/human-tts-skill` 或 `~/.agents/skills/human-tts-skill`

装好后直接对 Agent 说自然语言即可：
> *“用 human-tts-skill 帮我把这篇培训讲稿做一次多音字和嘲讽标签排雷预检，然后生成松弛活人感口播并混上轻底噪 BGM，响度统一到 -17 LUFS。”*

### 方式 B：独立命令行运行（仅需 Python 3.9+ 标准库）

```bash
# 1. 免费排雷预检（0 额度消耗：自动检查风险标签并预览 SSML 多音字替换结果）
python scripts/tts_director.py --manifest examples/sample_manifest.json --check-only

# 2. 配置密钥后一键流式合成 + 导出毫秒级字词时间戳 + LUFS 响度体检
# (.env 文件中写入 DOUBAO_SPEECH_API_KEY=你的密钥)
python scripts/tts_director.py --manifest examples/sample_manifest.json --env-file .env

# 3. 可选：直接叠加轻底噪 BGM 并自动归一到 -17.0 LUFS 成片标准
python scripts/tts_director.py --manifest examples/sample_manifest.json --env-file .env --bgm your_lofi_loop.wav
```

---

## 三、目录结构与长期演进路线图 (Roadmap)

```text
human-tts-skill/
├── SKILL.md                         # 标准 Agent Skill 调度指令与 5 步导演 SOP
├── references/
│   ├── pronunciation_dict.json      # 开源共建：中英术语发音映射 + 中文多音字 SSML 校准词库
│   └── voice_emotion_guardrails.md  # 音色人设路由矩阵与情绪控制标签红黑榜
├── scripts/
│   └── tts_director.py              # 零第三方依赖核心执行器（预检 / 合成 / 词级时间戳 / 混音质检）
└── examples/
    └── sample_manifest.json         # 开箱即用演示清单
```

- [x] **v0.1（当前首发）**：完整支持 **豆包 Seed TTS 3.0**（原生 SSML 多音字注音、情绪风险标签预检、毫秒级词时间戳导出、`-17 LUFS` 自动混音与 `ebur128` 质检）。
- [ ] **v0.2（下一阶段）**：接入 **MiniMax Voice Design 一句话捏专属活人声线** + 多引擎（豆包 / MiniMax / Fish Audio）按内容人设自动路由。
- [ ] **v0.3（社区共建）**：打造中文最全「AI 配音防社死多音字与专业术语词典」——欢迎提 Issue / PR 补充你遇到过的离谱误读词！
