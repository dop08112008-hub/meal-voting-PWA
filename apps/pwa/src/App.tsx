import { useEffect, useState } from "react";
import { BottomTabBar, type AppTab } from "./components/BottomTabBar";
import { IosInstallBanner } from "./components/IosInstallBanner";
import { OnboardingGate } from "./components/OnboardingGate";
import { api, ApiError, subscribeServerWake } from "./lib/api";
import { isStandalonePwa, registerServiceWorker } from "./lib/push";
import {
  clearFamilyAuth,
  getFamilyToken,
  getSelectedMember,
  setSelectedMember,
} from "./lib/storage";
import { tracker } from "./lib/tracker";
import { DishesPage } from "./pages/DishesPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TodayPage } from "./pages/TodayPage";
import { WheelPage } from "./pages/WheelPage";
import type { Member } from "./types";

function getDefaultSlot(): "lunch" | "dinner" {
  return new Date().getHours() < 13 ? "lunch" : "dinner";
}

function ServerWakeBanner({ isDinner }: { isDinner: boolean }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={`sticky top-0 z-50 px-3 py-2 text-center text-xs font-medium backdrop-blur ${
        isDinner
          ? "bg-indigo-950/90 text-indigo-100 border-b border-indigo-400/30"
          : "bg-amber-50/95 text-amber-900 border-b border-amber-200"
      }`}
    >
      Đang đánh thức máy chủ… (lần đầu có thể mất 20–30 giây)
    </div>
  );
}

export default function App() {
  const [hasToken, setHasToken] = useState<boolean>(() => Boolean(getFamilyToken()));
  const [members, setMembers] = useState<Member[]>([]);
  const [member, setMember] = useState<Member | null>(() => getSelectedMember());
  const [activeTab, setActiveTab] = useState<AppTab>("today");
  const [slot, setSlot] = useState<"lunch" | "dinner">(getDefaultSlot);
  const [isWakingServer, setIsWakingServer] = useState(false);

  const isDinner = slot === "dinner";

  useEffect(() => subscribeServerWake(setIsWakingServer), []);

  useEffect(() => {
    const themeMeta = document.querySelector('meta[name="theme-color"]');
    if (themeMeta) {
      themeMeta.setAttribute("content", isDinner ? "#1D1B42" : "#D95D39");
    }
    document.body.style.backgroundColor = isDinner ? "#121129" : "#FFFBF5";
  }, [isDinner]);

  useEffect(() => {
    void registerServiceWorker();
    if (hasToken) {
      void api
        .getMembers()
        .then((res) => setMembers(res.members))
        .catch((err) => {
          if (err instanceof ApiError && err.status === 401) {
            clearFamilyAuth();
            setHasToken(false);
            setMember(null);
          }
        });
    }
  }, [hasToken]);

  useEffect(() => {
    if (!hasToken || !member) return;
    const params = new URLSearchParams(window.location.search);
    const fromPush = params.get("from_push");
    if (fromPush) {
      tracker.track("push_click", { notification_type: fromPush });
    }
    tracker.track("app_open", {
      standalone: isStandalonePwa(),
      viewport_w: window.innerWidth,
      viewport_h: window.innerHeight,
    });
  }, [hasToken, member]);

  if (!hasToken || !member) {
    return (
      <>
        {isWakingServer && <ServerWakeBanner isDinner={isDinner} />}
        <OnboardingGate
          hasToken={hasToken}
          members={members}
          onAuthenticated={(loadedMembers) => {
            setMembers(loadedMembers);
            setHasToken(true);
          }}
          onSelectMember={(selected) => {
            setSelectedMember(selected);
            setMember(selected);
          }}
          onMemberAdded={(created) => {
            setMembers((prev) => [...prev, created]);
          }}
        />
      </>
    );
  }

  return (
    <div
      className={`min-h-screen transition-colors duration-300 ${
        isDinner ? "bg-[#121129] text-indigo-50" : "bg-cream text-ink"
      }`}
    >
      {isWakingServer && <ServerWakeBanner isDinner={isDinner} />}
      <IosInstallBanner memberId={member.id} isDinner={isDinner} />

      {activeTab === "today" && (
        <TodayPage
          member={member}
          members={members}
          slot={slot}
          onChangeSlot={setSlot}
          onSwitchMember={() => {
            setSelectedMember(null);
            setMember(null);
          }}
        />
      )}

      {activeTab === "wheel" && (
        <WheelPage
          member={member}
          slot={slot}
          onAcceptedToVote={() => setActiveTab("today")}
        />
      )}

      {activeTab === "dishes" && <DishesPage member={member} isDinner={isDinner} />}

      {activeTab === "settings" && (
        <SettingsPage
          member={member}
          isDinner={isDinner}
          onSwitchMember={() => {
            setSelectedMember(null);
            setMember(null);
          }}
          onSignOutPin={() => {
            clearFamilyAuth();
            setHasToken(false);
            setMember(null);
          }}
        />
      )}

      <BottomTabBar activeTab={activeTab} isDinner={isDinner} onChange={setActiveTab} />
    </div>
  );
}
