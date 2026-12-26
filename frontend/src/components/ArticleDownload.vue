<script setup lang="ts">
import { onUnmounted, ref } from 'vue'
import axios from 'axios'
import { api, errorMessage } from '../api/auth'
import { useAuth } from '../stores/auth'

const props = defineProps<{ taskId: string }>()
const store = useAuth()
const format = ref('docx')
const busy = ref(false)
const message = ref('')
const failed = ref(false)
const controller = new AbortController()
onUnmounted(() => controller.abort())

async function download() {
  if (busy.value) return
  busy.value = true
  failed.value = false
  message.value = ''
  const token = store.token
  try {
    const { data, headers } = await api.get<Blob>(
      `/tasks/${encodeURIComponent(props.taskId)}/article/export`,
      { params: { format: format.value }, responseType: 'blob', signal: controller.signal },
    )
    if (controller.signal.aborted || store.token !== token) return
    const name = headers['content-disposition']?.match(/filename="([^"]+)"/i)?.[1]
    const version = headers['x-article-version']
    if (!name || !version) {
      failed.value = true
      message.value = '文件信息不完整，请刷新后重试'
      return
    }
    const link = document.createElement('a')
    link.href = URL.createObjectURL(data)
    link.download = name
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(link.href), 30000)
    message.value = `已发起 v${version} 下载，可按 Ctrl+J 查看`
  } catch (error) {
    if (axios.isCancel(error)) return
    failed.value = true
    message.value = errorMessage(error)
    if (axios.isAxiosError(error) && error.response?.data instanceof Blob) {
      const text = await error.response.data.text()
      try {
        message.value = JSON.parse(text).message || message.value
      } catch { /* 非 JSON 错误沿用默认提示。 */ }
    }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="export">
    <div class="controls">
      <select v-model="format" aria-label="导出格式" :disabled="busy">
        <option value="docx">Word (.docx)</option>
        <option value="md">Markdown (.md)</option>
        <option value="txt">纯文本 (.txt)</option>
        <option value="zip">交付包 (.zip)</option>
      </select>
      <button type="button" :disabled="busy" @click="download">{{ busy ? '准备中…' : '下载' }}</button>
    </div>
    <small v-if="message" :role="failed ? 'alert' : 'status'">{{ message }}</small>
  </div>
</template>

<style scoped>
.export { flex-shrink: 0; max-width: 238px; }
.controls { display: flex; align-items: center; justify-content: end; gap: 8px; }
select, button { padding: 6px 10px; font: inherit; font-size: 13px; border-radius: 8px; }
select { background: white; color: var(--ink); border: 1px solid var(--line); }
button { color: white; background: var(--ink); border-color: var(--ink); }
small { text-align: right; font-size: 12px; }
</style>
