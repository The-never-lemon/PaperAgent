<!-- 文件作用：展示综述生成进度、章节状态和最终产物。 -->

<script setup lang="ts">
/**
 * 综述产物卡片（metadata.kind = "review"）。
 *
 * 中文说明：
 * 综述生成完成后展示主题、字数和章节目录。点「查看完整综述」打开右侧抽屉，
 * 在抽屉里阅读全文并下载 Markdown。卡片本身不塞整篇终稿。
 */
import { FileText, ScrollText } from "lucide-vue-next";

import type { ReviewCardPayload } from "../../types/chat";
import MathText from "./MathText.vue";

defineOptions({ name: "ReviewMessage" });

const props = defineProps<{
  payload: ReviewCardPayload;
}>();

/** 中文说明：这一节是不是受影响的小节（写作失败 / 没审成 / 审查没通过）。
 *  目录里标出来，用户一眼就能看到哪几节需要人工补。 */
function isAffected(sectionId: string): boolean {
  return (props.payload.affected_sections ?? []).includes(sectionId);
}

const emit = defineEmits<{
  open: [payload: ReviewCardPayload];
}>();
</script>

<template>
  <div class="chat-row chat-row-card">
    <section class="review-card">
      <header class="review-card-head">
        <ScrollText :size="16" />
        <h4 class="review-card-title">综述已生成：<MathText :text="payload.topic" /></h4>
        <span class="review-card-meta">{{ payload.word_count }} 字 · {{ payload.sections.length }} 节</span>
      </header>
      <!-- 中文注释：有章节没写完或没审成时，卡片上如实说明受影响的是哪几节。 -->
      <p
        v-if="payload.quality && payload.quality !== 'complete' && payload.degraded_reason"
        class="review-card-warning"
      >
        {{ payload.degraded_reason }}
      </p>
      <ol v-if="payload.sections.length" class="review-card-sections">
        <li
          v-for="section in payload.sections"
          :key="section.section_id"
          :class="{ 'review-card-section-affected': isAffected(section.section_id) }"
        >
          <code>{{ section.section_id }}</code> <MathText :text="section.title" />
        </li>
      </ol>
      <footer class="review-card-actions">
        <button
          type="button"
          class="paper-card-action"
          :disabled="!payload.artifact_id"
          @click="emit('open', payload)"
        >
          <FileText :size="14" /> 查看完整综述
        </button>
      </footer>
    </section>
  </div>
</template>
