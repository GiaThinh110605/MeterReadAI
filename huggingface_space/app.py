import cv2
import gradio as gr
import numpy as np
import spaces
import torch
import torch.nn as nn
from PIL import Image
from torchvision import transforms
from ultralytics import YOLO


class BidirectionalLSTM(nn.Module):
    def __init__(self, nIn: int, nHidden: int, nOut: int):
        super().__init__()
        self.rnn = nn.LSTM(nIn, nHidden, bidirectional=True)
        self.embedding = nn.Linear(nHidden * 2, nOut)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out, _ = self.rnn(x)
        t_steps, batch, hidden = out.size()
        return self.embedding(out.view(t_steps * batch, hidden)).view(t_steps, batch, -1)


class CRNN(nn.Module):
    def __init__(self, imgH: int = 32, nc: int = 1, nclass: int = 11, nh: int = 256):
        super().__init__()
        assert imgH % 16 == 0
        ks = [3, 3, 3, 3, 3, 3, 2]
        ps = [1, 1, 1, 1, 1, 1, 0]
        nm = [64, 128, 256, 256, 512, 512, 512]
        cnn = nn.Sequential()

        def conv_relu(i: int, bn: bool = False):
            n_in = nc if i == 0 else nm[i - 1]
            cnn.add_module(f"conv{i}", nn.Conv2d(n_in, nm[i], ks[i], 1, ps[i]))
            if bn:
                cnn.add_module(f"batchnorm{i}", nn.BatchNorm2d(nm[i]))
            cnn.add_module(f"relu{i}", nn.ReLU(True))

        conv_relu(0)
        cnn.add_module("pooling0", nn.MaxPool2d(2, 2))
        conv_relu(1)
        cnn.add_module("pooling1", nn.MaxPool2d(2, 2))
        conv_relu(2, True)
        conv_relu(3)
        cnn.add_module("pooling2", nn.MaxPool2d((2, 2), (2, 1), (0, 1)))
        conv_relu(4, True)
        conv_relu(5)
        cnn.add_module("pooling3", nn.MaxPool2d((2, 2), (2, 1), (0, 1)))
        conv_relu(6, True)
        self.cnn = cnn
        self.rnn = nn.Sequential(
            BidirectionalLSTM(512, nh, nh),
            BidirectionalLSTM(nh, nh, nclass),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        conv = self.cnn(x).squeeze(2).permute(2, 0, 1)
        return self.rnn(conv)


# Nạp sẵn 2 mô hình (đặt best.onnx và best_model.pth cùng thư mục với app.py)
yolo_model = YOLO("best.onnx", task="segment")
crnn_model = CRNN()
ckpt = torch.load("best_model.pth", map_location="cpu")
crnn_model.load_state_dict(ckpt["model_state_dict"])
crnn_model.eval()

crnn_transform = transforms.Compose([
    transforms.Grayscale(num_output_channels=1),
    transforms.Resize((32, 100)),
    transforms.ToTensor(),
    transforms.Normalize((0.5,), (0.5,)),
])


def decode_ctc(tensor: torch.Tensor):
    with torch.no_grad():
        out = crnn_model(tensor)
        pred = out.argmax(dim=2).permute(1, 0)[0]
        chars, prev = [], 10
        for idx in pred.tolist():
            if idx == 10:
                prev = idx
                continue
            if idx != prev:
                chars.append(str(idx))
                prev = idx
        seq = "".join(chars)
        if not seq:
            return "", 0.0
        conf = float(torch.softmax(out, dim=2).max(dim=2)[0].mean().item())
        return seq, round(conf, 3)


def crop_and_deskew(img: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """Cắt vùng đa giác và tự động nắn thẳng nếu dải số nghiêng >= 3 độ."""
    h, w = img.shape[:2]
    rect = cv2.minAreaRect(pts.astype(np.float32))
    box = cv2.boxPoints(rect)

    by_x = box[np.argsort(box[:, 0])]
    tl, bl = by_x[:2][np.argsort(by_x[:2, 1])]
    tr, br = by_x[2:][np.argsort(by_x[2:, 1])]

    angle = abs(np.degrees(np.arctan2(tr[1] - tl[1], tr[0] - tl[0])))
    if angle < 3.0:
        x, y, bw, bh = cv2.boundingRect(pts)
        return img[max(0, y):min(h, y + bh), max(0, x):min(w, x + bw)]

    dst_w = int(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl)))
    dst_h = int(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr)))
    if dst_w <= 0 or dst_h <= 0:
        x, y, bw, bh = cv2.boundingRect(pts)
        return img[max(0, y):min(h, y + bh), max(0, x):min(w, x + bw)]

    src = np.array([tl, tr, br, bl], dtype=np.float32)
    dst = np.array([[0, 0], [dst_w - 1, 0], [dst_w - 1, dst_h - 1], [0, dst_h - 1]], dtype=np.float32)
    matrix = cv2.getPerspectiveTransform(src, dst)
    return cv2.warpPerspective(img, matrix, (dst_w, dst_h), borderValue=(255, 255, 255))


@spaces.GPU
def predict_meter(image: Image.Image):
    if image is None:
        return None, None, "Chưa có ảnh", 0.0

    img = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
    h, w, _ = img.shape
    results = yolo_model(img, conf=0.25, verbose=False)
    if not results or len(results[0].boxes) == 0:
        return image, None, "Không tìm thấy vùng số", 0.0

    box = results[0].boxes[0]
    det_conf = float(box.conf[0].item())
    vis = img.copy()

    if results[0].masks is not None and len(results[0].masks.xy[0]) >= 3:
        pts = results[0].masks.xy[0].astype(np.int32)
        cv2.polylines(vis, [pts], True, (0, 255, 0), 3)
        crop = crop_and_deskew(img, pts)
    else:
        x1, y1, x2, y2 = [int(v.item()) for v in box.xyxy[0]]
        cv2.rectangle(vis, (x1, y1), (x2, y2), (0, 255, 0), 3)
        crop = img[max(0, y1):min(h, y2), max(0, x1):min(w, x2)]

    if crop is None or crop.size == 0:
        return cv2.cvtColor(vis, cv2.COLOR_BGR2RGB), None, "", 0.0

    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)

    candidates = [
        decode_ctc(crnn_transform(Image.fromarray(gray)).unsqueeze(0)),
        decode_ctc(crnn_transform(Image.fromarray(clahe)).unsqueeze(0)),
    ]
    ch, cw = crop.shape[:2]
    if ch > cw * 1.2:
        rot_ccw = cv2.rotate(gray, cv2.ROTATE_90_COUNTERCLOCKWISE)
        candidates.append(decode_ctc(crnn_transform(Image.fromarray(rot_ccw)).unsqueeze(0)))

    candidates = [c for c in candidates if c[0]]
    if candidates:
        seq, rec_conf = max(candidates, key=lambda c: (1 if 4 <= len(c[0]) <= 6 else 0, c[1]))
    else:
        seq, rec_conf = "", 0.0

    overall = round((det_conf + rec_conf) / 2, 3) if seq else 0.0
    return cv2.cvtColor(vis, cv2.COLOR_BGR2RGB), cv2.cvtColor(crop, cv2.COLOR_BGR2RGB), seq or "(Trống)", overall


demo = gr.Interface(
    fn=predict_meter,
    inputs=gr.Image(type="pil", label="Ảnh đồng hồ nước"),
    outputs=[
        gr.Image(label="Vùng phát hiện (YOLO11-seg)"),
        gr.Image(label="Vùng số đã cắt"),
        gr.Textbox(label="Chỉ số đọc được (giữ số 0 đầu)"),
        gr.Number(label="Độ tin cậy"),
    ],
    title="MeterReadAI — Demo Đọc Chỉ Số Đồng Hồ Nước",
    description="Tải lên ảnh mặt đồng hồ nước để phát hiện vùng số (YOLO11n-seg) và đọc chuỗi chỉ số (CRNN–CTC).",
)

if __name__ == "__main__":
    demo.launch()
