import { useState } from "react";
import { Disc3, RotateCcw, ThumbsUp } from "lucide-react";
import { api } from "../lib/api";
import { tracker } from "../lib/tracker";
import type { Dish, Member } from "../types";

interface WheelPageProps {
  member: Member;
  slot: "lunch" | "dinner";
  onAcceptedToVote: () => void;
}

const WHEEL_SEGMENTS = [
  "Thịt kho",
  "Canh chua",
  "Bún riêu",
  "Sườn xào",
  "Phở bò",
  "Cá kho tộ",
  "Đậu hũ",
  "Cơm tấm",
];

export function WheelPage({ member, slot, onAcceptedToVote }: WheelPageProps) {
  const [spinning, setSpinning] = useState(false);
  const [rotation, setRotation] = useState(0);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [result, setResult] = useState<{
    menu_id: string;
    title: string;
    dishes: Dish[];
    dish_ids: string[];
    prep_minutes: number;
    reason: string;
  } | null>(null);
  const [busyAccept, setBusyAccept] = useState(false);

  const handleSpin = async () => {
    if (spinning) return;
    setSpinning(true);
    setRotation((prev) => prev + 1080 + Math.floor(Math.random() * 360));

    try {
      const meal = await api.getCurrentMeal(slot);
      setSessionId(meal.id);
      const res = await api.spinWheel(meal.id, {
        member_id: member.id,
        exclude_dish_ids: result?.dish_ids ?? [],
      });
      window.setTimeout(() => {
        setResult(res.result);
        setSpinning(false);
        tracker.track(
          "wheel_spin",
          {
            result_menu_id: res.result.menu_id,
            dish_ids: res.result.dish_ids,
          },
          { mealSessionId: meal.id, modelVariant: "wheel_random_v1" }
        );
      }, 900);
    } catch {
      setSpinning(false);
    }
  };

  const handleAccept = async () => {
    if (!result || !sessionId || busyAccept) return;
    setBusyAccept(true);
    try {
      await api.proposeMenu(sessionId, {
        member_id: member.id,
        title: result.title,
        dish_ids: result.dish_ids,
        auto_vote: true,
      });
      tracker.track(
        "wheel_accept",
        {
          result_menu_id: result.menu_id,
          dish_ids: result.dish_ids,
          accepted: true,
        },
        { mealSessionId: sessionId, modelVariant: "wheel_random_v1" }
      );
      onAcceptedToVote();
    } finally {
      setBusyAccept(false);
    }
  };

  return (
    <div className="max-w-lg mx-auto px-4 pt-safe pb-28">
      <div className="text-center mt-2">
        <h1 className="text-2xl font-bold text-ink">Vòng Quay Hôm Nay Ăn Gì?</h1>
        <p className="text-sm text-ink/65 mt-1">
          Bí ý tưởng quá? Quay nhanh 1 thực đơn ít trùng mấy bữa gần đây
        </p>
      </div>

      <div className="mt-7 flex flex-col items-center">
        <div className="relative w-64 h-64 flex items-center justify-center">
          {/* Pointer */}
          <div className="absolute -top-3 z-20 w-0 h-0 border-l-[12px] border-r-[12px] border-t-[20px] border-l-transparent border-r-transparent border-t-terracotta drop-shadow" />

          {/* Wheel Circle */}
          <div
            style={{ transform: `rotate(${rotation}deg)` }}
            className="w-64 h-64 rounded-full border-8 border-white shadow-lg bg-gradient-to-tr from-terracotta via-amber-400 to-leaf transition-transform duration-1000 ease-out relative overflow-hidden flex items-center justify-center"
          >
            <div className="absolute inset-3 rounded-full bg-cream/90 grid grid-cols-2 gap-1 p-4 text-[11px] font-bold text-ink/75 text-center items-center">
              {WHEEL_SEGMENTS.map((seg) => (
                <div key={seg} className="truncate">
                  {seg}
                </div>
              ))}
            </div>
            <button
              type="button"
              onClick={() => void handleSpin()}
              disabled={spinning}
              className="relative z-10 w-20 h-20 rounded-full bg-terracotta text-white font-bold text-sm shadow-md border-4 border-white flex flex-col items-center justify-center active:scale-95 transition"
            >
              <Disc3 className={`w-6 h-6 ${spinning ? "animate-spin" : ""}`} />
              <span>{spinning ? "Đang..." : "QUAY!"}</span>
            </button>
          </div>
        </div>

        <button
          type="button"
          onClick={() => void handleSpin()}
          disabled={spinning}
          className="mt-6 px-8 py-4 rounded-2xl bg-terracotta text-white font-bold text-base shadow-sm active:scale-95 transition"
        >
          {spinning ? "Đang chọn món ngon..." : "🎲 Quay thực đơn ngẫu nhiên"}
        </button>
      </div>

      {result && !spinning && (
        <div className="mt-6 p-5 rounded-3xl bg-white border-2 border-terracotta shadow-sm">
          <div className="text-xs font-bold uppercase tracking-wide text-terracotta">
            Kết quả vòng quay (~{result.prep_minutes} phút)
          </div>
          <h2 className="mt-1 text-xl font-bold text-ink">{result.title}</h2>
          <p className="mt-1 text-xs text-ink/65">{result.reason}</p>

          <div className="mt-4 grid grid-cols-2 gap-2.5">
            <button
              type="button"
              onClick={() => void handleSpin()}
              className="py-3 rounded-2xl bg-warm text-ink font-bold text-sm inline-flex items-center justify-center gap-1.5"
            >
              <RotateCcw className="w-4 h-4" /> Quay lại
            </button>
            <button
              type="button"
              disabled={busyAccept}
              onClick={() => void handleAccept()}
              className="py-3 rounded-2xl bg-leaf text-white font-bold text-sm inline-flex items-center justify-center gap-1.5"
            >
              <ThumbsUp className="w-4 h-4" />{" "}
              {busyAccept ? "Đang đưa..." : "Đưa vào bình chọn"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
