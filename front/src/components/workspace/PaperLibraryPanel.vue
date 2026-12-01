<!-- 文件作用：管理当前会话工作区的论文列表、状态、批量删除和导出。 -->

<script setup lang="ts">
/**
 * 常驻论文工作区面板（包 4 新增）。
 *
 * 中文说明：
 * 这是对话页右侧的可折叠面板，列出当前会话的全部论文。支持：
 * - 筛选：状态（全部/未评价/已评价/已精读）、来源、加星
 * - 排序：加入时间（默认）、评分、年份
 * - 搜索：标题/作者关键词过滤
 * - 多选：勾选后批量精读、删除、导出
 * - 单篇动作：加星、打标签、写笔记、精读、打开报告
 *
 * 数据来源：GET /api/sessions/{key}/workspace（后端已实现）。
 * 动作分流：纯状态动作（加星/删除/导出）走 PATCH/DELETE REST，不启动 run；
 *           需要 Agent 产出的动作（精读）走主 Agent 工具。
 */
import { computed, nextTick, ref, watch } from "vue";
import { Star, Trash2, Download, BookOpenCheck, FileText, FolderX, Library, Search, Upload, X } from "lucide-vue-next";

import { pickPaperLink } from "../../lib/paper-link";
import type { WorkspacePaperItem, WorkspaceSnapshot } from "../../types/chat";
import {
  batchRemovePapers,
  exportWorkspace,
  purgePaperCache,
  updatePaperAnnotations,
  uploadPaper,
  type UploadPaperResult,
} from "../../api/workspace";
import { pushToast } from "../../stores/notifications";
import PaperMetadataDialog from "./PaperMetadataDialog.vue";
import MathText from "../chat/MathText.vue";

defineOptions({ name: "PaperLibraryPanel" });

const props = defineProps<{
  sessionKey: string;
  /** 选好 PDF 后才向父页面要会话编号；没有会话时由父页面创建空会话。 */
  ensureSession: () => Promise<string>;
  /** 运行中禁用批量动作按钮，避免和正在跑的 Agent 冲突。 */
  busy?: boolean;
  /** 论文清单由对话页拉一次再传进来，面板自己不再重复请求。 */
  snapshot?: WorkspaceSnapshot | null;
  /** 中文说明：窄屏时面板盖在对话上；关闭后不允许键盘进入隐藏的按钮。 */
  narrow?: boolean;
  open?: boolean;
}>();

const emit = defineEmits<{
  /** 请求精读某篇论文（交给主 Agent 处理）。 */
  requestDeepRead: [paperId: string];
  /** 打开某篇论文的精读报告抽屉。 */
  openReport: [paperId: string];
  /** 面板里的论文列表变了（增删后），通知 ChatView 刷新卡片状态。 */
  workspaceChanged: [sessionKey: string];
  /** 上传期间暂停发送消息，避免论文刚存好又被运行中的助手覆盖。 */
  uploadingChanged: [uploading: boolean];
  close: [];
}>();

const panelElement = ref<HTMLElement | null>(null);
let panelTrigger: HTMLElement | null = null;

watch(() => Boolean(props.narrow && props.open), async (open) => {
  if (open) {
    panelTrigger = document.activeElement as HTMLElement | null;
    await nextTick();
    // 中文说明：下一帧再聚焦，确保关闭按钮已经随面板显示出来。
    requestAnimationFrame(() => panelElement.value?.querySelector<HTMLButtonElement>(".panel-close")?.focus());
  } else {
    await nextTick();
    panelTrigger?.focus();
    panelTrigger = null;
  }
});

/** 中文说明：弹出的论文栏支持 Esc 关闭，Tab 在栏内循环，关闭后回到原来的入口。 */
function handlePanelKeydown(event: KeyboardEvent) {
  if (!props.narrow || !props.open) return;
  if (event.key === "Escape") {
    event.stopPropagation();
    emit("close");
  }
  if (event.key !== "Tab") return;
  const items = panelElement.value?.querySelectorAll<HTMLElement>("button:not(:disabled), input:not(:disabled):not([type='file']), select, a[href]");
  const first = items?.[0];
  const last = items?.[items.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last?.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first?.focus();
  }
}

// ---------------------------------------------------------------------------
// 数据加载
// ---------------------------------------------------------------------------

// 中文说明：清单由对话页拉好再传进来。面板改动（上传、删除、清全文）后
// 通知对话页再拉一次，两边看到的是同一份数据。
const snapshot = computed(() => props.snapshot ?? null);

// ---------------------------------------------------------------------------
// 上传本地 PDF
// ---------------------------------------------------------------------------

const uploading = ref(false);
const dragging = ref(false);
const fileInputRef = ref<HTMLInputElement | null>(null);
// 中文注释：上传成功后后端返回的核对信息，交给确认弹窗预填；用户点"保存修改"时用里面的论文编号。
const uploadedResult = ref<UploadPaperResult | null>(null);
const metaDialogVisible = ref(false);

// 中文说明：切到别的会话时关掉旧论文的核对框，避免把修改保存到错误的工作区。
watch(() => props.sessionKey, () => {
  metaDialogVisible.value = false;
  uploadedResult.value = null;
});

function pickFile() {
  fileInputRef.value?.click();
}

/** 处理用户选中或拖进来的文件：先传上去，再让他核对一下自动认出来的信息。 */
async function handleFiles(files: FileList | null) {
  if (props.busy || uploading.value) return;
  const file = files?.[0];
  if (!file) return;
  // 中文注释：先按文件后缀做一次很轻的检查，选错文件时立刻就有反馈，
  // 不用等把几十兆传完才被后端拒绝（后端还会按文件内容再检查一次）。
  if (!file.name.toLowerCase().endsWith(".pdf")) {
    pushToast({ tone: "error", title: "只能上传 PDF", description: "请选择 .pdf 格式的论文文件" });
    return;
  }
  uploading.value = true;
  emit("uploadingChanged", true);
  try {
    // 中文说明：先取得固定的会话编号，再上传文件。此时只准备存放论文的位置，不启动对话。
    const sessionKey = await props.ensureSession();
    const result = await uploadPaper(sessionKey, file);
    // 中文注释：提示语直接用后端给的那一句，它已经分好了"扫描版""没抽到摘要""重复上传"几种情况。
    pushToast({
      tone: result.has_text_layer === false ? "warning" : "success",
      title: result.is_new ? "已加入工作区" : "工作区里已经有这篇了",
      description: result.notice,
    });
    emit("workspaceChanged", sessionKey);
    // 中文说明：上传时用户可能切走了；论文仍保存在原会话，但不在新会话弹出旧论文的信息。
    if (props.sessionKey !== sessionKey) return;
    uploadedResult.value = result;
    metaDialogVisible.value = true;
  } catch (err) {
    pushToast({ tone: "error", title: "上传失败", description: (err as Error).message });
  } finally {
    uploading.value = false;
    emit("uploadingChanged", false);
    // 中文注释：把选择框清空，否则同一个文件连着选两次不会触发选择事件。
    if (fileInputRef.value) fileInputRef.value.value = "";
  }
}

function onDrop(event: DragEvent) {
  dragging.value = false;
  if (props.busy || uploading.value) return;
  handleFiles(event.dataTransfer?.files ?? null);
}

/** 来源在界面上的显示名。上传的论文来源标成 local，这里翻成中文，免得冒出个英文词。 */
function sourceLabel(source: string): string {
  if (source === "semantic_scholar") return "Semantic Scholar";
  if (source === "arxiv") return "arXiv";
  if (source === "openalex") return "OpenAlex";
  return source === "local" ? "本地上传" : source;
}

// ---------------------------------------------------------------------------
// 筛选 / 排序 / 搜索
// ---------------------------------------------------------------------------

const statusFilter = ref<"all" | "new" | "evaluated" | "deep_read">("all");
const sourceFilter = ref<string>("all");
const starredOnly = ref(false);
const sortBy = ref<"added_at" | "score" | "year">("added_at");
const searchQuery = ref("");

const hasFilters = computed(() => statusFilter.value !== "all" || sourceFilter.value !== "all" || starredOnly.value || Boolean(searchQuery.value));

/** 中文说明：清空筛选只恢复显示范围，不改论文，也不改变用户选好的排序。 */
function clearFilters() {
  statusFilter.value = "all";
  sourceFilter.value = "all";
  starredOnly.value = false;
  searchQuery.value = "";
}

const sources = computed(() => {
  if (!snapshot.value) return [];
  const set = new Set<string>();
  for (const p of snapshot.value.papers) {
    if (p.source) set.add(p.source);
  }
  return Array.from(set).sort();
});

const filteredPapers = computed(() => {
  if (!snapshot.value) return [];
  let list = snapshot.value.papers;

  // 状态筛选。
  if (statusFilter.value !== "all") {
    list = list.filter((p) => p.status === statusFilter.value);
  }
  // 来源筛选。
  if (sourceFilter.value !== "all") {
    list = list.filter((p) => p.source === sourceFilter.value);
  }
  // 只看加星。
  if (starredOnly.value) {
    list = list.filter((p) => p.starred);
  }
  // 关键词搜索（标题 + 作者）。
  if (searchQuery.value.trim()) {
    const q = searchQuery.value.trim().toLowerCase();
    list = list.filter((p) => {
      const title = (p.title || "").toLowerCase();
      const authors = (p.authors || []).join(" ").toLowerCase();
      return title.includes(q) || authors.includes(q);
    });
  }

  // 排序。
  const sorted = [...list];
  if (sortBy.value === "score") {
    sorted.sort((a, b) => (b.score ?? -1) - (a.score ?? -1));
  } else if (sortBy.value === "year") {
    sorted.sort((a, b) => (b.year ?? 0) - (a.year ?? 0));
  } else {
    // added_at 降序（最新的在前）。
    sorted.sort((a, b) => (b.added_at > a.added_at ? 1 : -1));
  }
  return sorted;
});

// ---------------------------------------------------------------------------
// 多选
// ---------------------------------------------------------------------------

const selectedIds = ref<Set<string>>(new Set());

// 中文说明：换研究主题后清空旧的筛选和勾选，避免新主题被旧条件筛成空白或误删旧编号。
watch(() => props.sessionKey, () => {
  clearFilters();
  clearSelection();
});

watch(snapshot, (workspace) => {
  const paperIds = new Set(workspace?.papers.map((paper) => paper.paper_id) ?? []);
  selectedIds.value = new Set([...selectedIds.value].filter((id) => paperIds.has(id)));
});

function toggleSelect(paperId: string) {
  const next = new Set(selectedIds.value);
  if (next.has(paperId)) {
    next.delete(paperId);
  } else {
    next.add(paperId);
  }
  selectedIds.value = next;
}

function selectAll() {
  selectedIds.value = new Set(filteredPapers.value.map((p) => p.paper_id));
}

function clearSelection() {
  selectedIds.value = new Set();
}

/** 工作区列表上的「原文」地址：没有 PDF 时也能用 DOI 或编号拼出来。 */
function originalLink(paper: WorkspacePaperItem) {
  return pickPaperLink(paper);
}

/** 已经下载过全文，或已经精读过，才显示「清除本地全文」。 */
function canPurgeLocalFulltext(paper: WorkspacePaperItem) {
  return Boolean(paper.fulltext_cached || paper.has_report || paper.status === "deep_read");
}

const purgingIds = ref<Set<string>>(new Set());

/** 清掉这篇论文的本机缓存。卡片留着，所有会话里的已精读都会变回可精读。 */
async function purgeLocalFulltext(paper: WorkspacePaperItem) {
  if (props.busy || purgingIds.value.has(paper.paper_id)) return;
  const confirmed = confirm(
    "确定清除这篇论文的本地全文吗？标题、评分和笔记会留在所有会话里，但已精读会变回可精读，需要重新下载和阅读。",
  );
  if (!confirmed) return;
  const next = new Set(purgingIds.value);
  next.add(paper.paper_id);
  purgingIds.value = next;
  try {
    const result = await purgePaperCache(props.sessionKey, paper.paper_id);
    pushToast({
      tone: "success",
      title: "已清除本地全文",
      description: result.sessions_updated
        ? `已把 ${result.sessions_updated} 个会话里的精读状态改回可精读`
        : "本机缓存已处理",
    });
    emit("workspaceChanged", props.sessionKey);
  } catch (err) {
    pushToast({ tone: "error", title: "清除本地全文失败", description: (err as Error).message });
  } finally {
    const remaining = new Set(purgingIds.value);
    remaining.delete(paper.paper_id);
    purgingIds.value = remaining;
  }
}

// ---------------------------------------------------------------------------
// 动作：加星 / 删除 / 导出
// ---------------------------------------------------------------------------

async function toggleStar(paper: WorkspacePaperItem) {
  try {
    await updatePaperAnnotations(props.sessionKey, paper.paper_id, { starred: !paper.starred });
    paper.starred = !paper.starred;
  } catch (err) {
    pushToast({ tone: "error", title: "加星失败", description: (err as Error).message });
  }
}

async function deleteSelected() {
  const ids = Array.from(selectedIds.value);
  if (ids.length === 0) return;
  if (!confirm(`确定删除 ${ids.length} 篇论文？`)) return;
  try {
    const result = await batchRemovePapers(props.sessionKey, ids);
    pushToast({ tone: "success", title: `已删除 ${result.removed} 篇` });
    selectedIds.value = new Set();
    emit("workspaceChanged", props.sessionKey);
  } catch (err) {
    pushToast({ tone: "error", title: "删除失败", description: (err as Error).message });
  }
}

function downloadSelected(format: "bibtex" | "markdown" | "csv") {
  const ids = selectedIds.value.size > 0 ? Array.from(selectedIds.value) : undefined;
  const url = exportWorkspace(props.sessionKey, format, ids);
  // 用 a 标签触发下载。
  const a = document.createElement("a");
  a.href = url;
  a.download = "";
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}

// ---------------------------------------------------------------------------
// 动作：精读 / 打开报告（交给父组件处理）
// ---------------------------------------------------------------------------

function requestDeepRead(paperId: string) {
  emit("requestDeepRead", paperId);
}

function openReport(paperId: string) {
  emit("openReport", paperId);
}

// ---------------------------------------------------------------------------
// 辅助函数
// ---------------------------------------------------------------------------

function statusLabel(status: string): string {
  if (status === "deep_read") return "已精读";
  if (status === "evaluated") return "已评价";
  return "未评价";
}
</script>

<template>
  <!-- 中文注释：整块面板就是一个拖拽区。@dragover.prevent 必须加，否则浏览器
       默认行为是直接打开这个文件，页面会整个跳走。 -->
  <aside
    id="paper-library"
    ref="panelElement"
    class="paper-library-panel"
    :role="narrow && open ? 'dialog' : undefined"
    :aria-modal="narrow && open ? true : undefined"
    aria-labelledby="paper-library-title"
    :inert="narrow && !open ? true : undefined"
    :class="{ 'drag-active': dragging }"
    @keydown="handlePanelKeydown"
    @dragover.prevent="dragging = !busy && !uploading"
    @dragleave="dragging = false"
    @drop.prevent="onDrop"
  >
    <header class="panel-header">
      <div class="panel-title"><h3 id="paper-library-title">研究文献</h3><span v-if="snapshot" class="paper-count">{{ snapshot.papers.length }} 篇</span></div>
      <div class="panel-header-actions">
        <button v-if="narrow" class="icon-button panel-close" type="button" aria-label="关闭研究文献" @click="emit('close')"><X :size="18" /></button>
      </div>
    </header>

    <!-- 中文说明：搜索放在筛选前，上传入口独占一行，不与标题争抢窄屏空间。 -->
    <div class="panel-upload-row">
      <span>当前调研的论文与报告</span>
        <!-- 中文注释：对话正在跑的时候不让上传。因为这一轮 run 手里攥着它开始时那份
             工作区内容，它下一次保存会把刚加上去的论文盖掉。 -->
        <button
          type="button"
          class="panel-upload-button"
          :disabled="busy || uploading"
          :title="busy ? '对话进行中，等这一轮结束再上传' : '上传本地 PDF 论文'"
          @click="pickFile"
        >
          <Upload :size="13" />
          {{ uploading ? "上传中…" : "上传 PDF" }}
        </button>
        <input
          ref="fileInputRef"
          type="file"
          accept="application/pdf,.pdf"
          class="hidden-file-input"
          @change="handleFiles(($event.target as HTMLInputElement).files)"
        />
    </div>

    <!-- 筛选栏 -->
    <div v-if="snapshot && snapshot.papers.length > 0" class="filter-bar">
      <label class="paper-search-field">
        <Search :size="15" aria-hidden="true" />
        <input v-model="searchQuery" type="search" placeholder="搜索标题或作者" aria-label="搜索研究文献" class="search-input" />
      </label>
      <div class="filter-row">
        <select v-model="statusFilter" class="filter-select" aria-label="按阅读状态筛选">
          <option value="all">全部状态</option>
          <option value="new">未评价</option>
          <option value="evaluated">已评价</option>
          <option value="deep_read">已精读</option>
        </select>
        <select v-model="sourceFilter" class="filter-select" aria-label="按论文来源筛选">
          <option value="all">全部来源</option>
          <option v-for="src in sources" :key="src" :value="src">{{ sourceLabel(src) }}</option>
        </select>
      </div>
      <div class="filter-row">
        <label class="starred-toggle">
          <input type="checkbox" v-model="starredOnly" />
          <Star :size="14" :class="{ filled: starredOnly }" />
          只看收藏
        </label>
        <select v-model="sortBy" class="filter-select" aria-label="论文排序">
          <option value="added_at">按加入时间</option>
          <option value="score">按评分</option>
          <option value="year">按年份</option>
        </select>
      </div>
      <div v-if="hasFilters" class="filter-summary" role="status">
        <span>找到 {{ filteredPapers.length }} 篇论文</span>
        <button type="button" class="text-button" @click="clearFilters">清空筛选</button>
      </div>
    </div>

    <!-- 多选工具栏 -->
    <div v-if="selectedIds.size > 0" class="selection-bar">
      <span>已选 {{ selectedIds.size }} 篇</span>
      <button type="button" class="selection-action" @click="selectAll">全选</button>
      <button type="button" class="selection-action" @click="clearSelection">取消</button>
      <button
        type="button"
        class="selection-action danger"
        :disabled="busy"
        @click="deleteSelected"
      >
        <Trash2 :size="14" /> 删除
      </button>
      <div class="export-group">
        <button
          type="button"
          class="selection-action"
          @click="downloadSelected('bibtex')"
          title="导出为 BibTeX"
        >
          <Download :size="14" /> BibTeX
        </button>
        <button
          type="button"
          class="selection-action"
          @click="downloadSelected('markdown')"
          title="导出为 Markdown"
        >
          <Download :size="14" /> MD
        </button>
        <button
          type="button"
          class="selection-action"
          @click="downloadSelected('csv')"
          title="导出为 CSV"
        >
          <Download :size="14" /> CSV
        </button>
      </div>
    </div>

    <!-- 论文列表 -->
    <div class="paper-list" v-if="snapshot && filteredPapers.length > 0">
      <div
        v-for="paper in filteredPapers"
        :key="paper.paper_id"
        class="paper-item"
        :class="{ selected: selectedIds.has(paper.paper_id) }"
      >
        <input
          type="checkbox"
          :checked="selectedIds.has(paper.paper_id)"
          @change="toggleSelect(paper.paper_id)"
          class="paper-checkbox"
          :aria-label="`选择论文：${paper.title}`"
        />
        <div class="paper-main">
          <div class="paper-title-row">
            <button
              type="button"
              class="star-button"
              :class="{ starred: paper.starred }"
              @click="toggleStar(paper)"
              :title="paper.starred ? '取消加星' : '加星'"
              :aria-label="paper.starred ? '取消收藏' : '收藏论文'"
              :aria-pressed="paper.starred"
            >
              <Star :size="14" :class="{ filled: paper.starred }" />
            </button>
            <h4 class="paper-title" :title="paper.title"><MathText :text="paper.title" /></h4>
          </div>
          <p class="paper-meta">
            <span v-if="paper.authors.length"><MathText :text="paper.authors.slice(0, 2).join(', ')" />{{ paper.authors.length > 2 ? " 等" : "" }}</span>
            <span v-if="paper.year">{{ paper.year }}</span>
            <span class="status-badge" :data-status="paper.status">{{ statusLabel(paper.status) }}</span>
            <span v-if="paper.score !== null" class="score-badge">{{ paper.score }} 分</span>
          </p>
          <div class="paper-actions">
            <button
              v-if="paper.status !== 'deep_read'"
              type="button"
              class="paper-action"
              :disabled="busy"
              @click="requestDeepRead(paper.paper_id)"
            >
              <BookOpenCheck :size="13" /> 精读
            </button>
            <button
              v-else
              type="button"
              class="paper-action"
              :disabled="busy"
              @click="requestDeepRead(paper.paper_id)"
            >
              <BookOpenCheck :size="13" /> 重新精读
            </button>
            <button
              v-if="paper.has_report"
              type="button"
              class="paper-action"
              @click="openReport(paper.paper_id)"
            >
              <FileText :size="13" /> 查看报告
            </button>
            <a
              v-if="originalLink(paper)"
              :href="originalLink(paper)"
              target="_blank"
              rel="noreferrer"
              class="paper-action link"
            >
              原文 ↗
            </a>
            <button
              v-if="canPurgeLocalFulltext(paper)"
              type="button"
              class="paper-action danger"
              :disabled="busy || purgingIds.has(paper.paper_id)"
              title="删掉本机缓存的全文；卡片会留下，所有会话里的已精读都会变回可精读"
              @click="purgeLocalFulltext(paper)"
            >
              <FolderX :size="13" />
              {{ purgingIds.has(paper.paper_id) ? "清除中…" : "清除本地全文" }}
            </button>
          </div>
        </div>
      </div>
    </div>

    <div v-else-if="!sessionKey" class="panel-empty">
      <Library :size="30" :stroke-width="1.4" aria-hidden="true" />
      <strong>为研究积累第一篇文献</strong>
      <p>在对话中检索论文，或上传已有 PDF。文献与报告会保存在这里。</p>
      <button type="button" class="panel-upload-button" :disabled="busy || uploading" @click="pickFile"><Upload :size="14" /> 上传 PDF</button>
    </div>
    <div v-else-if="!snapshot" class="panel-loading" role="status">正在读取研究文献…</div>
    <div v-else-if="snapshot && snapshot.papers.length === 0" class="panel-empty">
      <Library :size="30" :stroke-width="1.4" aria-hidden="true" />
      <strong>检索结果会收集在这里</strong>
      <p>发送研究问题开始检索，也可以将本地 PDF 拖到这里。</p>
    </div>
    <div v-else-if="filteredPapers.length === 0" class="panel-empty">
      <Search :size="28" :stroke-width="1.4" aria-hidden="true" />
      <strong>没有符合条件的论文</strong>
      <p>尝试其他关键词，或清空筛选查看全部文献。</p>
      <button type="button" class="text-button" @click="clearFilters">清空筛选</button>
    </div>
  </aside>

  <!-- 中文注释：上传成功后弹出来让用户核对自动认出来的标题、作者等信息。 -->
  <PaperMetadataDialog
    :visible="metaDialogVisible"
    :session-key="sessionKey"
    :result="uploadedResult"
    @close="metaDialogVisible = false"
    @saved="emit('workspaceChanged', sessionKey)"
  />
</template>
