import { api } from "./api";
import { detectDeviceOs } from "./tracker";

export function isIosDevice(): boolean {
  return detectDeviceOs() === "ios";
}

export function isStandalonePwa(): boolean {
  const nav = window.navigator as Navigator & { standalone?: boolean };
  return (
    window.matchMedia("(display-mode: standalone)").matches ||
    nav.standalone === true
  );
}

export function isIosNonStandalone(): boolean {
  return isIosDevice() && !isStandalonePwa();
}

export function isWebPushSupported(): boolean {
  return (
    "serviceWorker" in navigator &&
    "PushManager" in window &&
    "Notification" in window
  );
}

function urlBase64ToUint8Array(base64String: string): Uint8Array {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = window.atob(base64);
  const outputArray = new Uint8Array(rawData.length);
  for (let i = 0; i < rawData.length; ++i) {
    outputArray[i] = rawData.charCodeAt(i);
  }
  return outputArray;
}

export async function registerServiceWorker(): Promise<ServiceWorkerRegistration | null> {
  if (!("serviceWorker" in navigator)) return null;
  return navigator.serviceWorker.register("/sw.js");
}

export async function getCurrentPushSubscription(): Promise<PushSubscription | null> {
  if (!isWebPushSupported()) return null;
  const reg = await navigator.serviceWorker.ready;
  return reg.pushManager.getSubscription();
}

export async function enablePushForMember(memberId: string): Promise<PushSubscription> {
  if (!isWebPushSupported()) {
    throw new Error("Trình duyệt này chưa hỗ trợ thông báo Web Push.");
  }

  const permission = await Notification.requestPermission();
  if (permission !== "granted") {
    throw new Error("Bạn chưa cho phép nhận thông báo trên thiết bị.");
  }

  const reg = (await registerServiceWorker()) || (await navigator.serviceWorker.ready);
  await navigator.serviceWorker.ready;

  const { public_key } = await api.getVapidPublicKey();
  const appServerKey = urlBase64ToUint8Array(public_key);

  let subscription = await reg.pushManager.getSubscription();
  if (!subscription) {
    subscription = await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: appServerKey.buffer as ArrayBuffer,
    });
  }

  const subJson = subscription.toJSON();
  const keys = subJson.keys || {};
  if (!keys.p256dh || !keys.auth) {
    throw new Error("Không lấy được khóa bảo mật thông báo từ trình duyệt.");
  }

  await api.subscribePush({
    member_id: memberId,
    endpoint: subscription.endpoint,
    keys: {
      p256dh: keys.p256dh,
      auth: keys.auth,
    },
    device_os: detectDeviceOs(),
    user_agent: navigator.userAgent,
  });

  return subscription;
}

export async function disablePushNotifications(): Promise<void> {
  const sub = await getCurrentPushSubscription();
  if (sub) {
    try {
      await api.unsubscribePush(sub.endpoint);
    } finally {
      await sub.unsubscribe();
    }
  }
}
