<!-- 文件作用：在系统设置页编辑长期偏好、研究主题和使用开关。 -->
<script setup lang="ts">
import { nextTick, onMounted, reactive, ref, computed } from "vue";
import {
  deletePersonalMemoryItem,
  getPersonalMemory,
  PersonalMemoryError,
  savePersonalMemoryItem,
  setPersonalMemoryEnabled,
  type PersonalMemoryItem,
  type PersonalMemorySnapshot,
  type PreferenceInput,
  type ResearchTopicInput,
} from "../../api/personal-memory";
import { pushToast } from "../../stores/notifications";

type PreferenceKey = PreferenceInput["key"];
type SavedTopic = ResearchTopicInput & { id: string };

const controls = [
  {
    key: "response_language",
    label: "回复语言",
    options: [["", "跟随对话"], ["zh", "中文"], ["en", "英文"]],
  },
  {
    key: "prefer_open_access",
    label: "开放获取论文",
    options: [["", "沿用当前排序"], ["true", "优先展示"], ["false", "不设优先"]],
  },
] as const;

const snapshot = ref<PersonalMemorySnapshot | null>(null);
const loading = ref(true);
const busy = ref(false);
const actionError = ref("");
const preferenceErrors = reactive<Partial<Record<PreferenceKey, string>>>({});
const preferenceDraft = reactive<Record<PreferenceKey, string>>({
  response_language: "",
  prefer_open_access: "",
});
const topicName = ref<HTMLInputElement | null>(null);
const topicDraft = reactive({ name: "", aliases: "", note: "" });
// null 表示未打开编辑框，空字符串表示新增，有编号表示编辑原条目。
const editingTopicId = ref<string | null>(null);
const topicError = ref<PersonalMemoryError | null>(null);
const topics = computed(() =>
  snapshot.value?.items.filter((item): item is SavedTopic => item.kind === "research_topic") ?? [],
);

function savedPreference(key: PreferenceKey) {
  return snapshot.value?.items.find(
    (item): item is PreferenceInput & { id: string } => item.kind === "preference" && item.key === key,
  );
}

function savedPreferenceValue(key: PreferenceKey) {
  const item = savedPreference(key);
  return item ? String(item.value) : "";
}

async function loadMemory() {
  loading.value = true;
  actionError.value = "";
  try {
    snapshot.value = await getPersonalMemory();
    for (const { key } of controls) preferenceDraft[key] = savedPreferenceValue(key);
  } catch {
    actionError.value = "无法读取个人记忆，请重试。";
  } finally {
    loading.value = false;
  }
}

function applyItem(saved: PersonalMemoryItem) {
  if (snapshot.value) {
    snapshot.value.items = [saved, ...snapshot.value.items.filter((item) => item.id !== saved.id)];
  }
}

async function toggleMemory() {
  const state = snapshot.value;
  if (!state || busy.value) return;
  busy.value = true;
  actionError.value = "";
  try {
    // 只有后端保存成功才改变开关，失败时界面仍显示真实状态。
    state.enabled = (await setPersonalMemoryEnabled(!state.enabled)).enabled;
  } catch (error) {
    actionError.value = error instanceof Error ? error.message : "无法更新使用设置。";
  } finally {
    busy.value = false;
  }
}

async function savePreference(key: PreferenceKey) {
  const state = snapshot.value;
  if (!state || busy.value) return;
  busy.value = true;
  preferenceErrors[key] = "";
  const previous = savedPreference(key);
  const value = preferenceDraft[key];
  try {
    if (!value) {
      // 选回默认值就是清除这一条偏好。其他偏好和主题不受影响。
      if (previous) {
        await deletePersonalMemoryItem(previous.id);
        state.items = state.items.filter((item) => item.id !== previous.id);
      }
    } else {
      const payload: PreferenceInput = key === "response_language"
        ? { kind: "preference", key, value: value === "zh" ? "zh" : "en" }
        : { kind: "preference", key, value: value === "true" };
      applyItem(await savePersonalMemoryItem(payload, previous?.id));
    }
    pushToast({ tone: "success", title: "偏好已保存" });
  } catch (error) {
    preferenceErrors[key] = error instanceof Error ? error.message : "无法保存偏好。";
  } finally {
    busy.value = false;
  }
}

function editTopic(topic?: SavedTopic) {
  topicDraft.name = topic?.name ?? "";
  topicDraft.aliases = topic?.aliases.join("\n") ?? "";
  topicDraft.note = topic?.note ?? "";
  topicError.value = null;
  editingTopicId.value = topic?.id ?? "";
  void nextTick(() => topicName.value?.focus());
}

async function saveTopic() {
  if (busy.value || editingTopicId.value === null) return;
  busy.value = true;
  topicError.value = null;
  try {
    const saved = await savePersonalMemoryItem({
      kind: "research_topic",
      name: topicDraft.name.trim(),
      aliases: topicDraft.aliases.split(/\r?\n/).map((alias) => alias.trim()).filter(Boolean),
      note: topicDraft.note.trim(),
    }, editingTopicId.value || undefined);
    applyItem(saved);
    editingTopicId.value = null;
    pushToast({ tone: "success", title: "研究主题已保存" });
  } catch (error) {
    // 保留原来填写的内容，方便按字段提示修改后重试。
    topicError.value = error instanceof PersonalMemoryError
      ? error
      : new PersonalMemoryError("无法保存研究主题，请重试。");
  } finally {
    busy.value = false;
  }
}

async function deleteTopic(topic: SavedTopic) {
  const state = snapshot.value;
  if (!state || busy.value || !window.confirm(`删除研究主题“${topic.name}”？`)) return;
  busy.value = true;
  actionError.value = "";
  try {
    await deletePersonalMemoryItem(topic.id);
    state.items = state.items.filter((item) => item.id !== topic.id);
    if (editingTopicId.value === topic.id) editingTopicId.value = null;
    pushToast({ tone: "success", title: "研究主题已删除" });
  } catch (error) {
    actionError.value = error instanceof Error ? error.message : "无法删除研究主题。";
  } finally {
    busy.value = false;
  }
}

onMounted(loadMemory);
</script>

<template>
  <section id="personal-memory" class="panel-section" aria-labelledby="personal-memory-title">
    <div class="section-heading">
      <div>
        <h2 id="personal-memory-title">个人记忆</h2>
        <p>保存你希望在新对话中复用的偏好和研究主题。</p>
      </div>
      <button
        v-if="snapshot"
        type="button"
        class="button secondary memory-toggle"
        role="switch"
        aria-label="在对话中使用个人记忆"
        :aria-checked="snapshot.enabled"
        :disabled="busy"
        @click="toggleMemory"
      >
        <span class="memory-toggle-mark" aria-hidden="true"></span>
        {{ snapshot.enabled ? "对话记忆已开启" : "对话记忆已关闭" }}
      </button>
    </div>
    <p class="memory-muted">条目保存在本机。开启后，相关记忆会随请求发送给已配置的模型服务。</p>
    <p v-if="actionError" class="memory-error" role="alert">{{ actionError }}</p>
    <p v-if="loading" class="memory-muted" role="status">正在读取个人记忆…</p>
    <button v-else-if="!snapshot" type="button" class="button secondary" @click="loadMemory">重新读取</button>

    <template v-else>
      <div class="memory-group">
        <h3>长期偏好</h3>
        <div class="memory-preferences">
          <form v-for="control in controls" :key="control.key" @submit.prevent="savePreference(control.key)">
            <div class="field-group">
              <label :for="`memory-${control.key}`">{{ control.label }}</label>
              <div class="memory-input-actions">
                <select
                  :id="`memory-${control.key}`"
                  v-model="preferenceDraft[control.key]"
                  class="field"
                  :disabled="busy"
                  :aria-invalid="Boolean(preferenceErrors[control.key])"
                  :aria-describedby="preferenceErrors[control.key] ? `memory-error-${control.key}` : undefined"
                >
                  <option v-for="[value, label] in control.options" :key="value" :value="value">{{ label }}</option>
                </select>
                <button class="button secondary" type="submit" :aria-label="`保存${control.label}`" :disabled="busy || preferenceDraft[control.key] === savedPreferenceValue(control.key)">保存</button>
              </div>
            </div>
            <p v-if="preferenceErrors[control.key]" :id="`memory-error-${control.key}`" class="memory-error" role="alert">{{ preferenceErrors[control.key] }}</p>
          </form>
        </div>
      </div>

      <div class="memory-group">
        <div class="memory-row">
          <h3>研究主题</h3>
          <button class="button secondary" type="button" :disabled="busy || editingTopicId !== null" @click="editTopic()">新增主题</button>
        </div>
        <form v-if="editingTopicId !== null" class="editor-card memory-editor" @submit.prevent="saveTopic">
          <h4>{{ editingTopicId ? "编辑主题" : "新增主题" }}</h4>
          <label class="field-group">
            <span>主题名称</span>
            <input ref="topicName" v-model="topicDraft.name" class="field" maxlength="80" required :disabled="busy" :aria-invalid="topicError?.field === 'name'" :aria-describedby="topicError?.field === 'name' ? 'memory-topic-error' : undefined" />
          </label>
          <label class="field-group">
            <span>中英文别名（每行一个，最多 5 个）</span>
            <textarea v-model="topicDraft.aliases" class="field memory-aliases" rows="2" :disabled="busy" :aria-invalid="topicError?.field === 'aliases'" :aria-describedby="topicError?.field === 'aliases' ? 'memory-topic-error' : undefined"></textarea>
          </label>
          <label class="field-group">
            <span>研究备注</span>
            <input v-model="topicDraft.note" class="field" maxlength="160" :disabled="busy" :aria-invalid="topicError?.field === 'note'" :aria-describedby="topicError?.field === 'note' ? 'memory-topic-error' : undefined" />
          </label>
          <p v-if="topicError" id="memory-topic-error" class="memory-error" role="alert">{{ topicError.message }}</p>
          <div class="memory-input-actions">
            <button class="button primary" type="submit" :disabled="busy">保存主题</button>
            <button class="button secondary" type="button" :disabled="busy" @click="editingTopicId = null">取消</button>
          </div>
        </form>
        <ul v-if="topics.length" class="memory-topics">
          <li v-for="topic in topics" :key="topic.id" class="memory-row">
            <div class="memory-topic-copy">
              <strong>{{ topic.name }}</strong>
              <p v-if="topic.aliases.length" class="memory-muted">{{ topic.aliases.join("、") }}</p>
              <p v-if="topic.note">{{ topic.note }}</p>
            </div>
            <div class="memory-input-actions">
              <button class="button secondary" type="button" :aria-label="`编辑 ${topic.name}`" :disabled="busy || editingTopicId !== null" @click="editTopic(topic)">编辑</button>
              <button class="button secondary" type="button" :aria-label="`删除 ${topic.name}`" :disabled="busy" @click="deleteTopic(topic)">删除</button>
            </div>
          </li>
        </ul>
        <p v-else-if="editingTopicId === null" class="memory-muted">还没有保存研究主题。可从你正在关注的方向开始。</p>
      </div>
    </template>
  </section>
</template>

<style scoped>
.memory-group {
  margin-top: 18px;
  padding-top: 15px;
  border-top: 1px solid var(--line);
}
.memory-group h3, .memory-editor h4 { margin: 0; }
.memory-row, .memory-input-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.memory-row { justify-content: space-between; }
.memory-preferences {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 250px), 1fr));
  gap: 12px;
  margin-top: 10px;
}
.memory-preferences label { color: var(--ink-2); font-size: var(--fs-meta); }
.memory-input-actions select { flex: 1 1 130px; min-width: 0; }
.memory-editor { display: grid; gap: 10px; }
.memory-aliases { resize: vertical; }
.memory-topics { margin: 0; padding: 0; list-style: none; }
.memory-topics li { padding: 10px 0; border-bottom: 1px solid var(--line); }
.memory-topic-copy { min-width: 0; overflow-wrap: anywhere; }
.memory-topic-copy p { margin: 3px 0 0; }
.memory-muted, .memory-error { margin: 6px 0; font-size: var(--fs-small); }
.memory-muted { color: var(--ink-2); }
.memory-error { color: var(--danger-ink); }
.memory-toggle-mark {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--ink-3);
}
.memory-toggle[aria-checked="true"] .memory-toggle-mark { background: var(--accent); }
</style>
