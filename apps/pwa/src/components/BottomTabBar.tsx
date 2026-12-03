import { BookOpen, Disc3, Settings, UtensilsCrossed } from "lucide-react";

export type AppTab = "today" | "wheel" | "dishes" | "settings";

interface BottomTabBarProps {
  activeTab: AppTab;
  onChange: (tab: AppTab) => void;
}

const TABS: { id: AppTab; label: string; Icon: typeof UtensilsCrossed }[] = [
  { id: "today", label: "Hôm nay", Icon: UtensilsCrossed },
  { id: "wheel", label: "Vòng quay", Icon: Disc3 },
  { id: "dishes", label: "Kho món", Icon: BookOpen },
  { id: "settings", label: "Cài đặt", Icon: Settings },
];

export function BottomTabBar({ activeTab, onChange }: BottomTabBarProps) {
  return (
    <nav className="fixed bottom-0 inset-x-0 z-30 bg-white/95 backdrop-blur border-t border-warm pb-safe">
      <div className="max-w-lg mx-auto grid grid-cols-4 px-2 pt-1.5">
        {TABS.map(({ id, label, Icon }) => {
          const isActive = activeTab === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => onChange(id)}
              className={`flex flex-col items-center justify-center gap-1 py-2 rounded-2xl transition ${
                isActive ? "text-terracotta font-bold" : "text-ink/55 font-medium"
              }`}
            >
              <Icon className={`w-6 h-6 ${isActive ? "stroke-[2.5]" : "stroke-2"}`} />
              <span className="text-[11px] leading-none">{label}</span>
            </button>
          );
        })}
      </div>
    </nav>
  );
}
