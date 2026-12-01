/** 文件作用：统一设置页和后端的个人记忆字段，封装保存与删除请求。 */

export type PreferenceInput =
  | { kind: "preference"; key: "response_language"; value: "zh" | "en" }
  | { kind: "preference"; key: "prefer_open_access"; value: boolean };

export type ResearchTopicInput = {
  kind: "research_topic";
  name: string;
  aliases: string[];
  note: string;
};

export type PersonalMemoryInput = PreferenceInput | ResearchTopicInput;
export type PersonalMemoryItem = PersonalMemoryInput & { id: string };
export type PersonalMemorySnapshot = { enabled: boolean; items: PersonalMemoryItem[] };

export class PersonalMemoryError extends Error {
  constructor(message: string, readonly field = "") {
    super(message);
  }
}

const basePath = "/api/personal-memory";
const fieldMessages: Record<string, string> = {
  name: "请输入 1 到 80 字的主题名称。",
  aliases: "最多填写 5 个别名，每个别名最多 40 字。",
  note: "研究备注最多 160 字。",
  value: "请选择可用的偏好。",
};

async function request<T>(path: string, method = "GET", payload?: object): Promise<T> {
  const response = await fetch(basePath + path, {
    method,
    cache: "no-store",
    headers: payload ? { "Content-Type": "application/json" } : undefined,
    body: payload ? JSON.stringify(payload) : undefined,
  });
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (response.ok && data !== null) return data as T;

  // 后端会给出冲突字段或表单校验位置。界面用它把提示放到对应输入框旁边。
  const detail = data?.detail;
  if (Array.isArray(detail)) {
    const field = detail[0]?.loc?.find((part: string) => Object.prototype.hasOwnProperty.call(fieldMessages, part)) ?? "";
    throw new PersonalMemoryError(fieldMessages[field] ?? "请检查填写内容。", field);
  }
  if (typeof detail === "string") throw new PersonalMemoryError(detail);
  throw new PersonalMemoryError(detail?.message ?? "无法完成请求，请重试。", detail?.field);
}

export function getPersonalMemory() {
  return request<PersonalMemorySnapshot>("");
}

export function setPersonalMemoryEnabled(enabled: boolean) {
  return request<{ enabled: boolean }>("/settings", "PATCH", { enabled });
}

export function savePersonalMemoryItem(payload: PersonalMemoryInput, id?: string) {
  return id
    ? request<PersonalMemoryItem>(`/items/${encodeURIComponent(id)}`, "PATCH", payload)
    : request<PersonalMemoryItem>("/items", "POST", payload);
}

export function deletePersonalMemoryItem(id: string) {
  return request<void>(`/items/${encodeURIComponent(id)}`, "DELETE");
}
