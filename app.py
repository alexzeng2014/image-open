import os
import json
import requests
from flask import Flask, render_template, request, jsonify
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_BASE = "https://openrouter.ai/api/v1"
SITE_URL = os.getenv("SITE_URL", "http://localhost:5000")
SITE_NAME = os.getenv("SITE_NAME", "Image Generator")

if not API_KEY:
    print("WARNING: OPENROUTER_API_KEY not set in .env file")


def call_openrouter(model, messages, temperature=0.7, max_tokens=2000):
    """通用 OpenRouter chat completions 调用"""
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": SITE_URL,
        "X-Title": SITE_NAME,
    }
    data = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    resp = requests.post(
        f"{OPENROUTER_BASE}/chat/completions",
        headers=headers,
        json=data,
        timeout=120,
    )
    if resp.status_code != 200:
        raise Exception(f"API 调用失败 ({model}): {resp.status_code} {resp.text[:500]}")
    return resp.json()


def call_image_generation(prompt_text):
    """调用 OpenRouter 图片生成（两种方式，自动 fallback）"""
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": SITE_URL,
        "X-Title": SITE_NAME,
    }

    # 方式一：/images/generations 端点
    try:
        data = {"model": "openai/gpt-5.4-image-2", "prompt": prompt_text, "n": 1}
        resp = requests.post(
            f"{OPENROUTER_BASE}/images/generations",
            headers=headers, json=data, timeout=180,
        )
        if resp.status_code == 200:
            result = resp.json()
            if "data" in result and len(result["data"]) > 0:
                item = result["data"][0]
                if item.get("url"):
                    return item["url"]
                if item.get("b64_json"):
                    return f"data:image/png;base64,{item['b64_json']}"
            print(f"[WARN] images/generations 响应格式异常，尝试 fallback: {json.dumps(result, ensure_ascii=False)[:200]}")
        else:
            print(f"[WARN] images/generations HTTP {resp.status_code}，尝试 fallback: {resp.text[:200]}")
    except Exception as e:
        print(f"[WARN] images/generations 抛异常，尝试 fallback: {e}")

    # 方式二（fallback）：/chat/completions 多模态端点
    try:
        chat_data = {
            "model": "openai/gpt-5.4-image-2",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": f"Generate ONE image based on this detailed description. Output the image inline so I can save it.\n\nDescription:\n{prompt_text}"}
                    ],
                }
            ],
        }
        resp2 = requests.post(
            f"{OPENROUTER_BASE}/chat/completions",
            headers=headers, json=chat_data, timeout=180,
        )
        if resp2.status_code != 200:
            raise Exception(f"chat/completions HTTP {resp2.status_code}: {resp2.text[:300]}")

        result2 = resp2.json()
        msg = result2.get("choices", [{}])[0].get("message", {}) or {}

        # 情况 0：message.images 字段（GPT-5.4 Image 2 官方格式）
        images = msg.get("images")
        if images and isinstance(images, list):
            for img in images:
                if isinstance(img, dict):
                    if img.get("type") == "image_url":
                        url = img.get("image_url", {}).get("url", "")
                        if url:
                            return url
                    url = img.get("url", "")
                    if url:
                        return url

        content = msg.get("content")
        if content is not None:
            import re
            # 情况 A：content 是列表（多模态响应，有 image_url 对象）
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict):
                        if part.get("type") == "image_url":
                            url = part.get("image_url", {}).get("url", "")
                            if url:
                                return url
                        # 也可能是纯文本部分，提取 URL
                        text = part.get("text", "")
                        urls = re.findall(r'https?://[^\s<>"\'\)]+', text)
                        if urls:
                            return urls[0]

            # 情况 B：content 是字符串
            elif isinstance(content, str):
                # 先试 markdown 图片语法 ![alt](url)
                md_urls = re.findall(r'!\[.*?\]\(((?:https?|data):[^\s<>"\'\)]+)\)', content)
                if md_urls:
                    return md_urls[0]
                # 再试裸 URL 或 data URI
                urls = re.findall(r'(https?://[^\s<>"\'\)]+|data:image/[^\s<>"\'\)]+)', content)
                if urls:
                    return urls[0]

        # 情况 C：检查 message 中是否有 image 字段
        if "image" in msg and msg["image"]:
            return msg["image"] if isinstance(msg["image"], str) else str(msg["image"])

        raise Exception(f"响应中没有找到图片 URL，API 返回：{json.dumps(result2, ensure_ascii=False)[:800]}")

    except Exception as e:
        raise Exception(f"图片生成失败: {e}")


def extract_json_from_text(text):
    """从文本中提取 JSON 对象"""
    text = text.strip()
    # 尝试直接解析
    if text.startswith("{") and text.endswith("}"):
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

    # 去掉 markdown 代码块标记
    if "```json" in text:
        text = text.split("```json")[1]
        if "```" in text:
            text = text.split("```")[0]
    elif "```" in text:
        parts = text.split("```")
        for i, part in enumerate(parts):
            part = part.strip()
            if part.startswith("{") and part.endswith("}"):
                text = part
                break

    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def optimize_prompt(raw_prompt):
    """用 free 模型将用户提示词优化为 image-2 友好的 JSON"""
    system_prompt = """You are a prompt engineering expert for AI image generation. Your task is to take a user's raw prompt and expand it into a rich, detailed JSON structure that will produce the best possible image.

Return ONLY valid JSON with NO markdown, NO code fences, NO explanation. The JSON must have these fields:
{
  "prompt": "A detailed English description of the image, 100-300 words, very specific about subject, lighting, composition, colors, mood, and details",
  "style": "Art style, medium, or aesthetic (e.g., 'photorealistic', 'digital painting', 'cinematic', 'anime', 'oil painting')",
  "negative_prompt": "Things to avoid in the image",
  "quality_boosters": "Additional quality keywords like 'masterpiece, highly detailed, 8K, dramatic lighting'"
}

Make the prompt extremely detailed and visual. Always respond in English for the JSON values."""

    result = call_openrouter(
        model="openai/gpt-oss-120b:free",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"请优化下面这个图片提示词，返回符合 JSON 格式的详细描述：\n\n{raw_prompt}"},
        ],
        temperature=0.7,
        max_tokens=1500,
    )

    content = result["choices"][0]["message"]["content"]

    # 尝试提取 JSON
    parsed = extract_json_from_text(content)
    if parsed and "prompt" in parsed:
        # 构建完整的生成提示词
        parts = [parsed["prompt"]]
        if parsed.get("style"):
            parts.append(f"\nStyle: {parsed['style']}")
        if parsed.get("quality_boosters"):
            parts.append(f"\nQuality: {parsed['quality_boosters']}")
        if parsed.get("negative_prompt"):
            parts.append(f"\nAvoid: {parsed['negative_prompt']}")
        full_prompt = "".join(parts)
        return full_prompt, content

    # 如果没返回 JSON，直接把原内容当优化后的提示词
    return content, content


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/generate", methods=["POST"])
def generate():
    if not API_KEY:
        return jsonify({"error": "请在 .env 文件中设置 OPENROUTER_API_KEY"}), 400

    data = request.get_json()
    if not data or "prompt" not in data:
        return jsonify({"error": "请提供 prompt 参数"}), 400

    raw_prompt = data["prompt"].strip()
    if not raw_prompt:
        return jsonify({"error": "提示词不能为空"}), 400

    try:
        # Step 1: 用免费模型优化提示词
        optimized_prompt, raw_optimized = optimize_prompt(raw_prompt)

        # Step 2: 用 image-2 模型生成图片
        image_url = call_image_generation(optimized_prompt)

        return jsonify({
            "success": True,
            "optimized_prompt": raw_optimized,
            "image_url": image_url,
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
