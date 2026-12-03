import type { Member } from "../types";

const KEYS = {
  FAMILY_TOKEN: "cooking_family_token",
  HOUSEHOLD_ID: "cooking_household_id",
  MEMBER: "cooking_selected_member",
  SESSION_ID: "cooking_touch_session_id",
  PUSH_DISMISSED: "cooking_push_banner_dismissed",
};

export function getFamilyToken(): string | null {
  return localStorage.getItem(KEYS.FAMILY_TOKEN);
}

export function setFamilyAuth(token: string, householdId: string): void {
  localStorage.setItem(KEYS.FAMILY_TOKEN, token);
  localStorage.setItem(KEYS.HOUSEHOLD_ID, householdId);
}

export function clearFamilyAuth(): void {
  localStorage.removeItem(KEYS.FAMILY_TOKEN);
  localStorage.removeItem(KEYS.HOUSEHOLD_ID);
  localStorage.removeItem(KEYS.MEMBER);
}

export function getHouseholdId(): string {
  return localStorage.getItem(KEYS.HOUSEHOLD_ID) || "family_main";
}

export function getSelectedMember(): Member | null {
  const raw = localStorage.getItem(KEYS.MEMBER);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as Member;
  } catch {
    return null;
  }
}

export function setSelectedMember(member: Member | null): void {
  if (!member) {
    localStorage.removeItem(KEYS.MEMBER);
    return;
  }
  localStorage.setItem(KEYS.MEMBER, JSON.stringify(member));
}

export function getOrCreateSessionId(): string {
  let sid = sessionStorage.getItem(KEYS.SESSION_ID);
  if (!sid) {
    sid =
      typeof crypto !== "undefined" && crypto.randomUUID
        ? crypto.randomUUID()
        : `sess-${Date.now()}-${Math.random().toString(16).slice(2)}`;
    sessionStorage.setItem(KEYS.SESSION_ID, sid);
  }
  return sid;
}

export function isPushBannerDismissed(): boolean {
  return localStorage.getItem(KEYS.PUSH_DISMISSED) === "1";
}

export function dismissPushBanner(): void {
  localStorage.setItem(KEYS.PUSH_DISMISSED, "1");
}
