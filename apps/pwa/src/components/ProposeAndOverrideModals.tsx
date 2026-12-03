import { useEffect, useState } from "react";
import { Check, X } from "lucide-react";
import { api } from "../lib/api";
import type { Dish, SuggestedMenu } from "../types";

interface ProposeModalProps {
  open: boolean;
  onClose: () => void;
  onSubmit: (payload: { title?: string; dish_ids: string[] }) => Promise<void>;
}

export function ProposeMenuModal({ open, onClose, onSubmit }: ProposeModalProps) {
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

  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-end justify-center">
      <div className="w-full max-w-lg bg-white rounded-t-3xl p-5 max-h-[85vh] flex flex-col">
        <div className="flex items-center justify-between pb-3 border-b border-warm">
          <h3 className="text-lg font-bold text-ink">Đề xuất thực đơn (tối đa 4 món)</h3>
          <button type="button" onClick={onClose} className="p-1.5 text-ink/60">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="mt-3 space-y-2.5">
          <input
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Tên thực đơn (để trống sẽ tự ghép tên món)"
            className="w-full px-3.5 py-2.5 rounded-2xl bg-cream border border-warm text-sm"
          />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Tìm món ăn trong kho..."
            className="w-full px-3.5 py-2.5 rounded-2xl bg-cream border border-warm text-sm"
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
                  active ? "border-terracotta bg-terracotta/5" : "border-warm bg-white"
                }`}
              >
                <div>
                  <div className="text-sm font-semibold text-ink">{d.name}</div>
                  <div className="text-xs text-ink/55">
                    {d.category.toUpperCase()} · {d.prep_minutes}p
                  </div>
                </div>
                {active && <Check className="w-5 h-5 text-terracotta" />}
              </button>
            );
          })}
        </div>

        <button
          type="button"
          disabled={busy || selectedIds.length === 0}
          onClick={() => void handleConfirm()}
          className="mt-3 w-full py-3.5 rounded-2xl bg-terracotta disabled:opacity-40 text-white font-bold text-base"
        >
          {busy ? "Đang gửi..." : `Đưa vào bình chọn (${selectedIds.length} món)`}
        </button>
      </div>
    </div>
  );
}

interface CookOverrideModalProps {
  open: boolean;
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

  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-end justify-center">
      <div className="w-full max-w-lg bg-white rounded-t-3xl p-5 max-h-[82vh] flex flex-col">
        <div className="flex items-center justify-between pb-3 border-b border-warm">
          <h3 className="text-lg font-bold text-ink">Người nấu tự chọn món chốt</h3>
          <button type="button" onClick={onClose} className="p-1.5 text-ink/60">
            <X className="w-5 h-5" />
          </button>
        </div>

        <p className="text-xs text-ink/65 mt-2">
          Chọn 1 thực đơn khác trong danh sách hoặc gõ thẳng món hôm nay bạn nấu:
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
                  ? "border-terracotta bg-terracotta/5"
                  : "border-warm"
              }`}
            >
              <div className="text-sm font-bold text-ink">{m.title}</div>
              <div className="text-xs text-ink/55">{m.vote_count} phiếu</div>
            </button>
          ))}

          <div className="pt-2">
            <label className="text-xs font-semibold text-ink/70">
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
              className="mt-1.5 w-full px-3.5 py-3 rounded-2xl bg-cream border border-warm text-sm"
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
