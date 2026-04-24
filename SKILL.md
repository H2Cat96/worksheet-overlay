---
name: worksheet-overlay
description: >-
  将一张带文字的工作表图片（儿童教材、练习题等）处理为可编辑的 SVG + PPTX。
  自动用 PaddleOCR 识别文字位置，调用图像编辑 API 将文字从底图中抹除，
  再将干净底图与可编辑文字层合并输出。
  当用户提供工作表/练习题图片并希望制作可编辑版本时触发。
---

# worksheet-overlay

将一张带文字的工作表图片处理为可编辑的 SVG + PPTX。

**用法：** `/worksheet-overlay <图片路径>`

## 前置配置（首次使用前）

编辑 `~/.claude/skills/worksheet-overlay/scripts/worksheet_overlay.py` 顶部的三行 API 配置：

```python
ERASE_API_URL   = "https://your-api-endpoint/v1/images/edits"
ERASE_API_KEY   = "your-api-key"
ERASE_API_MODEL = "gpt-image-2"   # 或其他支持图像编辑的模型
```

## 执行步骤

用户传入的图片路径在 `$ARGUMENTS` 中。

脚本位置（安装后）：`~/.claude/skills/worksheet-overlay/scripts/worksheet_overlay.py`

### 第一步：用 PaddleOCR 检测文字位置

```bash
python3 ~/.claude/skills/worksheet-overlay/scripts/worksheet_overlay.py detect "$ARGUMENTS"
```

脚本输出 `<图片同目录>/<stem>_ocr.json`，格式：
```json
[
  {"text": "识别内容", "bbox": [[x1,y1],[x2,y1],[x2,y2],[x1,y2]], "score": 0.99}
]
```

读取并展示检测结果给用户确认（条数、置信度低于 0.8 的条目请标出）。

### 第二步：生成 mask 并调用图像编辑 API 抹字

```bash
python3 ~/.claude/skills/worksheet-overlay/scripts/worksheet_overlay.py erase "$ARGUMENTS"
```

脚本会：
1. 根据 OCR bbox 生成白色 mask PNG（文字区域白色，其余黑色）
2. 调用图像编辑 API 将文字从原图中抹除
3. 将干净底图保存为 `<stem>_blank.png`

### 第三步：生成 SVG + PPTX

```bash
python3 ~/.claude/skills/worksheet-overlay/scripts/worksheet_overlay.py export "$ARGUMENTS"
```

输出：
- `<stem>_output.svg` — 底图 base64 内嵌 + `<text>` 元素，可在 Illustrator/Inkscape 编辑
- `<stem>_output.pptx` — 底图背景 + 文本框，可在 PowerPoint 编辑

### 完成后

告知用户两个输出文件的完整路径，并用 `open` 命令打开它们。
如果任何步骤报错，展示错误并建议修复方案。
