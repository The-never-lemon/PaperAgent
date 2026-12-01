/**
 * 文件作用：把精读报告的覆盖情况翻译成给用户看的一句话。
 *
 * 中文说明：拿到全文不等于每一段都读到了。全文路径的报告可能只读了 8/10 段
 * （有的段落模型调用失败，有的段落太长被挤出汇总输入），旧报告则压根没记录
 * 逐段情况。这两种都不能当成"完整精读"来展示。
 * 卡片和抽屉共用这一份文案，避免两处说法不一致。
 */

/** 覆盖情况需要的最小字段。精读卡片预览和完整报告都带这几个字段。 */
export interface DeepReadCoverageInput {
  source?: string;
  quality?: string;
  total_chunks?: number;
  read_chunks?: number;
  /** 精读失败的片段编号（工作区里取到的完整报告带这个）。 */
  failed_chunk_ids?: string[];
  /** 因为篇幅没纳入汇总的片段编号（完整报告带这个）。 */
  omitted_chunk_ids?: string[];
  /** 卡片预览路径只带数量、不带编号。 */
  failed_chunks?: number;
  omitted_chunks?: number;
}

/** 优先用编号列表数出条数；卡片路径没有列表时退回数量字段。 */
function countOf(list: string[] | undefined, fallback: number | undefined): number {
  if (Array.isArray(list)) return list.length;
  if (typeof fallback === "number" && Number.isFinite(fallback)) return Math.max(0, Math.trunc(fallback));
  return 0;
}

/**
 * 返回一句覆盖说明；逐段读完整篇时返回空字符串（页面上就不显示这一条）。
 *
 * 中文说明：摘要降级的报告由"没拿到全文"那句说明负责，这里不再重复一遍。
 */
export function deepReadCoverageText(report: DeepReadCoverageInput | null | undefined): string {
  if (!report || report.source !== "fulltext") return "";
  if (report.quality === "complete") return "";
  if (!report.quality || report.quality === "unknown") {
    return "这份报告没有记录逐段阅读情况，无法确认是否读完整篇。";
  }
  const total = report.total_chunks ?? 0;
  const read = report.read_chunks ?? 0;
  const failed = countOf(report.failed_chunk_ids, report.failed_chunks);
  const omitted = countOf(report.omitted_chunk_ids, report.omitted_chunks);
  // 中文说明："没读到"和"读到了但没进汇总"是两回事，必须分开说。
  // 混成一句会写出自相矛盾的提示（"实际读到 10 段；未读到段落的内容未经核实"）。
  const parts = [
    `全文共 ${total} 段`,
    failed > 0 ? `读到 ${read} 段（${failed} 段读取失败）` : `读到 ${read} 段`,
  ];
  if (omitted > 0) {
    parts.push(`另有 ${omitted} 段因篇幅没纳入汇总`);
  }
  return parts.join("，") + "。报告只覆盖已纳入汇总的内容，其余部分未经核实。";
}
