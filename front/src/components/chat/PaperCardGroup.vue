<!-- 文件作用：展示一次检索得到的论文卡片列表和批量操作。 -->

<script setup lang="ts">
/**
 * 论文卡片组（metadata.kind = "paper_list"）。
 *
 * 中文说明：
 * 检索完成后展示"新增 X 篇 / 重复跳过 Y 篇"和论文卡片网格；
 * 评价完成后（action == "evaluate"）展示带分数徽章的卡片。
 * 每张卡片提供两个动作：
 * 1. "精读"——把请求发回聊天输入流（由主 Agent 调 deep_read_paper 工具）；
 * 2. "报告"——已精读的论文直接打开精读报告抽屉。
 */
import { computed, ref } from "vue";
import { BookOpenCheck, ChevronDown, ExternalLink, FileText } from "lucide-vue-next";

import { pickPaperLink } from "../../lib/paper-link";
import type { ChatPaperCard, PaperListPayload, WorkspacePaperItem } from "../../types/chat";
import MathText from "./MathText.vue";

defineOptions({ name: "PaperCardGroup" });

const props = defineProps<{
  payload: PaperListPayload;
  /** 当前会话里已经精读过、可以直接打开报告的论文编号集合。 */
  readablePaperIds?: Set<string>;
  /** 中文说明：工作区保存完整摘要。历史消息里的卡片只有节选时，也能从这里读到完整内容。 */
  workspacePapers?: Map<string, WorkspacePaperItem>;
  /** 运行中禁用卡片按钮，避免一次 run 里塞进多条指令。 */
  busy?: boolean;
}>();

const emit = defineEmits<{
  deepRead: [paper: ChatPaperCard];
  openReport: [paper: ChatPaperCard];
}>();

const isEvaluate = computed(() => props.payload.action === "evaluate");

// 中文说明：论文详情以工作区里的完整摘要为准；刚收到检索结果、详情尚未返回时，
// 先使用卡片自带的摘要。直接补到展示数据里，不额外请求，也不修改历史消息。
const papers = computed(() => props.payload.papers.map((paper) => ({
  ...paper,
  abstract: props.workspacePapers?.get(paper.paper_id)?.abstract || paper.abstract,
})));

const headerText = computed(() => {
  if (isEvaluate.value) {
    return `评价完成：${props.payload.evaluated ?? props.payload.papers.length} 篇已出分`;
  }
  const added = props.payload.added ?? 0;
  const duplicated = props.payload.duplicated ?? 0;
  const recalled = props.payload.recalled ?? 0;
  let text = `检索完成：新增 ${added} 篇`;
  if (duplicated) text += `，重复跳过 ${duplicated} 篇`;
  if (recalled) text += `，召回历史精读 ${recalled} 篇`;
  return text;
});

/** 分数对应的徽章色调：高分绿、中分黄、低分灰。 */
function scoreTone(score: number | null | undefined) {
  if (score === null || score === undefined) return "neutral";
  if (score >= 60) return "good";
  if (score >= 30) return "mid";
  return "low";
}

function statusLabel(status?: string) {
  if (status === "deep_read") return "已精读";
  if (status === "evaluated") return "已评价";
  return "未评价";
}

/** 中文说明：来源显示正式名称，不把程序里的下划线编号直接放到论文条目上。 */
function sourceLabel(source?: string) {
  if (source === "semantic_scholar") return "Semantic Scholar";
  if (source === "arxiv") return "arXiv";
  if (source === "openalex") return "OpenAlex";
  if (source === "local") return "本地上传";
  return source || "未知来源";
}

// 中文说明：哪几篇的摘要被用户点开了。默认只显示收起的纯文本，
// 点开以后才做公式排版，打开旧会话时就不会一次排几十段摘要。
const expandedAbstracts = ref<Record<string, boolean>>({});

function isAbstractExpanded(paperId: string) {
  return Boolean(expandedAbstracts.value[paperId]);
}

function toggleAbstract(paperId: string) {
  expandedAbstracts.value = {
    ...expandedAbstracts.value,
    [paperId]: !expandedAbstracts.value[paperId],
  };
}

/** 卡片上的「原文」地址：没有 PDF 时也能用 DOI 或编号拼出来。 */
function originalLink(paper: ChatPaperCard) {
  return pickPaperLink(paper);
}
</script>

<template>
  <div class="chat-row chat-row-card">
    <section class="paper-card-group">
      <header class="paper-card-group-head">
        <span class="paper-card-group-title">{{ headerText }}</span>
        <code v-if="payload.query" class="paper-card-group-query"><MathText :text="payload.query" /></code>
      </header>
      <div class="paper-card-grid">
        <article v-for="paper in papers" :key="paper.paper_id" class="paper-card">
          <!-- 中文说明：来源和阅读状态放在卡片顶部；评分靠右，不挤占论文标题的行宽。 -->
          <div class="paper-card-context">
            <div class="paper-card-state">
              <span class="paper-source-badge">{{ sourceLabel(paper.source) }}</span>
              <span v-if="paper.recalled" class="paper-memory-badge">历史精读</span>
              <span class="paper-status-badge">{{ statusLabel(paper.status) }}</span>
            </div>
            <span v-if="paper.score !== null && paper.score !== undefined" class="paper-score" :data-tone="scoreTone(paper.score)">
              {{ paper.score }} 分
            </span>
          </div>
          <header class="paper-card-title-row">
            <h4 class="paper-card-title" :title="paper.title"><MathText :text="paper.title" /></h4>
          </header>
          <!-- 中文说明：作者单独占一行，年份与发表位置在下面，避免一串小字挤在同一行。 -->
          <p class="paper-card-meta">
            <span v-if="paper.authors?.length" class="paper-card-authors" :title="paper.authors.join(', ')">{{ paper.authors.slice(0, 3).join(", ") }}{{ paper.authors.length > 3 ? " 等" : "" }}</span>
            <span v-if="paper.year">{{ paper.year }}</span>
            <span v-if="paper.venue">{{ paper.venue }}</span>
          </p>
          <div v-if="paper.abstract" class="paper-card-abstract-heading">{{ isAbstractExpanded(paper.paper_id) ? '摘要' : '摘要节选' }}</div>
          <p v-if="paper.abstract && isAbstractExpanded(paper.paper_id)" class="paper-card-abstract is-expanded">
            <MathText :text="paper.abstract" />
          </p>
          <p v-else-if="paper.abstract" class="paper-card-abstract">{{ paper.abstract }}</p>
          <button
            v-if="paper.abstract"
            type="button"
            class="paper-card-abstract-toggle"
            :aria-expanded="isAbstractExpanded(paper.paper_id)"
            @click="toggleAbstract(paper.paper_id)"
          >
            <ChevronDown :size="12" :class="{ expanded: isAbstractExpanded(paper.paper_id) }" />
            <span>{{ isAbstractExpanded(paper.paper_id) ? "收起摘要" : "展开完整摘要" }}</span>
          </button>
          <footer class="paper-card-actions">
            <button
              type="button"
              class="paper-card-action"
              :disabled="busy"
              @click="emit('deepRead', paper)"
            >
              <BookOpenCheck :size="14" />
              {{ paper.status === "deep_read" || readablePaperIds?.has(paper.paper_id) ? "重新精读" : "精读" }}
            </button>
            <button
              v-if="paper.status === 'deep_read' || readablePaperIds?.has(paper.paper_id)"
              type="button"
              class="paper-card-action"
              @click="emit('openReport', paper)"
            >
              <FileText :size="14" /> 查看报告
            </button>
            <a
              v-if="originalLink(paper)"
              class="paper-card-action paper-card-link"
              :href="originalLink(paper)"
              target="_blank"
              rel="noreferrer"
            >
              <ExternalLink :size="14" /> 原文
            </a>
          </footer>
        </article>
      </div>
    </section>
  </div>
</template>
