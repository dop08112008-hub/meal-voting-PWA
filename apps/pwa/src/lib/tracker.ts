import { API_BASE_URL } from "./api";
import {
  getFamilyToken,
  getHouseholdId,
  getOrCreateSessionId,
  getSelectedMember,
} from "./storage";

export type TouchEventType =
  | "app_open"
  | "push_click"
  | "checkin_submit"
  | "menu_impression"
  | "card_dwell"
  | "card_swipe"
  | "scroll_depth"
  | "menu_tap"
  | "vote_cast"
  | "vote_change"
  | "wheel_spin"
  | "wheel_accept"
  | "cook_confirm_suggestion"
  | "cook_override_menu"
  | "cook_announce_menu"
  | "cook_open_voting"
  | "cook_assign";

interface QueuedEvent {
  event_id: string;
  household_id: string;
  member_id: string | null;
  session_id: string;
  meal_session_id: string | null;
  event_type: TouchEventType;
  device_os: "ios" | "android" | "other";
  model_variant: string;
  schema_version: string;
  client_ts: string;
  payload: Record<string, unknown>;
}

export function detectDeviceOs(): "ios" | "android" | "other" {
  const ua = navigator.userAgent.toLowerCase();
  if (/iphone|ipad|ipod/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1)) {
    return "ios";
  }
  if (/android/.test(ua)) {
    return "android";
  }
  return "other";
}

function makeUuid(): string {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return `ev-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

class MobileEventTracker {
  private queue: QueuedEvent[] = [];
  private timer: number | null = null;
  private initialized = false;

  init() {
    if (this.initialized) return;
    this.initialized = true;
    this.timer = window.setInterval(() => {
      void this.flush();
    }, 5000);

    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "hidden") {
        void this.flush(true);
      }
    });
  }

  track(
    eventType: TouchEventType,
    payload: Record<string, unknown> = {},
    options: { mealSessionId?: string | null; modelVariant?: string } = {}
  ) {
    this.init();
    const member = getSelectedMember();
    this.queue.push({
      event_id: makeUuid(),
      household_id: getHouseholdId(),
      member_id: member ? member.id : null,
      session_id: getOrCreateSessionId(),
      meal_session_id: options.mealSessionId ?? null,
      event_type: eventType,
      device_os: detectDeviceOs(),
      model_variant: options.modelVariant ?? "champion_v1",
      schema_version: "1.0",
      client_ts: new Date().toISOString(),
      payload,
    });

    if (this.queue.length >= 12) {
      void this.flush();
    }
  }

  async flush(useKeepalive = false): Promise<void> {
    if (this.queue.length === 0) return;
    const token = getFamilyToken();
    if (!token) return;

    const batch = this.queue.splice(0, 50);
    try {
      await fetch(`${API_BASE_URL}/api/v1/events/batch`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Family-Token": token,
        },
        body: JSON.stringify({ events: batch }),
        keepalive: useKeepalive,
      });
    } catch {
      // Re-queue on transient failure (cap buffer to avoid unbounded growth)
      this.queue = [...batch, ...this.queue].slice(-100);
    }
  }

  destroy() {
    if (this.timer !== null) {
      clearInterval(this.timer);
      this.timer = null;
    }
  }
}

export const tracker = new MobileEventTracker();
