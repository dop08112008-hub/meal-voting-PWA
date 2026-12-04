import type { Dish, MealHistoryItem, MealSession, Member } from "../types";
import { getFamilyToken } from "./storage";

const configuredApiUrl = (import.meta.env.VITE_API_BASE_URL as string | undefined)
  ?.trim()
  .replace(/\/+$/, "");

export const API_BASE_URL = configuredApiUrl
  ? configuredApiUrl
  : import.meta.env.DEV
    ? ""
    : "http://localhost:8000";

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getFamilyToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["X-Family-Token"] = token;
  }

  let resp: Response;
  try {
    resp = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers,
    });
  } catch {
    const target = API_BASE_URL || "http://127.0.0.1:8000";
    throw new Error(
      `Không kết nối được server (${target}). Kiểm tra backend đang chạy, biến VITE_API_BASE_URL hoặc CORS_ORIGINS.`
    );
  }

  if (!resp.ok) {
    let msg = `Lỗi ${resp.status}`;
    let hasDetail = false;
    try {
      const data = await resp.json();
      if (data?.detail) {
        msg = String(data.detail);
        hasDetail = true;
      }
    } catch {
      // ignore non-json error body
    }
    if (!hasDetail && resp.status >= 500) {
      msg =
        "Không kết nối được Backend FastAPI (cổng 8000). Hãy bật backend bằng scripts\\start-local.ps1 hoặc uvicorn cổng 8000.";
    }
    throw new Error(msg);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  verifyPin(pin: string) {
    return request<{ household_id: string; token: string; members: Member[] }>(
      "/api/v1/auth/verify-pin",
      {
        method: "POST",
        body: JSON.stringify({ pin }),
      }
    );
  },

  getMembers() {
    return request<{ members: Member[] }>("/api/v1/members");
  },

  createMember(payload: { name: string; role_label: string; avatar_emoji: string }) {
    return request<Member>("/api/v1/members", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getCurrentMeal(slot?: "lunch" | "dinner") {
    const query = slot ? `?slot=${slot}` : "";
    return request<MealSession>(`/api/v1/meals/current${query}`);
  },

  getMealHistory(limit = 14) {
    return request<{ history: MealHistoryItem[] }>(`/api/v1/meals/history?limit=${limit}`);
  },

  submitCheckin(
    sessionId: string,
    payload: { member_id: string; status: "eating" | "not_eating" | "late"; eta_time?: string }
  ) {
    return request<MealSession>(`/api/v1/meals/${sessionId}/checkin`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  submitVote(
    sessionId: string,
    payload: { member_id: string; menu_id: string; menu_title?: string; dish_ids?: string[] }
  ) {
    return request<MealSession & { vote_meta?: { prev_menu_id?: string | null } }>(
      `/api/v1/meals/${sessionId}/vote`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },

  proposeMenu(
    sessionId: string,
    payload: { member_id: string; title?: string; dish_ids: string[]; auto_vote?: boolean }
  ) {
    return request<{ meal: MealSession }>(`/api/v1/meals/${sessionId}/propose`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  spinWheel(sessionId: string, payload: { member_id: string; exclude_dish_ids?: string[] }) {
    return request<{
      result: {
        menu_id: string;
        title: string;
        menu_type: "combo" | "single";
        dishes: Dish[];
        dish_ids: string[];
        prep_minutes: number;
        reason: string;
      };
    }>(`/api/v1/meals/${sessionId}/spin-wheel`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  assignCook(
    sessionId: string,
    payload: { cook_member_id: string; set_as_default?: boolean }
  ) {
    return request<MealSession>(`/api/v1/meals/${sessionId}/assign-cook`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  setVotingEnabled(sessionId: string, payload: { member_id: string; enabled: boolean }) {
    return request<MealSession>(`/api/v1/meals/${sessionId}/voting`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  confirmMeal(
    sessionId: string,
    payload: {
      member_id: string;
      mode: "accepted_suggestion" | "cook_override" | "cook_announced";
      menu_id?: string;
      custom_title?: string;
      dish_ids?: string[];
    }
  ) {
    return request<MealSession>(`/api/v1/meals/${sessionId}/confirm`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getDishes(category?: string, q?: string) {
    const params = new URLSearchParams();
    if (category) params.set("category", category);
    if (q) params.set("q", q);
    const qs = params.toString();
    return request<{ dishes: Dish[]; total: number }>(`/api/v1/dishes${qs ? `?${qs}` : ""}`);
  },

  createDish(payload: {
    name: string;
    category: "man" | "canh" | "xao" | "don";
    tags: string[];
    prep_minutes: number;
    is_vegetarian: boolean;
    spicy_level: number;
    description: string;
    created_by_member_id?: string;
  }) {
    return request<Dish>("/api/v1/dishes", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getVapidPublicKey() {
    return request<{ public_key: string }>("/api/v1/push/vapid-public-key");
  },

  subscribePush(payload: {
    member_id: string;
    endpoint: string;
    keys: { p256dh: string; auth: string };
    device_os: "ios" | "android" | "other";
    user_agent: string;
  }) {
    return request<{ status: string }>("/api/v1/push/subscribe", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  unsubscribePush(endpoint: string) {
    return request<{ status: string }>("/api/v1/push/subscribe", {
      method: "DELETE",
      body: JSON.stringify({ endpoint }),
    });
  },

  testPush(memberId?: string) {
    return request<{ status: string; push_stats: { sent: number; failed: number } }>(
      "/api/v1/push/test",
      {
        method: "POST",
        body: JSON.stringify({ member_id: memberId ?? null }),
      }
    );
  },
};
