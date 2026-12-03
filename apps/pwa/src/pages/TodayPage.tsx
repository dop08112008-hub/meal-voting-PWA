import { useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  ChefHat,
  Clock3,
  CloudRain,
  Moon,
  Plus,
  RefreshCw,
  Sun,
  Users,
  XCircle,
} from "lucide-react";
import { MenuCard } from "../components/MenuCard";
import {
  CookOverrideModal,
  ProposeMenuModal,
} from "../components/ProposeAndOverrideModals";
import { api } from "../lib/api";
import { tracker } from "../lib/tracker";
import type { MealSession, Member, SuggestedMenu } from "../types";

interface TodayPageProps {
  member: Member;
  slot: "lunch" | "dinner";
  onChangeSlot: (slot: "lunch" | "dinner") => void;
  onSwitchMember: () => void;
}

const LUNCH_ETAS = ["12:15", "12:45", "13:15", "13:45"];
const DINNER_ETAS = ["19:00", "19:30", "20:00", "20:30"];

export function TodayPage({
  member,
  slot,
  onChangeSlot,
  onSwitchMember,
}: TodayPageProps) {
  const [meal, setMeal] = useState<MealSession | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState(false);
  const [showLatePicker, setShowLatePicker] = useState(false);
  const [showProposeModal, setShowProposeModal] = useState(false);
  const [showOverrideModal, setShowOverrideModal] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const maxScrollRef = useRef(0);

  const loadMeal = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const data = await api.getCurrentMeal(slot);
      setMeal(data);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không tải được thực đơn");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadMeal();
  }, [slot]);

  useEffect(() => {
    maxScrollRef.current = 0;
    const onScroll = () => {
      const docHeight = document.documentElement.scrollHeight - window.innerHeight;
      if (docHeight <= 0) return;
      const pct = Math.min(100, Math.round((window.scrollY / docHeight) * 100));
      if (pct > maxScrollRef.current) {
        maxScrollRef.current = pct;
      }
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      if (maxScrollRef.current > 0 && meal) {
        tracker.track(
          "scroll_depth",
          { max_scroll_pct: maxScrollRef.current, page: "today" },
          { mealSessionId: meal.id }
        );
      }
    };
  }, [meal?.id]);

  const myCheckin = meal?.checkins.find((c) => c.member_id === member.id);
  const myVotedMenuId =
    meal?.suggested_menus.find((m) => m.voters.some((v) => v.id === member.id))
      ?.menu_id ?? null;

  const handleCheckin = async (
    status: "eating" | "not_eating" | "late",
    etaTime?: string
  ) => {
    if (!meal || busyAction) return;
    setBusyAction(true);
    try {
      const updated = await api.submitCheckin(meal.id, {
        member_id: member.id,
        status,
        eta_time: etaTime,
      });
      setMeal(updated);
      setShowLatePicker(false);
      tracker.track(
        "checkin_submit",
        { meal_slot: slot, status, eta_time: etaTime ?? null },
        { mealSessionId: meal.id }
      );
    } finally {
      setBusyAction(false);
    }
  };

  const handleVote = async (menu: SuggestedMenu) => {
    if (!meal || busyAction) return;
    setBusyAction(true);
    try {
      const updated = await api.submitVote(meal.id, {
        member_id: member.id,
        menu_id: menu.menu_id,
        menu_title: menu.title,
        dish_ids: menu.dish_ids,
      });
      const prevMenuId = updated.vote_meta?.prev_menu_id;
      setMeal(updated);
      tracker.track(
        prevMenuId ? "vote_change" : "vote_cast",
        {
          menu_id: menu.menu_id,
          prev_menu_id: prevMenuId ?? null,
          dish_ids: menu.dish_ids,
        },
        { mealSessionId: meal.id, modelVariant: menu.model_variant }
      );
    } finally {
      setBusyAction(false);
    }
  };

  const handleConfirmSuggestion = async () => {
    if (!meal || busyAction) return;
    setBusyAction(true);
    try {
      const updated = await api.confirmMeal(meal.id, {
        member_id: member.id,
        mode: "accepted_suggestion",
      });
      setMeal(updated);
      tracker.track(
        "cook_confirm_suggestion",
        {
          suggested_menu_id: updated.confirmation_meta?.suggested_top1_menu_id ?? null,
          final_menu_id: updated.final_menu?.menu_id ?? null,
          was_tie: updated.confirmation_meta?.was_tie_or_no_votes ?? false,
        },
        { mealSessionId: meal.id }
      );
    } finally {
      setBusyAction(false);
    }
  };

  const handleConfirmOverride = async (payload: {
    menu_id?: string;
    custom_title?: string;
    dish_ids?: string[];
  }) => {
    if (!meal) return;
    const updated = await api.confirmMeal(meal.id, {
      member_id: member.id,
      mode: "cook_override",
      ...payload,
    });
    setMeal(updated);
    tracker.track(
      "cook_override_menu",
      {
        suggested_menu_id: updated.confirmation_meta?.suggested_top1_menu_id ?? null,
        final_menu_id: updated.final_menu?.menu_id ?? null,
        dish_ids: updated.final_menu?.dish_ids ?? [],
      },
      { mealSessionId: meal.id }
    );
  };

  const handlePropose = async (payload: { title?: string; dish_ids: string[] }) => {
    if (!meal) return;
    const res = await api.proposeMenu(meal.id, {
      member_id: member.id,
      title: payload.title,
      dish_ids: payload.dish_ids,
      auto_vote: true,
    });
    setMeal(res.meal);
  };

  const etaOptions = slot === "lunch" ? LUNCH_ETAS : DINNER_ETAS;

  return (
    <div className="pb-28">
      {/* Compact Sticky Header */}
      <header className="sticky top-0 z-20 bg-cream/95 backdrop-blur border-b border-warm px-4 pt-safe pb-3">
        <div className="max-w-lg mx-auto">
          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={onSwitchMember}
              className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-white border border-warm shadow-sm active:scale-95 transition"
            >
              <span className="text-xl leading-none">{member.avatar_emoji}</span>
              <span className="text-sm font-bold text-ink">{member.name}</span>
              <span className="text-[11px] text-terracotta font-semibold">Đổi</span>
            </button>

            <div className="inline-flex p-1 rounded-2xl bg-warm">
              <button
                type="button"
                onClick={() => onChangeSlot("lunch")}
                className={`px-3.5 py-1.5 rounded-xl text-xs font-bold transition ${
                  slot === "lunch"
                    ? "bg-white text-terracotta shadow-sm"
                    : "text-ink/60"
                }`}
              >
                ☀️ Bữa Trưa
              </button>
              <button
                type="button"
                onClick={() => onChangeSlot("dinner")}
                className={`px-3.5 py-1.5 rounded-xl text-xs font-bold transition ${
                  slot === "dinner"
                    ? "bg-white text-terracotta shadow-sm"
                    : "text-ink/60"
                }`}
              >
                🌙 Bữa Tối
              </button>
            </div>
          </div>

          {meal && (
            <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs">
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-white border border-warm text-ink/80 font-medium">
                {meal.weather.bucket === "rainy_cold" ? (
                  <CloudRain className="w-3.5 h-3.5 text-sky-600" />
                ) : (
                  <Sun className="w-3.5 h-3.5 text-amber-500" />
                )}
                <span>
                  {meal.weather.temp_c ?? 30}°C · {meal.weather.label}
                </span>
              </span>
              <span
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full border font-medium ${
                  meal.lunar.is_vegetarian_day
                    ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                    : "bg-white border-warm text-ink/75"
                }`}
              >
                <Moon className="w-3.5 h-3.5" />
                <span>
                  {meal.lunar.weekday} · {meal.lunar.label}
                </span>
              </span>
            </div>
          )}
        </div>
      </header>

      <div className="max-w-lg mx-auto px-4 mt-4 space-y-5">
        {loading && !meal ? (
          <div className="p-8 text-center text-ink/60 text-sm">Đang tải thực đơn hôm nay...</div>
        ) : errorMsg ? (
          <div className="p-5 rounded-3xl bg-red-50 border border-red-200 text-center space-y-3">
            <div className="text-sm font-semibold text-red-700">{errorMsg}</div>
            <button
              type="button"
              onClick={() => void loadMeal()}
              className="px-4 py-2 rounded-2xl bg-terracotta text-white text-sm font-bold inline-flex items-center gap-1.5"
            >
              <RefreshCw className="w-4 h-4" /> Thử lại
            </button>
          </div>
        ) : meal ? (
          <>
            {/* Finalized Banner OR Cook Decision Card */}
            {meal.status === "finalized" && meal.final_menu ? (
              <section className="rounded-3xl p-4 bg-leaf text-white shadow-sm">
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide opacity-90">
                    <CheckCircle2 className="w-4 h-4" /> Thực đơn đã chốt
                  </span>
                  <button
                    type="button"
                    onClick={() => setShowOverrideModal(true)}
                    className="text-xs underline opacity-90"
                  >
                    Đổi món
                  </button>
                </div>
                <h2 className="mt-1.5 text-xl font-bold">{meal.final_menu.title}</h2>
                <p className="mt-1 text-xs opacity-90">
                  {meal.total_eating} người ăn ·{" "}
                  {meal.final_menu.confirmation_mode === "accepted_suggestion"
                    ? "Chốt theo gợi ý / bình chọn"
                    : "Người nấu tự chọn món"}
                </p>
              </section>
            ) : (
              <section
                className={`rounded-3xl p-4 border-2 ${
                  meal.status === "awaiting_cook"
                    ? "bg-amber-50 border-amber-300 shadow-sm"
                    : "bg-white border-warm"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <ChefHat className="w-5 h-5 text-terracotta" />
                    <div>
                      <div className="text-sm font-bold text-ink">
                        {meal.status === "awaiting_cook"
                          ? "Đã đến giờ chốt sổ! Đợi người nấu xác nhận"
                          : "Người nấu chốt thực đơn"}
                      </div>
                      <div className="text-xs text-ink/65">
                        Đang có <strong>{meal.total_eating}</strong> người ăn (
                        {meal.headcount.late} ăn muộn · {meal.headcount.not_eating} nghỉ)
                      </div>
                    </div>
                  </div>
                </div>

                <div className="mt-3 grid grid-cols-2 gap-2.5">
                  <button
                    type="button"
                    disabled={busyAction}
                    onClick={() => void handleConfirmSuggestion()}
                    className="py-3 px-3 rounded-2xl bg-terracotta text-white font-bold text-sm active:scale-95 transition"
                  >
                    ✅ Chốt theo gợi ý
                  </button>
                  <button
                    type="button"
                    disabled={busyAction}
                    onClick={() => setShowOverrideModal(true)}
                    className="py-3 px-3 rounded-2xl bg-warm text-ink font-bold text-sm active:scale-95 transition"
                  >
                    ✍️ Tự chọn món khác
                  </button>
                </div>
              </section>
            )}

            {/* Quick Meal Check-in Section */}
            <section className="rounded-3xl p-4 bg-white border border-warm shadow-sm">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-ink flex items-center gap-1.5">
                  <Users className="w-4 h-4 text-terracotta" />
                  <span>Điểm danh bữa {slot === "lunch" ? "Trưa" : "Tối"}</span>
                </h2>
                <span className="text-xs font-semibold text-leaf">
                  {meal.total_eating}/{meal.checkins.length} ăn cơm
                </span>
              </div>

              <div className="mt-3 grid grid-cols-3 gap-2.5">
                <button
                  type="button"
                  disabled={busyAction}
                  onClick={() => void handleCheckin("eating")}
                  className={`py-3.5 px-2 rounded-2xl border-2 flex flex-col items-center gap-1 font-bold text-sm active:scale-95 transition ${
                    myCheckin?.status === "eating"
                      ? "border-leaf bg-leaf text-white"
                      : "border-warm bg-cream text-ink"
                  }`}
                >
                  <span className="text-xl">🍚</span>
                  <span>Có ăn</span>
                </button>

                <button
                  type="button"
                  disabled={busyAction}
                  onClick={() => setShowLatePicker((v) => !v)}
                  className={`py-3.5 px-2 rounded-2xl border-2 flex flex-col items-center gap-1 font-bold text-sm active:scale-95 transition ${
                    myCheckin?.status === "late"
                      ? "border-amber-500 bg-amber-500 text-white"
                      : "border-warm bg-cream text-ink"
                  }`}
                >
                  <Clock3 className="w-5 h-5" />
                  <span>
                    {myCheckin?.status === "late" && myCheckin.eta_time
                      ? `Muộn ${myCheckin.eta_time}`
                      : "Ăn muộn"}
                  </span>
                </button>

                <button
                  type="button"
                  disabled={busyAction}
                  onClick={() => void handleCheckin("not_eating")}
                  className={`py-3.5 px-2 rounded-2xl border-2 flex flex-col items-center gap-1 font-bold text-sm active:scale-95 transition ${
                    myCheckin?.status === "not_eating"
                      ? "border-ink bg-ink text-white"
                      : "border-warm bg-cream text-ink"
                  }`}
                >
                  <XCircle className="w-5 h-5" />
                  <span>Không ăn</span>
                </button>
              </div>

              {showLatePicker && (
                <div className="mt-3 p-3 rounded-2xl bg-amber-50 border border-amber-200">
                  <div className="text-xs font-semibold text-amber-900 mb-2">
                    Chọn giờ về dự kiến để nhà để phần:
                  </div>
                  <div className="grid grid-cols-4 gap-2">
                    {etaOptions.map((eta) => (
                      <button
                        key={eta}
                        type="button"
                        onClick={() => void handleCheckin("late", eta)}
                        className="py-2 rounded-xl bg-white border border-amber-300 text-xs font-bold text-amber-900 active:scale-95"
                      >
                        {eta}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Family status pills */}
              <div className="mt-3.5 pt-3 border-t border-warm flex flex-wrap gap-2">
                {meal.checkins.map((c) => {
                  let badgeCls = "bg-cream text-ink/55 border-warm";
                  let label = "Chưa báo";
                  if (c.status === "eating") {
                    badgeCls = "bg-emerald-50 text-emerald-800 border-emerald-200";
                    label = "Có ăn";
                  } else if (c.status === "late") {
                    badgeCls = "bg-amber-50 text-amber-800 border-amber-200";
                    label = `Để phần ${c.eta_time || ""}`.trim();
                  } else if (c.status === "not_eating") {
                    badgeCls = "bg-stone-100 text-stone-500 border-stone-200";
                    label = "Nghỉ";
                  }
                  return (
                    <span
                      key={c.member_id}
                      className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full border text-xs font-medium ${badgeCls}`}
                    >
                      <span>{c.avatar_emoji}</span>
                      <span className="font-semibold">{c.member_name}:</span>
                      <span>{label}</span>
                    </span>
                  );
                })}
              </div>
            </section>

            {/* Menu Suggestions & Voting */}
            <section className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-ink">Thực đơn gợi ý &amp; Vote</h2>
                <button
                  type="button"
                  onClick={() => setShowProposeModal(true)}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full bg-white border border-warm text-xs font-bold text-terracotta active:scale-95"
                >
                  <Plus className="w-3.5 h-3.5" /> Đề xuất khác
                </button>
              </div>

              {meal.suggested_menus.map((menu) => (
                <MenuCard
                  key={menu.menu_id}
                  menu={menu}
                  mealSessionId={meal.id}
                  myVotedMenuId={myVotedMenuId}
                  disabled={busyAction}
                  onVote={(m) => void handleVote(m)}
                />
              ))}
            </section>
          </>
        ) : null}
      </div>

      <ProposeMenuModal
        open={showProposeModal}
        onClose={() => setShowProposeModal(false)}
        onSubmit={handlePropose}
      />

      <CookOverrideModal
        open={showOverrideModal}
        candidates={meal?.suggested_menus ?? []}
        onClose={() => setShowOverrideModal(false)}
        onConfirmOverride={handleConfirmOverride}
      />
    </div>
  );
}
