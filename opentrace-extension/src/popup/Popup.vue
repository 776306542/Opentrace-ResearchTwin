<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { AppState, MessageAction } from '../shared/types'
import { DEFAULT_STATE } from '../shared/types'
import { checkHealth } from '../shared/api'
import '../styles/popup.css'

const state = ref<AppState>({ ...DEFAULT_STATE })
const loading = ref(false)
const backendOnline = ref<boolean | null>(null)

const statusLabel = computed(() => {
  const map = { idle: 'Idle', recording: 'Recording', paused: 'Paused' } as const
  return map[state.value.status]
})

const statusClass = computed(() => `status-badge status-${state.value.status}`)

const sessionIdShort = computed(() => {
  const id = state.value.sessionId
  if (!id) return '—'
  return id.slice(0, 8) + '…'
})

async function sendAction(action: MessageAction): Promise<void> {
  loading.value = true
  try {
    const response = await chrome.runtime.sendMessage({ action })
    if (response?.state) {
      state.value = response.state
    }
    if (!response?.success && response?.error) {
      state.value.lastError = response.error
    }
  } catch (err) {
    state.value.lastError = err instanceof Error ? err.message : 'Operation failed'
  } finally {
    loading.value = false
    backendOnline.value = await checkHealth()
  }
}

async function refreshState(): Promise<void> {
  await sendAction('GET_STATE')
}

onMounted(async () => {
  backendOnline.value = await checkHealth()
  await refreshState()
})
</script>

<template>
  <div class="popup">
    <header class="header">
      <h1 class="title">OpenTrace</h1>
      <span :class="statusClass">{{ statusLabel }}</span>
    </header>

    <div v-if="backendOnline === false" class="alert alert-error">
      Backend offline — start OpenTrace Server (127.0.0.1:9876)
    </div>
    <div v-if="state.lastError" class="alert alert-warn">
      {{ state.lastError }}
    </div>

    <section class="info">
      <div class="info-row">
        <span class="label">Session ID</span>
        <span class="value mono" :title="state.sessionId ?? ''">{{ sessionIdShort }}</span>
      </div>
      <div class="info-row">
        <span class="label">Pages captured</span>
        <span class="value">{{ state.pageCount }}</span>
      </div>
    </section>

    <section class="actions">
      <button
        class="btn btn-primary"
        :disabled="loading || state.status === 'recording'"
        @click="sendAction('START_RESEARCH')"
      >
        Start research
      </button>
      <button
        class="btn"
        :disabled="loading || state.status !== 'recording'"
        @click="sendAction('PAUSE_RESEARCH')"
      >
        Pause capture
      </button>
      <button
        class="btn btn-danger"
        :disabled="loading || !state.sessionId"
        @click="sendAction('END_RESEARCH')"
      >
        End research
      </button>
      <button
        class="btn"
        :disabled="loading || !state.sessionId"
        @click="sendAction('SAVE_CURRENT_PAGE')"
      >
        Save current page
      </button>
      <button class="btn btn-ghost" :disabled="loading" @click="refreshState">
        Refresh status
      </button>
    </section>
  </div>
</template>
