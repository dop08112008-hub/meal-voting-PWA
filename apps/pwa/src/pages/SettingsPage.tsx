import { useEffect, useState } from "react";
import { Bell, BellOff, History, LogOut, Send, UserCheck } from "lucide-react";
import { api } from "../lib/api";
import {
  disablePushNotifications,
  enablePushForMember,
  getCurrentPushSubscription,
  isIosNonStandalone,
} from "../lib/push";
import type { MealHistoryItem, Member } from "../types";

interface SettingsPageProps {
  member: Member;
  onSwitchMember: () => void;
  onSignOutPin: () => void;
}

export function SettingsPage({
  member,
  onSwitchMember,
  onSignOutPin,
}: SettingsPageProps) {
  const [pushSubscribed, setPushSubscribed] = useState(false);
  const [pushMsg, setPushMsg] = useState<string | null>(null);
  const [history, setHistory] = useState<MealHistoryItem[]>([]);

  useEffect(() => {
    void getCurrentPushSubscription().then((sub) => setPushSubscribed(Boolean(sub)));
    void api.getMealHistory(10).then((res) => setHistory(res.history));
  }, []);

  const handleTogglePush = async () => {
    setPushMsg(null);
    try {
      if (pushSubscribed) {
        await disablePushNotifications();
        setPushSubscribed(false);
        setPushMsg("Đã tắt thông báo trên thiết bị này.");
      } else {
        await enablePushForMember(member.id);
        setPushSubscribed(true);
        setPushMsg("Đã bật thông báo bữa ăn!");
      }
    } catch (err) {
      setPushMsg(err instanceof Error ? err.message : "Thao tác thất bại.");
    }
  };

  const handleTestPush = async () => {
    setPushMsg(null);
    const res = await api.testPush(member.id);
    setPushMsg(`Đã gửi thử: ${res.push_stats.sent} thiết bị nhận.`);
  };

  return (
    <div className="max-w-lg mx-auto px-4 pt-safe pb-28 space-y-4">
      <h1 className="text-2xl font-bold text-ink mt-2">Cài đặt &amp; Lịch sử</h1>

      <section className="p-4 rounded-3xl bg-white border border-warm flex items-center justify-between">
        <div className="flex items-center gap-3">
          <span className="text-4xl">{member.avatar_emoji}</span>
          <div>
            <div className="font-bold text-base text-ink">{member.name}</div>
            <div className="text-xs text-ink/60">Đang đăng nhập trên máy này</div>
          </div>
        </div>
        <button
          type="button"
          onClick={onSwitchMember}
          className="px-3.5 py-2 rounded-2xl bg-warm text-ink text-xs font-bold inline-flex items-center gap-1"
        >
          <UserCheck className="w-4 h-4" /> Đổi người
        </button>
      </section>

      <section className="p-4 rounded-3xl bg-white border border-warm space-y-3">
        <div className="font-bold text-sm text-ink">Thông báo Web Push (9h30, 10h, 15h30, 16h)</div>
        {isIosNonStandalone() && (
          <div className="p-3 rounded-2xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
            Trên iPhone, bạn cần bấm <strong>Chia sẻ → Thêm vào Màn hình chính</strong> rồi mở
            app từ icon mới bật được thông báo.
          </div>
        )}
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => void handleTogglePush()}
            className={`flex-1 py-3 rounded-2xl text-sm font-bold inline-flex items-center justify-center gap-1.5 ${
              pushSubscribed ? "bg-warm text-ink" : "bg-terracotta text-white"
            }`}
          >
            {pushSubscribed ? <BellOff className="w-4 h-4" /> : <Bell className="w-4 h-4" />}
            <span>{pushSubscribed ? "Tắt thông báo" : "Bật thông báo"}</span>
          </button>
          {pushSubscribed && (
            <button
              type="button"
              onClick={() => void handleTestPush()}
              className="px-4 py-3 rounded-2xl bg-leaf text-white text-sm font-bold inline-flex items-center gap-1.5"
            >
              <Send className="w-4 h-4" /> Gửi thử
            </button>
          )}
        </div>
        {pushMsg && <div className="text-xs text-ink/70">{pushMsg}</div>}
      </section>

      <section className="p-4 rounded-3xl bg-white border border-warm space-y-2.5">
        <div className="font-bold text-sm text-ink flex items-center gap-1.5">
          <History className="w-4 h-4 text-terracotta" />
          <span>Các bữa đã chốt gần đây</span>
        </div>
        {history.length === 0 ? (
          <div className="text-xs text-ink/50">Chưa có bữa ăn nào được chốt.</div>
        ) : (
          <div className="space-y-2">
            {history.map((h) => (
              <div
                key={h.id}
                className="p-3 rounded-2xl bg-cream border border-warm flex items-center justify-between gap-2"
              >
                <div>
                  <div className="text-sm font-bold text-ink">{h.final_menu_title}</div>
                  <div className="text-xs text-ink/55">
                    {h.meal_date} · {h.meal_slot === "lunch" ? "Bữa Trưa" : "Bữa Tối"}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <button
        type="button"
        onClick={onSignOutPin}
        className="w-full py-3.5 rounded-2xl bg-white border border-red-200 text-red-600 font-bold text-sm inline-flex items-center justify-center gap-1.5"
      >
        <LogOut className="w-4 h-4" /> Thoát khỏi mã PIN gia đình
      </button>
    </div>
  );
}
