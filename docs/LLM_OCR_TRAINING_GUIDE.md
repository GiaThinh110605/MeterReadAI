# LLM OCR Training Guide - GLM-OCR 0.9B & Qwen3-VL 2B

Hướng dẫn fine-tune GLM-OCR 0.9B và Qwen3-VL 2B cho OCR trên Kaggle.

## 1. GLM-OCR 0.9B Fine-tuning

**Nguồn chính thức:** [zai-org/GLM-OCR](https://github.com/zai-org/GLM-OCR)

### 1.1 Cài đặt trên Kaggle

```python
# Cài đặt LLaMA-Factory
!git clone --depth 1 https://github.com/hiyouga/LLaMA-Factory.git
%cd LLaMA-Factory
!pip install -e .
!pip install -r requirements/metrics.txt

# Upgrade transformers để hỗ trợ GLM-OCR
!pip install --upgrade transformers
```

### 1.2 Download Model

```python
# Option A: Từ HuggingFace
!pip install huggingface_hub
from huggingface_hub import snapshot_download
snapshot_download(repo_id="zai-org/GLM-OCR", local_dir="/kaggle/working/GLM-OCR")

# Option B: Từ ModelScope
!pip install modelscope
from modelscope import snapshot_download
snapshot_download('ZhipuAI/GLM-OCR', cache_dir='/kaggle/working/GLM-OCR')
```

### 1.3 Chuẩn bị Dataset

**Format dataset:**
```json
[
  {
    "image": "/path/to/image1.jpg",
    "conversations": [
      {
        "from": "user",
        "value": "Transcribe the text in this image."
      },
      {
        "from": "assistant",
        "value": "012345"
      }
    ]
  }
]
```

**Chuyển đổi data MeterReadAI sang format GLM-OCR:**
```python
import json
import os

def convert_to_glm_ocr_format(images_dir, data_json, output_json):
    """
    Chuyển data MeterReadAI sang format GLM-OCR
    images_dir: thư mục chứa ảnh
    data_json: file JSON có {image_path: "text"}
    output_json: file output
    """
    with open(data_json, 'r') as f:
        data = json.load(f)

    glm_ocr_data = []
    for img_path, text in data.items():
        glm_ocr_data.append({
            "image": os.path.join(images_dir, img_path),
            "conversations": [
                {
                    "from": "user",
                    "value": "Transcribe the text in this image."
                },
                {
                    "from": "assistant",
                    "value": text
                }
            ]
        })

    with open(output_json, 'w') as f:
        json.dump(glm_ocr_data, f, indent=2)

# Sử dụng
convert_to_glm_ocr_format(
    images_dir="/kaggle/input/meterreadai-images",
    data_json="/kaggle/input/meterreadai-data/labels.json",
    output_json="/kaggle/working/glm_ocr_dataset.json"
)
```

### 1.4 Config Training (LoRA)

Tạo file `glm_ocr_lora.yaml`:
```yaml
### model
model_name_or_path: /kaggle/working/GLM-OCR
trust_remote_code: true

### method
stage: sft
do_train: true
finetuning_type: lora
lora_rank: 8
lora_target: all

### dataset
dataset: meterreadai_ocr
template: glm_ocr
cutoff_len: 2048
max_samples: 1000
preprocessing_num_workers: 4
dataloader_num_workers: 2

### output
output_dir: /kaggle/working/saves/glm-ocr/lora/sft
logging_steps: 10
save_steps: 500
plot_loss: true
overwrite_output_dir: true
save_only_model: false
report_to: tensorboard

### train
per_device_train_batch_size: 2
gradient_accumulation_steps: 4
learning_rate: 1.0e-4
num_train_epochs: 3
lr_scheduler_type: cosine
warmup_ratio: 0.1
bf16: true
ddp_timeout: 180000000
```

### 1.5 Đăng ký Dataset

Tạo file `dataset_info.json`:
```json
{
  "meterreadai_ocr": {
    "file_name": "/kaggle/working/glm_ocr_dataset.json",
    "formatting": "sharegpt",
    "columns": {
      "messages": "conversations",
      "images": "image"
    }
  }
}
```

### 1.6 Chạy Training

```python
!llamafactory-cli train glm_ocr_lora.yaml
```

### 1.7 Export Model

```python
# Merge LoRA vào base model
!llamafactory-cli export \
    model_name_or_path=/kaggle/working/GLM-OCR \
    adapter_name_or_path=/kaggle/working/saves/glm-ocr/lora/sft \
    export_dir=/kaggle/working/glm-ocr-merged \
    export_size=2 \
    export_device=cpu \
    export_legacy_format=False
```

---

## 2. Qwen3-VL 2B Fine-tuning

**Nguồn:** [Unsloth + TRL](https://github.com/unslothai/unsloth) - Training 2x nhanh hơn

### 2.1 Cài đặt trên Kaggle

```python
# Cài đặt Unsloth
!pip install "unsloth[colab-new] @ git+https://github.com/unslothai/unsloth.git"
!pip install --no-deps "xformers<0.0.26" trl peft accelerate bitsandbytes
```

### 2.2 Load Model (4-bit quantization)

```python
import torch
from unsloth import FastVisionModel

model, tokenizer = FastVisionModel.from_pretrained(
    model_name="unsloth/Qwen3-VL-2B-Instruct-unsloth-bnb-4bit",
    load_in_4bit=True,
    device_map="auto",
)
model = FastVisionModel.get_peft_model(
    model,
    r=16,
    lora_alpha=16,
    lora_dropout=0,
    bias="none",
    random_state=3407,
    gradient_checkpointing="unsloth",
)
```

### 2.3 Chuẩn bị Dataset

**Format cho Qwen3-VL:**
```python
from datasets import load_dataset

def prepare_qwen3vl_dataset(images_dir, labels_json):
    """
    Chuẩn bị dataset cho Qwen3-VL
    """
    import json
    from PIL import Image

    with open(labels_json, 'r') as f:
        labels = json.load(f)

    data = []
    for img_path, text in labels.items():
        full_path = os.path.join(images_dir, img_path)
        if os.path.exists(full_path):
            data.append({
                "image": full_path,
                "text": text
            })

    return data

# Sử dụng
dataset = prepare_qwen3vl_dataset(
    images_dir="/kaggle/input/meterreadai-images",
    labels_json="/kaggle/input/meterreadai-data/labels.json"
)
```

### 2.4 Training Config

```python
from trl import SFTTrainer
from transformers import TrainingArguments

training_args = TrainingArguments(
    per_device_train_batch_size=2,
    gradient_accumulation_steps=4,
    warmup_steps=5,
    max_steps=100,  # Tăng lên cho training đầy đủ
    learning_rate=2e-4,
    fp16=not torch.cuda.is_bf16_supported(),
    bf16=torch.cuda.is_bf16_supported(),
    logging_steps=1,
    optim="adamw_8bit",
    weight_decay=0.01,
    lr_scheduler_type="linear",
    seed=3407,
    output_dir="outputs",
    report_to="none",
)

trainer = SFTTrainer(
    model=model,
    tokenizer=tokenizer,
    train_dataset=dataset,
    dataset_text_field="text",
    max_seq_length=2048,
    dataset_num_proc=2,
    packing=False,
    args=training_args,
)

trainer.train()
```

### 2.5 Save Model

```python
model.save_pretrained("/kaggle/working/qwen3vl-ocr-lora")
tokenizer.save_pretrained("/kaggle/working/qwen3vl-ocr-lora")
```

---

## 3. Kaggle Notebook Template

Tạo file `kaggle_train_llm_ocr.ipynb` với cấu trúc:

```python
# Cell 1: Setup
!pip install -q -U torch transformers peft trl accelerate bitsandbytes

# Cell 2: Import
import torch
from unsloth import FastVisionModel
from datasets import load_dataset

# Cell 3: Load model
model, tokenizer = FastVisionModel.from_pretrained(
    "unsloth/Qwen3-VL-2B-Instruct-unsloth-bnb-4bit",
    load_in_4bit=True,
)
model = FastVisionModel.get_peft_model(model, r=16)

# Cell 4: Load dataset
dataset = prepare_qwen3vl_dataset(...)

# Cell 5: Training
trainer = SFTTrainer(...)
trainer.train()

# Cell 6: Save & Upload to HuggingFace
from huggingface_hub import login
login(token="YOUR_HF_TOKEN")
model.push_to_hub("your-username/qwen3vl-meterreadai-ocr")
```

---

## 4. So sánh GLM-OCR vs Qwen3-VL

| Tiêu chí | GLM-OCR 0.9B | Qwen3-VL 2B |
|----------|--------------|-------------|
| Parameters | 0.9B | 2B |
| VRAM tối thiểu (LoRA) | 8GB | 12GB |
| Training tool | LLaMA-Factory | Unsloth + TRL |
| Độ dễ sử dụng | Trung bình | Dễ |
| Tốc độ training | Trung bình | Nhanh (2x) |
| OCR performance | Tốt cho tài liệu phức tạp | Tốt cho UI, screenshot |
| License | Apache 2.0 | Apache 2.0 |

---

## 5. Tích hợp vào MeterReadAI Backend

### 5.1 Cấu trúc thư mục

```
backend/
├── app/
│   ├── services/
│   │   ├── llm_ocr_service.py    # Service LLM OCR
│   │   └── ai_service.py         # YOLO+CRNN (hiện tại)
│   └── models/
│       ├── glm_ocr/              # GLM-OCR model
│       └── qwen3vl/              # Qwen3-VL model
```

### 5.2 API Endpoint mới

```python
# backend/app/api/v1/llm_ocr.py
from fastapi import APIRouter, UploadFile
from app.services.llm_ocr_service import LLMOCRService

router = APIRouter()
llm_service = LLMOCRService()

@router.post("/llm-ocr/predict")
async def llm_ocr_predict(file: UploadFile):
    """Predict sử dụng LLM OCR (GLM-OCR hoặc Qwen3-VL)"""
    result = await llm_service.predict(file)
    return result
```

### 5.3 Switch giữa các model

```python
# backend/app/services/llm_ocr_service.py
class LLMOCRService:
    def __init__(self, model_type="glm_ocr"):
        self.model_type = model_type
        if model_type == "glm_ocr":
            self.load_glm_ocr()
        elif model_type == "qwen3vl":
            self.load_qwen3vl()

    async def predict(self, image):
        if self.model_type == "glm_ocr":
            return self.predict_glm_ocr(image)
        else:
            return self.predict_qwen3vl(image)
```

---

## 6. Tham khảo thêm

- **GLM-OCR Official:** https://github.com/zai-org/GLM-OCR
- **LLaMA-Factory:** https://github.com/hiyouga/LLaMA-Factory
- **Unsloth:** https://github.com/unslothai/unsloth
- **Qwen3-VL:** https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct
- **Kaggle GPU:** T4 (16GB), P100 (16GB), V100 (16GB), A100 (40GB)
