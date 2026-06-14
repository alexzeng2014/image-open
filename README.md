# AI Image Generator

通过 OpenRouter 调用 AI 模型生成图片的 Web 应用。

**工作流：** 输入提示词 → 免费模型优化为详细描述 → GPT-5.4 Image 2 生成图片

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置 API Key

复制 `.env.example` 为 `.env`，填入你的 OpenRouter API Key：

```bash
cp .env.example .env
```

在 [openrouter.ai/keys](https://openrouter.ai/keys) 获取 Key，格式如 `sk-or-v1-xxxxxxxx...`，填入 `.env`：

```
OPENROUTER_API_KEY=sk-or-v1-你的key
```

### 3. 启动

```bash
python app.py
```

浏览器打开 `http://localhost:5000` 即可使用。

## 使用说明

1. 在文本框中输入图片描述（支持中文/英文）
2. 点击「生成图片」
3. 等待两个步骤完成：
   - **Step 1 → 2：** 免费模型 `openai/gpt-oss-120b:free` 将你的提示词优化为详细的 JSON 描述
   - **Step 2 → 3：** `openai/gpt-5.4-image-2` 根据优化后的描述生成图片
4. 生成后可「下载图片」或「复制图片链接」

## 模型说明

| 步骤 | 模型 | 费用 |
|------|------|------|
| 优化提示词 | `openai/gpt-oss-120b:free` | 免费 |
| 生成图片 | `openai/gpt-5.4-image-2` | 付费（从 OpenRouter 余额扣费） |

## 项目结构

```
├── app.py              # Flask 后端
├── requirements.txt    # Python 依赖
├── .env                # 环境变量（API Key）
├── .env.example        # 环境变量模板
└── templates/
    └── index.html      # 前端界面
```

## 技术栈

- **后端：** Python Flask
- **前端：** 原生 HTML/CSS/JS（暗色主题）
- **API：** OpenRouter（兼容 OpenAI 格式）
