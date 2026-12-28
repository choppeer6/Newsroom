<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../api/client'
import { newsroomApi } from '../api/newsroom'
import NoticeBox from '../components/NoticeBox.vue'
import StatusBadge from '../components/StatusBadge.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import type { ArticleVersionSummary, DeliveryPackage, ExecutionLogEntry, FactCheckReport, SpecialCheckReport, TaskDetail } from '../types'

const route = useRoute(); const router = useRouter(); const taskId = computed(() => String(route.params.taskId || ''))
const task = ref<TaskDetail | null>(null); const events = ref<ExecutionLogEntry[]>([]); const versions = ref<ArticleVersionSummary[]>([]); const article = ref<{ title: string; content: string; version_number: number } | null>(null)
const factReport = ref<FactCheckReport | null>(null); const specialReport = ref<SpecialCheckReport | null>(null); const delivery = ref<DeliveryPackage | null>(null)
const loading = ref(true); const error = ref(''); const notice = ref(''); const acting = ref(false); const showTerminate = ref(false); const showRetry = ref(false); let timer: number | undefined
const stageLabels: Record<string, string> = { created: '立项', chief_planning: '选题规划', research: '检索', editing: '编辑', fact_check: '核查', special_check: '专项核查', chief_review: '主编审核', revision_required: '退回修改', human_review: '人工审核', prepare_delivery: '准备交付', pending_review: '待复核', delivered: '已交付', error: '执行异常', terminated: '已终止' }
const workflowStages = ['created', 'chief_planning', 'research', 'editing', 'fact_check', 'special_check', 'chief_review', 'human_review', 'prepare_delivery', 'pending_review', 'delivered']
const issueResults = new Set(['CONTRADICTED', 'UNVERIFIED', 'PARTIALLY_VERIFIED', 'PARTIAL', 'FAILED'])
const passedResults = new Set(['VERIFIED', 'PASSED'])
const currentIndex = computed(() => task.value ? workflowStages.indexOf(task.value.current_stage) : -1)
const canExecute = computed(() => task.value?.status === 'CREATED' && !task.value.paused)
const canRetry = computed(() => task.value?.status === 'FAILED')
const canPause = computed(() => Boolean(task.value && (task.value.status === 'CREATED' || task.value.status === 'RUNNING') && !task.value.paused))
const canResume = computed(() => Boolean(task.value?.paused))
const canHumanReview = computed(() => task.value?.status === 'HUMAN_REVIEW')
const canConfirmDelivery = computed(() => task.value?.status === 'PENDING_REVIEW')
const canExport = computed(() => Boolean(task.value && ['PENDING_REVIEW', 'DELIVERED'].includes(task.value.status)))
const canTerminate = computed(() => Boolean(task.value && !['DELIVERED', 'TERMINATED'].includes(task.value.status)))
const factIssues = computed(() => factReport.value?.claims.filter(claim => issueResults.has(String(claim.result).toUpperCase())) || [])
const factPassed = computed(() => factReport.value?.claims.filter(claim => passedResults.has(String(claim.result).toUpperCase())) || [])
const LOG_LIMIT = 80
const visibleEvents = computed(() => [...events.value].sort((a, b) => String(a.started_at).localeCompare(String(b.started_at))).reverse().slice(0, LOG_LIMIT))

function formatTime(value?: string | null) { return value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '—' }
function stageLabel(value?: string) { return value ? stageLabels[value] || value : '—' }
function duration(event: ExecutionLogEntry) { if (!event.finished_at) return '进行中'; const ms = new Date(event.finished_at).getTime() - new Date(event.started_at).getTime(); return ms < 1000 ? '< 1 秒' : `${Math.round(ms / 1000)} 秒` }
function messageOf(e: unknown) { return e instanceof ApiError ? e.message : e instanceof Error ? e.message : '操作失败，请稍后重试' }
async function load(silent = false) {
  if (!silent) loading.value = true
  error.value = ''
  try {
    task.value = await newsroomApi.getTask(taskId.value)
    const results = await Promise.allSettled([newsroomApi.events(taskId.value), newsroomApi.versions(taskId.value), newsroomApi.currentArticle(taskId.value), newsroomApi.delivery(taskId.value)])
    events.value = results[0].status === 'fulfilled' ? results[0].value : []
    versions.value = results[1].status === 'fulfilled' ? results[1].value.items : []
    article.value = results[2].status === 'fulfilled' ? results[2].value : null
    delivery.value = results[3].status === 'fulfilled' ? results[3].value : null
    const version = task.value.article_version || article.value?.version_number
    if (version) {
      const reports = await Promise.allSettled([newsroomApi.factCheckReports(taskId.value, version), newsroomApi.specialCheckReports(taskId.value, version)])
      factReport.value = reports[0].status === 'fulfilled' ? reports[0].value[0] || null : null
      specialReport.value = reports[1].status === 'fulfilled' ? reports[1].value[0] || null : null
    }
  } catch (e) { error.value = messageOf(e) } finally { loading.value = false }
}
async function perform(action: 'execute' | 'pause' | 'resume') { if (!task.value || acting.value) return; acting.value = true; error.value = ''; try { task.value = action === 'execute' ? await newsroomApi.execute(taskId.value) : action === 'pause' ? await newsroomApi.pause(taskId.value) : await newsroomApi.resume(taskId.value); notice.value = '操作已提交，页面将跟随服务端状态更新'; await load() } catch (e) { error.value = messageOf(e) } finally { acting.value = false } }
async function retryTask() { if (!task.value || acting.value) return; showRetry.value = false; acting.value = true; error.value = ''; try { task.value = await newsroomApi.retry(taskId.value); notice.value = '重新执行已提交，任务将从选题规划阶段重新开始'; await load() } catch (e) { error.value = messageOf(e) } finally { acting.value = false } }
async function review(decision: 'APPROVE' | 'REQUEST_EDIT' | 'REQUEST_RESEARCH') {
  if (!task.value || acting.value) return
  const reason = decision === 'APPROVE' ? undefined : window.prompt(decision === 'REQUEST_EDIT' ? '请输入退回修改原因' : '请输入补充资料要求')
  if (decision !== 'APPROVE' && !reason?.trim()) return
  acting.value = true; error.value = ''
  try { task.value = await newsroomApi.humanReview(taskId.value, { decision, comments: decision === 'APPROVE' ? '用户确认继续交付' : undefined, revision_reason: decision === 'REQUEST_EDIT' ? (reason || undefined) : undefined, revision_requirements: decision === 'REQUEST_EDIT' ? [reason || ''] : decision === 'REQUEST_RESEARCH' ? [reason || ''] : [] }); notice.value = '人工审核决策已提交'; await load() } catch (e) { error.value = messageOf(e) } finally { acting.value = false }
}
async function confirmDelivery() { if (!window.confirm('确认当前交付材料？确认后任务将以服务端状态为准进入已交付。')) return; acting.value = true; try { task.value = await newsroomApi.confirmDelivery(taskId.value, true); notice.value = '交付确认已提交'; await load() } catch (e) { error.value = messageOf(e) } finally { acting.value = false } }
async function terminate() { showTerminate.value = false; acting.value = true; try { await newsroomApi.cancel(taskId.value); notice.value = '终止请求已提交'; await load() } catch (e) { error.value = messageOf(e) } finally { acting.value = false } }
async function exportFile() { try { const download = await newsroomApi.downloadDelivery(taskId.value); const url = URL.createObjectURL(download.blob); const anchor = document.createElement('a'); anchor.href = url; anchor.download = download.filename || `newsroom_${taskId.value}`; anchor.click(); URL.revokeObjectURL(url); notice.value = '交付材料已开始下载' } catch (e) { error.value = messageOf(e) } }
watch(taskId, () => { load() }); onMounted(() => { load(); timer = window.setInterval(() => { if (task.value && ['RUNNING', 'HUMAN_REVIEW'].includes(task.value.status)) load(true) }, 8000) }); onBeforeUnmount(() => { if (timer) window.clearInterval(timer) })
</script>

<template>
  <div class="page-heading task-detail-heading"><div><div class="eyebrow">TASK DETAIL</div><h1>任务详情</h1><p v-if="task">任务 {{ task.task_id }} · 最近更新 {{ formatTime(task.updated_at) }}</p></div><button class="btn btn-secondary" type="button" @click="router.push('/tasks')">返回历史记录</button></div>
  <NoticeBox v-if="error" tone="error" title="操作未完成" :text="error" /><NoticeBox v-if="notice" tone="success" title="操作成功" :text="notice" />
  <div v-if="loading" class="panel state-block"><strong>正在加载任务详情…</strong><span>正在读取该任务的执行记录。</span></div>
  <template v-else-if="task">
    <section class="panel task-overview"><div class="task-overview-main"><div class="eyebrow">{{ task.task_id }}</div><h2>{{ task.topic }}</h2><p>{{ task.description || '未提供补充说明' }}</p><div class="task-overview-meta"><StatusBadge :value="task.status" /><span>当前阶段：{{ stageLabel(task.current_stage) }}</span><span>创建于 {{ formatTime(task.created_at) }}</span></div></div><div class="task-overview-actions"><button v-if="canExecute" class="btn btn-primary" :disabled="acting" @click="perform('execute')">发起执行</button><button v-if="canRetry" class="btn btn-primary" :disabled="acting" @click="showRetry = true">重新执行</button><button v-if="canPause" class="btn btn-secondary" :disabled="acting" @click="perform('pause')">暂停</button><button v-if="canResume" class="btn btn-primary" :disabled="acting" @click="perform('resume')">继续</button><RouterLink v-if="article" :to="`/tasks/${task.task_id}/article`" class="btn btn-secondary">打开稿件</RouterLink><button v-if="canExport" class="btn btn-secondary" :disabled="acting" @click="exportFile">导出交付材料</button><button v-if="canConfirmDelivery" class="btn btn-primary" :disabled="acting" @click="confirmDelivery">确认交付</button><button v-if="canTerminate" class="btn btn-danger-outline" :disabled="acting" @click="showTerminate = true">终止</button></div></section>
    <section class="panel stage-panel"><div class="panel-title"><h2>采编流程</h2><span class="soft-label">服务端当前阶段：{{ stageLabel(task.current_stage) }}</span></div><div class="workflow-track"><div v-for="(stage, index) in workflowStages" :key="stage" class="workflow-step" :class="{ done: currentIndex > index, current: currentIndex === index }"><span>{{ index + 1 }}</span><small>{{ stageLabel(stage) }}</small></div></div><NoticeBox v-if="!workflowStages.includes(task.current_stage)" tone="warning" title="非主干阶段" :text="`${stageLabel(task.current_stage)}：页面展示服务端返回值，不对流程结果做前端推断。`" /><NoticeBox v-if="task.error" tone="error" title="任务执行异常" :text="task.error.message" /></section>
    <div class="detail-content-grid"><section class="panel"><div class="panel-title"><h2>执行日志</h2><span class="soft-label">{{ events.length > LOG_LIMIT ? `显示最近 ${visibleEvents.length} / 共 ${events.length} 条` : `${events.length} 条记录` }}</span></div><div v-if="!events.length" class="state-block compact-state"><strong>暂无执行日志</strong><span>服务端尚未返回执行事件。</span></div><div v-else class="log-scroll"><div v-for="event in visibleEvents" :key="event.log_id" class="detail-log-row"><span class="log-dot" :class="`log-dot-${event.status.toLowerCase()}`" /><div class="detail-log-body"><div><strong>{{ event.agent_name }}</strong><span class="event-status">{{ event.status }}</span><span class="event-duration">{{ duration(event) }}</span></div><p>{{ event.output_summary || event.error_message || event.input_summary || '节点已记录' }}</p><small>{{ formatTime(event.started_at) }}{{ event.finished_at ? ` — ${formatTime(event.finished_at)}` : '' }}</small></div></div></div></section>
      <aside class="detail-side"><section class="panel"><div class="panel-title"><h2>任务摘要</h2></div><dl class="detail-dl"><dt>报道要求</dt><dd>{{ task.requirements.style }} · {{ task.requirements.target_length }} 字</dd><dt>关注角度</dt><dd>{{ task.requirements.focus?.join('、') || '未指定' }}</dd><dt>当前稿件</dt><dd>{{ task.article_version ? `v${task.article_version}` : '尚未生成' }}</dd><dt>修改轮次</dt><dd>{{ task.revision_round }}</dd><dt>交付材料</dt><dd>{{ task.delivery ? `v${task.delivery.article_version} 已准备` : '暂无' }}</dd></dl></section><section class="panel"><div class="panel-title"><h2>稿件版本</h2><span class="soft-label">{{ versions.length }} 个版本</span></div><div v-if="!versions.length" class="muted">暂无稿件版本</div><RouterLink v-for="version in versions" :key="version.version_number" :to="`/tasks/${task.task_id}/article`" class="detail-version-row"><strong>v{{ version.version_number }}</strong><span>{{ version.title }}</span><small>{{ version.editor_name }} · {{ formatTime(version.created_at) }}</small></RouterLink></section></aside>
    </div>
    <section class="panel fact-panel"><div class="panel-title"><h2>事实核查</h2><span v-if="factReport" class="soft-label">关联 v{{ factReport.article_version }}</span></div><div v-if="!factReport" class="state-block compact-state"><strong>暂无事实核查报告</strong><span>页面不会用任务摘要推测详细结论。</span></div><template v-else><div class="check-scroll"><div class="check-group check-issues"><h3>问题（{{ factIssues.length }}）</h3><p v-if="!factIssues.length" class="muted">没有返回存在冲突、无法验证或部分验证的主张。</p><div v-for="claim in factIssues" :key="claim.claim" class="check-claim"><strong>{{ claim.result }} · {{ claim.claim }}</strong><span>{{ claim.reason }}</span></div></div><div class="check-group check-passed"><h3>已核实（{{ factPassed.length }}）</h3><p v-if="!factPassed.length" class="muted">暂无已验证主张。</p><div v-for="claim in factPassed" :key="claim.claim" class="check-claim"><strong>{{ claim.result }} · {{ claim.claim }}</strong><span>{{ claim.reason }}</span></div></div></div></template></section>
    <section class="panel special-panel"><div class="panel-title"><h2>专项检查</h2><span v-if="specialReport" class="soft-label">{{ specialReport.result }} · v{{ specialReport.article_version }}</span></div><p v-if="specialReport" class="summary-text">{{ specialReport.summary }}</p><div v-if="specialReport?.issues.length" class="check-scroll"><div class="special-issues"><div v-for="issue in specialReport.issues" :key="issue.category + issue.description"><strong>{{ issue.severity }} · {{ issue.category }}</strong><span>{{ issue.description }}</span></div></div></div><p v-else class="muted">暂无专项检查问题或报告。</p></section>
    <section class="panel delivery-panel"><div class="panel-title"><h2>交付材料</h2><span class="soft-label">{{ delivery ? '已准备' : '尚未准备' }}</span></div><div v-if="delivery" class="delivery-summary"><strong>材料包 {{ delivery.package_id }}</strong><span>稿件 v{{ delivery.article_version }} · 准备于 {{ formatTime(delivery.prepared_at) }}</span><span v-if="delivery.note">{{ delivery.note }}</span></div><p v-else class="muted">服务端尚未返回交付材料摘要。</p></section>
  </template>
  <section v-if="task && canHumanReview" class="panel human-actions"><div><h3>人工审核</h3><p>请根据当前稿件和服务端返回的审核信息选择后续操作。</p></div><div><button class="btn btn-secondary" :disabled="acting" @click="review('REQUEST_RESEARCH')">退回补充资料</button><button class="btn btn-secondary" :disabled="acting" @click="review('REQUEST_EDIT')">退回修改</button><button class="btn btn-primary" :disabled="acting" @click="review('APPROVE')">继续交付</button></div></section>
  <div v-else-if="!task" class="panel state-block"><strong>任务不存在或无法读取</strong><button class="btn btn-secondary" type="button" @click="load()">重试</button></div>
  <ConfirmDialog v-if="showTerminate" title="终止当前任务？" message="终止后任务不会继续推进，已产生的稿件和执行日志仍会保留。" confirm-text="确认终止" @cancel="showTerminate = false" @confirm="terminate" />
  <ConfirmDialog v-if="showRetry" title="重新执行失败任务？" message="任务将从选题规划阶段重新执行完整采编流程，并重新消耗模型与检索额度。若你曾手动修改过稿件，人工修改内容将被重新生成的稿件覆盖；历史版本仍可在版本历史中查看。" confirm-text="确认重新执行" @cancel="showRetry = false" @confirm="retryTask" />
</template>
