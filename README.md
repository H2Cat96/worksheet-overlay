# worksheet-overlay

将带文字的工作表图片（儿童教材、练习题等）处理为可编辑的 SVG + PPTX 的 Claude Code skill。

## 功能

1. **OCR 识别**：用 PaddleOCR 检测图片中所有文字的位置和内容
2. **自动抹字**：调用图像编辑 API（兼容 OpenAI images/edits 接口）将文字从底图中移除
3. **字体匹配**：分析笔画特征自动推断字体类别（黑体 / 宋体 / 楷体 / 仿宋 / 圆体）
4. **导出**：生成底图 + 可编辑文字层的 SVG 和 PPTX 文件

## 安装

```bash
npx skills add <your-github-username>/worksheet-overlay -g
```

或手动安装：
```bash
# 1. 复制命令文件
cp SKILL.md ~/.claude/commands/worksheet-overlay.md

# 2. 复制脚本
mkdir -p ~/.claude/scripts
cp scripts/worksheet_overlay.py ~/.claude/scripts/
```

> 手动安装时，SKILL.md 里的脚本路径需从
> `~/.claude/skills/worksheet-overlay/scripts/worksheet_overlay.py`
> 改为 `~/.claude/scripts/worksheet_overlay.py`

## 配置

编辑安装后的 `worksheet_overlay.py` 顶部三行：

```python
ERASE_API_URL   = "https://your-api-endpoint/v1/images/edits"
ERASE_API_KEY   = "your-api-key"
ERASE_API_MODEL = "gpt-image-2"   # 或其他支持图像编辑的模型
```

API 需兼容 OpenAI `POST /v1/images/edits` 接口（multipart/form-data，支持 `image` + `prompt` 参数）。

## 用法

在 Claude Code 中：

```
/worksheet-overlay /path/to/worksheet.png
```

## 字体支持

脚本优先使用 `~/Library/Fonts/` 下的字体，缺失时自动回退到 macOS 系统字体。  
推荐安装：方正兰亭黑、Adobe Kaiti Std、Adobe Song Std、DFFangYuan 等。

## 依赖

Python 依赖会在首次运行时自动安装：
- `paddlepaddle` + `paddleocr`（detect 步骤）
- `pillow` + `requests`（erase 步骤）
- `pillow` + `python-pptx`（export 步骤）
