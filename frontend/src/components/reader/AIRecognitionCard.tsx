import React, { useEffect, useState } from 'react';
import { Target, CheckCircle2, AlertOctagon, ArrowRight, Cloud, History } from 'lucide-react';

// Quy ước chỉ số của backend (METER_INTEGER_DIGITS + METER_DECIMAL_DIGITS) và ngưỡng cảnh báo tiêu thụ
const INTEGER_DIGITS = 5;
const DECIMAL_DIGITS = 3;
const MAX_CONSUMPTION_PER_PERIOD_M3 = 200;

const fmt = (v: number) => v.toLocaleString('vi-VN', { maximumFractionDigits: DECIMAL_DIGITS });
// Ô nhập dùng dấu phẩy thập phân như phần hiển thị; chấp nhận cả dấu chấm khi gõ
const fmtInput = (v: number) => v.toLocaleString('vi-VN', { maximumFractionDigits: DECIMAL_DIGITS, useGrouping: false });
const parseInput = (t: string) => parseFloat(t.replace(/\s/g, '').replace(',', '.'));

interface AIRecognitionCardProps {
  previousIndex: number;
  aiPredictedSequence: string;
  aiValue?: number | null;
  aiConfidence: number;
  confirmedIndex: number;
  onChangeConfirmedIndex: (val: number) => void;
  correctionReason: string;
  onChangeCorrectionReason: (val: string) => void;
  onSubmit: () => void;
  isSubmitting: boolean;
  nextCustomerName?: string;
}

export const AIRecognitionCard: React.FC<AIRecognitionCardProps> = ({
  previousIndex,
  aiPredictedSequence,
  aiValue = null,
  aiConfidence,
  confirmedIndex,
  onChangeConfirmedIndex,
  correctionReason,
  onChangeCorrectionReason,
  onSubmit,
  isSubmitting,
  nextCustomerName
}) => {
  const [indexText, setIndexText] = useState(fmtInput(confirmedIndex));
  useEffect(() => {
    if (parseInput(indexText) !== confirmedIndex) setIndexText(fmtInput(confirmedIndex));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [confirmedIndex]);

  const consumption = Math.round((confirmedIndex - previousIndex) * 1000) / 1000;
  const isModified = aiValue === null
    ? confirmedIndex !== Number(aiPredictedSequence)
    : Math.abs(confirmedIndex - aiValue) > 1e-9;
  const isInvalid = confirmedIndex < previousIndex;
  const isAbnormal = !isInvalid && consumption > MAX_CONSUMPTION_PER_PERIOD_M3;
  const hasDecimal = aiPredictedSequence.length === INTEGER_DIGITS + DECIMAL_DIGITS;

  const quickReasons = [
    'Mặt kính chói sáng làm mờ số cuối',
    'Chữ số bị trôi lửng giữa 2 nấc',
    'Góc chụp nghiêng do vị trí hẹp'
  ];

  return (
    <div className="space-y-4">
      {/* 1. Chỉ số kỳ trước */}
      <div className="bg-white rounded-2xl p-4 border border-slate-200/80 shadow-sm flex items-center justify-between">
        <div>
          <p className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">
            CHỈ SỐ KỲ TRƯỚC (THÁNG 03)
          </p>
          <p className="text-[11px] text-slate-500 font-medium mt-0.5">
            Ngày chốt: 14/03/2025
          </p>
        </div>
        <div className="text-right">
          <span className="text-2xl font-black text-slate-800 tracking-tight">
            {fmt(previousIndex)}
          </span>
          <span className="text-xs font-bold text-slate-500 ml-1">m³</span>
        </div>
      </div>

      {/* 2. Kết quả AI nhận diện Card */}
      <div className="bg-sky-50/70 border border-sky-100 rounded-2xl p-5 shadow-sm">
        <div className="flex items-center justify-between mb-2">
          <div className="flex items-center gap-1.5 text-sky-800 font-bold text-xs">
            <Target className="w-4 h-4 text-sky-600" />
            <span>KẾT QUẢ AI NHẬN DIỆN</span>
          </div>
          {aiConfidence > 0 ? (
            <span className="px-2.5 py-1 bg-emerald-700 text-white text-[10px] font-extrabold rounded-full flex items-center gap-1 shadow-sm">
              <CheckCircle2 className="w-3 h-3" />
              <span>Đã nhận diện</span>
            </span>
          ) : (
            <span className="px-2.5 py-1 bg-amber-100 text-amber-800 text-[10px] font-extrabold rounded-full flex items-center gap-1 shadow-sm">
              <AlertOctagon className="w-3 h-3 text-amber-600" />
              <span>Chưa nhận diện</span>
            </span>
          )}
        </div>

        {/* Big numbers */}
        <div className="flex items-baseline justify-between mt-3">
          <div>
            <span className="text-4xl font-black text-sky-950 tracking-tight">
              {fmt(confirmedIndex)}
            </span>
            <span className="text-base font-bold text-sky-800 ml-1">m³</span>
          </div>
          <div className="text-right">
            <span className="text-[10px] font-bold text-slate-400 block uppercase">TIÊU THỤ TÍNH TOÁN</span>
            <span className={`text-xl font-extrabold ${consumption >= 0 ? 'text-sky-800' : 'text-rose-600'}`}>
              {consumption >= 0 ? `+${fmt(consumption)}` : fmt(consumption)} m³
            </span>
          </div>
        </div>

        {/* Recognized Sequence with leading zeros preserved */}
        {aiPredictedSequence ? (
          <div className="mt-3 p-2.5 bg-sky-100/70 border border-sky-200/90 rounded-xl flex items-center justify-between">
            <span className="text-[11px] font-bold text-sky-900">Số nhận diện:</span>
            <div className="flex items-center gap-1 font-mono text-base font-black text-sky-950 bg-white px-3 py-1 rounded-lg border border-sky-200 shadow-sm">
              {aiPredictedSequence.split('').map((char, idx) => (
                <React.Fragment key={idx}>
                  {hasDecimal && idx === INTEGER_DIGITS && <span className="text-sky-950 font-black">,</span>}
                  <span
                    className={`px-1 py-0.5 rounded ${
                      hasDecimal && idx >= INTEGER_DIGITS
                        ? 'text-rose-700 bg-rose-50 font-black'
                        : char === '0' ? 'text-slate-400 bg-slate-50' : 'text-sky-900 bg-sky-50 font-black'
                    }`}
                  >
                    {char}
                  </span>
                </React.Fragment>
              ))}
            </div>
          </div>
        ) : null}

        {/* Manual Edit Input Box */}
        <div className="mt-4 pt-4 border-t border-sky-200/60">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-600 mb-1.5">
            <span>Chỉnh sửa thủ công nếu phát hiện sai sót:</span>
            <span className="text-[11px] text-sky-600 font-medium">Tự động tính lại</span>
          </div>

          <input
            type="text"
            inputMode="decimal"
            value={indexText}
            onChange={(e) => {
              setIndexText(e.target.value);
              onChangeConfirmedIndex(parseInput(e.target.value) || 0);
            }}
            className="w-full px-4 py-2.5 bg-white border border-sky-200 focus:border-sky-500 rounded-xl text-lg font-black text-slate-800 focus:outline-none focus:ring-2 focus:ring-sky-500/20 transition-all shadow-inner"
          />

          {/* Audit trail reason (shown when edited) */}
          {(isModified || isAbnormal) && (
            <div className="mt-3 p-3 bg-amber-50/90 border border-amber-200/80 rounded-xl animate-in fade-in duration-200">
              <label className="block text-[11px] font-bold text-amber-900 mb-1">
                Lý do chỉnh sửa (Bắt buộc theo Audit Trail) *
              </label>
              <input
                type="text"
                required
                value={correctionReason}
                onChange={(e) => onChangeCorrectionReason(e.target.value)}
                placeholder="Nhập lý do con người xác minh lại..."
                className="w-full px-3 py-2 bg-white border border-amber-200 text-xs rounded-lg focus:outline-none focus:ring-2 focus:ring-amber-500"
              />
              <div className="flex items-center gap-1.5 mt-2 flex-wrap">
                {quickReasons.map((qr) => (
                  <button
                    key={qr}
                    type="button"
                    onClick={() => onChangeCorrectionReason(qr)}
                    className="text-[10px] px-2 py-0.5 bg-amber-100/60 hover:bg-amber-100 text-amber-900 rounded font-medium"
                  >
                    + {qr}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* 3. Automatic Validation Banner */}
      {isInvalid ? (
        <div className="p-4 bg-rose-50 border border-rose-200 rounded-2xl flex items-start gap-3 text-rose-800">
          <AlertOctagon className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
          <div className="text-xs">
            <p className="font-extrabold text-rose-900">Vi phạm ràng buộc nghiệp vụ (I_mới &lt; I_cũ)!</p>
            <p className="mt-0.5 text-rose-700">
              Chỉ số mới ({confirmedIndex}) nhỏ hơn chỉ số cũ ({previousIndex}). Hệ thống từ chối lưu theo quy chuẩn kỹ thuật. Vui lòng kiểm tra lại hoặc lập Biên bản bất thường.
            </p>
          </div>
        </div>
      ) : isAbnormal ? (
        <div className="p-4 bg-amber-50 border border-amber-200 rounded-2xl flex items-start gap-3 text-amber-900">
          <AlertOctagon className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
          <div className="text-xs">
            <p className="font-extrabold text-amber-950">Lượng tiêu thụ bất thường</p>
            <p className="mt-0.5 text-amber-800">
              Mức tiêu thụ {fmt(consumption)} m³ vượt ngưỡng {MAX_CONSUMPTION_PER_PERIOD_M3} m³/kỳ. Kiểm tra lại vị trí dấu thập phân; nếu chỉ số đúng, chỉnh sửa và ghi lý do xác nhận.
            </p>
          </div>
        </div>
      ) : (
        <div className="p-4 bg-emerald-50/80 border border-emerald-100 rounded-2xl flex items-start gap-3 text-emerald-900">
          <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0 mt-0.5" />
          <div className="text-xs">
            <p className="font-bold text-emerald-950">Chỉ số hợp lệ - Đã kiểm tra sai số tự động</p>
            <p className="mt-0.5 text-emerald-700">
              Mức tiêu thụ {fmt(consumption)} m³ không vượt ngưỡng cảnh báo {MAX_CONSUMPTION_PER_PERIOD_M3} m³/kỳ. Nhân viên kiểm tra dấu thập phân trước khi xác nhận.
            </p>
          </div>
        </div>
      )}

      {/* 4. Main CTA Button */}
      <button
        onClick={onSubmit}
        disabled={isSubmitting || isInvalid || ((isModified || isAbnormal) && !correctionReason.trim())}
        className="w-full py-4 px-6 rounded-2xl bg-sky-800 hover:bg-sky-900 text-white font-extrabold text-sm flex items-center justify-center gap-2 shadow-lg shadow-sky-800/20 disabled:opacity-50 disabled:cursor-not-allowed transition-all"
      >
        <span>{isSubmitting ? 'Đang gửi chỉ số...' : 'Xác nhận & Gửi chỉ số'}</span>
        <ArrowRight className="w-5 h-5" />
      </button>

      {/* 5. Footer synchronization cues */}
      <div className="flex items-center justify-between text-[11px] text-slate-400 font-medium px-1">
        <span className="flex items-center gap-1">
          <Cloud className="w-3.5 h-3.5 text-slate-400" />
          <span>Đồng bộ tức thì lên máy chủ trung tâm</span>
        </span>
        <button
          onClick={() => alert('Đang mở bảng tra cứu 12 tháng lịch sử')}
          className="text-sky-700 hover:underline flex items-center gap-1 font-semibold"
        >
          <History className="w-3.5 h-3.5" />
          <span>Xem lịch sử 12 tháng</span>
        </button>
      </div>

      {nextCustomerName && (
        <div className="p-3 bg-slate-100/70 rounded-xl text-center text-xs text-slate-500 font-medium">
          Sau khi gửi, hệ thống tự động chuyển sang: <strong className="text-slate-700">{nextCustomerName}</strong>
        </div>
      )}
    </div>
  );
};
