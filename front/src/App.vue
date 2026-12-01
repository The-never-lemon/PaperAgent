<!-- 文件作用：作为前端外壳，管理左侧会话栏、页面路由、全局提示和启动数据。 -->

<script setup lang="ts">
import { AlertCircle, LoaderCircle, Menu } from "lucide-vue-next";
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { RouterView, useRoute, useRouter } from "vue-router";

import { createSession, deleteSession, listSessions } from "./api/sessions";
import { fetchTopicSuggestions, type TopicSuggestion } from "./api/topics";
import AppSidebar from "./components/AppSidebar.vue";
import ToastStack from "./components/ToastStack.vue";
import { pushToast } from "./stores/notifications";
import type { SessionSummary } from "./types/sessions";

const route = useRoute();
const router = useRouter();

const sidebarCollapsed = ref(localStorage.getItem("pa.sidebar.collapsed") === "1");
// 中文说明：手机上导航改成可以关闭的侧栏，不占用聊天宽度；桌面的收起习惯单独保留。
const mobileQuery = window.matchMedia("(max-width: 720px)");
const mobileViewport = ref(mobileQuery.matches);
const mobileNavOpen = ref(false);
const menuButton = ref<HTMLButtonElement | null>(null);

function updateMobileViewport(event: MediaQueryListEvent) {
  mobileViewport.value = event.matches;
  mobileNavOpen.value = false;
}

/** 中文说明：打开导航后把键盘光标移入侧栏，关闭后还给菜单按钮。 */
async function toggleMobileNav() {
  mobileNavOpen.value = !mobileNavOpen.value;
  await nextTick();
  if (mobileNavOpen.value) {
    // 中文说明：等侧栏从隐藏变为可见后再聚焦，浏览器会忽略对隐藏按钮的聚焦请求。
    requestAnimationFrame(() => document.querySelector<HTMLButtonElement>("#workspace-navigation button")?.focus());
  } else {
    menuButton.value?.focus();
  }
}

function closeMobileNav() {
  if (mobileNavOpen.value) {
    mobileNavOpen.value = false;
    menuButton.value?.focus();
  }
}

/** 中文说明：手机导航打开时，Tab 只在导航内移动，避免光标跑到被遮住的页面。 */
function handleNavKeydown(event: KeyboardEvent) {
  if (!mobileViewport.value || !mobileNavOpen.value || event.key !== "Tab") return;
  const items = (event.currentTarget as HTMLElement).querySelectorAll<HTMLElement>("button:not(:disabled), a, [tabindex='0']");
  const first = items[0];
  const last = items[items.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last?.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first?.focus();
  }
}

watch(() => route.name, closeMobileNav);
const sessions = ref<SessionSummary[]>([]);
const sessionsLoading = ref(false);
const creatingSession = ref(false);
const selectedSessionKey = ref("");
const pendingRemovalSession = ref<SessionSummary | null>(null);
const deletingSession = ref(false);
const suggestedTopics = ref<TopicSuggestion[]>([]);
let topicsTimer = 0;
let appDisposed = false;

/** 中文说明：页面只读取推荐。启动提炼尚未完成时再读一次，这些查询不会调用模型。 */
async function loadTopicSuggestions() {
  try {
    const payload = await fetchTopicSuggestions();
    if (appDisposed) return;
    suggestedTopics.value = payload.topics;
    if (payload.status === "loading") {
      topicsTimer = window.setTimeout(loadTopicSuggestions, 2000);
    }
  } catch {
    // 中文说明：推荐接口暂时不可用时保留默认示例，不弹提示打断用户。
  }
}

const workspaceBindings = computed(() => ({
  sessions: sessions.value,
  selectedKey: selectedSessionKey.value,
  creatingSession: creatingSession.value,
  suggestedTopics: suggestedTopics.value,
  "onUpdate:selectedKey": selectSession,
  onRefreshSessions: handleRefreshSessions,
}));

watch(sidebarCollapsed, (value) => {
  localStorage.setItem("pa.sidebar.collapsed", value ? "1" : "0");
});

onMounted(async () => {
  mobileQuery.addEventListener("change", updateMobileViewport);
  void loadTopicSuggestions();
  await refreshSessions(true);
});

onBeforeUnmount(() => {
  mobileQuery.removeEventListener("change", updateMobileViewport);
  appDisposed = true;
  window.clearTimeout(topicsTimer);
});

/**
 * 中文注释：从后端重新读取历史会话列表。
 * 第一次进入页面时会自动选中最新会话；后续刷新时尽量保持用户当前正在看的会话不变。
 */
async function refreshSessions(shouldPickFirst = false) {
  // 中文注释：只有第一次还没有任何会话时才显示「正在加载历史」。
  // 发送消息、工具调用后也会刷新列表；如果这时把整栏换成转圈，
  // 看起来就像聊天区被强制刷新了一遍。
  const showLoading = sessions.value.length === 0;
  if (showLoading) {
    sessionsLoading.value = true;
  }
  try {
    const payload = await listSessions();
    sessions.value = payload.sessions;

    const stillExists = payload.sessions.some((session) => session.key === selectedSessionKey.value);
    if (!stillExists) {
      selectedSessionKey.value = shouldPickFirst && payload.sessions.length > 0 ? payload.sessions[0].key : "";
    } else if (!selectedSessionKey.value && shouldPickFirst && payload.sessions.length > 0) {
      selectedSessionKey.value = payload.sessions[0].key;
    }
  } catch (error) {
    handleError(error, "加载历史会话失败");
  } finally {
    if (showLoading) {
      sessionsLoading.value = false;
    }
  }
}

/** 中文注释：点击左侧栏的新建按钮时，先创建一条空会话，再让中间工作台切到这条会话。 */
async function createNewSession() {
  if (creatingSession.value) {
    return;
  }

  closeMobileNav();

  creatingSession.value = true;
  try {
    const payload = await createSession();
    sessions.value = [payload.session, ...sessions.value.filter((session) => session.key !== payload.session.key)];
    selectedSessionKey.value = payload.session.key;
    await ensureSessionsRoute();
  } catch (error) {
    handleError(error, "创建会话失败");
  } finally {
    creatingSession.value = false;
  }
}

/** 中文注释：用户在左侧历史里点某条记录时，记录 key，并确保右侧显示会话工作台页面。 */
async function selectSession(sessionKey: string) {
  closeMobileNav();
  if (!sessionKey) {
    selectedSessionKey.value = "";
    return;
  }

  selectedSessionKey.value = sessionKey;
  await ensureSessionsRoute();
}

/** 中文注释：点击左侧删除按钮时先记住用户选中的会话，弹出确认框后不立刻删，避免误点导致记录丢失。 */
function requestSessionRemoval(sessionKey: string) {
  if (deletingSession.value) {
    return;
  }

  pendingRemovalSession.value = sessions.value.find((session) => session.key === sessionKey) ?? null;
}

/** 中文注释：取消操作只关闭确认框，不会向后端发送任何删除请求。 */
function cancelSessionRemoval() {
  if (!deletingSession.value) {
    pendingRemovalSession.value = null;
  }
}

/** 中文注释：用户在确认框中再次点“删除”后，才真正删除会话；删掉当前会话时仍按原规则切到下一条。 */
async function confirmSessionRemoval() {
  const session = pendingRemovalSession.value;
  if (!session || deletingSession.value) {
    return;
  }

  const sessionKey = session.key;
  const removedIndex = sessions.value.findIndex((session) => session.key === sessionKey);
  const wasSelected = selectedSessionKey.value === sessionKey;

  deletingSession.value = true;
  try {
    await deleteSession(sessionKey);
    const nextSessions = sessions.value.filter((session) => session.key !== sessionKey);
    sessions.value = nextSessions;

    if (wasSelected) {
      const fallback = nextSessions[removedIndex] ?? nextSessions[removedIndex - 1] ?? nextSessions[0];
      selectedSessionKey.value = fallback?.key ?? "";
    }

    pushToast({
      tone: "success",
      title: "会话已删除",
      description: "左侧历史记录已同步更新。",
    });
    pendingRemovalSession.value = null;
  } catch (error) {
    handleError(error, "删除会话失败");
  } finally {
    deletingSession.value = false;
  }
}

/** 中文注释：工作台执行开始或结束后会通知这里刷新，让左侧历史里的状态和摘要保持最新。 */
async function handleRefreshSessions() {
  await refreshSessions(false);
}

/** 中文注释：历史会话在任何页面都能点；如果当前在设置页，就先跳回会话页。 */
async function ensureSessionsRoute() {
  if (route.name !== "sessions") {
    await router.push({ name: "sessions" });
  }
}

/** 中文注释：把接口错误统一显示成右上角提示，避免页面静默失败。 */
function handleError(error: unknown, title: string) {
  const description = error instanceof Error ? error.message : "未知错误";
  pushToast({
    tone: "error",
    title,
    description,
  });
}
</script>

<template>
  <div class="app-shell" :data-collapsed="sidebarCollapsed" :data-mobile-nav="mobileNavOpen" @keydown.esc="closeMobileNav">
    <header class="mobile-app-bar">
      <button ref="menuButton" class="icon-button" type="button" aria-label="打开研究导航" aria-controls="workspace-navigation" :aria-expanded="mobileNavOpen" @click="toggleMobileNav">
        <Menu :size="20" />
      </button>
      <img src="/logo.svg?v=2" alt="" width="26" height="26" />
      <strong>PaperAgent</strong>
      <span>{{ route.name === 'settings' ? '系统设置' : '研究工作台' }}</span>
    </header>
    <button v-if="mobileNavOpen" class="mobile-nav-backdrop" type="button" aria-label="关闭研究导航" tabindex="-1" @click="closeMobileNav"></button>
    <AppSidebar
      :collapsed="sidebarCollapsed && !mobileViewport"
      :inert="mobileViewport && !mobileNavOpen ? true : undefined"
      :sessions="sessions"
      :selected-key="selectedSessionKey"
      :loading-sessions="sessionsLoading"
      :creating-session="creatingSession"
      @toggle="mobileViewport ? closeMobileNav() : sidebarCollapsed = !sidebarCollapsed"
      @keydown="handleNavKeydown"
      @create-session="createNewSession"
      @select-session="selectSession"
      @remove-session="requestSessionRemoval"
    />
    <main id="main-content" class="app-main" :inert="mobileViewport && mobileNavOpen ? true : undefined">
      <RouterView v-slot="{ Component }">
        <component
          :is="Component"
          v-bind="route.name === 'sessions' ? workspaceBindings : {}"
        />
      </RouterView>
    </main>
    <ToastStack />
    <Teleport to="body">
      <div
        v-if="pendingRemovalSession"
        class="session-delete-dialog-backdrop"
        @click.self="cancelSessionRemoval"
      >
        <section
          class="session-delete-dialog"
          role="alertdialog"
          aria-modal="true"
          aria-labelledby="session-delete-dialog-title"
          aria-describedby="session-delete-dialog-description"
        >
          <div class="session-delete-dialog-copy">
            <span class="session-delete-dialog-icon" aria-hidden="true"><AlertCircle :size="20" /></span>
            <div>
              <h2 id="session-delete-dialog-title">确定删除对话？</h2>
              <p id="session-delete-dialog-description">删除后，聊天记录将不可恢复。</p>
            </div>
          </div>
          <div class="session-delete-dialog-actions">
            <button class="session-delete-dialog-cancel" type="button" :disabled="deletingSession" @click="cancelSessionRemoval">
              取消
            </button>
            <button class="session-delete-dialog-confirm" type="button" :disabled="deletingSession" @click="confirmSessionRemoval">
              <LoaderCircle v-if="deletingSession" class="spinning" :size="16" />
              <span>{{ deletingSession ? "删除中" : "删除" }}</span>
            </button>
          </div>
        </section>
      </div>
    </Teleport>
  </div>
</template>
