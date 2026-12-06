# AI/ML Vision and Reasoning Architecture

**Document Purpose:** Documents every verified AI/ML component in ATLAS AI — VLM perception providers, offline computer-vision heuristics, OCR integration, LLM recovery advisor, and explicit boundaries (what is implemented vs. not applicable).  
**Implementation Status:** `VERIFIED` (Note: ATLAS AI performs **inference only** via pre-trained local OCR models and optional external VLM/LLM APIs; custom model training and training datasets are `NOT APPLICABLE`.)

---

## 1. AI / Vision / Reasoning Pipeline Diagram

```mermaid
flowchart TB
    IMG["Window / Page RGB Screenshot (ClientArea)"] --> SA["SceneAnalyzer (atlas/vision/scene.py)<br/>8x-strided MD5 hash cache (TTL = 2.0 s)"]
    SA -->|Cache Hit| SD["Cached SceneDescription"]
    SA -->|Cache Miss| VP{"create_vision_provider(VISION_PROVIDER)"}
    VP -->|openai / auto+key| OAI["OpenAIVisionProvider<br/>POST /chat/completions<br/>(base64 PNG, temp=0.0, max_tokens=4096)"]
    VP -->|gemini+key| GEM["GeminiVisionProvider<br/>POST /v1beta/models/{m}:generateContent<br/>(inline_data PNG, temp=0.0)"]
    VP -->|local / auto offline| RULE["RuleVisionProvider<br/>OpenCV Canny/Otsu contours + OcrReader"]
    VP -->|mock (tests)| MOCK["MockVisionProvider<br/>In-memory fixture registry"]
    OAI --> SD
    GEM --> SD
    RULE --> SD
    MOCK --> SD
    SD --> PLG["PluginManager.refine_scene() -> MpfDetector"]

    FAIL["Action Failure / Verification Mismatch"] --> RP["RecoveryPlanner (atlas/reason/recovery.py)"]
    RP -->|REASONING_API_KEY set| ADV["LLMAdvisor -> OpenAILLMProvider / GeminiLLMProvider<br/>JSON advice (assessment, next_action, confidence)"]
    RP -->|Offline / None| DET["Deterministic Ladder<br/>WAIT x3 -> CLICK x2 -> ANALYZE x2 -> STOP"]
    ADV --> DEC["RecoveryDecision"]
    DET --> DEC
```

---

## 2. Vision Providers (`atlas/vision/providers.py`)

| Provider | Selection Rule (`create_vision_provider`) | Default Model & Base URL | Offline Capable? | Output Confidence |
| :--- | :--- | :--- | :---: | :---: |
| **`OpenAIVisionProvider`** | `VISION_PROVIDER=openai`, or `auto` when `VISION_API_KEY` or `VISION_API_BASE` is set | `gpt-4o-mini` @ `https://api.openai.com/v1` (also supports DeepSeek / Ollama OpenAI-compatible bases) | Only if local base URL | Model-reported JSON |
| **`GeminiVisionProvider`** | `VISION_PROVIDER=gemini` with `VISION_API_KEY` | `gemini-2.0-flash` @ `https://generativelanguage.googleapis.com` | No | Model-reported JSON |
| **`RuleVisionProvider`** | `VISION_PROVIDER=local`, or `auto` with no key/base | Local OpenCV + optional `OcrReader` | **Yes** | Fixed `0.45` (`TEXTBOX=0.50`, `BUTTON=0.45`, `LABEL=0.35`) |
| **`MockVisionProvider`** | `VISION_PROVIDER=mock` | In-memory dict keyed by `window_title.lower()` | **Yes** | Fixture-defined |

### Offline `RuleVisionProvider` Computer Vision Heuristics (`atlas/vision/providers.py:351`)
1. Converts RGB to grayscale → `cv2.medianBlur(3)` → Otsu inverse binary threshold → horizontal morphological close `(40, 2)` for `text_blocks`.
2. Runs `cv2.Canny(50, 150)` + `dilate(3, 3)` contours; rectangles matching `8 <= w <= 0.6*W`, `10 <= h <= 60`, `w/h > 1.2` become `ElementType.TEXTBOX`.
3. Dilates threshold `(5, 5)`; rectangles matching `10 <= w <= 300`, `12 <= h <= 80`, `mean(gray) < 210` become `ElementType.BUTTON`.
4. Non-overlapping `text_blocks` (`w >= 30`, `h >= 8`) become `ElementType.LABEL`.
5. If an `OcrReader` is injected, runs `ocr.read_image(image)` and assigns each word to the element with largest bounding-box intersection area (`_attach_text`).

### Verified Parsing Discrepancy (`atlas/vision/providers.py`)
`OpenAIVisionProvider.SCENE_PROMPT` instructs the VLM to output top-level `"x"`, `"y"`, `"width"`, `"height"` keys on each element object, while `_parse_scene()` reads nested `item["bbox" | "box" | "bounds"]` (only `sections` read top-level coordinates). See [Known Issues & Technical Debt](../11-MAINTENANCE-AND-OPERATIONS/known-issues-and-technical-debt.md).

---

## 3. Reasoning & LLM Recovery Advisor (`atlas/reason/provider.py`, `recovery.py`)

- `create_llm_provider(config.reasoning)` instantiates `OpenAILLMProvider` (`openai` or `auto` with key/base) or `GeminiLLMProvider` (`gemini` with key); returns `None` when offline.
- `LLMAdvisor.consult(context)` serializes failure state (`situation`, `failed_action`, `result`, `verification_status`, `field_failure_count`, `screen`), calls the LLM at `temperature=0.0`, parses JSON (`_parse_json_response`), and never raises on error (returns `None`).
- `RecoveryPlanner._from_advice()` safely ignores any LLM suggestion containing `submit=True` and maps `click/retry`, `scroll`, `wait`, `analyze`, `verify` to `RecoveryDecision(retry=True)`.

---

## 4. Model Training & Dataset Status

| Topic | Status | Explanation |
| :--- | :---: | :--- |
| **Custom Model Training Pipeline** | `NOT APPLICABLE` | No training code, fine-tuning scripts, PyTorch/TensorFlow loops, or weight checkpoints exist in this repository. |
| **Training Datasets** | `NOT APPLICABLE` | Only synthetic evaluation datasets exist (`tools/mpf_simulator/synthetic_records.py` with 27 catalogs and `tools/mpf_simulator/source_panel/dataset.py` with 100+ deterministic test records) for automated QA/benchmarking. |
| **Pre-Trained Models Used Locally** | `VERIFIED` | PaddleOCR (`en_PP-OCRv3` detection/recognition downloaded at runtime into user `~/.paddleocr/` cache) or Tesseract binary. |

---

## 5. Related Documents

- [OCR Preprocessing & Inference](./ocr-preprocessing-and-inference.md)
- [Third-Party Integrations & Limitations](./third-party-integrations-and-limitations.md)
- [Complete API Reference](../05-DATABASE-AND-APIS/complete-api-reference.md)
