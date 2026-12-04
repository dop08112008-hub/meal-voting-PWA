import { useEffect, useState } from "react";
import { BellRing, PlusSquare, Share, X } from "lucide-react";
import {
  enablePushForMember,
  getCurrentPushSubscription,
  isIosNonStandalone,
  isWebPushSupported,
} from "../lib/push";
import { dismissPushBanner, isPushBannerDismissed } from "../lib/storage";

interface IosInstallBannerProps {
  memberId: string;
  isDinner?: boolean;
}

export function IosInstallBanner({ memberId, isDinner = false }: IosInstallBannerProps) {
  const [dismissed, setDismissed] = useState(() => isPushBannerDismissed());
  const [iosNeedsInstall, setIosNeedsInstall] = useState(false);
  const [canAskPush, setCanAskPush] = useState(false);
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  useEffect(() => {
    if (dismissed) return;
    if (isIosNonStandalone()) {
      setIosNeedsInstall(true);
      return;
    }
    if (isWebPushSupported() && Notification.permission !== "denied") {
      void getCurrentPushSubscription().then((sub) => {
        if (!sub) setCanAskPush(true);
      });
    }
  }, [dismissed]);

  if (dismissed || (!iosNeedsInstall && !canAskPush)) {
    return null;
  }

  const handleDismiss = () => {
    dismissPushBanner();
    setDismissed(true);
  };

  const handleEnablePush = async () => {
    setBusy(true);
    setStatusMsg(null);
    try {
      await enablePushForMember(memberId);
      setCanAskPush(false);
      setStatusMsg("Đã bật thông báo nhắc bữa thành công!");
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Chưa bật được thông báo.");
    } finally {
      setBusy(false);
    }
  };

  if (iosNeedsInstall) {
    return (
      <div
        className={`mx-4 mt-3 p-4 rounded-3xl border relative ${
          isDinner
            ? "bg-[#1E1C47] border-indigo-400/30 text-indigo-50"
            : "bg-amber-50 border-amber-200 text-ink"
        }`}
      >
        <button
          type="button"
          onClick={handleDismiss}
          aria-label="Đóng hướng dẫn"
          className={`absolute top-3 right-3 p-1 ${isDinner ? "text-indigo-200/60" : "text-ink/50"}`}
        >
          <X className="w-4 h-4" />
        </button>
        <div className="font-bold text-sm pr-6">
          📲 Cài ra Màn hình chính để nhận thông báo trên iPhone
        </div>
        <div className={`mt-2 space-y-1.5 text-xs ${isDinner ? "text-indigo-100/80" : "text-ink/80"}`}>
          <div className="flex items-center gap-2">
            <Share className={`w-4 h-4 shrink-0 ${isDinner ? "text-indigo-300" : "text-terracotta"}`} />
            <span>
              Bước 1: Chạm nút <strong>Chia sẻ</strong> ở thanh dưới Safari
            </span>
          </div>
          <div className="flex items-center gap-2">
            <PlusSquare className={`w-4 h-4 shrink-0 ${isDinner ? "text-indigo-300" : "text-terracotta"}`} />
            <span>
              Bước 2: Chọn <strong>&quot;Thêm vào Màn hình chính&quot;</strong> rồi mở lại app
            </span>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div
      className={`mx-4 mt-3 p-3.5 rounded-3xl border shadow-sm flex items-center justify-between gap-3 ${
        isDinner
          ? "bg-[#1E1C47] border-indigo-400/30 text-indigo-50"
          : "bg-white border-terracotta/25 text-ink"
      }`}
    >
      <div className="flex items-center gap-2.5 min-w-0">
        <div
          className={`w-10 h-10 rounded-2xl flex items-center justify-center shrink-0 ${
            isDinner ? "bg-indigo-500/20 text-indigo-300" : "bg-terracotta/10 text-terracotta"
          }`}
        >
          <BellRing className="w-5 h-5" />
        </div>
        <div className="min-w-0">
          <div className="text-sm font-bold truncate">Nhận nhắc bữa 9h30 &amp; 15h30</div>
          <div className={`text-xs ${isDinner ? "text-indigo-200/70" : "text-ink/60"}`}>
            {statusMsg || "Báo khi có thực đơn chốt mỗi ngày"}
          </div>
        </div>
      </div>
      <div className="flex items-center gap-1.5 shrink-0">
        <button
          type="button"
          disabled={busy}
          onClick={() => void handleEnablePush()}
          className={`px-3.5 py-2 rounded-2xl text-white text-xs font-bold active:scale-95 transition ${
            isDinner ? "bg-[#6C5CE7]" : "bg-terracotta"
          }`}
        >
          {busy ? "Đang bật..." : "Bật ngay"}
        </button>
        <button
          type="button"
          onClick={handleDismiss}
          aria-label="Ẩn"
          className={`p-1.5 ${isDinner ? "text-indigo-200/50" : "text-ink/40"}`}
        >
          <X className="w-4 h-4" />
        </button>
      </div>
    </div>
  );
}
