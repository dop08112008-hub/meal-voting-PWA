import { useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  ChefHat,
  Clock3,
  CloudRain,
  Megaphone,
  Moon,
  Plus,
  RefreshCw,
  Sparkles,
  Sun,
  Users,
  Vote,
  XCircle,
} from "lucide-react";
import { MenuCard } from "../components/MenuCard";
import {
  AssignCookModal,
  CookAnnounceModal,
  CookOverrideModal,
  ProposeMenuModal,
} from "../components/ProposeAndOverrideModals";
import { api } from "../lib/api";
import { tracker } from "../lib/tracker";
import type { MealSession, Member, SuggestedMenu } from "../types";

interface TodayPageProps {
  member: Member;
  members: Member[];
  slot: "lunch" | "dinner";
  onChangeSlot: (slot: "lunch" | "dinner") => void;
  onSwitchMember: () => void;
}

const LUNCH_ETAS = ["12:15", "12:45", "13:15", "13:45"];
const DINNER_ETAS = ["19:00", "19:30", "20:00", "20:30"];

export function TodayPage({
  member,
  members,
  slot,
  onChangeSlot,
  onSwitchMember,
}: TodayPageProps) {
  const isDinner = slot === "dinner";

  const [meal, setMeal] = useState<MealSession | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState(false);
  const [showLatePicker, setShowLatePicker] = useState(false);
  const [showCustomTimeInput, setShowCustomTimeInput] = useState(false);
  const [customEta, setCustomEta] = useState(() => (slot === "lunch" ? "14:00" : "21:00"));

  const [showCookSuggestions, setShowCookSuggestions] = useState(false);
  const [showAnnounceModal, setShowAnnounceModal] = useState(false);
  const [showAssignCookModal, setShowAssignCookModal] = useState(false);
  const [showProposeModal, setShowProposeModal] = useState(false);
  const [showOverrideModal, setShowOverrideModal] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const maxScrollRef = useRef(0);

  useEffect(() => {
    setCustomEta(slot === "lunch" ? "14:00" : "21:00");
    setShowLatePicker(false);
    setShowCustomTimeInput(false);
  }, [slot]);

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

  const isCook = Boolean(meal?.cook_member_id && meal.cook_member_id === member.id);
  const cookDisplay = meal?.cook;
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
      setShowCustomTimeInput(false);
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

  const handleToggleVoting = async () => {
    if (!meal || busyAction || !isCook) return;
    setBusyAction(true);
    try {
      const nextEnabled = !meal.voting_enabled;
      const updated = await api.setVotingEnabled(meal.id, {
        member_id: member.id,
        enabled: nextEnabled,
      });
      setMeal(updated);
      tracker.track(
        "cook_open_voting",
        { enabled: nextEnabled },
        { mealSessionId: meal.id }
      );
    } finally {
      setBusyAction(false);
    }
  };

  const handleAnnounceMenu = async (payload: {
    custom_title?: string;
    dish_ids: string[];
  }) => {
    if (!meal) return;
    const updated = await api.confirmMeal(meal.id, {
      member_id: member.id,
      mode: "cook_announced",
      custom_title: payload.custom_title,
      dish_ids: payload.dish_ids,
    });
    setMeal(updated);
    tracker.track(
      "cook_announce_menu",
      {
        final_menu_id: updated.final_menu?.menu_id ?? null,
        dish_ids: updated.final_menu?.dish_ids ?? [],
      },
      { mealSessionId: meal.id }
    );
  };

  const handleConfirmSuggestion = async () => {
    if (!meal || busyAction || !isCook) return;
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

  const handlePickSuggestionDirectly = async (menu: SuggestedMenu) => {
    if (!meal || busyAction || !isCook) return;
    setBusyAction(true);
    try {
      const updated = await api.confirmMeal(meal.id, {
        member_id: member.id,
        mode: "cook_override",
        menu_id: menu.menu_id,
        custom_title: menu.title,
        dish_ids: menu.dish_ids,
      });
      setMeal(updated);
      tracker.track(
        "cook_override_menu",
        {
          final_menu_id: updated.final_menu?.menu_id ?? null,
          dish_ids: menu.dish_ids,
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

  const handleAssignCook = async (cookMemberId: string, setAsDefault: boolean) => {
    if (!meal) return;
    const updated = await api.assignCook(meal.id, {
      cook_member_id: cookMemberId,
      set_as_default: setAsDefault,
    });
    setMeal(updated);
    tracker.track(
      "cook_assign",
      { cook_member_id: cookMemberId, set_as_default: setAsDefault },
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

  const headerCls = isDinner
    ? "bg-[#19173A]/95 border-indigo-400/20"
    : "bg-cream/95 border-warm";
  const cardCls = isDinner
    ? "bg-[#1E1C47] border-indigo-400/25 text-indigo-50"
    : "bg-white border-warm text-ink";
  const softPillCls = isDinner
    ? "bg-[#29265C] border-indigo-400/30 text-indigo-100"
    : "bg-white border-warm text-ink/80";
  const primaryBtnCls = isDinner ? "bg-[#6C5CE7]" : "bg-terracotta";

  return (
    <div className="pb-28">
      {/* Compact Sticky Header */}
      <header
        className={`sticky top-0 z-20 backdrop-blur border-b px-4 pt-safe pb-3 transition-colors duration-300 ${headerCls}`}
      >
        <div className="max-w-lg mx-auto">
          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={onSwitchMember}
              className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-full border shadow-sm active:scale-95 transition ${softPillCls}`}
            >
              <span className="text-xl leading-none">{member.avatar_emoji}</span>
              <span className="text-sm font-bold">{member.name}</span>
              <span
                className={`text-[11px] font-semibold ${
                  isDinner ? "text-indigo-300" : "text-terracotta"
                }`}
              >
                Đổi
              </span>
            </button>

            <div
              className={`inline-flex p-1 rounded-2xl ${
                isDinner ? "bg-[#29265C]" : "bg-warm"
              }`}
            >
              <button
                type="button"
                onClick={() => onChangeSlot("lunch")}
                className={`px-3.5 py-1.5 rounded-xl text-xs font-bold transition ${
                  slot === "lunch"
                    ? "bg-white text-terracotta shadow-sm"
                    : isDinner
                      ? "text-indigo-200/70"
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
                    ? "bg-[#6C5CE7] text-white shadow-sm"
                    : "text-ink/60"
                }`}
              >
                🌙 Bữa Tối
              </button>
            </div>
          </div>

          {meal && (
            <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs">
              <span
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full border font-medium ${softPillCls}`}
              >
                {meal.weather.bucket === "rainy_cold" ? (
                  <CloudRain className="w-3.5 h-3.5 text-sky-400" />
                ) : (
                  <Sun className="w-3.5 h-3.5 text-amber-400" />
                )}
                <span>
                  {meal.weather.temp_c ?? 30}°C · {meal.weather.label}
                </span>
              </span>
              <span
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full border font-medium ${
                  meal.lunar.is_vegetarian_day
                    ? isDinner
                      ? "bg-emerald-500/20 border-emerald-400/40 text-emerald-200"
                      : "bg-emerald-50 border-emerald-200 text-emerald-800"
                    : softPillCls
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

      <div className="max-w-lg mx-auto px-4 mt-4 space-y-4">
        {loading && !meal ? (
          <div className={`p-8 text-center text-sm ${isDinner ? "text-indigo-200/70" : "text-ink/60"}`}>
            Đang tải thực đơn hôm nay...
          </div>
        ) : errorMsg ? (
          <div className="p-5 rounded-3xl bg-red-500/10 border border-red-400/30 text-center space-y-3">
            <div className="text-sm font-semibold text-red-500">{errorMsg}</div>
            <button
              type="button"
              onClick={() => void loadMeal()}
              className={`px-4 py-2 rounded-2xl text-white text-sm font-bold inline-flex items-center gap-1.5 ${primaryBtnCls}`}
            >
              <RefreshCw className="w-4 h-4" /> Thử lại
            </button>
          </div>
        ) : meal ? (
          <>
            {/* Always-visible Cook Identity & Role Banner */}
            <section
              className={`rounded-3xl p-4 border shadow-sm flex items-center justify-between gap-3 ${cardCls}`}
            >
              <div className="flex items-center gap-3 min-w-0">
                <div
                  className={`w-11 h-11 rounded-2xl flex items-center justify-center text-2xl shrink-0 ${
                    isDinner ? "bg-indigo-500/25" : "bg-terracotta/10"
                  }`}
                >
                  {cookDisplay?.avatar_emoji || "👩‍🍳"}
                </div>
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span
                      className={`text-xs font-semibold ${
                        isDinner ? "text-indigo-200/75" : "text-ink/60"
                      }`}
                    >
                      Người nấu bữa {slot === "lunch" ? "Trưa" : "Tối"}:
                    </span>
                    <span className="text-sm font-bold">
                      {cookDisplay?.name || "Chưa phân"}
                    </span>
                  </div>
                  <div className="mt-0.5 flex items-center gap-1.5">
                    <span
                      className={`px-2 py-0.5 rounded-full text-[11px] font-bold ${
                        isCook
                          ? isDinner
                            ? "bg-[#6C5CE7] text-white"
                            : "bg-terracotta text-white"
                          : isDinner
                            ? "bg-indigo-500/20 text-indigo-200"
                            : "bg-warm text-ink/75"
                      }`}
                    >
                      {isCook ? "👨‍🍳 Bạn là Người nấu (có quyền chốt món)" : "🍽️ Vai trò: Người ăn"}
                    </span>
                  </div>
                </div>
              </div>

              <button
                type="button"
                onClick={() => setShowAssignCookModal(true)}
                className={`px-3 py-2 rounded-2xl text-xs font-bold shrink-0 border active:scale-95 transition ${softPillCls}`}
              >
                Đổi người nấu
              </button>
            </section>

            {/* Finalized Menu Banner (Visible to everyone!) */}
            {meal.status === "finalized" && meal.final_menu ? (
              <section
                className={`rounded-3xl p-4 text-white shadow-sm ${
                  isDinner
                    ? "bg-gradient-to-br from-[#4834D4] to-[#2E7D5B]"
                    : "bg-leaf"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide opacity-95">
                    <CheckCircle2 className="w-4 h-4" />{" "}
                    {cookDisplay?.name || "Người nấu"} đã chốt bữa{" "}
                    {slot === "lunch" ? "Trưa" : "Tối"}
                  </span>
                  {isCook && (
                    <button
                      type="button"
                      onClick={() => setShowOverrideModal(true)}
                      className="text-xs underline opacity-90 font-semibold"
                    >
                      Đổi món
                    </button>
                  )}
                </div>
                <h2 className="mt-1.5 text-xl font-bold">{meal.final_menu.title}</h2>
                <p className="mt-1 text-xs opacity-90">
                  {meal.total_eating} người ăn ·{" "}
                  {meal.final_menu.confirmation_mode === "cook_announced"
                    ? "Người nấu thông báo thực đơn"
                    : meal.final_menu.confirmation_mode === "accepted_suggestion"
                      ? "Chốt theo bình chọn / gợi ý"
                      : "Người nấu chọn món"}
                </p>
              </section>
            ) : isCook ? (
              /* Cook-Only Workspace: 3 clear options */
              <section
                className={`rounded-3xl p-4 border-2 space-y-3 ${
                  meal.status === "awaiting_cook"
                    ? isDinner
                      ? "bg-[#242058] border-amber-400/60"
                      : "bg-amber-50 border-amber-300"
                    : cardCls
                }`}
              >
                <div className="flex items-start gap-2.5">
                  <ChefHat
                    className={`w-5 h-5 mt-0.5 shrink-0 ${
                      isDinner ? "text-indigo-300" : "text-terracotta"
                    }`}
                  />
                  <div>
                    <div className="text-sm font-bold">
                      {meal.status === "awaiting_cook"
                        ? "Đã đến giờ chốt sổ! Chọn cách chốt bữa:"
                        : "Bảng điều khiển của Người nấu"}
                    </div>
                    <div className={`text-xs ${isDinner ? "text-indigo-200/75" : "text-ink/65"}`}>
                      Hiện có <strong>{meal.total_eating}</strong> người ăn (
                      {meal.headcount.late} ăn muộn · {meal.headcount.not_eating} nghỉ)
                    </div>
                  </div>
                </div>

                {/* 3 Options for the Cook */}
                <div className="grid grid-cols-1 gap-2">
                  <button
                    type="button"
                    disabled={busyAction}
                    onClick={() => setShowAnnounceModal(true)}
                    className={`w-full py-3 px-4 rounded-2xl text-white font-bold text-sm flex items-center justify-center gap-2 active:scale-95 transition ${primaryBtnCls}`}
                  >
                    <Megaphone className="w-4 h-4" />
                    <span>Thông báo món sẽ nấu (không cần vote)</span>
                  </button>

                  <div className="grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      onClick={() => setShowCookSuggestions((v) => !v)}
                      className={`py-2.5 px-3 rounded-2xl border font-bold text-xs flex items-center justify-center gap-1.5 active:scale-95 transition ${
                        showCookSuggestions
                          ? isDinner
                            ? "bg-indigo-500/30 border-indigo-300 text-white"
                            : "bg-terracotta/15 border-terracotta text-terracotta"
                          : softPillCls
                      }`}
                    >
                      <Sparkles className="w-4 h-4" />
                      <span>{showCookSuggestions ? "Ẩn gợi ý" : "Xem gợi ý món"}</span>
                    </button>

                    <button
                      type="button"
                      disabled={busyAction}
                      onClick={() => void handleToggleVoting()}
                      className={`py-2.5 px-3 rounded-2xl border font-bold text-xs flex items-center justify-center gap-1.5 active:scale-95 transition ${
                        meal.voting_enabled
                          ? "bg-leaf text-white border-leaf"
                          : softPillCls
                      }`}
                    >
                      <Vote className="w-4 h-4" />
                      <span>
                        {meal.voting_enabled
                          ? "Đang mở vote (Tắt)"
                          : "Hỏi ý kiến người ăn"}
                      </span>
                    </button>
                  </div>
                </div>

                {meal.voting_enabled && (
                  <div
                    className={`pt-3 border-t grid grid-cols-2 gap-2 ${
                      isDinner ? "border-indigo-400/20" : "border-warm"
                    }`}
                  >
                    <button
                      type="button"
                      disabled={busyAction}
                      onClick={() => void handleConfirmSuggestion()}
                      className="py-3 px-3 rounded-2xl bg-leaf text-white font-bold text-xs active:scale-95 transition"
                    >
                      ✅ Chốt theo vote (Top 1)
                    </button>
                    <button
                      type="button"
                      disabled={busyAction}
                      onClick={() => setShowOverrideModal(true)}
                      className={`py-3 px-3 rounded-2xl font-bold text-xs border active:scale-95 transition ${softPillCls}`}
                    >
                      ✍️ Tự chọn món chốt
                    </button>
                  </div>
                )}
              </section>
            ) : (
              /* Eater Status Banner when meal is not yet finalized */
              <section className={`rounded-3xl p-4 border ${cardCls}`}>
                <div className="flex items-center gap-2.5">
                  <ChefHat
                    className={`w-5 h-5 shrink-0 ${
                      isDinner ? "text-indigo-300" : "text-terracotta"
                    }`}
                  />
                  <div>
                    <div className="text-sm font-bold">
                      {meal.voting_enabled
                        ? `${cookDisplay?.name || "Người nấu"} đang hỏi ý kiến món ăn`
                        : `${cookDisplay?.name || "Người nấu"} đang lên thực đơn bữa ${
                            slot === "lunch" ? "Trưa" : "Tối"
                          }`}
                    </div>
                    <div className={`text-xs ${isDinner ? "text-indigo-200/70" : "text-ink/60"}`}>
                      {meal.voting_enabled
                        ? "Hãy điểm danh và bình chọn món bạn thích bên dưới nhé."
                        : "Bạn chỉ cần bấm điểm danh có ăn hay không. Thực đơn chốt sẽ hiển thị ngay khi người nấu báo."}
                    </div>
                  </div>
                </div>
              </section>
            )}

            {/* Quick Meal Check-in Section */}
            <section className={`rounded-3xl p-4 border shadow-sm ${cardCls}`}>
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold flex items-center gap-1.5">
                  <Users className={`w-4 h-4 ${isDinner ? "text-indigo-300" : "text-terracotta"}`} />
                  <span>Điểm danh bữa {slot === "lunch" ? "Trưa" : "Tối"}</span>
                </h2>
                <span className={`text-xs font-semibold ${isDinner ? "text-emerald-300" : "text-leaf"}`}>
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
                      : isDinner
                        ? "border-indigo-400/25 bg-[#29265C] text-indigo-100"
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
                      : isDinner
                        ? "border-indigo-400/25 bg-[#29265C] text-indigo-100"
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
                      ? isDinner
                        ? "border-slate-400 bg-slate-600 text-white"
                        : "border-ink bg-ink text-white"
                      : isDinner
                        ? "border-indigo-400/25 bg-[#29265C] text-indigo-100"
                        : "border-warm bg-cream text-ink"
                  }`}
                >
                  <XCircle className="w-5 h-5" />
                  <span>Không ăn</span>
                </button>
              </div>

              {showLatePicker && (
                <div
                  className={`mt-3 p-3 rounded-2xl border space-y-2.5 ${
                    isDinner
                      ? "bg-[#29265C] border-amber-400/40"
                      : "bg-amber-50 border-amber-200"
                  }`}
                >
                  <div
                    className={`text-xs font-semibold ${
                      isDinner ? "text-amber-200" : "text-amber-900"
                    }`}
                  >
                    Chọn giờ về dự kiến để nhà để phần:
                  </div>
                  <div className="grid grid-cols-5 gap-1.5">
                    {etaOptions.map((eta) => (
                      <button
                        key={eta}
                        type="button"
                        onClick={() => void handleCheckin("late", eta)}
                        className={`py-2 rounded-xl border text-xs font-bold active:scale-95 ${
                          isDinner
                            ? "bg-[#1E1C47] border-indigo-400/35 text-indigo-50"
                            : "bg-white border-amber-300 text-amber-900"
                        }`}
                      >
                        {eta}
                      </button>
                    ))}
                    <button
                      type="button"
                      onClick={() => setShowCustomTimeInput((v) => !v)}
                      className={`py-2 rounded-xl border text-xs font-bold active:scale-95 ${
                        showCustomTimeInput
                          ? primaryBtnCls + " text-white border-transparent"
                          : isDinner
                            ? "bg-indigo-500/30 border-indigo-300/40 text-indigo-100"
                            : "bg-amber-100 border-amber-300 text-amber-900"
                      }`}
                    >
                      Khác...
                    </button>
                  </div>

                  {showCustomTimeInput && (
                    <div className="flex items-center gap-2 pt-1">
                      <input
                        type="time"
                        value={customEta}
                        onChange={(e) => setCustomEta(e.target.value)}
                        className={`flex-1 px-3 py-2 rounded-xl border text-sm font-bold ${
                          isDinner
                            ? "bg-[#1E1C47] border-indigo-400/40 text-indigo-50"
                            : "bg-white border-amber-300 text-ink"
                        }`}
                      />
                      <button
                        type="button"
                        disabled={!customEta}
                        onClick={() => void handleCheckin("late", customEta)}
                        className={`px-4 py-2 rounded-xl text-white text-xs font-bold active:scale-95 ${primaryBtnCls}`}
                      >
                        Lưu giờ này
                      </button>
                    </div>
                  )}
                </div>
              )}

              {/* Family status pills */}
              <div
                className={`mt-3.5 pt-3 border-t flex flex-wrap gap-2 ${
                  isDinner ? "border-indigo-400/20" : "border-warm"
                }`}
              >
                {meal.checkins.map((c) => {
                  let badgeCls = isDinner
                    ? "bg-[#29265C] text-indigo-200/70 border-indigo-400/20"
                    : "bg-cream text-ink/55 border-warm";
                  let label = "Chưa báo";
                  if (c.status === "eating") {
                    badgeCls = isDinner
                      ? "bg-emerald-500/20 text-emerald-200 border-emerald-400/35"
                      : "bg-emerald-50 text-emerald-800 border-emerald-200";
                    label = "Có ăn";
                  } else if (c.status === "late") {
                    badgeCls = isDinner
                      ? "bg-amber-500/20 text-amber-200 border-amber-400/35"
                      : "bg-amber-50 text-amber-800 border-amber-200";
                    label = `Để phần ${c.eta_time || ""}`.trim();
                  } else if (c.status === "not_eating") {
                    badgeCls = isDinner
                      ? "bg-slate-700/60 text-slate-300 border-slate-500/30"
                      : "bg-stone-100 text-stone-500 border-stone-200";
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

            {/* Cook-only private suggestions preview (when voting is OFF) */}
            {isCook && showCookSuggestions && !meal.voting_enabled && meal.status !== "finalized" && (
              <section className="space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-bold">Gợi ý riêng cho Người nấu</h2>
                  <span className={`text-xs ${isDinner ? "text-indigo-200/65" : "text-ink/55"}`}>
                    Người ăn chưa thấy vote
                  </span>
                </div>
                {meal.suggested_menus.map((menu) => (
                  <MenuCard
                    key={menu.menu_id}
                    menu={menu}
                    mealSessionId={meal.id}
                    myVotedMenuId={null}
                    isDinner={isDinner}
                    disabled={busyAction}
                    actionLabel="Chốt món này"
                    onVote={(m) => void handlePickSuggestionDirectly(m)}
                  />
                ))}
              </section>
            )}

            {/* Voting Section — ONLY shown when Cook explicitly asked eaters for input */}
            {meal.voting_enabled && (
              <section className="space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-bold">Bình chọn thực đơn (Người nấu hỏi ý kiến)</h2>
                  <button
                    type="button"
                    onClick={() => setShowProposeModal(true)}
                    className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-full border text-xs font-bold active:scale-95 ${
                      isDinner
                        ? "bg-[#1E1C47] border-indigo-400/30 text-indigo-200"
                        : "bg-white border-warm text-terracotta"
                    }`}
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
                    isDinner={isDinner}
                    disabled={busyAction || meal.status === "finalized"}
                    onVote={(m) => void handleVote(m)}
                  />
                ))}
              </section>
            )}
          </>
        ) : null}
      </div>

      <AssignCookModal
        open={showAssignCookModal}
        isDinner={isDinner}
        members={members}
        currentCookId={meal?.cook_member_id ?? null}
        onClose={() => setShowAssignCookModal(false)}
        onAssign={handleAssignCook}
      />

      <CookAnnounceModal
        open={showAnnounceModal}
        isDinner={isDinner}
        onClose={() => setShowAnnounceModal(false)}
        onAnnounce={handleAnnounceMenu}
      />

      <ProposeMenuModal
        open={showProposeModal}
        isDinner={isDinner}
        onClose={() => setShowProposeModal(false)}
        onSubmit={handlePropose}
      />

      <CookOverrideModal
        open={showOverrideModal}
        isDinner={isDinner}
        candidates={meal?.suggested_menus ?? []}
        onClose={() => setShowOverrideModal(false)}
        onConfirmOverride={handleConfirmOverride}
      />
    </div>
  );
}
