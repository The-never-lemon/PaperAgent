<!-- 文件作用：显示左侧会话列表，并处理新建、切换、重命名和删除操作。 -->

<script setup lang="ts">
import {
  ChevronLeft,
  History,
  LoaderCircle,
  MessageSquareText,
  PanelsTopLeft,
  Plus,
  Trash2,
  Workflow,
} from "lucide-vue-next";
import { computed } from "vue";
import { RouterLink, useRoute } from "vue-router";

import type { SessionStatus, SessionSummary } from "../types/sessions";

const props = defineProps<{
  collapsed: boolean;
  sessions: SessionSummary[];
  selectedKey: string;
  loadingSessions: boolean;
  creatingSession: boolean;
}>();

const emit = defineEmits<{
  toggle: [];
  createSession: [];
  selectSession: [sessionKey: string];
  removeSession: [sessionKey: string];
}>();

const route = useRoute();

const groupedSessions = computed(() => {
  const groups = [
    { key: "today", label: "今天", sessions: [] as SessionSummary[] },
    { key: "week", label: "本周", sessions: [] as SessionSummary[] },
    { key: "earlier", label: "更早", sessions: [] as SessionSummary[] },
  ];

  for (const session of props.sessions) {
    const bucket = sessionBucket(session.updated_at);
    const group = groups.find((item) => item.key === bucket) ?? groups[2];
    group.sessions.push(session);
  }

  return groups.filter((group) => group.sessions.length > 0);
});

const compactSessions = computed(() => props.sessions.slice(0, 6));

/** 中文说明：历史摘要只用来快速辨认主题，去掉正文里的标题、加粗等标记，避免挤满符号。 */
function previewText(value: string) {
  return value.replace(/[#*_`]/g, "").replace(/\s+/g, " ").trim() || "等待输入主题";
}

/** 中文注释：把会话按更新时间分成几个简单区域，让历史列表更像“最近对话”，不会一长串看不清。 */
function sessionBucket(value: string) {
  const updatedAt = new Date(value);
  if (Number.isNaN(updatedAt.getTime())) {
    return "earlier";
  }

  const now = new Date();
  const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const updatedStart = new Date(updatedAt.getFullYear(), updatedAt.getMonth(), updatedAt.getDate()).getTime();
  const dayGap = Math.floor((todayStart - updatedStart) / 86_400_000);

  if (dayGap <= 0) {
    return "today";
  }
  if (dayGap < 7) {
    return "week";
  }
  return "earlier";
}

/** 中文注释：侧栏空间有限，所以时间只显示用户最容易理解的短格式。 */
function formatUpdatedAt(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "刚刚";
  }

  const now = new Date();
  const isToday = date.toDateString() === now.toDateString();
  if (isToday) {
    return new Intl.DateTimeFormat("zh-CN", {
      hour: "2-digit",
      minute: "2-digit",
    }).format(date);
  }

  return new Intl.DateTimeFormat("zh-CN", {
    month: "short",
    day: "numeric",
  }).format(date);
}

function statusLabel(status: SessionStatus) {
  if (status === "running") {
    return "运行中";
  }
  if (status === "cancel_requested") {
    return "正在停止";
  }
  if (status === "cancelled") {
    return "已停止";
  }
  if (status === "completed") {
    return "已完成";
  }
  if (status === "failed") {
    return "失败";
  }
  return "未开始";
}
</script>

<template>
  <aside id="workspace-navigation" class="sidebar" :data-collapsed="collapsed" aria-label="研究导航">
    <div class="sidebar-head">
      <div class="brand-lockup">
        <!-- 品牌 logo：同一个 SVG 文件也用作浏览器标签页图标（见 index.html） -->
        <img class="brand-mark" src="/logo.svg?v=2" alt="PaperAgent 标志" />
        <div v-if="!collapsed" class="brand-copy">
          <strong>PaperAgent</strong>
          <span class="eyebrow">论文调研工作台</span>
        </div>
      </div>
      <button
        class="icon-button"
        type="button"
        :aria-label="collapsed ? '展开导航' : '收起导航'"
        @click="emit('toggle')"
      >
        <ChevronLeft :size="16" :class="{ rotated: collapsed }" />
      </button>
    </div>

    <!-- 中文说明：新建调研是最常用的入口，直接显示文字，不再藏在历史旁的小加号里。 -->
    <button class="sidebar-new-session" type="button" :disabled="creatingSession" aria-label="新建调研" @click="emit('createSession')">
      <LoaderCircle v-if="creatingSession" class="spinning" :size="18" />
      <Plus v-else :size="18" />
      <span v-if="!collapsed">{{ creatingSession ? '正在创建…' : '新建调研' }}</span>
    </button>

    <nav class="sidebar-nav" aria-label="主导航">
      <RouterLink
        class="nav-item"
        :class="{ active: route.name === 'sessions' }"
        to="/sessions"
        aria-label="调研对话"
        :aria-current="route.name === 'sessions' ? 'page' : undefined"
      >
        <Workflow :size="18" />
        <span v-if="!collapsed">调研对话</span>
      </RouterLink>

      <RouterLink
        class="nav-item"
        :class="{ active: route.name === 'settings' }"
        to="/settings"
        aria-label="系统设置"
        :aria-current="route.name === 'settings' ? 'page' : undefined"
      >
        <PanelsTopLeft :size="18" />
        <span v-if="!collapsed">系统设置</span>
      </RouterLink>
    </nav>

    <section class="sidebar-history" aria-label="历史会话">
      <div v-if="!collapsed" class="sidebar-history-head">
        <div>
          <h2>最近调研</h2>
        </div>
        <span class="sidebar-history-count">{{ sessions.length }}</span>
      </div>

      <div v-if="collapsed" class="sidebar-history-compact">
        <button
          v-for="session in compactSessions"
          :key="session.key"
          class="sidebar-session-mini"
          type="button"
          :class="{ active: session.key === selectedKey }"
          :data-status="session.status"
          :aria-label="`打开会话：${session.title}`"
          @click="emit('selectSession', session.key)"
        >
          <MessageSquareText :size="16" />
        </button>
      </div>

      <template v-else>
        <div v-if="loadingSessions" class="sidebar-history-state">
          <LoaderCircle class="spinning" :size="16" />
          <span>正在加载历史…</span>
        </div>

        <div v-else-if="!sessions.length" class="sidebar-history-state">
          <History :size="16" />
          <span>暂无历史，先新建一个主题。</span>
        </div>

        <div v-else class="sidebar-session-list">
          <div v-for="group in groupedSessions" :key="group.key" class="sidebar-session-group">
            <span class="sidebar-session-group-title">{{ group.label }}</span>
            <div
              v-for="session in group.sessions"
              :key="session.key"
              class="sidebar-session-item"
              role="button"
              tabindex="0"
              :class="{ active: session.key === selectedKey }"
              :data-status="session.status"
              @click="emit('selectSession', session.key)"
              @keydown.enter.prevent="emit('selectSession', session.key)"
              @keydown.space.prevent="emit('selectSession', session.key)"
            >
              <span class="sidebar-session-accent" aria-hidden="true"></span>
              <span class="sidebar-session-main">
                <span class="sidebar-session-title">{{ session.title || '未命名会话' }}</span>
                <span class="sidebar-session-preview">{{ previewText(session.preview || '') }}</span>
                <span class="sidebar-session-meta">
                  <span class="sidebar-session-status-dot" aria-hidden="true"></span>
                  <span>{{ statusLabel(session.status) }}</span>
                  <span>·</span>
                  <span>{{ formatUpdatedAt(session.updated_at) }}</span>
                </span>
              </span>
              <button
                class="sidebar-session-delete"
                type="button"
                aria-label="删除会话"
                :title="`删除调研：${session.title || '未命名会话'}`"
                @click.stop="emit('removeSession', session.key)"
                @keydown.stop
              >
                <Trash2 :size="13" />
                <span>删除</span>
              </button>
            </div>
          </div>
        </div>
      </template>
    </section>

    <!-- 中文说明：项目没有账户功能，不显示虚构的姓名和邮箱；底部说明论文归属。 -->
    <div v-if="!collapsed" class="sidebar-workspace-note">
      <strong>一段对话，一个研究主题</strong>
      <span>论文与报告随当前调研保存。</span>
    </div>
  </aside>
</template>
