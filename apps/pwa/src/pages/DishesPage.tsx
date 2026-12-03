import { useEffect, useState } from "react";
import { Clock, Plus, Search, X } from "lucide-react";
import { api } from "../lib/api";
import type { Dish, Member } from "../types";

interface DishesPageProps {
  member: Member;
}

const CATEGORIES: { id: string; label: string }[] = [
  { id: "", label: "Tất cả" },
  { id: "man", label: "Món mặn" },
  { id: "canh", label: "Món canh" },
  { id: "xao", label: "Xào / Rau" },
  { id: "don", label: "Món đơn" },
];

export function DishesPage({ member }: DishesPageProps) {
  const [dishes, setDishes] = useState<Dish[]>([]);
  const [category, setCategory] = useState("");
  const [query, setQuery] = useState("");
  const [showAdd, setShowAdd] = useState(false);

  const [name, setName] = useState("");
  const [newCat, setNewCat] = useState<"man" | "canh" | "xao" | "don">("man");
  const [prepMinutes, setPrepMinutes] = useState(25);
  const [isVeg, setIsVeg] = useState(false);
  const [weatherTag, setWeatherTag] = useState("all_weather");
  const [desc, setDesc] = useState("");
  const [saving, setSaving] = useState(false);

  const loadDishes = async () => {
    const res = await api.getDishes(category || undefined, query || undefined);
    setDishes(res.dishes);
  };

  useEffect(() => {
    void loadDishes();
  }, [category, query]);

  const handleCreateDish = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setSaving(true);
    try {
      await api.createDish({
        name: name.trim(),
        category: newCat,
        tags: [weatherTag],
        prep_minutes: prepMinutes,
        is_vegetarian: isVeg,
        spicy_level: 0,
        description: desc.trim(),
        created_by_member_id: member.id,
      });
      setName("");
      setDesc("");
      setShowAdd(false);
      await loadDishes();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="max-w-lg mx-auto px-4 pt-safe pb-28">
      <div className="flex items-center justify-between mt-2">
        <div>
          <h1 className="text-2xl font-bold text-ink">Kho Món Gia Đình</h1>
          <p className="text-xs text-ink/60">{dishes.length} món ăn đang sẵn sàng</p>
        </div>
        <button
          type="button"
          onClick={() => setShowAdd(true)}
          className="px-4 py-2.5 rounded-2xl bg-terracotta text-white text-sm font-bold inline-flex items-center gap-1.5 active:scale-95"
        >
          <Plus className="w-4 h-4" /> Thêm món tủ
        </button>
      </div>

      <div className="mt-4 relative">
        <Search className="w-4 h-4 text-ink/40 absolute left-3.5 top-3.5" />
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Tìm món (vd: cá kho, canh chua, chay...)"
          className="w-full pl-10 pr-4 py-3 rounded-2xl bg-white border border-warm text-sm focus:outline-none focus:border-terracotta"
        />
      </div>

      <div className="mt-3 flex gap-2 overflow-x-auto pb-1">
        {CATEGORIES.map((c) => (
          <button
            key={c.id}
            type="button"
            onClick={() => setCategory(c.id)}
            className={`px-3.5 py-2 rounded-2xl text-xs font-bold whitespace-nowrap transition ${
              category === c.id
                ? "bg-terracotta text-white"
                : "bg-white border border-warm text-ink/70"
            }`}
          >
            {c.label}
          </button>
        ))}
      </div>

      <div className="mt-4 space-y-2.5">
        {dishes.map((d) => (
          <div
            key={d.id}
            className="p-3.5 rounded-2xl bg-white border border-warm flex items-start justify-between gap-3"
          >
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="font-bold text-sm text-ink">{d.name}</span>
                {d.is_custom && (
                  <span className="px-2 py-0.5 rounded-full bg-terracotta/10 text-terracotta text-[10px] font-bold">
                    Món nhà thêm
                  </span>
                )}
                {d.is_vegetarian && (
                  <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-bold">
                    Chay
                  </span>
                )}
              </div>
              {d.description && (
                <p className="text-xs text-ink/60 mt-0.5">{d.description}</p>
              )}
            </div>
            <div className="inline-flex items-center gap-1 text-xs text-ink/50 shrink-0">
              <Clock className="w-3.5 h-3.5" />
              <span>{d.prep_minutes}p</span>
            </div>
          </div>
        ))}
      </div>

      {showAdd && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-end justify-center">
          <form
            onSubmit={handleCreateDish}
            className="w-full max-w-lg bg-white rounded-t-3xl p-5 space-y-3"
          >
            <div className="flex items-center justify-between pb-2 border-b border-warm">
              <h3 className="text-lg font-bold text-ink">Thêm món tủ của gia đình</h3>
              <button
                type="button"
                onClick={() => setShowAdd(false)}
                className="p-1 text-ink/60"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Tên món (vd: Canh mướp đắng chả cá)"
              className="w-full px-3.5 py-3 rounded-2xl bg-cream border border-warm text-sm"
            />

            <div className="grid grid-cols-2 gap-2.5">
              <select
                value={newCat}
                onChange={(e) =>
                  setNewCat(e.target.value as "man" | "canh" | "xao" | "don")
                }
                className="px-3.5 py-3 rounded-2xl bg-cream border border-warm text-sm font-medium"
              >
                <option value="man">Món mặn</option>
                <option value="canh">Món canh</option>
                <option value="xao">Món xào / rau</option>
                <option value="don">Món đơn / nước</option>
              </select>

              <select
                value={weatherTag}
                onChange={(e) => setWeatherTag(e.target.value)}
                className="px-3.5 py-3 rounded-2xl bg-cream border border-warm text-sm font-medium"
              >
                <option value="all_weather">Mọi thời tiết</option>
                <option value="hot_weather">Hợp trời nóng</option>
                <option value="rainy_cold">Hợp trời mưa/lạnh</option>
              </select>
            </div>

            <div className="flex items-center justify-between gap-3">
              <label className="text-xs font-semibold text-ink/75 flex items-center gap-2">
                <span>Thời gian nấu (phút):</span>
                <input
                  type="number"
                  min={5}
                  max={180}
                  value={prepMinutes}
                  onChange={(e) => setPrepMinutes(Number(e.target.value))}
                  className="w-16 px-2 py-1.5 rounded-xl bg-cream border border-warm text-sm text-center"
                />
              </label>

              <label className="text-xs font-semibold text-ink/75 flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={isVeg}
                  onChange={(e) => setIsVeg(e.target.checked)}
                  className="w-4 h-4 accent-leaf"
                />
                <span>Món chay</span>
              </label>
            </div>

            <input
              type="text"
              value={desc}
              onChange={(e) => setDesc(e.target.value)}
              placeholder="Ghi chú ngắn (tùy chọn)"
              className="w-full px-3.5 py-3 rounded-2xl bg-cream border border-warm text-sm"
            />

            <button
              type="submit"
              disabled={saving}
              className="w-full py-3.5 rounded-2xl bg-terracotta text-white font-bold text-base"
            >
              {saving ? "Đang lưu..." : "Lưu món vào kho"}
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
