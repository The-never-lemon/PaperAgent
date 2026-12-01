/** 文件作用：读取应用启动时生成的研究主题，页面本身不触发模型调用。 */

export interface TopicSuggestion {
  title: string;
  hint: string;
  prompt: string;
}

export interface TopicSuggestionsPayload {
  status: "loading" | "ready";
  source: "default" | "history";
  topics: TopicSuggestion[];
  updated_at: string | null;
}

/** 中文说明：这是只读接口；生成尚未完成时，调用方可以稍后再读一次。 */
export async function fetchTopicSuggestions(): Promise<TopicSuggestionsPayload> {
  const response = await fetch("/api/topic-suggestions", { cache: "no-store" });
  if (!response.ok) throw new Error("暂时无法读取推荐主题");
  return response.json();
}
