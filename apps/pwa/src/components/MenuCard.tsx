import { useEffect, useRef } from "react";
import { Clock, Heart, Sparkles } from "lucide-react";
import { tracker } from "../lib/tracker";
import type { SuggestedMenu } from "../types";

interface MenuCardProps {
  menu: SuggestedMenu;
  mealSessionId: string;
  myVotedMenuId: string | null;
  isDinner?: boolean;
  disabled?: boolean;
  actionLabel?: string;
  onVote: (menu: SuggestedMenu) => void;
}

const CATEGORY_BADGES: Record<string, { label: string; cls: string }> = {
  man: { label: "Mặn", cls: "bg-orange-100 text-orange-800" },
  canh: { label: "Canh", cls: "bg-emerald-100 text-emerald-800" },
  xao: { label: "Xào/Rau", cls: "bg-lime-100 text-lime-800" },
  don: { label: "Món đơn", cls: "bg-amber-100 text-amber-800" },
};

export function MenuCard({
  menu,
  mealSessionId,
  myVotedMenuId,
  isDinner = false,
  disabled,
  actionLabel,
  onVote,
}: MenuCardProps) {
  const cardRef = useRef<HTMLDivElement | null>(null);
  const impressionSent = useRef(false);
  const visibleSince = useRef<number | null>(null);
  const touchStartX = useRef<number | null>(null);

  useEffect(() => {
    const el = cardRef.current;
    if (!el) return;

    const flushDwell = () => {
      if (visibleSince.current !== null) {
        const dwellMs = Date.now() - visibleSince.current;
        visibleSince.current = null;
        if (dwellMs >= 800) {
          tracker.track(
            "card_dwell",
            {
              menu_id: menu.menu_id,
              dish_ids: menu.dish_ids,
              dwell_ms: dwellMs,
            },
            { mealSessionId, modelVariant: menu.model_variant }
          );
        }
      }
    };

    const observer = new IntersectionObserver(
      (entries) => {
        const entry = entries[0];
        if (!entry) return;
        if (entry.isIntersecting && entry.intersectionRatio >= 0.5) {
          if (!impressionSent.current) {
            impressionSent.current = true;
            tracker.track(
              "menu_impression",
              {
                menu_id: menu.menu_id,
                dish_ids: menu.dish_ids,
                rank_position: menu.rank_position ?? 1,
              },
              { mealSessionId, modelVariant: menu.model_variant }
            );
          }
          if (visibleSince.current === null) {
            visibleSince.current = Date.now();
          }
        } else {
          flushDwell();
        }
      },
      { threshold: [0.5] }
    );

    observer.observe(el);
    return () => {
      observer.disconnect();
      flushDwell();
    };
  }, [mealSessionId, menu.dish_ids, menu.menu_id, menu.model_variant, menu.rank_position]);

  const isVotedByMe = myVotedMenuId === menu.menu_id;

  return (
    <div
      ref={cardRef}
      onTouchStart={(e) => {
        touchStartX.current = e.changedTouches[0]?.clientX ?? null;
      }}
      onTouchEnd={(e) => {
        if (touchStartX.current === null) return;
        const dx = (e.changedTouches[0]?.clientX ?? 0) - touchStartX.current;
        touchStartX.current = null;
        if (Math.abs(dx) > 48) {
          tracker.track(
            "card_swipe",
            {
              menu_id: menu.menu_id,
              direction: dx > 0 ? "right" : "left",
            },
            { mealSessionId, modelVariant: menu.model_variant }
          );
        }
      }}
      onClick={() => {
        tracker.track(
          "menu_tap",
          { menu_id: menu.menu_id, dish_ids: menu.dish_ids },
          { mealSessionId, modelVariant: menu.model_variant }
        );
      }}
      className={`rounded-3xl p-4 border-2 transition shadow-sm ${
        isDinner
          ? isVotedByMe
            ? "bg-[#1E1C47] border-[#7C6FF6] ring-2 ring-[#7C6FF6]/25"
            : "bg-[#1E1C47] border-indigo-400/25"
          : isVotedByMe
            ? "bg-white border-terracotta ring-2 ring-terracotta/15"
            : "bg-white border-warm"
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div
          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold ${
            isDinner
              ? "bg-indigo-500/20 text-indigo-200"
              : "bg-cream text-terracotta"
          }`}
        >
          <Sparkles className="w-3.5 h-3.5" />
          <span>{menu.is_custom ? "Gia đình đề xuất" : `Gợi ý #${menu.rank_position ?? 1}`}</span>
        </div>
        <div
          className={`inline-flex items-center gap-1 text-xs ${
            isDinner ? "text-indigo-200/70" : "text-ink/55"
          }`}
        >
          <Clock className="w-3.5 h-3.5" />
          <span>~{menu.prep_minutes}p</span>
        </div>
      </div>

      <h3
        className={`mt-2.5 text-lg font-bold leading-snug ${
          isDinner ? "text-indigo-50" : "text-ink"
        }`}
      >
        {menu.title}
      </h3>
      <p className={`mt-1 text-xs ${isDinner ? "text-indigo-200/75" : "text-ink/65"}`}>
        {menu.reason}
      </p>

      <div className="mt-3 flex flex-wrap gap-1.5">
        {menu.dishes.map((d) => {
          const badge = CATEGORY_BADGES[d.category] || CATEGORY_BADGES.don;
          return (
            <span
              key={d.id}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-xl text-xs font-medium ${
                isDinner ? "bg-[#29265C] text-indigo-100 border border-indigo-400/25" : badge.cls
              }`}
            >
              <span className="opacity-75">{badge.label}:</span>
              <span className="font-semibold">{d.name}</span>
            </span>
          );
        })}
      </div>

      <div
        className={`mt-4 pt-3 border-t flex items-center justify-between gap-3 ${
          isDinner ? "border-indigo-400/20" : "border-warm"
        }`}
      >
        <div className="flex items-center gap-1.5 min-w-0">
          {menu.voters.length > 0 ? (
            <>
              <div className="flex -space-x-1">
                {menu.voters.map((v) => (
                  <span
                    key={v.id}
                    title={v.name}
                    className={`w-7 h-7 rounded-full border flex items-center justify-center text-sm ${
                      isDinner
                        ? "bg-[#29265C] border-indigo-400/30"
                        : "bg-cream border-warm"
                    }`}
                  >
                    {v.avatar_emoji}
                  </span>
                ))}
              </div>
              <span
                className={`text-xs font-semibold ml-1 ${
                  isDinner ? "text-indigo-100/80" : "text-ink/70"
                }`}
              >
                {menu.vote_count} phiếu
              </span>
            </>
          ) : (
            <span className={`text-xs ${isDinner ? "text-indigo-200/50" : "text-ink/45"}`}>
              Chưa có phiếu nào
            </span>
          )}
        </div>

        <button
          type="button"
          disabled={disabled}
          onClick={(e) => {
            e.stopPropagation();
            onVote(menu);
          }}
          className={`px-4 py-2.5 rounded-2xl text-sm font-bold inline-flex items-center gap-1.5 active:scale-95 transition ${
            isVotedByMe
              ? isDinner
                ? "bg-[#6C5CE7] text-white"
                : "bg-terracotta text-white"
              : isDinner
                ? "bg-indigo-500/25 text-indigo-100 hover:bg-indigo-500/35"
                : "bg-terracotta/10 text-terracotta hover:bg-terracotta/20"
          }`}
        >
          <Heart className={`w-4 h-4 ${isVotedByMe ? "fill-current" : ""}`} />
          <span>
            {actionLabel ||
              (isVotedByMe ? "Đã chọn" : myVotedMenuId ? "Đổi chọn" : "Vote món này")}
          </span>
        </button>
      </div>
    </div>
  );
}
