import os
import uuid
import logging
from pathlib import Path
from typing import Tuple, List, Optional
import cv2
import numpy as np
import torch
import torch.nn as nn
from PIL import Image
from torchvision import transforms
from fastapi import HTTPException, status
from app.core.config import settings
from app.services.ctc_decode import greedy_path, fixed_length_path, sequence_to_index
from app.schemas.ai import PolygonPoint, PredictionDetail, VisualizationDetail
from app.core.metrics import (
    AI_PREDICTIONS_TOTAL,
    AI_LATENCY,
    AI_CONFIDENCE,
    AI_IN_PROGRESS,
)

logger = logging.getLogger("uvicorn")

class BidirectionalLSTM(nn.Module):
    def __init__(self, nIn: int, nHidden: int, nOut: int):
        super().__init__()
        self.rnn = nn.LSTM(nIn, nHidden, bidirectional=True)
        self.embedding = nn.Linear(nHidden * 2, nOut)

    def forward(self, input: torch.Tensor) -> torch.Tensor:
        recurrent, _ = self.rnn(input)
        T, b, h = recurrent.size()
        t_rec = recurrent.view(T * b, h)
        output = self.embedding(t_rec)
        return output.view(T, b, -1)

class CRNN(nn.Module):
    def __init__(self, imgH: int = 32, nc: int = 1, nclass: int = 11, nh: int = 256):
        super().__init__()
        assert imgH % 16 == 0
        ks = [3, 3, 3, 3, 3, 3, 2]
        ps = [1, 1, 1, 1, 1, 1, 0]
        ss = [1, 1, 1, 1, 1, 1, 1]
        nm = [64, 128, 256, 256, 512, 512, 512]
        cnn = nn.Sequential()

        def convRelu(i: int, batchNormalization: bool = False):
            nIn = nc if i == 0 else nm[i - 1]
            nOut = nm[i]
            cnn.add_module(f"conv{i}", nn.Conv2d(nIn, nOut, ks[i], ss[i], ps[i]))
            if batchNormalization:
                cnn.add_module(f"batchnorm{i}", nn.BatchNorm2d(nOut))
            cnn.add_module(f"relu{i}", nn.ReLU(True))

        convRelu(0)
        cnn.add_module("pooling0", nn.MaxPool2d(2, 2))
        convRelu(1)
        cnn.add_module("pooling1", nn.MaxPool2d(2, 2))
        convRelu(2, True)
        convRelu(3)
        cnn.add_module("pooling2", nn.MaxPool2d((2, 2), (2, 1), (0, 1)))
        convRelu(4, True)
        convRelu(5)
        cnn.add_module("pooling3", nn.MaxPool2d((2, 2), (2, 1), (0, 1)))
        convRelu(6, True)
        self.cnn = cnn
        self.rnn = nn.Sequential(
            BidirectionalLSTM(512, nh, nh),
            BidirectionalLSTM(nh, nh, nclass)
        )

    def forward(self, input: torch.Tensor) -> torch.Tensor:
        conv = self.cnn(input)
        b, c, h, w = conv.size()
        conv = conv.squeeze(2).permute(2, 0, 1)
        return self.rnn(conv)

class AIService:
    _instance = None
    yolo_model = None
    crnn_model = None
    crnn_transform = None

    def __init__(self):
        self._load_models()

    def _load_models(self):
        try:
            from ultralytics import YOLO
            if os.path.exists(settings.YOLO_MODEL_PATH):
                # Khai báo rõ task="segment" để hỗ trợ cả tệp .pt và .onnx (tránh lỗi KeyError do ONNX mặc định detect)
                self.yolo_model = YOLO(settings.YOLO_MODEL_PATH, task="segment")
                logger.info(f"✅ [AIService] YOLO Segmentation model loaded: {settings.YOLO_MODEL_PATH}")
            else:
                logger.warning(f"⚠️ [AIService] YOLO model path does not exist: {settings.YOLO_MODEL_PATH}")
        except Exception as e:
            logger.error(f"❌ [AIService] Failed to load YOLO model: {e}")
            self.yolo_model = None

        try:
            if os.path.exists(settings.CRNN_MODEL_PATH):
                checkpoint = torch.load(settings.CRNN_MODEL_PATH, map_location="cpu")
                self.crnn_model = CRNN(imgH=32, nc=1, nclass=11, nh=256)
                self.crnn_model.load_state_dict(checkpoint["model_state_dict"])
                self.crnn_model.eval()
                self.crnn_width = int(checkpoint.get("img_width", 100))
                self.crnn_transform = transforms.Compose([
                    transforms.Grayscale(num_output_channels=1),
                    transforms.Resize((32, self.crnn_width)),
                    transforms.ToTensor(),
                    transforms.Normalize((0.5,), (0.5,))
                ])
                logger.info(f"✅ [AIService] CRNN OCR model loaded: {settings.CRNN_MODEL_PATH}")
            else:
                logger.warning(f"⚠️ [AIService] CRNN model path does not exist: {settings.CRNN_MODEL_PATH}")
        except Exception as e:
            logger.error(f"❌ [AIService] Failed to load CRNN model: {e}")
            self.crnn_model = None

    @classmethod
    def get_instance(cls) -> "AIService":
        if cls._instance is None:
            cls._instance = AIService()
        return cls._instance

    def validate_image_bytes(self, contents: bytes):
        if len(contents) > settings.MAX_FILE_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Dung lượng tệp vượt quá giới hạn cho phép ({settings.MAX_FILE_SIZE_BYTES / (1024*1024):.0f}MB)."
            )
        
        is_jpeg = len(contents) >= 3 and contents[0] == 0xFF and contents[1] == 0xD8 and contents[2] == 0xFF
        is_png = len(contents) >= 8 and contents[:8] == b"\x89PNG\r\n\x1a\n"

        if not (is_jpeg or is_png):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Định dạng tệp không hợp lệ. Chỉ chấp nhận tệp ảnh JPEG hoặc PNG."
            )

    def decode_image_safely(self, contents: bytes) -> np.ndarray:
        self.validate_image_bytes(contents)
        np_arr = np.frombuffer(contents, np.uint8)
        img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        if img is None or img.size == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tệp ảnh bị lỗi hoặc không thể giải mã (corrupted image)."
            )
        return img

    def _decode_tensor(self, tensor: torch.Tensor) -> Tuple[str, float]:
        with torch.no_grad():
            output = self.crnn_model(tensor)
            log_probs = output.log_softmax(2)[:, 0, :].cpu().numpy()
            if settings.METER_FIXED_LENGTH > 0:
                seq, _ = fixed_length_path(log_probs, settings.METER_FIXED_LENGTH)
            else:
                seq, _ = greedy_path(log_probs)
            if not seq:
                return "", 0.0

            probs = torch.softmax(output, dim=2)
            max_probs, _ = probs.max(dim=2)
            conf = float(max_probs.mean().item())
            return seq, round(float(conf), 3)

    def _ocr_crop(self, crop_bgr: np.ndarray) -> Tuple[str, float]:
        if crop_bgr is None or crop_bgr.size == 0:
            return "", 0.0

        gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
        if float(gray.std()) < 8.0:
            return "", 0.0

        if self.crnn_model is not None and self.crnn_transform is not None:
            try:
                candidates: List[Tuple[str, float]] = []

                # 1. Ảnh Grayscale trực tiếp
                pil1 = Image.fromarray(gray)
                t1 = self.crnn_transform(pil1).unsqueeze(0)
                s1, c1 = self._decode_tensor(t1)
                if s1:
                    candidates.append((s1, c1))

                # 2. Tiền xử lý CLAHE tăng cường độ tương phản
                clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                cl_gray = clahe.apply(gray)
                pil2 = Image.fromarray(cl_gray)
                t2 = self.crnn_transform(pil2).unsqueeze(0)
                s2, c2 = self._decode_tensor(t2)
                if s2:
                    candidates.append((s2, c2))

                # 3. Nếu vùng cắt dạng dọc (h > w * 1.2), thử xoay cả hai chiều
                h, w = crop_bgr.shape[:2]
                if h > w * 1.2:
                    for rot in (cv2.ROTATE_90_COUNTERCLOCKWISE, cv2.ROTATE_90_CLOCKWISE):
                        t3 = self.crnn_transform(Image.fromarray(cv2.rotate(gray, rot))).unsqueeze(0)
                        s3, c3 = self._decode_tensor(t3)
                        if s3:
                            candidates.append((s3, c3))

                if candidates:
                    if settings.METER_FIXED_LENGTH > 0:
                        valid = {settings.METER_FIXED_LENGTH}
                    else:
                        valid = {4, 5, 6, settings.METER_INTEGER_DIGITS + settings.METER_DECIMAL_DIGITS}
                    candidates.sort(key=lambda x: (1 if len(x[0]) in valid else 0, x[1]), reverse=True)
                    return candidates[0]
            except Exception:
                pass

        return "", 0.0

    @staticmethod
    def _crop_and_deskew(img: np.ndarray, poly_pts: np.ndarray) -> Tuple[np.ndarray, List[int]]:
        """Cắt vùng đa giác phủ trắng nền ngoài và tự động nắn thẳng nếu nghiêng >= 3 độ."""
        h, w = img.shape[:2]
        px, py, pbw, pbh = cv2.boundingRect(poly_pts)
        px1, py1 = max(0, px), max(0, py)
        px2, py2 = min(w, px + pbw), min(h, py + pbh)
        bbox = [px1, py1, px2, py2]

        mask = np.zeros((h, w), dtype=np.uint8)
        cv2.fillPoly(mask, [poly_pts], 255)
        masked_img = np.full_like(img, 255)
        masked_img[mask == 255] = img[mask == 255]

        rect = cv2.minAreaRect(poly_pts.astype(np.float32))
        box = cv2.boxPoints(rect)
        by_x = box[np.argsort(box[:, 0])]
        tl, bl = by_x[:2][np.argsort(by_x[:2, 1])]
        tr, br = by_x[2:][np.argsort(by_x[2:, 1])]

        angle = abs(np.degrees(np.arctan2(tr[1] - tl[1], tr[0] - tl[0])))
        if angle < 3.0:
            return masked_img[py1:py2, px1:px2], bbox

        dst_w = int(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl)))
        dst_h = int(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr)))
        if dst_w <= 0 or dst_h <= 0:
            return masked_img[py1:py2, px1:px2], bbox

        src = np.array([tl, tr, br, bl], dtype=np.float32)
        dst = np.array([[0, 0], [dst_w - 1, 0], [dst_w - 1, dst_h - 1], [0, dst_h - 1]], dtype=np.float32)
        matrix = cv2.getPerspectiveTransform(src, dst)
        warped = cv2.warpPerspective(masked_img, matrix, (dst_w, dst_h), borderValue=(255, 255, 255))
        return warped, bbox

    def predict(
        self,
        image_bytes: bytes,
        meter_id: int,
        previous_index: float = 1240.0
    ) -> Tuple[PredictionDetail, VisualizationDetail, str, str]:
        img = self.decode_image_safely(image_bytes)
        h, w, _ = img.shape

        file_id = f"{meter_id}_{uuid.uuid4().hex[:8]}"
        raw_filename = f"{file_id}_raw.jpg"
        crop_filename = f"{file_id}_crop.jpg"

        raw_path = settings.UPLOAD_DIR / "raw" / raw_filename
        crop_path = settings.UPLOAD_DIR / "crop" / crop_filename

        cv2.imwrite(str(raw_path), img)

        bbox = []
        polygon = []
        cropped_img = None
        det_conf = 0.0
        yolo_error = False

        with AI_IN_PROGRESS.track_inprogress(), AI_LATENCY.labels(stage="total").time():
            if self.yolo_model is not None:
                try:
                    with AI_LATENCY.labels(stage="yolo").time():
                        results = self.yolo_model(img, conf=0.25, verbose=False)
                    if len(results) > 0 and len(results[0].boxes) > 0:
                        box = results[0].boxes[0]
                        det_conf = round(float(box.conf[0].item()), 3)
                        x1, y1, x2, y2 = [int(v.item()) for v in box.xyxy[0]]
                        bbox = [max(0, x1), max(0, y1), min(w, x2), min(h, y2)]
                        
                        if results[0].masks is not None and len(results[0].masks) > 0 and len(results[0].masks.xy[0]) >= 3:
                            seg = results[0].masks.xy[0]
                            poly_pts = seg.astype(np.int32)
                            polygon = [PolygonPoint(x=int(pt[0]), y=int(pt[1])) for pt in poly_pts]
                            cropped_img, bbox = self._crop_and_deskew(img, poly_pts)
                        else:
                            polygon = [
                                PolygonPoint(x=bbox[0], y=bbox[1]),
                                PolygonPoint(x=bbox[2], y=bbox[1]),
                                PolygonPoint(x=bbox[2], y=bbox[3]),
                                PolygonPoint(x=bbox[0], y=bbox[3]),
                            ]
                            cropped_img = img[bbox[1]:bbox[3], bbox[0]:bbox[2]]
                except Exception:
                    yolo_error = True

            if cropped_img is None or cropped_img.size == 0 or len(bbox) == 0:
                bbox = []
                polygon = []
                det_conf = 0.0
                raw_seq = ""
                rec_conf = 0.0
            else:
                cv2.imwrite(str(crop_path), cropped_img)
                with AI_LATENCY.labels(stage="crnn").time():
                    raw_seq, rec_conf = self._ocr_crop(cropped_img)
        
        predicted_seq = raw_seq
        try:
            num_val = sequence_to_index(predicted_seq, settings.METER_INTEGER_DIGITS,
                                        settings.METER_DECIMAL_DIGITS) if predicted_seq else 0.0
        except ValueError:
            predicted_seq = ""
            num_val = 0.0

        if not predicted_seq or rec_conf == 0.0:
            overall_conf = 0.0
            predicted_seq = ""
            num_val = 0.0
        else:
            if det_conf > 0:
                overall_conf = round(float((det_conf + rec_conf) / 2.0), 3)
            else:
                overall_conf = round(float(rec_conf), 3)

        raw_url = f"/uploads/raw/{raw_filename}"
        crop_url = f"/uploads/crop/{crop_filename}" if cropped_img is not None else ""

        prediction = PredictionDetail(
            predictedSequence=predicted_seq,
            numericalValue=num_val,
            confidence=overall_conf,
            modelVersion="yolo11n-seg-crnn-v2.1"
        )

        visualization = VisualizationDetail(
            originalImageUrl=raw_url,
            croppedImageUrl=crop_url,
            polygon=polygon,
            bbox=bbox,
            imageWidth=w,
            imageHeight=h
        )

        if yolo_error:
            pred_status = "error"
        elif cropped_img is None or cropped_img.size == 0 or len(bbox) == 0:
            pred_status = "empty_crop"
        elif not predicted_seq:
            pred_status = "empty_ocr"
        else:
            pred_status = "success"

        AI_PREDICTIONS_TOTAL.labels(
            status=pred_status,
            model_version="yolo11n-seg-crnn-v2.1"
        ).inc()
        AI_CONFIDENCE.labels(stage="det").observe(det_conf)
        AI_CONFIDENCE.labels(stage="rec").observe(rec_conf)
        AI_CONFIDENCE.labels(stage="overall").observe(overall_conf)


        return prediction, visualization, raw_url, crop_url
