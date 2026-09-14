# 10 · 客户端调用指南（其它项目如何调用 VisionHub）

本指南面向 **VisionHub 的调用方**——任何需要文字识别能力的项目，
只要能通过 HTTP 访问 VisionHub 服务，即可获得 OCR 能力，**无需在本机安装 paddle / PaddleOCR / opencv 等任何重依赖**。

> 服务地址约定：下文统一用 `http://<host>:1010` 表示。
> 其中 `<host>` 为 VisionHub 容器可达的 IP 或域名，端口固定为 **1010**（`config.py` 的 `PORT`）。

---

## 1. 调用前确认服务可用

调用前建议先打健康检查探针，确认服务在线：

```bash
curl -s http://<host>:1010/health
# => {"status":"ok"}
```

返回 `{"status":"ok"}` 即代表服务就绪。正式调用前做这个检查，可提前暴露网络不通 / 容器未启动等问题。

---

## 2. 核心接口：POST /ocr

上传图片（表单文件），返回识别出的文字、置信度与坐标框。

- **请求**：`Content-Type: multipart/form-data`，字段名固定为 `file`
- **支持格式**：`jpg` / `jpeg` / `png` / `webp`（扩展名大小写不敏感）
- **成功**：`200`，JSON 见下文
- **失败**：`400`（文件类型不支持）/ `500`（识别失败）

### 响应结构（200）

```json
{
  "success": true,
  "text": ["发票", "金额 1234.00"],
  "items": [
    {
      "text": "发票",
      "score": 0.99,
      "box": { "x": 60, "y": 20, "width": 120, "height": 30 }
    },
    {
      "text": "金额 1234.00",
      "score": 0.96,
      "box": { "x": 55, "y": 70, "width": 200, "height": 32 }
    }
  ]
}
```

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `success` | bool | 是否识别成功 |
| `text` | string[] | 所有识别文本的扁平列表（按出现顺序） |
| `items` | object[] | 逐行结果 |
| `items[].text` | string | 该行识别文本 |
| `items[].score` | float | 置信度，0~1，保留 4 位小数 |
| `items[].box.x` | int | 文本行外接框左上角 x（像素） |
| `items[].box.y` | int | 文本行外接框左上角 y（像素） |
| `items[].box.width` | int | 框宽 |
| `items[].box.height` | int | 框高 |

> `box` 为**外接矩形**：由检测框取 min/max 推导，`(x, y)` 为左上角。

---

## 3. 各语言调用示例

### 3.1 curl（最快捷，适合脚本/调试）

```bash
curl -F "file=@invoice.png" http://<host>:1010/ocr
```

### 3.2 Python（requests）

```python
import requests

def ocr_image(path: str) -> list[dict]:
    with open(path, "rb") as f:
        resp = requests.post(
            "http://<host>:1010/ocr",
            files={"file": (path, f, "image/png")},
            timeout=30,
        )
    resp.raise_for_status()
    data = resp.json()
    if not data.get("success"):
        raise RuntimeError(f"OCR failed: {data}")
    return data["items"]

# 使用
for item in ocr_image("invoice.png"):
    print(item["text"], item["score"], item["box"])
```

### 3.3 Python（异步 aiohttp，高并发场景）

```python
import aiohttp

async def ocr_image(path: str) -> list[dict]:
    async with aiohttp.ClientSession() as session:
        with open(path, "rb") as f:
            data = aiohttp.FormData()
            data.add_field("file", f, filename=path, content_type="image/png")
            async with session.post("http://<host>:1010/ocr", data=data) as resp:
                result = await resp.json()
    if not result.get("success"):
        raise RuntimeError(f"OCR failed: {result}")
    return result["items"]
```

### 3.4 Node.js（fetch / undici）

```javascript
import fs from "fs";

async function ocrImage(path) {
  const form = new FormData();
  form.append("file", fs.createReadStream(path));
  const res = await fetch("http://<host>:1010/ocr", { method: "POST", body: form });
  const data = await res.json();
  if (!data.success) throw new Error("OCR failed: " + JSON.stringify(data));
  return data.items;
}
```

### 3.5 Java（OkHttp）

```java
OkHttpClient client = new OkHttpClient();

Request request = new Request.Builder()
    .url("http://<host>:1010/ocr")
    .post(new MultipartBody.Builder()
        .setType(MultipartBody.FORM)
        .addFormDataPart("file", "invoice.png",
            RequestBody.create(MediaType.parse("image/png"), new File("invoice.png")))
        .build())
    .build();

try (Response response = client.newCall(request).execute()) {
    if (!response.isSuccessful()) throw new IOException("OCR HTTP " + response.code());
    JsonObject data = JsonParser.parseString(response.body().string()).getAsJsonObject();
    if (!data.get("success").getAsBoolean()) throw new RuntimeException("OCR failed");
    JsonArray items = data.getAsJsonArray("items");
    // 遍历 items：text / score / box{x,y,width,height}
}
```

### 3.6 Go（net/http + mime/multipart）

```go
package main

import (
    "bytes"
    "mime/multipart"
    "net/http"
    "os"
)

func ocrImage(path string) (*http.Response, error) {
    f, _ := os.Open(path)
    defer f.Close()

    body := &bytes.Buffer{}
    w := multipart.NewWriter(body)
    fw, _ := w.CreateFormFile("file", path)
    io.Copy(fw, f)
    w.Close()

    req, _ := http.NewRequest("POST", "http://<host>:1010/ocr", body)
    req.Header.Set("Content-Type", w.FormDataContentType())
    return http.DefaultClient.Do(req)
}
```

---

## 4. 从内存/字节流直接识别（不上传临时文件）

多数 HTTP 客户端支持直接传字节流，无需先落盘。

**Python 示例（PIL 图像直接发送）**

```python
import io, requests
from PIL import Image

img = Image.open("invoice.png").convert("RGB")
buf = io.BytesIO()
img.save(buf, format="PNG")

resp = requests.post(
    "http://<host>:1010/ocr",
    files={"file": ("image.png", buf.getvalue(), "image/png")},
    timeout=30,
)
```

---

## 5. 错误处理建议

| 状态码 | 含义 | 调用方建议 |
| --- | --- | --- |
| `200` | 成功 | 读取 `items`；注意 `success` 可能为 `false`（见下） |
| `400` | 文件类型不支持 | 检查扩展名是否在 `jpg/jpeg/png/webp`；不要传 pdf/gif/bmp |
| `500` | 识别失败 | 网络正常但引擎异常；可重试 1~2 次，仍失败则告警/降级 |
| 网络层超时/连接拒绝 | 服务不可达 | 先做 `/health` 探活，再决定重试或熔断 |

> **注意 `success` 字段**：即使 HTTP 200，也可能 `success: false`（引擎返回了错误详情）。
> 调用方务必同时判断 HTTP 状态码 **和** `success` 字段，二者都为成功才使用 `items`。

推荐调用方加入：超时控制（建议 30s）、失败重试（指数退避，最多 2 次）、以及服务不可达时的熔断降级。

---

## 6. 交互式文档

启动后访问 `http://<host>:1010/docs` 可看到 Swagger UI，支持在线填表调试 `/ocr` 接口，
OpenAPI 描述在 `http://<host>:1010/openapi.json`，可用于自动生成各语言 SDK。

---

## 7. 常见问题

**Q：能识别 PDF 吗？**
A：当前 `/ocr` 只接受图片（`jpg/jpeg/png/webp`）。PDF 需调用方先转成图片（如 pdf2image）再上传。

**Q：支持批量图片一次识别吗？**
A：当前接口单次只接收一个 `file`。批量请循环调用，或在调用方侧并发请求（服务为 FastAPI 异步，可承受一定并发）。

**Q：跨主机调用连不上？**
A：确认 VisionHub 容器已将 1010 端口映射/暴露，且防火墙放行；`<host>` 填容器可达地址。

**Q：返回的中文会乱码吗？**
A：不会。服务响应 `ensure_ascii=False`，UTF-8 直出中文。
