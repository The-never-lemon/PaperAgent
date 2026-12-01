<!-- 文件作用：提供聊天输入框、发送按钮、停止按钮和上传入口。 -->

<script setup lang="ts">
/**
 * 聊天输入框。
 *
 * 中文说明：
 * 多行输入，Enter 发送、Shift+Enter 换行；运行中发送按钮变成"停止"按钮
 * （点了以后向后端发真正的取消请求）。欢迎态（variant=welcome）会显示
 * 研究问题、输入框和示例方向，用于还没有任何消息的新会话。
 */
import { computed, nextTick, ref, watch } from "vue";
import { BookOpen, LoaderCircle, NotebookPen, Search, SendHorizonal, Square } from "lucide-vue-next";
import type { TopicSuggestion } from "../../api/topics";

defineOptions({ name: "ChatComposer" });

const props = withDefaults(
  defineProps<{
    modelValue: string;
    running: boolean;
    sending: boolean;
    cancelling?: boolean;
    /** 中文注释：当前这次 run 是不是可以被取消的。没有 activeRunId 时是 false，
     * 此时停止按钮不显示，避免用户看到一个能点但毫无反应的「停止」。 */
    cancellable?: boolean;
    /** 中文注释：运行状态的中文说明（「正在连接」「助手工作中」），显示在输入框附近。 */
    statusText?: string;
    variant?: "default" | "welcome";
    heading?: string;
    helperText?: string;
    placeholder?: string;
    rows?: number;
    /** 中文说明：来自应用启动提炼的主题；没有模型、没有历史或生成失败时使用下面的默认示例。 */
    suggestedTopics?: TopicSuggestion[];
  }>(),
  {
    cancelling: false,
    cancellable: false,
    statusText: "",
    variant: "default",
    heading: "开始一次论文调研对话",
    helperText: "",
    placeholder: "例如：帮我调研 LLM 推理优化的最新论文",
    rows: 2,
  },
);

const emit = defineEmits<{
  "update:modelValue": [value: string];
  submit: [];
  cancel: [];
}>();

const textareaElement = ref<HTMLTextAreaElement | null>(null);

const canSubmit = computed(() => Boolean(props.modelValue.trim()) && !props.sending && !props.running);
const isWelcome = computed(() => props.variant === "welcome");

/**
 * 欢迎态的快速开始示例。
 * 中文说明：左边写短标题（像目录里的条目名），右边写领域提示；
 * 点击后只填入问题，让用户先修改范围、年份和篇数，确认后再发送。
 */
const defaultQuickStarts = [
  {
    title: "KV Cache 压缩",
    hint: "推理加速",
    prompt: "帮我调研大语言模型推理加速里的 KV Cache 压缩方法",
  },
  {
    title: "LLM 推理优化",
    hint: "近两年",
    prompt: "调研 LLM 推理优化的最新论文，检索 5 篇左右并评价相关性",
  },
  {
    title: "医学图像分割",
    hint: "扩散模型",
    prompt: "我想了解扩散模型在医学图像分割中的应用，近两年的",
  },
  {
    title: "多智能体协作",
    hint: "代表性工作",
    prompt: "帮我梳理多智能体协作（multi-agent）方向的代表性工作",
  },
];

// 中文说明：启动提炼成功后替换示例，点击行为仍然只是填入问题，不会自动发送。
const quickStarts = computed(() => props.suggestedTopics?.length ? props.suggestedTopics : defaultQuickStarts);

/** 中文说明：示例只是起点，不会因为误点就开始调用模型。填好后把光标交给用户。 */
async function useQuickStart(text: string) {
  if (props.sending || props.running) {
    return;
  }
  emit("update:modelValue", text);
  await nextTick();
  focusInput();
}

/** 中文说明：输入较长问题时自动加高，到上限后在框内滚动，避免挡住上面的回复。 */
function resizeInput() {
  const input = textareaElement.value;
  if (!input) return;
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 220)}px`;
}

watch(() => props.modelValue, () => nextTick(resizeInput), { flush: "post" });

/** 把输入框内容更新回父组件。 */
function onInput(event: Event) {
  const target = event.target as HTMLTextAreaElement;
  emit("update:modelValue", target.value);
}

/** Enter 直接发送，Shift+Enter 换行。 */
function onKeydown(event: KeyboardEvent) {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (canSubmit.value) {
      emit("submit");
    }
  }
}

/** 发送后让输入框重新获得焦点，方便连续对话。 */
function focusInput() {
  requestAnimationFrame(() => textareaElement.value?.focus());
}

defineExpose({ focusInput });
</script>

<template>
  <div class="chat-composer" :data-variant="variant">
    <!-- 中文说明：品牌只在侧栏展示；这里把空间留给研究问题和输入框。 -->
    <div :class="isWelcome ? 'chat-welcome-spread' : undefined">
      <div v-if="isWelcome" class="chat-welcome-copy">
        <div class="chat-welcome-lead">
          <h2>{{ heading }}</h2>
          <p v-if="helperText">{{ helperText }}</p>
        </div>
        <div class="chat-welcome-path" aria-label="支持的研究操作">
          <span><Search :size="15" /> 检索文献</span>
          <span><BookOpen :size="15" /> 精读与追问</span>
          <span><NotebookPen :size="15" /> 整理研究综述</span>
        </div>
      </div>

      <div :class="isWelcome ? 'chat-welcome-desk' : undefined">
        <div class="chat-composer-box">
          <textarea
            ref="textareaElement"
            class="chat-composer-input"
            :value="modelValue"
            :rows="rows"
            :placeholder="placeholder"
            :disabled="sending"
            aria-label="调研问题"
            @input="onInput"
            @keydown="onKeydown"
          ></textarea>
          <div class="chat-composer-actions">
            <!-- 中文说明：欢迎页空闲时不写「准备就绪」，那几个字不帮用户做事，只占位置。
                 改成键盘提示；真的在发送或停止时，再换成原来的状态文字。 -->
            <span v-if="!statusText" class="chat-welcome-keyhint">Enter 发送，Shift + Enter 换行</span>
            <span v-else class="chat-composer-status" role="status">{{ statusText }}</span>
            <!-- 中文注释：只有 cancellable 为 true 时才显示停止按钮，避免刷新后
                 activeRunId 丢失时用户看到一个能点但毫无反应的「停止」。 -->
            <button
              v-if="running && cancellable"
              type="button"
              class="chat-composer-cancel"
              :disabled="cancelling"
              @click="emit('cancel')"
            >
              <LoaderCircle v-if="cancelling" class="spinning" :size="15" />
              <Square v-else :size="13" />
              <span>{{ cancelling ? "正在停止" : "停止" }}</span>
            </button>
            <button
              type="button"
              class="chat-composer-submit"
              :disabled="!canSubmit"
              @click="emit('submit')"
            >
              <LoaderCircle v-if="sending" class="spinning" :size="15" />
              <SendHorizonal v-else :size="15" />
              <span>{{ sending ? "发送中" : isWelcome ? "开始调研" : "发送" }}</span>
            </button>
          </div>
        </div>

        <div v-if="isWelcome" class="chat-welcome-toc">
          <p class="chat-welcome-toc-label">{{ props.suggestedTopics?.length ? '根据历史对话推荐，点击后可修改' : '试试这些问题，点击后可修改' }}</p>
          <button
            v-for="topic in quickStarts"
            :key="topic.prompt"
            type="button"
            class="chat-welcome-toc-item"
            :disabled="sending || running"
            @click="useQuickStart(topic.prompt)"
          >
            <span class="chat-welcome-toc-title">{{ topic.title }}</span>
            <span class="chat-welcome-toc-hint">{{ topic.hint }}</span>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
