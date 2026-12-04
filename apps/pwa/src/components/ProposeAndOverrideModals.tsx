import { useEffect, useState } from "react";
import { Check, ChefHat, X } from "lucide-react";
import { api } from "../lib/api";
import type { Dish, Member, SuggestedMenu } from "../types";

interface ProposeModalProps {
  open: boolean;
  isDinner?: boolean;
  onClose: () => void;
  onSubmit: (payload: { title?: string; dish_ids: string[] }) => Promise<void>;
}

export function ProposeMenuModal({
  open,
  isDinner = false,
  onClose,
  onSubmit,
}: ProposeModalProps) {
  const [dishes, setDishes] = useState<Dish[]>([]);
  const [query, setQuery] = useState("");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    void api.getDishes().then((res) => setDishes(res.dishes));
  }, [open]);

  if (!open) return null;

  const filtered = dishes.filter((d) =>
    d.name.toLowerCase().includes(query.trim().toLowerCase())
  );

  const toggleDish = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : prev.length < 4 ? [...prev, id] : prev
    );
  };

  const handleConfirm = async () => {
    if (selectedIds.length === 0) return;
    setBusy(true);
    try {
      await onSubmit({ title: title.trim() || undefined, dish_ids: selectedIds });
      setSelectedIds([]);
      setTitle("");
      onClose();
    } finally {
      setBusy(false);
    }
  };

  const sheetCls = isDinner
    ? "bg-[#1B1940] text-indigo-50 border-t border-indigo-400/25"
    : "bg-white text-ink";
  const borderCls = isDinner ? "border-indigo-400/25" : "border-warm";
  const inputCls = isDinner
    ? "bg-[#29265C] border-indigo-400/30 text-indigo-50 placeholder:text-indigo-200/45"
    : "bg-cream border-warm text-ink";

  return (
    <div className="fixed inset-0 z-50 bg-black/50 flex items-end justify-center">
      <div className={`w-full max-w-lg rounded-t-3xl p-5 max-h-[85vh] flex flex-col ${sheetCls}`}>
        <div className={`flex items-center justify-between pb-3 border-b ${borderCls}`}>
          <h3 className="text-lg font-bold">Đề xuất thực đơn (tối đa 4 món)</h3>
          <button
            type="button"
            onClick={onClose}
            className={`p-1.5 ${isDinner ? "text-indigo-200/70" : "text-ink/60"}`}
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="mt-3 space-y-2.5">
          <input
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Tên thực đơn (để trống sẽ tự ghép tên món)"
            className={`w-full px-3.5 py-2.5 rounded-2xl border text-sm ${inputCls}`}
          />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Tìm món ăn trong kho..."
            className={`w-full px-3.5 py-2.5 rounded-2xl border text-sm ${inputCls}`}
          />
        </div>

        <div className="mt-3 overflow-y-auto flex-1 space-y-1.5 pr-1">
          {filtered.map((d) => {
            const active = selectedIds.includes(d.id);
            return (
              <button
                key={d.id}
                type="button"
                onClick={() => toggleDish(d.id)}
                className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-2xl border text-left transition ${
                  active
                    ? isDinner
                      ? "border-[#7C6FF6] bg-indigo-500/25"
                      : "border-terracotta bg-terracotta/5"
                    : isDinner
                      ? "border-indigo-400/20 bg-[#232050]"
                      : "border-warm bg-white"
                }`}
              >
                <div>
                  <div className="text-sm font-semibold">{d.name}</div>
                  <div className={`text-xs ${isDinner ? "text-indigo-200/65" : "text-ink/55"}`}>
                    {d.category.toUpperCase()} · {d.prep_minutes}p
                  </div>
                </div>
                {active && (
                  <Check className={`w-5 h-5 ${isDinner ? "text-indigo-300" : "text-terracotta"}`} />
                )}
              </button>
            );
          })}
        </div>

        <button
          type="button"
          disabled={busy || selectedIds.length === 0}
          onClick={() => void handleConfirm()}
          className={`mt-3 w-full py-3.5 rounded-2xl disabled:opacity-40 text-white font-bold text-base ${
            isDinner ? "bg-[#6C5CE7]" : "bg-terracotta"
          }`}
        >
          {busy ? "Đang gửi..." : `Đưa vào bình chọn (${selectedIds.length} món)`}
        </button>
      </div>
    </div>
  );
}

interface CookOverrideModalProps {
  open: boolean;
  isDinner?: boolean;
  candidates: SuggestedMenu[];
  onClose: () => void;
  onConfirmOverride: (payload: {
    menu_id?: string;
    custom_title?: string;
    dish_ids?: string[];
  }) => Promise<void>;
}

export function CookOverrideModal({
  open,
  isDinner = false,
  candidates,
  onClose,
  onConfirmOverride,
}: CookOverrideModalProps) {
  const [customTitle, setCustomTitle] = useState("");
  const [selectedMenuId, setSelectedMenuId] = useState<string>("");
  const [busy, setBusy] = useState(false);

  if (!open) return null;

  const handleSave = async () => {
    setBusy(true);
    try {
      await onConfirmOverride({
        menu_id: selectedMenuId || undefined,
        custom_title: customTitle.trim() || undefined,
      });
      setCustomTitle("");
      setSelectedMenuId("");
      onClose();
    } finally {
      setBusy(false);
    }
  };

  const sheetCls = isDinner
    ? "bg-[#1B1940] text-indigo-50 border-t border-indigo-400/25"
    : "bg-white text-ink";
  const borderCls = isDinner ? "border-indigo-400/25" : "border-warm";
  const inputCls = isDinner
    ? "bg-[#29265C] border-indigo-400/30 text-indigo-50 placeholder:text-indigo-200/45"
    : "bg-cream border-warm text-ink";

  return (
    <div className="fixed inset-0 z-50 bg-black/50 flex items-end justify-center">
      <div className={`w-full max-w-lg rounded-t-3xl p-5 max-h-[82vh] flex flex-col ${sheetCls}`}>
        <div className={`flex items-center justify-between pb-3 border-b ${borderCls}`}>
          <h3 className="text-lg font-bold">Người nấu tự chọn món chốt</h3>
          <button
            type="button"
            onClick={onClose}
            className={`p-1.5 ${isDinner ? "text-indigo-200/70" : "text-ink/60"}`}
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <p className={`text-xs mt-2 ${isDinner ? "text-indigo-200/75" : "text-ink/65"}`}>
          Chọn 1 thực đơn trong danh sách hoặc gõ thẳng món hôm nay bạn nấu:
        </p>

        <div className="mt-3 space-y-2 overflow-y-auto flex-1">
          {candidates.map((m) => (
            <button
              key={m.menu_id}
              type="button"
              onClick={() => {
                setSelectedMenuId(m.menu_id);
                setCustomTitle("");
              }}
              className={`w-full p-3 rounded-2xl border text-left transition ${
                selectedMenuId === m.menu_id
                  ? isDinner
                    ? "border-[#7C6FF6] bg-indigo-500/25"
                    : "border-terracotta bg-terracotta/5"
                  : isDinner
                    ? "border-indigo-400/20 bg-[#232050]"
                    : "border-warm"
              }`}
            >
              <div className="text-sm font-bold">{m.title}</div>
              <div className={`text-xs ${isDinner ? "text-indigo-200/65" : "text-ink/55"}`}>
                {m.vote_count} phiếu
              </div>
            </button>
          ))}

          <div className="pt-2">
            <label className={`text-xs font-semibold ${isDinner ? "text-indigo-200/80" : "text-ink/70"}`}>
              Hoặc nhập món tự nấu hôm nay:
            </label>
            <input
              type="text"
              value={customTitle}
              onChange={(e) => {
                setCustomTitle(e.target.value);
                setSelectedMenuId("");
              }}
              placeholder="Ví dụ: Cá diêu hồng chiên + Canh cải xanh"
              className={`mt-1.5 w-full px-3.5 py-3 rounded-2xl border text-sm ${inputCls}`}
            />
          </div>
        </div>

        <button
          type="button"
          disabled={busy || (!selectedMenuId && !customTitle.trim())}
          onClick={() => void handleSave()}
          className="mt-4 w-full py-3.5 rounded-2xl bg-leaf disabled:opacity-40 text-white font-bold text-base"
        >
          {busy ? "Đang chốt..." : "Xác nhận chốt thực đơn này"}
        </button>
      </div>
    </div>
  );
}

interface CookAnnounceModalProps {
  open: boolean;
  isDinner?: boolean;
  onClose: () => void;
  onAnnounce: (payload: { custom_title?: string; dish_ids: string[] }) => Promise<void>;
}

export function CookAnnounceModal({
  open,
  isDinner = false,
  onClose,
  onAnnounce,
}: CookAnnounceModalProps) {
  const [dishes, setDishes] = useState<Dish[]>([]);
  const [query, setQuery] = useState("");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [customTitle, setCustomTitle] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    void api.getDishes().then((res) => setDishes(res.dishes));
  }, [open]);

  if (!open) return null;

  const filtered = dishes.filter((d) =>
    d.name.toLowerCase().includes(query.trim().toLowerCase())
  );

  const toggleDish = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : prev.length < 4 ? [...prev, id] : prev
    );
  };

  const handleSubmit = async () => {
    if (selectedIds.length === 0 && !customTitle.trim()) return;
    setBusy(true);
    try {
      await onAnnounce({
        custom_title: customTitle.trim() || undefined,
        dish_ids: selectedIds,
      });
      setSelectedIds([]);
      setCustomTitle("");
      onClose();
    } finally {
      setBusy(false);
    }
  };

  const sheetCls = isDinner
    ? "bg-[#1B1940] text-indigo-50 border-t border-indigo-400/25"
    : "bg-white text-ink";
  const borderCls = isDinner ? "border-indigo-400/25" : "border-warm";
  const inputCls = isDinner
    ? "bg-[#29265C] border-indigo-400/30 text-indigo-50 placeholder:text-indigo-200/45"
    : "bg-cream border-warm text-ink";

  return (
    <div className="fixed inset-0 z-50 bg-black/50 flex items-end justify-center">
      <div className={`w-full max-w-lg rounded-t-3xl p-5 max-h-[86vh] flex flex-col ${sheetCls}`}>
        <div className={`flex items-center justify-between pb-3 border-b ${borderCls}`}>
          <h3 className="text-lg font-bold">Thông báo món sẽ nấu</h3>
          <button
            type="button"
            onClick={onClose}
            className={`p-1.5 ${isDinner ? "text-indigo-200/70" : "text-ink/60"}`}
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <p className={`text-xs mt-2 ${isDinner ? "text-indigo-200/75" : "text-ink/65"}`}>
          Gõ nhanh thực đơn hoặc chạm chọn món từ kho — cả nhà sẽ thấy ngay mà không cần mở vote:
        </p>

        <div className="mt-2.5 space-y-2">
          <input
            type="text"
            value={customTitle}
            onChange={(e) => setCustomTitle(e.target.value)}
            placeholder="Ví dụ: Thịt kho trứng · Canh bí đỏ · Rau muống xào"
            className={`w-full px-3.5 py-2.5 rounded-2xl border text-sm ${inputCls}`}
          />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Hoặc lọc món nhanh từ kho..."
            className={`w-full px-3.5 py-2.5 rounded-2xl border text-sm ${inputCls}`}
          />
        </div>

        <div className="mt-3 overflow-y-auto flex-1 space-y-1.5 pr-1">
          {filtered.map((d) => {
            const active = selectedIds.includes(d.id);
            return (
              <button
                key={d.id}
                type="button"
                onClick={() => toggleDish(d.id)}
                className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-2xl border text-left transition ${
                  active
                    ? isDinner
                      ? "border-[#7C6FF6] bg-indigo-500/25"
                      : "border-terracotta bg-terracotta/5"
                    : isDinner
                      ? "border-indigo-400/20 bg-[#232050]"
                      : "border-warm bg-white"
                }`}
              >
                <div>
                  <div className="text-sm font-semibold">{d.name}</div>
                  <div className={`text-xs ${isDinner ? "text-indigo-200/65" : "text-ink/55"}`}>
                    {d.category.toUpperCase()} · {d.prep_minutes}p
                  </div>
                </div>
                {active && (
                  <Check className={`w-5 h-5 ${isDinner ? "text-indigo-300" : "text-terracotta"}`} />
                )}
              </button>
            );
          })}
        </div>

        <button
          type="button"
          disabled={busy || (selectedIds.length === 0 && !customTitle.trim())}
          onClick={() => void handleSubmit()}
          className={`mt-3 w-full py-3.5 rounded-2xl disabled:opacity-40 text-white font-bold text-base ${
            isDinner ? "bg-[#6C5CE7]" : "bg-terracotta"
          }`}
        >
          {busy ? "Đang thông báo..." : "📢 Thông báo thực đơn cho cả nhà"}
        </button>
      </div>
    </div>
  );
}

interface AssignCookModalProps {
  open: boolean;
  isDinner?: boolean;
  members: Member[];
  currentCookId: string | null;
  onClose: () => void;
  onAssign: (cookMemberId: string, setAsDefault: boolean) => Promise<void>;
}

export function AssignCookModal({
  open,
  isDinner = false,
  members,
  currentCookId,
  onClose,
  onAssign,
}: AssignCookModalProps) {
  const [setAsDefault, setSetAsDefault] = useState(false);
  const [busy, setBusy] = useState(false);

  if (!open) return null;

  const sheetCls = isDinner
    ? "bg-[#1B1940] text-indigo-50 border-t border-indigo-400/25"
    : "bg-white text-ink";
  const borderCls = isDinner ? "border-indigo-400/25" : "border-warm";

  const handleSelect = async (memberId: string) => {
    setBusy(true);
    try {
      await onAssign(memberId, setAsDefault);
      onClose();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/50 flex items-end justify-center">
      <div className={`w-full max-w-lg rounded-t-3xl p-5 flex flex-col ${sheetCls}`}>
        <div className={`flex items-center justify-between pb-3 border-b ${borderCls}`}>
          <h3 className="text-lg font-bold flex items-center gap-2">
            <ChefHat className={`w-5 h-5 ${isDinner ? "text-indigo-300" : "text-terracotta"}`} />
            <span>Ai nấu bữa này?</span>
          </h3>
          <button
            type="button"
            onClick={onClose}
            className={`p-1.5 ${isDinner ? "text-indigo-200/70" : "text-ink/60"}`}
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <label className={`mt-3 flex items-center gap-2 text-xs font-semibold ${isDinner ? "text-indigo-200/80" : "text-ink/75"}`}>
          <input
            type="checkbox"
            checked={setAsDefault}
            onChange={(e) => setSetAsDefault(e.target.checked)}
            className="w-4 h-4 accent-indigo-500"
          />
          <span>Đặt làm người nấu chính mặc định cho các bữa sau</span>
        </label>

        <div className="mt-3 grid grid-cols-2 gap-2.5">
          {members.map((m) => {
            const isCurrent = m.id === currentCookId;
            return (
              <button
                key={m.id}
                type="button"
                disabled={busy}
                onClick={() => void handleSelect(m.id)}
                className={`p-3.5 rounded-2xl border-2 flex items-center gap-2.5 text-left transition active:scale-95 ${
                  isCurrent
                    ? isDinner
                      ? "border-[#7C6FF6] bg-indigo-500/25"
                      : "border-terracotta bg-terracotta/5"
                    : isDinner
                      ? "border-indigo-400/20 bg-[#232050]"
                      : "border-warm bg-cream"
                }`}
              >
                <span className="text-2xl">{m.avatar_emoji}</span>
                <div>
                  <div className="font-bold text-sm">{m.name}</div>
                  {isCurrent && (
                    <div className={`text-[11px] font-semibold ${isDinner ? "text-indigo-300" : "text-terracotta"}`}>
                      Đang nấu bữa này
                    </div>
                  )}
                </div>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
