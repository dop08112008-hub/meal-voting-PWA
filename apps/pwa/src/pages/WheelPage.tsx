import { useEffect, useState } from "react";
import { CheckCircle2, Disc3, RotateCcw, ThumbsUp } from "lucide-react";
import { api } from "../lib/api";
import { tracker } from "../lib/tracker";
import type { Dish, MealSession, Member } from "../types";

interface WheelPageProps {
  member: Member;
  slot: "lunch" | "dinner";
  onAcceptedToVote: () => void;
}

const DEFAULT_SEGMENTS = [
  "Thịt kho tàu",
  "Canh chua cá",
  "Bún riêu cua",
  "Sườn xào",
  "Phở bò",
  "Cá kho tộ",
  "Đậu hũ sốt",
  "Cơm tấm",
];

const LUNCH_COLORS = [
  "#D95D39",
  "#F4A261",
  "#2E7D5B",
  "#E76F51",
  "#E9C46A",
  "#B84725",
  "#457B9D",
  "#8D5B4C",
];

const DINNER_COLORS = [
  "#6C5CE7",
  "#4834D4",
  "#3B82F6",
  "#7C3AED",
  "#4F46E5",
  "#2E7D5B",
  "#6366F1",
  "#5B21B6",
];

function polarToCartesian(cx: number, cy: number, r: number, angleDeg: number) {
  const rad = (angleDeg * Math.PI) / 180;
  return {
    x: cx + r * Math.cos(rad),
    y: cy + r * Math.sin(rad),
  };
}

function describeSector(
  cx: number,
  cy: number,
  r: number,
  startAngle: number,
  endAngle: number
) {
  const start = polarToCartesian(cx, cy, r, startAngle);
  const end = polarToCartesian(cx, cy, r, endAngle);
  const largeArc = endAngle - startAngle <= 180 ? "0" : "1";
  return `M ${cx} ${cy} L ${start.x.toFixed(2)} ${start.y.toFixed(2)} A ${r} ${r} 0 ${largeArc} 1 ${end.x.toFixed(2)} ${end.y.toFixed(2)} Z`;
}

function truncateLabel(text: string, maxLen = 13): string {
  return text.length > maxLen ? `${text.slice(0, maxLen - 1)}…` : text;
}

export function WheelPage({ member, slot, onAcceptedToVote }: WheelPageProps) {
  const isDinner = slot === "dinner";

  const [segments, setSegments] = useState<string[]>(DEFAULT_SEGMENTS);
  const [meal, setMeal] = useState<MealSession | null>(null);
  const [spinning, setSpinning] = useState(false);
  const [rotation, setRotation] = useState(0);
  const [result, setResult] = useState<{
    menu_id: string;
    title: string;
    dishes: Dish[];
    dish_ids: string[];
    prep_minutes: number;
    reason: string;
  } | null>(null);
  const [busyAction, setBusyAction] = useState(false);

  useEffect(() => {
    void api.getCurrentMeal(slot).then(setMeal);
    void api.getDishes().then((res) => {
      const top = res.dishes.slice(0, 8).map((d) => truncateLabel(d.name));
      if (top.length === 8) {
        setSegments(top);
      }
    });
  }, [slot]);

  const isCook = Boolean(meal?.cook_member_id && meal.cook_member_id === member.id);
  const sliceColors = isDinner ? DINNER_COLORS : LUNCH_COLORS;
  const sliceCount = segments.length;
  const sliceAngle = 360 / sliceCount;

  const handleSpin = async () => {
    if (spinning) return;
    setSpinning(true);

    const targetIndex = Math.floor(Math.random() * sliceCount);
    const targetMod = (360 - targetIndex * sliceAngle) % 360;
    const currentMod = ((rotation % 360) + 360) % 360;
    const deltaMod = (targetMod - currentMod + 360) % 360;
    const nextRotation = rotation + 1440 + deltaMod;
    setRotation(nextRotation);

    try {
      const currentMeal = meal || (await api.getCurrentMeal(slot));
      setMeal(currentMeal);
      const res = await api.spinWheel(currentMeal.id, {
        member_id: member.id,
        exclude_dish_ids: result?.dish_ids ?? [],
      });

      const landedName = res.result.dishes[0]?.name || res.result.title;
      setSegments((prev) => {
        const next = [...prev];
        next[targetIndex] = truncateLabel(landedName);
        return next;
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
          { mealSessionId: currentMeal.id, modelVariant: "wheel_random_v1" }
        );
      }, 1500);
    } catch {
      setSpinning(false);
    }
  };

  const handleProposeToVote = async () => {
    if (!result || !meal || busyAction) return;
    setBusyAction(true);
    try {
      await api.proposeMenu(meal.id, {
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
        { mealSessionId: meal.id, modelVariant: "wheel_random_v1" }
      );
      onAcceptedToVote();
    } finally {
      setBusyAction(false);
    }
  };

  const handleCookConfirmDirect = async () => {
    if (!result || !meal || busyAction || !isCook) return;
    setBusyAction(true);
    try {
      await api.confirmMeal(meal.id, {
        member_id: member.id,
        mode: "cook_announced",
        custom_title: result.title,
        dish_ids: result.dish_ids,
      });
      tracker.track(
        "wheel_accept",
        {
          result_menu_id: result.menu_id,
          dish_ids: result.dish_ids,
          accepted: true,
          cook_finalized: true,
        },
        { mealSessionId: meal.id, modelVariant: "wheel_random_v1" }
      );
      onAcceptedToVote();
    } finally {
      setBusyAction(false);
    }
  };

  return (
    <div className="max-w-lg mx-auto px-4 pt-safe pb-28">
      <div className="text-center mt-2">
        <h1 className="text-2xl font-bold">Vòng Quay Hôm Nay Ăn Gì?</h1>
        <p className={`text-sm mt-1 ${isDinner ? "text-indigo-200/75" : "text-ink/65"}`}>
          Bí ý tưởng quá? Quay nhanh 1 thực đơn ít trùng mấy bữa gần đây
        </p>
      </div>

      <div className="mt-6 flex flex-col items-center">
        <div className="relative w-80 h-80 flex items-center justify-center">
          {/* Top Pointer */}
          <div
            className={`absolute -top-2 z-20 w-0 h-0 border-l-[14px] border-r-[14px] border-t-[24px] border-l-transparent border-r-transparent drop-shadow-md ${
              isDinner ? "border-t-amber-300" : "border-t-ink"
            }`}
          />

          {/* SVG Segmented Wheel with Radial Text */}
          <svg
            viewBox="0 0 320 320"
            style={{ transform: `rotate(${rotation}deg)` }}
            className="w-80 h-80 transition-transform duration-[1500ms] ease-out drop-shadow-lg"
          >
            {/* Outer Rim */}
            <circle
              cx="160"
              cy="160"
              r="156"
              fill={isDinner ? "#29265C" : "#FFFFFF"}
              stroke={isDinner ? "#818CF8" : "#F4EDE4"}
              strokeWidth="4"
            />

            {segments.map((label, idx) => {
              // Center slice 0 at -90 deg (top 12 o'clock)
              const midDeg = idx * sliceAngle - 90;
              const startDeg = midDeg - sliceAngle / 2;
              const endDeg = midDeg + sliceAngle / 2;
              const normalized = ((midDeg % 360) + 360) % 360;
              const flipText = normalized > 90 && normalized < 270;

              return (
                <g key={`${idx}-${label}`}>
                  <path
                    d={describeSector(160, 160, 148, startDeg, endDeg)}
                    fill={sliceColors[idx % sliceColors.length]}
                    stroke={isDinner ? "#121129" : "#FFFBF5"}
                    strokeWidth="2.5"
                  />
                  {/* Radial text oriented along the slice centerline (hướng tâm) */}
                  <g transform={`translate(160, 160) rotate(${midDeg})`}>
                    <text
                      x={96}
                      y={0}
                      fill="#FFFFFF"
                      fontSize="11"
                      fontWeight="700"
                      textAnchor="middle"
                      dominantBaseline="central"
                      transform={flipText ? "rotate(180, 96, 0)" : undefined}
                      style={{
                        textShadow: "0 1px 2px rgba(0,0,0,0.45)",
                      }}
                    >
                      {label}
                    </text>
                  </g>
                </g>
              );
            })}

            {/* Rim dots between dividers */}
            {segments.map((_, idx) => {
              const divAngle = idx * sliceAngle - 90 - sliceAngle / 2;
              const dotPos = polarToCartesian(160, 160, 151, divAngle);
              return (
                <circle
                  key={`dot-${idx}`}
                  cx={dotPos.x}
                  cy={dotPos.y}
                  r="3"
                  fill={isDinner ? "#FDE68A" : "#D95D39"}
                />
              );
            })}
          </svg>

          {/* Center Spin Button */}
          <button
            type="button"
            onClick={() => void handleSpin()}
            disabled={spinning}
            className={`absolute z-10 w-20 h-20 rounded-full text-white font-bold text-xs shadow-lg border-4 flex flex-col items-center justify-center active:scale-95 transition ${
              isDinner
                ? "bg-[#6C5CE7] border-[#19173A]"
                : "bg-terracotta border-white"
            }`}
          >
            <Disc3 className={`w-6 h-6 ${spinning ? "animate-spin" : ""}`} />
            <span>{spinning ? "Đang..." : "QUAY!"}</span>
          </button>
        </div>

        <button
          type="button"
          onClick={() => void handleSpin()}
          disabled={spinning}
          className={`mt-6 px-8 py-4 rounded-2xl text-white font-bold text-base shadow-sm active:scale-95 transition ${
            isDinner ? "bg-[#6C5CE7]" : "bg-terracotta"
          }`}
        >
          {spinning ? "Đang chọn món ngon..." : "🎲 Quay thực đơn ngẫu nhiên"}
        </button>
      </div>

      {result && !spinning && (
        <div
          className={`mt-6 p-5 rounded-3xl border-2 shadow-sm ${
            isDinner
              ? "bg-[#1E1C47] border-[#7C6FF6] text-indigo-50"
              : "bg-white border-terracotta text-ink"
          }`}
        >
          <div
            className={`text-xs font-bold uppercase tracking-wide ${
              isDinner ? "text-indigo-300" : "text-terracotta"
            }`}
          >
            Kết quả vòng quay (~{result.prep_minutes} phút)
          </div>
          <h2 className="mt-1 text-xl font-bold">{result.title}</h2>
          <p className={`mt-1 text-xs ${isDinner ? "text-indigo-200/75" : "text-ink/65"}`}>
            {result.reason}
          </p>

          <div className="mt-4 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => void handleSpin()}
              className={`flex-1 py-3 px-3 rounded-2xl font-bold text-sm inline-flex items-center justify-center gap-1.5 ${
                isDinner ? "bg-[#29265C] text-indigo-100" : "bg-warm text-ink"
              }`}
            >
              <RotateCcw className="w-4 h-4" /> Quay lại
            </button>

            {isCook && (
              <button
                type="button"
                disabled={busyAction}
                onClick={() => void handleCookConfirmDirect()}
                className="flex-1 py-3 px-3 rounded-2xl bg-leaf text-white font-bold text-sm inline-flex items-center justify-center gap-1.5"
              >
                <CheckCircle2 className="w-4 h-4" /> Chốt nấu món này
              </button>
            )}

            {meal?.voting_enabled && (
              <button
                type="button"
                disabled={busyAction}
                onClick={() => void handleProposeToVote()}
                className={`flex-1 py-3 px-3 rounded-2xl text-white font-bold text-sm inline-flex items-center justify-center gap-1.5 ${
                  isDinner ? "bg-[#6C5CE7]" : "bg-terracotta"
                }`}
              >
                <ThumbsUp className="w-4 h-4" /> Đưa vào vote
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
