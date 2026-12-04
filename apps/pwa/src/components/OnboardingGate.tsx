import { useCallback, useEffect, useRef, useState } from "react";
import { Delete, KeyRound, Plus, Sparkles } from "lucide-react";
import { api } from "../lib/api";
import { setFamilyAuth } from "../lib/storage";
import type { Member } from "../types";

interface OnboardingGateProps {
  hasToken: boolean;
  members: Member[];
  onAuthenticated: (members: Member[]) => void;
  onSelectMember: (member: Member) => void;
  onMemberAdded: (member: Member) => void;
}

const AVATAR_OPTIONS = ["👨", "👩", "🧑", "👧", "👦", "👵", "👴", "🧑‍🍳"];

export function OnboardingGate({
  hasToken,
  members,
  onAuthenticated,
  onSelectMember,
  onMemberAdded,
}: OnboardingGateProps) {
  const [pin, setPin] = useState("");
  const pinRef = useRef("");
  const [loading, setLoading] = useState(false);
  const loadingRef = useRef(false);
  const [error, setError] = useState<string | null>(null);

  const [showAddMember, setShowAddMember] = useState(false);
  const [newName, setNewName] = useState("");
  const [newEmoji, setNewEmoji] = useState("🙂");

  const handleDigit = useCallback(
    async (digit: string) => {
      if (loadingRef.current || pinRef.current.length >= 4) return;
      const nextPin = pinRef.current + digit;
      pinRef.current = nextPin;
      setPin(nextPin);
      setError(null);

      if (nextPin.length === 4) {
        loadingRef.current = true;
        setLoading(true);
        try {
          const res = await api.verifyPin(nextPin);
          setFamilyAuth(res.token, res.household_id);
          onAuthenticated(res.members);
        } catch (err) {
          setError(err instanceof Error ? err.message : "Mã PIN không đúng");
          pinRef.current = "";
          setPin("");
        } finally {
          loadingRef.current = false;
          setLoading(false);
        }
      }
    },
    [onAuthenticated]
  );

  const handleBackspace = useCallback(() => {
    if (loadingRef.current) return;
    const nextPin = pinRef.current.slice(0, -1);
    pinRef.current = nextPin;
    setPin(nextPin);
    setError(null);
  }, []);

  useEffect(() => {
    if (hasToken) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (/^[0-9]$/.test(e.key)) {
        e.preventDefault();
        void handleDigit(e.key);
      } else if (e.key === "Backspace") {
        e.preventDefault();
        handleBackspace();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [hasToken, handleDigit, handleBackspace]);

  const handleCreateMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    setLoading(true);
    try {
      const created = await api.createMember({
        name: newName.trim(),
        role_label: newName.trim(),
        avatar_emoji: newEmoji,
      });
      onMemberAdded(created);
      onSelectMember(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thêm được thành viên");
    } finally {
      setLoading(false);
    }
  };

  if (!hasToken) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center px-6 py-8 bg-cream">
        <div className="w-full max-w-sm bg-white rounded-3xl shadow-sm border border-warm p-6 text-center">
          <div className="w-16 h-16 mx-auto mb-4 rounded-2xl bg-terracotta/10 flex items-center justify-center text-terracotta">
            <KeyRound className="w-8 h-8" />
          </div>
          <h1 className="text-2xl font-bold text-ink">Hôm Nay Ăn Gì? 🍚</h1>
          <p className="text-sm text-ink/65 mt-1">
            Nhập mã PIN gia đình 4 số (chỉ cần nhập 1 lần)
          </p>

          <div className="flex justify-center gap-3 my-6">
            {[0, 1, 2, 3].map((idx) => (
              <div
                key={idx}
                className={`w-12 h-14 rounded-2xl border-2 flex items-center justify-center text-2xl font-bold transition-all ${
                  pin[idx]
                    ? "border-terracotta bg-terracotta/5 text-terracotta"
                    : "border-warm bg-cream text-ink/30"
                }`}
              >
                {pin[idx] ? "•" : ""}
              </div>
            ))}
          </div>

          {loading && (
            <div className="mb-4 px-3 py-2 rounded-xl bg-amber-50 text-amber-800 text-xs font-medium">
              Đang xác thực mã PIN... (nếu server Render đang ngủ sẽ mất ~30s)
            </div>
          )}

          {error && (
            <div className="mb-4 px-3 py-2 rounded-xl bg-red-50 text-red-700 text-sm font-medium break-words">
              {error}
            </div>
          )}

          <div className="grid grid-cols-3 gap-3">
            {["1", "2", "3", "4", "5", "6", "7", "8", "9"].map((d) => (
              <button
                key={d}
                type="button"
                disabled={loading}
                onClick={() => void handleDigit(d)}
                className="h-14 rounded-2xl bg-cream hover:bg-warm active:scale-95 text-xl font-semibold text-ink transition"
              >
                {d}
              </button>
            ))}
            <div className="h-14 flex items-center justify-center text-xs text-ink/40">
              PIN: 1234
            </div>
            <button
              type="button"
              disabled={loading}
              onClick={() => void handleDigit("0")}
              className="h-14 rounded-2xl bg-cream hover:bg-warm active:scale-95 text-xl font-semibold text-ink transition"
            >
              0
            </button>
            <button
              type="button"
              disabled={loading}
              onClick={handleBackspace}
              aria-label="Xóa số"
              className="h-14 rounded-2xl bg-cream hover:bg-warm active:scale-95 flex items-center justify-center text-ink/70 transition"
            >
              <Delete className="w-6 h-6" />
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex flex-col items-center justify-center px-5 py-8 bg-cream">
      <div className="w-full max-w-md">
        <div className="text-center mb-6">
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-terracotta/10 text-terracotta text-xs font-semibold mb-2">
            <Sparkles className="w-3.5 h-3.5" /> Chọn vai trò của bạn
          </span>
          <h1 className="text-2xl font-bold text-ink">Bạn là ai trong nhà mình?</h1>
          <p className="text-sm text-ink/65 mt-1">
            Chạm 1 lần — máy sẽ nhớ cho những bữa sau
          </p>
        </div>

        <div className="grid grid-cols-2 gap-3.5">
          {members.map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => onSelectMember(m)}
              className="flex flex-col items-center justify-center gap-2 p-5 rounded-3xl bg-white border-2 border-warm hover:border-terracotta active:scale-95 shadow-sm transition"
            >
              <span className="text-4xl">{m.avatar_emoji}</span>
              <span className="text-lg font-bold text-ink">{m.name}</span>
            </button>
          ))}

          <button
            type="button"
            onClick={() => setShowAddMember(true)}
            className="flex flex-col items-center justify-center gap-2 p-5 rounded-3xl bg-warm/60 border-2 border-dashed border-ink/20 hover:border-terracotta active:scale-95 transition"
          >
            <Plus className="w-8 h-8 text-terracotta" />
            <span className="text-sm font-semibold text-ink/80">Thêm người nhà</span>
          </button>
        </div>

        {showAddMember && (
          <form
            onSubmit={handleCreateMember}
            className="mt-5 p-4 rounded-3xl bg-white border border-warm shadow-sm space-y-3"
          >
            <div className="font-semibold text-sm text-ink">Thêm thành viên mới</div>
            <input
              type="text"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="Ví dụ: Cô Út, Bé Na..."
              className="w-full px-4 py-3 rounded-2xl border border-warm bg-cream text-base focus:outline-none focus:border-terracotta"
              required
            />
            <div className="flex flex-wrap gap-2">
              {AVATAR_OPTIONS.map((emoji) => (
                <button
                  key={emoji}
                  type="button"
                  onClick={() => setNewEmoji(emoji)}
                  className={`w-10 h-10 rounded-xl text-xl flex items-center justify-center ${
                    newEmoji === emoji
                      ? "bg-terracotta/15 ring-2 ring-terracotta"
                      : "bg-cream"
                  }`}
                >
                  {emoji}
                </button>
              ))}
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setShowAddMember(false)}
                className="flex-1 py-3 rounded-2xl bg-warm text-ink font-semibold text-sm"
              >
                Hủy
              </button>
              <button
                type="submit"
                disabled={loading}
                className="flex-1 py-3 rounded-2xl bg-terracotta text-white font-semibold text-sm"
              >
                Lưu & Vào app
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
